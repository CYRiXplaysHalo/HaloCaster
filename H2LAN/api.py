"""
api.py - FastAPI application with WebSocket for H2LAN engine connections
and REST endpoints for matchmaking/stats.

Server-routed Discord OAuth: exe opens browser -> spartanlounge.gg -> Discord
-> spartanlounge.gg sets cookie + redirects to localhost with engine token.
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from typing import Dict, Set, List
import json
import os
import asyncio
import secrets
import logging
import urllib.parse
import time

import aiohttp

from auth import (
    exchange_code, get_discord_user,
    create_session_token, verify_session_token,
    create_engine_token, verify_engine_token, verify_engine_token_allow_expired,
    store_engine_nonce, consume_engine_nonce, get_engine_oauth_url,
    get_web_oauth_url,
    DISCORD_ENGINE_REDIRECT_URI, DISCORD_WEB_REDIRECT_URI,
)
from matchmaking import MatchmakingEngine, QueuePlayer
from proxmox import ProxmoxClient, ProxmoxError
from db import init_db, get_connection, users, playlists, matches, match_players

import sqlalchemy as sa

log = logging.getLogger("h2lan")


# --- H2LAN client version management ---
# Update these when pushing a new client build.
# Clients check on startup (version.json) AND at login (/auth/token).
# Connected engines get a push notification via WebSocket.
LATEST_H2LAN_VERSION = "v1.04.000"
H2LAN_DOWNLOAD_URL = "https://spartanlounge.gg/downloads/H2LAN.exe"


def _read_version_json():
    """Try to read version from /var/www/downloads/version.json if it exists."""
    try:
        with open("/var/www/downloads/version.json") as f:
            data = json.load(f)
        return data.get("version", LATEST_H2LAN_VERSION), data.get("url", H2LAN_DOWNLOAD_URL)
    except Exception:
        return LATEST_H2LAN_VERSION, H2LAN_DOWNLOAD_URL


def fetch_emblem_urls(discord_ids: list) -> dict:
    """Batch-fetch emblem_url for a list of discord_ids from the DB."""
    if not discord_ids:
        return {}
    with get_connection() as conn:
        rows = conn.execute(
            sa.select(users.c.discord_id, users.c.emblem_url)
            .where(users.c.discord_id.in_(discord_ids))
        ).fetchall()
    return {r.discord_id: (r.emblem_url or "") for r in rows}


# --- App setup ---

app = FastAPI(title="H2LAN Server")

engine = MatchmakingEngine()
proxmox = ProxmoxClient()
ws_connections: Set[WebSocket] = set()
engine_connections: Dict[str, "EngineConnection"] = {}
ws_user_info: Dict[WebSocket, dict] = {}  # authenticated WS -> {discord_id, username, emblem_url}
private_lobbies: Dict[str, dict] = {}  # lobby_id -> {id, host_id, host_name, password, players: [...]}


# --- HaloCaster live game state (received from ws_server.py:9090) ---
HALOCASTER_WS_URL = os.environ.get("HALOCASTER_WS_URL", "ws://127.0.0.1:9090/ws")

halocaster_servers: Dict[str, dict] = {}   # slot -> {host, map, player_names, scoreboard, killfeed, ...}
halocaster_killfeed: List[dict] = []       # global killfeed (last 50 events)

# Grace period for browser-only users who disconnect briefly (tab sleep, network hiccup).
# Keeps them in the online list for a few seconds so the UI doesn't flicker.
WEB_USER_GRACE_SECONDS = 10
recent_web_users: Dict[str, dict] = {}    # discord_id -> {username, emblem_url, ping, disconnected_at}


class EngineConnection:
    __slots__ = ("ws", "discord_id", "username", "mode", "state", "public_ip")

    def __init__(self, ws: WebSocket, discord_id: str, username: str, public_ip: str = ""):
        self.ws = ws
        self.discord_id = discord_id
        self.username = username
        self.mode = "client"
        self.state = {}
        self.public_ip = public_ip


@app.on_event("startup")
async def startup():
    init_db()
    engine.set_match_ready_callback(on_match_ready)
    asyncio.create_task(periodic_broadcast())
    asyncio.create_task(halocaster_ws_client())


async def on_match_ready(series):
    """Called when matchmaking pops or a private match starts.
    Provisions a Proxmox LXC container to host the game server."""
    if not proxmox.configured:
        log.warning("[Proxmox] Not configured — skipping container provisioning")
        series.status = "ready"
        await broadcast_full_state()
        return

    series.status = "provisioning"
    await broadcast_full_state()

    try:
        result = await proxmox.provision_game_server(
            series.series_id, match_label=series.series_label
        )
        series.container_vmid = result["vmid"]
        series.container_ip = result["ip"]
        series.status = "ready"
        log.info(f"[Match] Server ready for {series.series_id}: "
                 f"VMID={result['vmid']} IP={result['ip']}")

        # Notify matched players' engines with the server IP
        all_players = series.red_team + series.blue_team
        for discord_id in all_players:
            await send_to_engine(discord_id, {
                "type": "match_server",
                "series_id": series.series_id,
                "server_ip": series.container_ip,
                "team": "RED" if discord_id in series.red_team else "BLUE",
            })

    except ProxmoxError as e:
        log.error(f"[Match] Failed to provision server: {e}")
        series.status = "error"

    await broadcast_full_state()


async def halocaster_ws_client():
    """Connect to ws_server.py and receive live game data from HaloCaster dedis."""
    global halocaster_servers, halocaster_killfeed
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                log.info(f"[HaloCaster] Connecting to {HALOCASTER_WS_URL}")
                async with session.ws_connect(HALOCASTER_WS_URL, heartbeat=30, timeout=10) as ws:
                    log.info("[HaloCaster] Connected to ws_server")
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            try:
                                data = json.loads(msg.data)
                                msg_type = data.get("type", "")

                                if msg_type == "init":
                                    # Full state of all active servers
                                    halocaster_servers = data.get("servers", {})

                                elif msg_type == "server_added":
                                    sid = str(data.get("server_id", ""))
                                    if sid:
                                        halocaster_servers[sid] = data.get("server", {})

                                elif msg_type == "server_removed":
                                    sid = str(data.get("server_id", ""))
                                    halocaster_servers.pop(sid, None)

                                elif msg_type == "scoreboard":
                                    sid = str(data.get("server_id", ""))
                                    if sid and sid in halocaster_servers:
                                        halocaster_servers[sid]["scoreboard"] = data.get("data", {})

                                elif msg_type == "killfeed":
                                    sid = str(data.get("server_id", ""))
                                    kill_data = data.get("data", {})
                                    kill_data["server_id"] = sid
                                    kill_data["timestamp"] = time.time()
                                    halocaster_killfeed.append(kill_data)
                                    halocaster_killfeed = halocaster_killfeed[-50:]
                                    # Also append to per-server killfeed
                                    if sid and sid in halocaster_servers:
                                        kf = halocaster_servers[sid].get("killfeed", [])
                                        kf.append(kill_data)
                                        halocaster_servers[sid]["killfeed"] = kf[-20:]

                                elif msg_type == "game_data":
                                    sid = str(data.get("server_id", ""))
                                    if sid and sid in halocaster_servers:
                                        gd = data.get("data", {})
                                        halocaster_servers[sid]["game_data"] = gd
                                        halocaster_servers[sid]["map"] = gd.get("map_name", gd.get("map", ""))
                                        halocaster_servers[sid]["player_names"] = gd.get("player_names", [])

                                elif msg_type == "game_end":
                                    sid = str(data.get("server_id", ""))
                                    if sid and sid in halocaster_servers:
                                        halocaster_servers[sid]["scoreboard"] = {}
                                        halocaster_servers[sid]["killfeed"] = []
                                        halocaster_servers[sid]["game_data"] = {}

                                elif msg_type == "server_status":
                                    sid = str(data.get("server_id", ""))
                                    if sid and sid in halocaster_servers:
                                        halocaster_servers[sid]["connected"] = data.get("status") == "connected"

                            except json.JSONDecodeError:
                                pass
                        elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break
        except Exception as e:
            log.warning(f"[HaloCaster] WS connection error: {e}")
        # Reconnect after 5s
        log.info("[HaloCaster] Reconnecting in 5s...")
        await asyncio.sleep(5)


def build_voice_participants_list():
    """Build voice participants list for broadcast."""
    return [
        {"discord_id": vp.discord_id, "username": vp.username,
         "avatar_url": vp.avatar_url, "emblem_url": vp.emblem_url,
         "muted": vp.muted}
        for vp in voice_participants.values()
    ]


def build_private_lobbies_list():
    """Build lobby list for broadcast (never exposes passwords)."""
    return [
        {
            "id": lobby["id"],
            "host_id": lobby["host_id"],
            "host_name": lobby["host_name"],
            "has_password": bool(lobby["password"]),
            "players": lobby["players"],
        }
        for lobby in private_lobbies.values()
    ]


def build_full_state():
    """Build the complete widget state: queues, online users, voice, etc."""
    state = engine.get_state()
    state["online_users"] = build_online_users_list()
    state["voice_participants"] = build_voice_participants_list()
    state["private_lobbies"] = build_private_lobbies_list()
    state["halocaster"] = {
        "servers": halocaster_servers,
        "killfeed": halocaster_killfeed[-20:],
    }
    return state


async def broadcast_full_state():
    """Broadcast everything in one message."""
    await broadcast("state", build_full_state())


async def periodic_broadcast():
    """Broadcast full widget state every 1s."""
    sweep_counter = 0
    while True:
        await asyncio.sleep(1)
        try:
            sweep_counter += 1
            if sweep_counter >= 60:
                sweep_counter = 0
                engine.sweep_expired()
            await broadcast_full_state()
        except Exception:
            pass


async def broadcast(event: str, data: dict):
    message = json.dumps({"event": event, "data": data})
    dead = set()
    for ws in ws_connections:
        try:
            await ws.send_text(message)
        except Exception:
            dead.add(ws)
    ws_connections.difference_update(dead)
    for ws in dead:
        removed = ws_user_info.pop(ws, None)
        if removed:
            _add_to_grace_period(removed)


def _add_to_grace_period(removed_info: dict):
    """Add a disconnected browser user to the grace period so they don't
    instantly vanish from the online list."""
    did = removed_info.get("discord_id")
    if not did:
        return
    # Only add if they don't have another active browser WS
    still_connected = any(
        info["discord_id"] == did for info in ws_user_info.values()
    )
    if not still_connected:
        recent_web_users[did] = {
            "username": removed_info.get("username", ""),
            "emblem_url": removed_info.get("emblem_url", ""),
            "ping": removed_info.get("ping", 0),
            "disconnected_at": time.time(),
        }


# --- Online Users tracking ---

def build_online_users_list():
    """Build deduplicated list of authenticated online users with engine info.
    Includes users from BOTH browser WS and engine connections so that
    closing the browser doesn't remove someone whose engine is still connected."""
    seen = set()
    discord_ids = []

    # Collect discord_ids from browser WS connections
    for info in ws_user_info.values():
        did = info["discord_id"]
        if did not in seen:
            seen.add(did)
            discord_ids.append(did)

    # Also collect discord_ids from engine connections (may not have browser open)
    for did, ec in engine_connections.items():
        if did not in seen:
            seen.add(did)
            discord_ids.append(did)

    emblems = fetch_emblem_urls(discord_ids)
    user_list = []
    seen2 = set()

    # First pass: users with browser WS open
    for info in ws_user_info.values():
        did = info["discord_id"]
        if did in seen2:
            continue
        seen2.add(did)
        ping = info.get("ping", 0)
        ec = engine_connections.get(did)
        if ec:
            # Always read ping from the live engine state, not the stale
            # ws_user_info copy which resets to 0 when the browser WS reconnects.
            conn_info = (ec.state.get("connection") or {}) if ec.state else {}
            raw_ping = conn_info.get("ping", 0)
            if isinstance(raw_ping, int) and raw_ping > 0:
                ping = min(raw_ping, 9999)
        entry = {
            "discord_id": did,
            "username": info["username"],
            "emblem_url": emblems.get(did, ""),
            "ping": ping,
        }
        if ec:
            entry["engine"] = True
            entry["state"] = ec.state
        user_list.append(entry)

    # Second pass: engine-only users (no browser open)
    for did, ec in engine_connections.items():
        if did in seen2:
            continue
        seen2.add(did)
        engine_ping = 0
        conn_info = (ec.state.get("connection") or {}) if ec.state else {}
        raw_ping = conn_info.get("ping", 0)
        if isinstance(raw_ping, int) and raw_ping > 0:
            engine_ping = min(raw_ping, 9999)
        entry = {
            "discord_id": did,
            "username": ec.username,
            "emblem_url": emblems.get(did, ""),
            "ping": engine_ping,
            "engine": True,
            "state": ec.state,
        }
        user_list.append(entry)

    # Third pass: recently disconnected browser users (grace period).
    # Prevents flickering when a browser tab sleeps or WS hiccups.
    now = time.time()
    for did, info in list(recent_web_users.items()):
        if now - info["disconnected_at"] > WEB_USER_GRACE_SECONDS:
            del recent_web_users[did]
            continue
        if did in seen2:
            # Already in the list via active WS or engine — remove from grace
            del recent_web_users[did]
            continue
        seen2.add(did)
        user_list.append({
            "discord_id": did,
            "username": info["username"],
            "emblem_url": info.get("emblem_url", ""),
            "ping": info.get("ping", 0),
        })

    return user_list


async def broadcast_online_users():
    """Broadcast online users to all WS clients."""
    await broadcast("online_users", {"users": build_online_users_list()})


# --- Auth endpoints (server-routed Discord OAuth) ---

@app.get("/auth/engine-login")
async def engine_login(nonce: str = "", redirect_port: int = 18943):
    """Exe opens browser here. Redirects to Discord."""
    if not nonce:
        raise HTTPException(400, "Missing nonce")
    store_engine_nonce(nonce, redirect_port)
    return RedirectResponse(get_engine_oauth_url(nonce, redirect_port))


@app.get("/auth/engine-callback")
async def engine_callback(code: str = "", state: str = ""):
    """Discord redirects here. Sets browser cookie + redirects to localhost."""
    if not code or not state:
        raise HTTPException(400, "Missing code or state")

    parts = state.split(":", 1)
    if len(parts) != 2:
        raise HTTPException(400, "Invalid state")
    nonce, port_str = parts
    try:
        redirect_port = int(port_str)
    except ValueError:
        raise HTTPException(400, "Invalid port in state")

    stored_port = consume_engine_nonce(nonce)
    if stored_port is None:
        return HTMLResponse("<h2>Login expired. Please try again from H2LAN.</h2>", 400)
    if stored_port != redirect_port:
        return HTMLResponse("<h2>Login mismatch. Please try again from H2LAN.</h2>", 400)

    token_data = await exchange_code(code, redirect_uri=DISCORD_ENGINE_REDIRECT_URI)
    if not token_data:
        return HTMLResponse("<h2>Discord login failed. Please try again.</h2>", 400)

    discord_user = await get_discord_user(token_data["access_token"])
    if not discord_user:
        return HTMLResponse("<h2>Failed to get Discord profile. Please try again.</h2>", 400)

    # Upsert user in database
    with get_connection() as conn:
        existing = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_user.id)
        ).fetchone()
        if existing:
            conn.execute(
                users.update()
                .where(users.c.discord_id == discord_user.id)
                .values(username=discord_user.username, avatar_url=discord_user.avatar_url)
            )
        else:
            conn.execute(
                users.insert().values(
                    discord_id=discord_user.id,
                    username=discord_user.username,
                    avatar_url=discord_user.avatar_url,
                )
            )
        conn.commit()

    # Create tokens
    engine_token = create_engine_token(discord_user.id, discord_user.username)
    session_token = create_session_token(discord_user.id, discord_user.username)

    # Redirect to localhost with engine token (exe gets it)
    params = urllib.parse.urlencode({
        "engine_token": engine_token,
        "discord_id": discord_user.id,
        "username": discord_user.username,
    })
    redirect_url = f"http://localhost:{redirect_port}/callback?{params}"

    # Set browser cookie (website is logged in) + redirect to exe
    response = RedirectResponse(redirect_url)
    response.set_cookie("session", session_token, httponly=True, secure=True,
                         samesite="lax", max_age=86400)
    return response


@app.get("/auth/web-login")
async def web_login():
    """Browser-only Discord login (mobile/web). No exe needed."""
    return RedirectResponse(get_web_oauth_url())


@app.get("/auth/callback")
async def web_callback(code: str = ""):
    """Discord redirects here for browser-only login. Sets cookie, redirects to site."""
    if not code:
        raise HTTPException(400, "Missing code")

    token_data = await exchange_code(code, redirect_uri=DISCORD_WEB_REDIRECT_URI)
    if not token_data:
        return HTMLResponse("<h2>Discord login failed. Please try again.</h2>", 400)

    discord_user = await get_discord_user(token_data["access_token"])
    if not discord_user:
        return HTMLResponse("<h2>Failed to get Discord profile. Please try again.</h2>", 400)

    with get_connection() as conn:
        existing = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_user.id)
        ).fetchone()
        if existing:
            conn.execute(
                users.update()
                .where(users.c.discord_id == discord_user.id)
                .values(username=discord_user.username, avatar_url=discord_user.avatar_url)
            )
        else:
            conn.execute(
                users.insert().values(
                    discord_id=discord_user.id,
                    username=discord_user.username,
                    avatar_url=discord_user.avatar_url,
                )
            )
        conn.commit()

    session_token = create_session_token(discord_user.id, discord_user.username)

    # Return an intermediate HTML page instead of a 302 redirect.
    # Mobile Safari drops cookies set on redirect responses after
    # cross-origin navigations (Discord -> spartanlounge.gg), so we need
    # the browser to actually render a response and store the cookie
    # before navigating to the home page.
    html = (
        "<html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width'>"
        "</head><body>"
        "<p>Logged in — redirecting...</p>"
        "<script>window.location.replace('https://spartanlounge.gg');</script>"
        "<noscript><a href='https://spartanlounge.gg'>Continue</a></noscript>"
        "</body></html>"
    )
    response = HTMLResponse(html)
    response.set_cookie("session", session_token, httponly=True, secure=True,
                         samesite="lax", max_age=86400)
    return response


@app.get("/auth/me")
async def get_me(request: Request):
    """Get current logged-in user from session cookie."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    with get_connection() as conn:
        row = conn.execute(
            sa.select(users).where(users.c.discord_id == payload["sub"])
        ).fetchone()

    if not row:
        raise HTTPException(404, "User not found")

    return {
        "discord_id": row.discord_id,
        "username": row.username,
        "avatar_url": row.avatar_url,
        "mmr": row.mmr,
        "display_name": getattr(row, "display_name", None) or "",
        "emblem_url": getattr(row, "emblem_url", None) or "",
        "twitter": getattr(row, "twitter", None) or "",
        "twitch": getattr(row, "twitch_name", None) or "",
        "youtube": getattr(row, "youtube", None) or "",
    }


@app.post("/auth/token")
async def auth_token(request: Request):
    """Exchange a Discord access_token for an engine_token.
    Used by the exe during silent re-auth (auto-login) when it already
    has a valid Discord token but needs a server engine_token."""
    body = await request.json()
    access_token = body.get("access_token", "")
    if not access_token:
        raise HTTPException(400, "Missing access_token")

    discord_user = await get_discord_user(access_token)
    if not discord_user:
        raise HTTPException(401, "Invalid Discord token")

    # Upsert user
    with get_connection() as conn:
        existing = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_user.id)
        ).fetchone()
        if existing:
            conn.execute(
                users.update()
                .where(users.c.discord_id == discord_user.id)
                .values(username=discord_user.username, avatar_url=discord_user.avatar_url)
            )
        else:
            conn.execute(
                users.insert().values(
                    discord_id=discord_user.id,
                    username=discord_user.username,
                    avatar_url=discord_user.avatar_url,
                )
            )
        conn.commit()

    engine_token = create_engine_token(discord_user.id, discord_user.username)
    session_token = create_session_token(discord_user.id, discord_user.username)

    latest_ver, dl_url = _read_version_json()
    response = JSONResponse({
        "engine_token": engine_token,
        "discord_id": discord_user.id,
        "username": discord_user.username,
        "latest_version": latest_ver,
        "download_url": dl_url,
    })
    response.set_cookie("session", session_token, httponly=True, secure=True,
                         samesite="lax", max_age=86400)
    return response


@app.get("/auth/logout")
async def logout():
    response = RedirectResponse("/")
    response.delete_cookie("session", secure=True, samesite="lax")
    return response


@app.post("/api/profile")
async def update_profile(request: Request):
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    body = await request.json()
    with get_connection() as conn:
        conn.execute(
            users.update()
            .where(users.c.discord_id == payload["sub"])
            .values(
                display_name=body.get("display_name", "")[:32],
                emblem_url=body.get("emblem_url", "")[:256],
                twitter=body.get("twitter", "")[:64],
                twitch_name=body.get("twitch", "")[:64],
                youtube=body.get("youtube", "")[:64],
            )
        )
        conn.commit()
    return {"ok": True}


# --- Push update notification to all connected engines ---

@app.post("/api/push-update")
async def push_update():
    """Push update_available to all connected engines.
    Call this after deploying a new H2LAN.exe + version.json."""
    latest_ver, dl_url = _read_version_json()
    msg = json.dumps({
        "type": "update_available",
        "version": latest_ver,
        "url": dl_url,
    })
    count = 0
    for ec in list(engine_connections.values()):
        try:
            await ec.ws.send_text(msg)
            count += 1
        except Exception:
            pass
    return {"ok": True, "notified": count, "version": latest_ver}


# --- Queue endpoints ---

@app.get("/api/queues")
async def get_queues():
    return engine.get_state()


@app.post("/api/queue/join")
async def queue_join(request: Request):
    """Join a matchmaking queue."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    body = await request.json()
    playlist = body.get("playlist", "")
    if not playlist:
        raise HTTPException(400, "Missing playlist")

    discord_id = payload["sub"]
    username = payload.get("username", "")

    # Get MMR + emblem from DB
    mmr = 500
    emblem_url = ""
    with get_connection() as conn:
        row = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_id)
        ).fetchone()
        if row:
            mmr = row.mmr or 500
            emblem_url = getattr(row, "emblem_url", None) or ""

    player = QueuePlayer(user_id=discord_id, username=username, mmr=mmr, emblem_url=emblem_url)
    result = engine.join_queue(playlist, player)

    if result.get("ok"):
        await broadcast_full_state()

    return result


@app.post("/api/queue/leave")
async def queue_leave(request: Request):
    """Leave a matchmaking queue."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    body = await request.json()
    playlist = body.get("playlist", "")
    if not playlist:
        raise HTTPException(400, "Missing playlist")

    result = engine.leave_queue(playlist, payload["sub"])

    if result.get("ok"):
        await broadcast_full_state()

    return result


# --- Private Match Lobbies ---

@app.post("/api/private-match/create")
async def private_match_create(request: Request):
    """Create a private match lobby."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    body = await request.json()
    password = body.get("password", "").strip()
    if not password:
        return {"ok": False, "error": "Password is required"}
    discord_id = payload["sub"]
    username = payload.get("username", "")

    # Check if already hosting
    for lobby in private_lobbies.values():
        if lobby["host_id"] == discord_id:
            return {"ok": False, "error": "Already hosting a lobby"}

    emblem_url = ""
    with get_connection() as conn:
        row = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_id)
        ).fetchone()
        if row:
            username = row.display_name or row.username or username
            emblem_url = row.emblem_url or ""

    lobby_id = secrets.token_hex(6)
    private_lobbies[lobby_id] = {
        "id": lobby_id,
        "host_id": discord_id,
        "host_name": username,
        "password": password,
        "players": [{"user_id": discord_id, "username": username, "emblem_url": emblem_url}],
    }

    await broadcast_full_state()
    return {"ok": True, "lobby_id": lobby_id}


@app.post("/api/private-match/join")
async def private_match_join(request: Request):
    """Join a private match lobby."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    body = await request.json()
    lobby_id = body.get("lobby_id", "")
    password = body.get("password", "")
    discord_id = payload["sub"]
    username = payload.get("username", "")

    lobby = private_lobbies.get(lobby_id)
    if not lobby:
        return {"ok": False, "error": "Lobby not found"}
    if lobby["password"] and lobby["password"] != password:
        return {"ok": False, "error": "Wrong password"}

    # Check if already in this lobby
    for p in lobby["players"]:
        if p["user_id"] == discord_id:
            return {"ok": False, "error": "Already in lobby"}

    emblem_url = ""
    with get_connection() as conn:
        row = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_id)
        ).fetchone()
        if row:
            username = row.display_name or row.username or username
            emblem_url = row.emblem_url or ""

    lobby["players"].append({"user_id": discord_id, "username": username, "emblem_url": emblem_url})
    await broadcast_full_state()
    return {"ok": True}


@app.post("/api/private-match/leave")
async def private_match_leave(request: Request):
    """Leave or close a private match lobby."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    discord_id = payload["sub"]

    for lobby_id, lobby in list(private_lobbies.items()):
        # Host leaving = close the lobby
        if lobby["host_id"] == discord_id:
            del private_lobbies[lobby_id]
            await broadcast_full_state()
            return {"ok": True, "closed": True}
        # Player leaving
        lobby["players"] = [p for p in lobby["players"] if p["user_id"] != discord_id]
        if not lobby["players"]:
            del private_lobbies[lobby_id]
        await broadcast_full_state()
        return {"ok": True}

    return {"ok": False, "error": "Not in any lobby"}


@app.post("/api/private-match/start")
async def private_match_start(request: Request):
    """Host starts the private match - provisions a game server container."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Not logged in")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(401, "Invalid session")

    discord_id = payload["sub"]
    body = await request.json()
    lobby_id = body.get("lobby_id", "")
    playlist = body.get("playlist", "Head to Head")

    lobby = private_lobbies.get(lobby_id)
    if not lobby:
        return {"ok": False, "error": "Lobby not found"}
    if lobby["host_id"] != discord_id:
        return {"ok": False, "error": "Only the host can start the match"}
    if len(lobby["players"]) < 2:
        return {"ok": False, "error": "Need at least 2 players"}

    # Build QueuePlayer list from lobby
    lobby_players = []
    with get_connection() as conn:
        for p in lobby["players"]:
            row = conn.execute(
                sa.select(users).where(users.c.discord_id == p["user_id"])
            ).fetchone()
            mmr = row.mmr if row else 500
            lobby_players.append(QueuePlayer(
                user_id=p["user_id"],
                username=p["username"],
                mmr=mmr,
                emblem_url=p.get("emblem_url", ""),
            ))

    # Create the match — no team assignment, dedi handles that
    series = engine.create_private_match(playlist, lobby_players)

    # Remove the lobby now that the match is starting
    del private_lobbies[lobby_id]
    await broadcast_full_state()

    return {"ok": True, "series": series.to_dict()}


# --- Proxmox game server management ---

@app.get("/api/game-servers")
async def get_game_servers():
    """Get status of all game server containers."""
    if not proxmox.configured:
        return {"configured": False, "servers": []}
    try:
        servers = await proxmox.get_game_servers_status()
        return {"configured": True, "servers": servers}
    except ProxmoxError as e:
        return {"configured": True, "error": str(e), "servers": []}


@app.post("/api/game-servers/teardown")
async def teardown_game_server(request: Request):
    """Tear down a game server container after match ends."""
    body = await request.json()
    series_id = body.get("series_id", "")

    series = engine.get_series(series_id)
    if not series:
        return {"ok": False, "error": "Series not found"}
    if not series.container_vmid:
        return {"ok": False, "error": "No container associated with this series"}

    try:
        await proxmox.teardown_game_server(series.container_vmid)
        series.container_vmid = None
        series.container_ip = ""
        series.status = "finished"
        await broadcast_full_state()
        return {"ok": True}
    except ProxmoxError as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/engines")
async def get_engines():
    ids = [ec.discord_id for ec in engine_connections.values()]
    emblems = fetch_emblem_urls(ids)
    return [
        {
            "discord_id": ec.discord_id,
            "username": ec.username,
            "mode": ec.mode,
            "public_ip": ec.public_ip,
            "state": ec.state,
            "emblem_url": emblems.get(ec.discord_id, ""),
        }
        for ec in engine_connections.values()
    ]


@app.get("/api/online-users")
async def get_online_users():
    """Get all authenticated users currently connected."""
    return build_online_users_list()


@app.get("/api/matches/active")
async def get_active_matches():
    return {
        sid: s.to_dict() for sid, s in engine.active_series.items()
    }


@app.get("/api/halocaster")
async def get_halocaster():
    """Get all active HaloCaster game servers with scoreboards and killfeeds."""
    return {
        "servers": halocaster_servers,
        "killfeed": halocaster_killfeed[-20:],
    }


@app.get("/api/scoreboard/{slot}")
async def get_scoreboard_slot(slot: str):
    """Get scoreboard for a specific HaloCaster server slot (OBS overlay)."""
    if slot not in halocaster_servers:
        return {"status": "no_data", "data": {}}
    sb = halocaster_servers[slot].get("scoreboard", {})
    if not sb:
        return {"status": "no_data", "data": {}}
    data = {
        "red_team": dict(sb.get("red_team", {})),
        "blue_team": dict(sb.get("blue_team", {})),
        "game_type": sb.get("game_type", ""),
        "map_name": sb.get("map_name", ""),
    }
    if data["red_team"]:
        data["red_team"].setdefault("team_name", "Red Team")
        data["red_team"].setdefault("team_score", data["red_team"].get("score", 0))
    if data["blue_team"]:
        data["blue_team"].setdefault("team_name", "Blue Team")
        data["blue_team"].setdefault("team_score", data["blue_team"].get("score", 0))
    return {"status": "ok", "data": data}


@app.get("/api/killfeed/{slot}")
async def get_killfeed_slot(slot: str, since: float = 0):
    """Get recent kills for a specific HaloCaster server slot (OBS overlay)."""
    if slot not in halocaster_servers:
        return {"kills": []}
    kills = halocaster_servers[slot].get("killfeed", [])
    if since > 0:
        kills = [k for k in kills if k.get("timestamp", 0) > since]
    result = []
    for i, k in enumerate(kills):
        entry = dict(k)
        entry["id"] = f"{slot}-{int(k.get('timestamp', 0) * 1000)}-{i}"
        kt = str(k.get("killer_team", "")).lower()
        vt = str(k.get("victim_team", "")).lower()
        entry["killer_team"] = "0" if kt in ("red", "0") else "1"
        entry["victim_team"] = "0" if vt in ("red", "0") else "1"
        result.append(entry)
    return {"kills": result}


# --- Stats endpoints ---

@app.get("/api/stats/{discord_id}")
async def get_stats(discord_id: str):
    with get_connection() as conn:
        user_row = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_id)
        ).fetchone()
        if not user_row:
            raise HTTPException(404, "Player not found")

        playlist_rows = conn.execute(
            sa.select(playlists).where(playlists.c.user_id == user_row.id)
        ).fetchall()

    return {
        "discord_id": user_row.discord_id,
        "username": user_row.username,
        "avatar_url": user_row.avatar_url,
        "mmr": user_row.mmr,
        "playlists": {
            row.playlist_type: {
                "rank": row.rank,
                "highest_rank": row.highest_rank,
                "xp": row.xp,
                "wins": row.wins,
                "losses": row.losses,
            }
            for row in playlist_rows
        },
    }


@app.get("/api/leaderboard/{playlist_type}")
async def get_leaderboard(playlist_type: str, limit: int = 50):
    with get_connection() as conn:
        rows = conn.execute(
            sa.select(playlists, users.c.username, users.c.avatar_url, users.c.discord_id)
            .join(users, playlists.c.user_id == users.c.id)
            .where(playlists.c.playlist_type == playlist_type)
            .order_by(playlists.c.rank.desc(), playlists.c.xp.desc())
            .limit(limit)
        ).fetchall()

    return [
        {
            "discord_id": row.discord_id,
            "username": row.username,
            "avatar_url": row.avatar_url,
            "rank": row.rank,
            "xp": row.xp,
            "wins": row.wins,
            "losses": row.losses,
        }
        for row in rows
    ]


# --- Database helpers ---

async def save_match_to_db(series):
    from datetime import datetime

    with get_connection() as conn:
        result = conn.execute(
            matches.insert().values(
                series_label=series.series_label,
                playlist_type=series.playlist_type,
                match_type=series.match_type,
                winning_team=series.winning_team,
                red_wins=series.red_wins,
                blue_wins=series.blue_wins,
                games_played=series.games_played,
                game_results=series.game_results,
                started_at=series.started_at,
                ended_at=datetime.utcnow(),
            )
        )
        match_id = result.inserted_primary_key[0]

        for uid in series.red_team:
            user_row = conn.execute(
                sa.select(users).where(users.c.discord_id == uid)
            ).fetchone()
            if user_row:
                conn.execute(
                    match_players.insert().values(
                        match_id=match_id, user_id=user_row.id, team="RED",
                    )
                )

        for uid in series.blue_team:
            user_row = conn.execute(
                sa.select(users).where(users.c.discord_id == uid)
            ).fetchone()
            if user_row:
                conn.execute(
                    match_players.insert().values(
                        match_id=match_id, user_id=user_row.id, team="BLUE",
                    )
                )

        conn.commit()


# --- WebSocket (website live updates) ---

@app.websocket("/ws/")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    ws_connections.add(ws)

    # Authenticate via session cookie (anonymous connections still allowed)
    discord_id = None
    try:
        token = ws.cookies.get("session")
        if token:
            payload = verify_session_token(token)
            if payload:
                discord_id = payload["sub"]
                username = payload.get("username", "")
                emblem_url = ""
                try:
                    with get_connection() as conn:
                        row = conn.execute(
                            sa.select(users).where(users.c.discord_id == discord_id)
                        ).fetchone()
                        if row:
                            username = row.display_name or row.username or username
                            emblem_url = row.emblem_url or ""
                except Exception:
                    pass
                ws_user_info[ws] = {
                    "discord_id": discord_id,
                    "username": username,
                    "emblem_url": emblem_url,
                    "ping": 0,
                }
                recent_web_users.pop(discord_id, None)  # Clear grace period on reconnect
                await broadcast_full_state()
    except Exception as e:
        print(f"[ws] Auth error: {e}", flush=True)

    # Send full state in one shot
    await ws.send_text(json.dumps({
        "event": "state",
        "data": build_full_state(),
    }))

    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "ping":
                await ws.send_text(json.dumps({"event": "pong"}))
            elif msg.get("type") == "report_ping":
                pass  # Ignored — only engine client-to-host ping matters

            # --- Private lobby management via WS ---
            elif msg.get("type") == "private_lobby_create":
                info = ws_user_info.get(ws)
                if not info:
                    continue
                password = (msg.get("password") or "").strip()
                if not password:
                    continue
                discord_id = info["discord_id"]
                # Don't allow creating if already in a lobby
                already = any(
                    any(p["user_id"] == discord_id for p in lb["players"])
                    for lb in private_lobbies.values()
                )
                if already:
                    continue
                lobby_id = secrets.token_hex(6)
                private_lobbies[lobby_id] = {
                    "id": lobby_id,
                    "host_id": discord_id,
                    "host_name": info["username"],
                    "password": password,
                    "players": [{
                        "user_id": discord_id,
                        "username": info["username"],
                        "emblem_url": info.get("emblem_url", ""),
                    }],
                }
                await broadcast_full_state()

            elif msg.get("type") == "private_lobby_join":
                info = ws_user_info.get(ws)
                if not info:
                    continue
                lobby_id = msg.get("lobby_id", "")
                password = msg.get("password", "")
                lobby = private_lobbies.get(lobby_id)
                if not lobby:
                    await ws.send_text(json.dumps({"event": "error", "data": {"message": "Lobby not found"}}))
                    continue
                if lobby["password"] != password:
                    await ws.send_text(json.dumps({"event": "error", "data": {"message": "Wrong password"}}))
                    continue
                discord_id = info["discord_id"]
                if any(p["user_id"] == discord_id for p in lobby["players"]):
                    continue
                lobby["players"].append({
                    "user_id": discord_id,
                    "username": info["username"],
                    "emblem_url": info.get("emblem_url", ""),
                })
                await broadcast_full_state()

            elif msg.get("type") == "private_lobby_leave":
                info = ws_user_info.get(ws)
                if not info:
                    continue
                discord_id = info["discord_id"]
                for lid, lb in list(private_lobbies.items()):
                    lb["players"] = [p for p in lb["players"] if p["user_id"] != discord_id]
                    if not lb["players"]:
                        del private_lobbies[lid]
                await broadcast_full_state()

            elif msg.get("type") == "private_lobby_destroy":
                info = ws_user_info.get(ws)
                if not info:
                    continue
                lobby_id = msg.get("lobby_id", "")
                lobby = private_lobbies.get(lobby_id)
                if not lobby:
                    continue
                discord_id = info["discord_id"]
                # Only players IN the lobby can destroy it
                in_lobby = any(p["user_id"] == discord_id for p in lobby["players"])
                if not in_lobby:
                    continue
                del private_lobbies[lobby_id]
                await broadcast_full_state()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        ws_connections.discard(ws)
        removed = ws_user_info.pop(ws, None)
        if removed:
            _add_to_grace_period(removed)
            try:
                await broadcast_full_state()
            except Exception:
                pass


# --- Engine WebSocket (/ws/engine) ---

@app.websocket("/ws/engine")
async def ws_engine(ws: WebSocket):
    """Engine WebSocket. First message must be hello with engine_token
    (received from the OAuth callback redirect)."""
    await ws.accept()
    ec = None
    print("[ws/engine] Connection accepted", flush=True)

    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=10.0)
        print(f"[ws/engine] Received: {raw[:200]}", flush=True)
        msg = json.loads(raw)

        if msg.get("type") != "hello":
            print("[ws/engine] Not a hello message, closing", flush=True)
            await ws.close(code=4001, reason="Expected hello")
            return

        token = msg.get("engine_token", "")
        payload = verify_engine_token(token)
        token_was_expired = False
        if not payload:
            # Try accepting an expired token and auto-refresh it so users
            # don't have to re-login after the JWT expires.
            payload = verify_engine_token_allow_expired(token)
            if not payload:
                print(f"[ws/engine] Invalid engine_token (len={len(token)})", flush=True)
                await ws.close(code=4003, reason="Invalid engine_token")
                return
            token_was_expired = True
            print(f"[ws/engine] Expired engine_token accepted, will refresh", flush=True)

        discord_id = payload["sub"]
        username = payload.get("username", "")
        mode = msg.get("mode", "client")

        # Extract public IP from Cloudflare/nginx headers.
        public_ip = (ws.headers.get("cf-connecting-ip")
                     or ws.headers.get("x-real-ip")
                     or "")

        ec = EngineConnection(ws, discord_id, username, public_ip)
        ec.mode = mode

        old = engine_connections.pop(discord_id, None)
        if old:
            try:
                await old.ws.close(code=4002, reason="Replaced by new connection")
            except Exception:
                pass

        engine_connections[discord_id] = ec
        recent_web_users.pop(discord_id, None)  # Clear grace period on engine reconnect
        print(f"[ws/engine] Engine connected: {username} ({discord_id}) mode={mode}", flush=True)
        await broadcast_full_state()

        # If the token was expired, issue a fresh one and send it to the client
        # so it can save it for next restart (no re-login needed).
        if token_was_expired:
            try:
                new_token = create_engine_token(discord_id, username)
                await ws.send_text(json.dumps({
                    "type": "token_refresh",
                    "engine_token": new_token,
                }))
                print(f"[ws/engine] Sent refreshed token to {username}", flush=True)
            except Exception as e:
                print(f"[ws/engine] Token refresh send error: {e}", flush=True)

        # Push update notification if the client reports an older version.
        try:
            client_version = msg.get("version", "")
            latest_ver, dl_url = _read_version_json()
            if client_version and latest_ver:
                # Simple semver comparison: strip 'v', split on '.', compare as ints.
                def _parse_ver(v):
                    v = v.lstrip("vV")
                    parts = v.split(".")
                    return tuple(int(x) for x in parts[:3])
                try:
                    if _parse_ver(client_version) < _parse_ver(latest_ver):
                        await ws.send_text(json.dumps({
                            "type": "update_available",
                            "version": latest_ver,
                            "url": dl_url,
                        }))
                except (ValueError, IndexError):
                    pass
        except Exception as e:
            print(f"[ws/engine] Version check error: {e}", flush=True)

        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type", "")

            if msg_type == "heartbeat":
                pass
            elif msg_type == "state":
                ec.state = msg
                ec.mode = msg.get("mode", ec.mode)
                # Propagate tunnel ping from engine client to ws_user_info
                # so build_online_users_list() includes the real game RTT.
                engine_ping = (msg.get("connection") or {}).get("ping", 0)
                if isinstance(engine_ping, int) and engine_ping > 0:
                    for ws_conn, info in ws_user_info.items():
                        if info.get("discord_id") == ec.discord_id:
                            info["ping"] = min(engine_ping, 9999)
                            break
                await broadcast_full_state()

    except asyncio.TimeoutError:
        print("[ws/engine] Timed out waiting for hello", flush=True)
    except WebSocketDisconnect:
        print("[ws/engine] Client disconnected", flush=True)
    except Exception as e:
        print(f"[ws/engine] Error: {e}", flush=True)
    finally:
        if ec and ec.discord_id in engine_connections:
            if engine_connections[ec.discord_id] is ec:
                del engine_connections[ec.discord_id]
                print(f"[ws/engine] Engine removed: {ec.username} ({ec.discord_id})", flush=True)
                # Grace period: keep engine-only users visible so UI doesn't flicker
                still_has_browser = any(
                    info["discord_id"] == ec.discord_id for info in ws_user_info.values()
                )
                if not still_has_browser and ec.discord_id not in recent_web_users:
                    recent_web_users[ec.discord_id] = {
                        "username": ec.username,
                        "emblem_url": "",
                        "ping": 0,
                        "disconnected_at": time.time(),
                    }
                await broadcast_full_state()


# --- Voice Lounge (WebRTC signaling) ---

voice_participants: Dict[str, "VoiceParticipant"] = {}


class VoiceParticipant:
    __slots__ = ("ws", "discord_id", "username", "avatar_url", "emblem_url", "muted")

    def __init__(self, ws: WebSocket, discord_id: str, username: str,
                 avatar_url: str = "", emblem_url: str = ""):
        self.ws = ws
        self.discord_id = discord_id
        self.username = username
        self.avatar_url = avatar_url
        self.emblem_url = emblem_url
        self.muted = False


async def broadcast_voice_participants():
    """Tell everyone in the voice lounge who else is in it."""
    plist = [
        {"discord_id": vp.discord_id, "username": vp.username,
         "avatar_url": vp.avatar_url, "emblem_url": vp.emblem_url,
         "muted": vp.muted}
        for vp in voice_participants.values()
    ]
    msg = json.dumps({"type": "voice_participants", "participants": plist})
    dead = []
    for vp in voice_participants.values():
        try:
            await vp.ws.send_text(msg)
        except Exception:
            dead.append(vp.discord_id)
    for did in dead:
        voice_participants.pop(did, None)
    # Also broadcast to website viewers so the dropdown can show who's in voice
    await broadcast("voice_participants", {"participants": plist})


@app.websocket("/ws/voice")
async def ws_voice(ws: WebSocket):
    """Voice lounge WebSocket. Auth via session cookie.
    Relays WebRTC signaling between peers in the lounge."""
    token = ws.cookies.get("session")
    if not token:
        await ws.close(code=4001, reason="Not logged in")
        return

    payload = verify_session_token(token)
    if not payload:
        await ws.close(code=4001, reason="Invalid session")
        return

    discord_id = payload["sub"]
    username = payload.get("username", "")

    # Get avatar + emblem from DB
    avatar_url = ""
    emblem_url = ""
    with get_connection() as conn:
        row = conn.execute(
            sa.select(users).where(users.c.discord_id == discord_id)
        ).fetchone()
        if row:
            avatar_url = row.avatar_url or ""
            emblem_url = getattr(row, "emblem_url", None) or ""

    await ws.accept()
    print(f"[voice] {username} ({discord_id}) joined lounge", flush=True)

    # Kick existing connection for same user
    old = voice_participants.pop(discord_id, None)
    if old:
        try:
            await old.ws.close(code=4002, reason="Replaced")
        except Exception:
            pass

    vp = VoiceParticipant(ws, discord_id, username, avatar_url, emblem_url)
    voice_participants[discord_id] = vp

    # Tell the new peer who's already here (so they can send offers)
    existing = [
        {"discord_id": p.discord_id, "username": p.username}
        for p in voice_participants.values() if p.discord_id != discord_id
    ]
    await ws.send_text(json.dumps({"type": "voice_peers", "peers": existing}))
    await broadcast_voice_participants()

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type", "")

            if msg_type == "offer":
                target = voice_participants.get(msg.get("target"))
                if target:
                    await target.ws.send_text(json.dumps({
                        "type": "offer",
                        "from": discord_id,
                        "sdp": msg["sdp"],
                    }))

            elif msg_type == "answer":
                target = voice_participants.get(msg.get("target"))
                if target:
                    await target.ws.send_text(json.dumps({
                        "type": "answer",
                        "from": discord_id,
                        "sdp": msg["sdp"],
                    }))

            elif msg_type == "ice":
                target = voice_participants.get(msg.get("target"))
                if target:
                    await target.ws.send_text(json.dumps({
                        "type": "ice",
                        "from": discord_id,
                        "candidate": msg["candidate"],
                    }))

            elif msg_type == "mute":
                vp.muted = msg.get("muted", False)
                await broadcast_voice_participants()

    except WebSocketDisconnect:
        print(f"[voice] {username} ({discord_id}) left lounge", flush=True)
    except Exception as e:
        print(f"[voice] Error for {username}: {e}", flush=True)
    finally:
        if discord_id in voice_participants and voice_participants[discord_id] is vp:
            del voice_participants[discord_id]
            await broadcast_voice_participants()


async def send_to_engine(discord_id: str, message: dict) -> bool:
    ec = engine_connections.get(discord_id)
    if not ec:
        return False
    try:
        await ec.ws.send_text(json.dumps(message))
        return True
    except Exception:
        return False
