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
                            print(f"[WS] Slot {slot}: {games[slot]['map']} - {len(games[slot]['player_names'])} players", flush=True)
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
    if slot in games:
        return jsonify(games[slot])
    return jsonify({'error': 'not found'}), 404

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8085, threaded=True)
