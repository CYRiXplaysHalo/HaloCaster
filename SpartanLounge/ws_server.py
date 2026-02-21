#!/usr/bin/env python3
"""
SpartanLounge.gg - HaloCaster WebSocket Stats Server

Receives live game data from HaloCaster dedicated servers and
broadcasts it to website viewers in real-time via WebSocket.

Runs on the SpartanLounge container (10.10.10.2) on port 9090.

Architecture:
  HaloCaster dedi servers --> ws_server.py:9090 --> Browser viewers
  (HTTP webhooks + WS:3333)    (aiohttp)            (WebSocket)

How it works:
  1. Each HaloCaster dedi server registers via POST /webhook/register
     (sending its overlay host IP and port, typically 3333)
  2. This server assigns a slot ID and connects BACK to the dedi's
     WebSocket server on port 3333 to receive full game data
  3. HaloCaster also pushes scoreboards and kill events via HTTP webhooks
  4. All received data is broadcast to browser viewers via WebSocket on /ws
  5. Each message includes a server_id so browsers can tell servers apart

Supports 10+ simultaneous dedicated servers.

HaloCaster dedi config should be set to:
  vps_host = 10.10.10.2  (SpartanLounge container, internal)
  vps_port = 9090
"""

import asyncio
import json
import time
import logging

from aiohttp import web, WSMsgType, ClientSession

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
log = logging.getLogger('ws_server')

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
games = {}              # slot -> game info dict
next_slot = 1
browser_clients = set() # Connected browser WebSocket responses
dedi_tasks = {}         # slot -> asyncio.Task for WS client to dedi


# ---------------------------------------------------------------------------
# Dedi WebSocket Client (connects BACK to each dedi's overlay WS on :3333)
# ---------------------------------------------------------------------------
async def _connect_dedi(slot, host, port):
    """Maintain a persistent WS connection to a dedi server's overlay port."""
    uri = f"ws://{host}:{port}"
    session = ClientSession()
    try:
        while slot in games:
            try:
                log.info(f"[Slot {slot}] Connecting to dedi at {uri}")
                async with session.ws_connect(uri, heartbeat=20, timeout=10) as ws:
                    log.info(f"[Slot {slot}] Connected to dedi at {uri}")
                    games[slot]['connected'] = True
                    await _broadcast({
                        'type': 'server_status',
                        'server_id': slot,
                        'status': 'connected',
                        'host': host
                    })

                    async for msg in ws:
                        if msg.type == WSMsgType.TEXT:
                            try:
                                data = json.loads(msg.data)
                                games[slot]['game_data'] = data
                                games[slot]['last_seen'] = time.time()
                                games[slot]['player_names'] = data.get('player_names', [])
                                games[slot]['map'] = data.get('map_name', data.get('map', ''))

                                await _broadcast({
                                    'type': 'game_data',
                                    'server_id': slot,
                                    'host': host,
                                    'data': data
                                })
                            except json.JSONDecodeError:
                                pass
                        elif msg.type in (WSMsgType.CLOSED, WSMsgType.ERROR):
                            break

                    games[slot]['connected'] = False

            except Exception as e:
                log.warning(f"[Slot {slot}] WS error: {e}")
                if slot in games:
                    games[slot]['connected'] = False

            if slot in games:
                log.info(f"[Slot {slot}] Reconnecting in 5s...")
                await asyncio.sleep(5)
    finally:
        await session.close()


# ---------------------------------------------------------------------------
# Browser Broadcasting
# ---------------------------------------------------------------------------
async def _broadcast(payload):
    """Send a JSON payload to every connected browser viewer."""
    if not browser_clients:
        return
    msg = json.dumps(payload)
    dead = set()
    for ws in browser_clients:
        try:
            await ws.send_str(msg)
        except Exception:
            dead.add(ws)
    browser_clients -= dead


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------
def _find_slot_by_host(host, remote=None):
    """Find slot number for a given dedi host IP, falling back to request.remote."""
    for slot, game in games.items():
        if game['host'] == host:
            return slot
    # Fallback: match by the actual source IP (request.remote)
    if remote and remote != host:
        for slot, game in games.items():
            if game['host'] == remote or game.get('remote') == remote:
                return slot
    return None


async def _auto_register(host, remote):
    """Auto-register a dedi that sends data without registering first."""
    global next_slot
    slot = str(next_slot)
    next_slot += 1
    games[slot] = {
        'host': remote,  # Use actual source IP as the canonical host
        'remote': remote,
        'port': '3333',
        'player_names': [],
        'map': '',
        'scores': {},
        'game_data': {},
        'scoreboard': {},
        'killfeed': [],
        'label': f'Server {slot}',
        'connected': False,
        'last_seen': time.time(),
    }
    log.info(f"[Auto-Register] New slot {slot}: {remote} (payload host: {host})")
    dedi_tasks[slot] = asyncio.create_task(_connect_dedi(slot, remote, '3333'))
    await _broadcast({
        'type': 'server_added',
        'server_id': slot,
        'server': _sanitize_game(games[slot]),
    })
    return slot


def _sanitize_game(game):
    """Return a browser-safe summary of a game slot (no raw game_data)."""
    return {
        'host': game['host'],
        'map': game['map'],
        'player_names': game['player_names'],
        'scoreboard': game.get('scoreboard', {}),
        'killfeed': game.get('killfeed', [])[-10:],
        'label': game['label'],
        'connected': game.get('connected', False),
        'last_seen': game['last_seen'],
    }


# ---------------------------------------------------------------------------
# HTTP Webhook Handlers  (called by HaloCaster dedi servers)
# ---------------------------------------------------------------------------
async def webhook_register(request):
    """POST /webhook/register - Dedi server announces itself."""
    global next_slot
    try:
        data = await request.json()
    except Exception:
        return web.json_response({'error': 'invalid json'}, status=400)

    host = data.get('host', request.remote)
    port = data.get('port', '3333')

    # Re-register if host already known
    for slot, game in games.items():
        if game['host'] == host:
            game['port'] = port
            game['last_seen'] = time.time()
            # Restart WS client if dead
            if slot not in dedi_tasks or dedi_tasks[slot].done():
                dedi_tasks[slot] = asyncio.create_task(_connect_dedi(slot, host, port))
            log.info(f"[Register] Slot {slot} updated: {host}:{port}")
            return web.json_response({'slot': slot, 'status': 'updated'})

    # New registration
    slot = str(next_slot)
    next_slot += 1
    games[slot] = {
        'host': host,
        'remote': request.remote,
        'port': port,
        'player_names': [],
        'map': '',
        'scores': {},
        'game_data': {},
        'scoreboard': {},
        'killfeed': [],
        'label': f'Server {slot}',
        'connected': False,
        'last_seen': time.time(),
    }

    dedi_tasks[slot] = asyncio.create_task(_connect_dedi(slot, host, port))
    log.info(f"[Register] New slot {slot}: {host}:{port}")

    # Notify browsers
    await _broadcast({
        'type': 'server_added',
        'server_id': slot,
        'server': _sanitize_game(games[slot]),
    })

    return web.json_response({'slot': slot, 'status': 'registered'})


async def webhook_scoreboard(request):
    """POST /webhook/scoreboard - Live scoreboard push from dedi."""
    try:
        data = await request.json()
    except Exception:
        return web.json_response({'error': 'invalid json'}, status=400)

    log.debug(f"[Scoreboard] Data from {request.remote}: {json.dumps(data)[:200]}")

    host = data.get('host', request.remote)
    slot = _find_slot_by_host(host, request.remote)

    # Auto-register if unknown
    if not slot:
        slot = await _auto_register(host, request.remote)

    games[slot]['scoreboard'] = data
    games[slot]['last_seen'] = time.time()
    await _broadcast({
        'type': 'scoreboard',
        'server_id': slot,
        'host': request.remote,
        'data': data,
    })

    return web.json_response({'status': 'ok'})


async def webhook_killfeed(request):
    """POST /webhook/killfeed - Kill event push from dedi."""
    try:
        data = await request.json()
    except Exception:
        return web.json_response({'error': 'invalid json'}, status=400)

    host = data.get('host', request.remote)
    slot = _find_slot_by_host(host, request.remote)

    if not slot:
        slot = await _auto_register(host, request.remote)

    entry = {**data, 'timestamp': time.time()}
    games[slot]['killfeed'].append(entry)
    games[slot]['killfeed'] = games[slot]['killfeed'][-50:]
    games[slot]['last_seen'] = time.time()
    await _broadcast({
        'type': 'killfeed',
        'server_id': slot,
        'host': request.remote,
        'data': data,
    })

    return web.json_response({'status': 'ok'})


async def webhook_game(request):
    """POST /webhook/game - Game end notification."""
    log.info(f"[Webhook] Game end from {request.remote}")
    host = request.remote

    slot = _find_slot_by_host(host, request.remote)
    if slot:
        await _broadcast({
            'type': 'game_end',
            'server_id': slot,
            'host': host,
        })

    return web.json_response({'status': 'ok'})


# ---------------------------------------------------------------------------
# WebSocket Handler  (browser viewers connect here)
# ---------------------------------------------------------------------------
async def ws_handler(request):
    """GET /ws - Browser viewer WebSocket connection."""
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)
    browser_clients.add(ws)
    log.info(f"[Browser] Connected ({len(browser_clients)} viewers)")

    # Send current state of all active servers
    now = time.time()
    active = {}
    for k, v in games.items():
        if now - v['last_seen'] < 300:
            active[k] = _sanitize_game(v)

    await ws.send_str(json.dumps({'type': 'init', 'servers': active}))

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    # Clients can request a full refresh
                    if data.get('action') == 'refresh':
                        now = time.time()
                        active = {}
                        for k, v in games.items():
                            if now - v['last_seen'] < 300:
                                active[k] = _sanitize_game(v)
                        await ws.send_str(json.dumps({
                            'type': 'init',
                            'servers': active,
                        }))
                except json.JSONDecodeError:
                    pass
            elif msg.type in (WSMsgType.CLOSED, WSMsgType.ERROR):
                break
    finally:
        browser_clients.discard(ws)
        log.info(f"[Browser] Disconnected ({len(browser_clients)} viewers)")

    return ws


# ---------------------------------------------------------------------------
# REST API  (for polling / debugging)
# ---------------------------------------------------------------------------
async def api_games(request):
    """GET /api/halocaster - List all active game servers."""
    now = time.time()
    result = {}
    for k, v in games.items():
        if now - v['last_seen'] < 300:
            result[k] = _sanitize_game(v)
    return web.json_response(result)


async def api_scoreboard(request):
    """GET /api/scoreboard/{slot} - Get scoreboard for a specific server."""
    slot = request.match_info['slot']
    if slot in games:
        return web.json_response(games[slot].get('scoreboard', {}))
    return web.json_response({'error': 'not found'}, status=404)


async def api_killfeed(request):
    """GET /api/killfeed/{slot} - Get recent kills for a specific server."""
    slot = request.match_info['slot']
    if slot in games:
        return web.json_response(games[slot].get('killfeed', []))
    return web.json_response({'error': 'not found'}, status=404)


async def api_server_detail(request):
    """GET /api/server/{slot} - Get full detail for a specific server."""
    slot = request.match_info['slot']
    if slot in games:
        game = games[slot]
        return web.json_response({
            **_sanitize_game(game),
            'game_data': game.get('game_data', {}),
        })
    return web.json_response({'error': 'not found'}, status=404)


# ---------------------------------------------------------------------------
# Background Tasks
# ---------------------------------------------------------------------------
async def _cleanup_stale(app):
    """Remove servers that haven't sent data in 5 minutes."""
    while True:
        await asyncio.sleep(60)
        now = time.time()
        stale = [k for k, v in games.items() if now - v['last_seen'] > 300]
        for slot in stale:
            log.info(f"[Cleanup] Removing stale slot {slot} ({games[slot]['host']})")
            del games[slot]
            if slot in dedi_tasks:
                dedi_tasks[slot].cancel()
                del dedi_tasks[slot]
            await _broadcast({
                'type': 'server_removed',
                'server_id': slot,
            })


async def on_startup(app):
    app['cleanup_task'] = asyncio.create_task(_cleanup_stale(app))


async def on_cleanup(app):
    app['cleanup_task'].cancel()
    for task in dedi_tasks.values():
        task.cancel()


# ---------------------------------------------------------------------------
# CORS middleware (allow browser connections from any origin)
# ---------------------------------------------------------------------------
@web.middleware
async def cors_middleware(request, handler):
    if request.method == 'OPTIONS':
        resp = web.Response()
    else:
        resp = await handler(request)
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    return resp


# ---------------------------------------------------------------------------
# App Setup
# ---------------------------------------------------------------------------
def create_app():
    app = web.Application(middlewares=[cors_middleware])
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    # Webhook endpoints (HaloCaster dedi servers push here)
    app.router.add_post('/webhook/register', webhook_register)
    app.router.add_post('/webhook/scoreboard', webhook_scoreboard)
    app.router.add_post('/webhook/killfeed', webhook_killfeed)
    app.router.add_post('/webhook/game', webhook_game)

    # WebSocket endpoint (browser viewers connect here)
    app.router.add_get('/ws', ws_handler)

    # REST API (polling / debug)
    app.router.add_get('/api/halocaster', api_games)
    app.router.add_get('/api/scoreboard/{slot}', api_scoreboard)
    app.router.add_get('/api/killfeed/{slot}', api_killfeed)
    app.router.add_get('/api/server/{slot}', api_server_detail)

    return app


if __name__ == '__main__':
    app = create_app()
    log.info("Starting SpartanLounge.gg WebSocket Stats Server on port 9090")
    web.run_app(app, host='0.0.0.0', port=9090)
