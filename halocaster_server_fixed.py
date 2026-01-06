#!/usr/bin/env python3
from flask import Flask, request, jsonify
import time
import json
import threading
import asyncio
import websockets
import subprocess
import os

app = Flask(__name__)

games = {}
scoreboards = {}
next_slot = 1
ws_connections = {}

POPULATE_STATS_PATH = '/home/carnagereport/CarnageReport.com/populate_stats.py'

async def connect_to_game_server(slot, host, port):
    uri = f"ws://{host}:{port}"
    print(f"[WS] Connecting to {uri} for slot {slot}", flush=True)

    while slot in games:
        try:
            async with websockets.connect(uri, ping_interval=20) as ws:
                print(f"[WS] Connected to {uri}", flush=True)
                async for message in ws:
                    try:
                        data = json.loads(message)
                        if slot in games:
                            games[slot]['player_names'] = data.get('player_names', [])
                            games[slot]['map'] = data.get('map_name', data.get('map', ''))
                            games[slot]['scores'] = data.get('scores', {})
                            games[slot]['game_data'] = data
                            games[slot]['last_seen'] = time.time()
                    except json.JSONDecodeError as e:
                        print(f"[WS] JSON error: {e}", flush=True)
        except Exception as e:
            print(f"[WS] Connection error for slot {slot}: {e}", flush=True)
            if slot in games:
                await asyncio.sleep(5)
            else:
                break

def start_ws_client(slot, host, port):
    def run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(connect_to_game_server(slot, host, port))
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    ws_connections[slot] = thread

@app.route('/webhook/register', methods=['POST'])
def register():
    global next_slot
    data = request.json or {}
    host = data.get('host', request.remote_addr)
    port = data.get('port', '3333')
    print(f"[REGISTER] host={host}, port={port}", flush=True)

    for slot, game in games.items():
        if game['host'] == host:
            games[slot]['port'] = port
            games[slot]['last_seen'] = time.time()
            if slot not in ws_connections or not ws_connections[slot].is_alive():
                start_ws_client(slot, host, port)
            return jsonify({'slot': slot, 'status': 'updated'})

    slot = str(next_slot)
    next_slot += 1
    games[slot] = {
        'host': host, 'port': port, 'player_names': [], 'map': '',
        'scores': {}, 'game_data': {}, 'label': f'Game {slot}', 'last_seen': time.time()
    }
    start_ws_client(slot, host, port)
    return jsonify({'slot': slot, 'status': 'registered'})

@app.route('/webhook/scoreboard', methods=['POST'])
def update_scoreboard():
    global next_slot
    data = request.json or {}
    host = data.get('host', request.remote_addr)

    slot = None
    for s, game in games.items():
        if game['host'] == host:
            slot = s
            break

    if not slot:
        slot = str(next_slot)
        next_slot += 1
        games[slot] = {
            'host': host, 'port': '3333', 'player_names': [], 'map': '',
            'scores': {}, 'game_data': {}, 'label': f'Game {slot}', 'last_seen': time.time()
        }
        print(f"[SCOREBOARD] Auto-registered slot {slot} for {host}", flush=True)

    scoreboards[slot] = {
        'red_team': data.get('red_team', {}),
        'blue_team': data.get('blue_team', {}),
        'game_type': data.get('game_type', ''),
        'map_name': data.get('map_name', ''),
        'last_updated': time.time()
    }

    games[slot]['last_seen'] = time.time()
    games[slot]['map'] = data.get('map_name', '')

    red_players = [p.get('name', '') for p in data.get('red_team', {}).get('players', [])]
    blue_players = [p.get('name', '') for p in data.get('blue_team', {}).get('players', [])]
    all_players = red_players + blue_players
    if all_players:
        games[slot]['label'] = ', '.join(all_players[:4])
        if len(all_players) > 4:
            games[slot]['label'] += f' +{len(all_players) - 4}'

    return jsonify({'status': 'ok', 'slot': slot})

@app.route('/webhook/game', methods=['POST'])
def game_end():
    print(f"[WEBHOOK] Game end webhook received from {request.remote_addr}", flush=True)
    if os.path.exists(POPULATE_STATS_PATH):
        try:
            print(f"[WEBHOOK] Running {POPULATE_STATS_PATH}", flush=True)
            result = subprocess.run(
                ['python3', POPULATE_STATS_PATH],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=os.path.dirname(POPULATE_STATS_PATH)
            )
            if result.returncode == 0:
                print(f"[WEBHOOK] populate_stats.py completed successfully", flush=True)
                return jsonify({'status': 'ok', 'message': 'Stats populated'})
            else:
                print(f"[WEBHOOK] populate_stats.py failed: {result.stderr}", flush=True)
                return jsonify({'status': 'error', 'message': result.stderr}), 500
        except subprocess.TimeoutExpired:
            return jsonify({'status': 'error', 'message': 'Script timed out'}), 500
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    else:
        return jsonify({'status': 'error', 'message': 'populate_stats.py not found'}), 404

@app.route('/api/halocaster', methods=['GET'])
def get_all_games():
    now = time.time()
    active = {k: v for k, v in games.items() if now - v['last_seen'] < 300}
    return jsonify(active)

@app.route('/api/scoreboard/<slot>', methods=['GET'])
def get_scoreboard(slot):
    if slot in scoreboards:
        if time.time() - scoreboards[slot].get('last_updated', 0) > 30:
            return jsonify({'status': 'stale', 'data': scoreboards[slot]})
        return jsonify({'status': 'ok', 'data': scoreboards[slot]})
    return jsonify({'status': 'no_data'}), 404

@app.route('/api/scoreboard', methods=['GET'])
def get_all_scoreboards():
    now = time.time()
    active = {}
    for slot, data in scoreboards.items():
        if now - data.get('last_updated', 0) < 300:
            active[slot] = data
    return jsonify(active)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8085, threaded=True)
