from flask import Flask, request, jsonify
from flask_cors import CORS
import subprocess
import time
import os

app = Flask(__name__)
CORS(app)

# Store registered HaloCaster instances: {slot: {host, port, player_names, ...}}
games = {}
next_slot = 1

# Store live scoreboard data from HaloCaster instances: {slot: {red_team, blue_team, ...}}
scoreboards = {}

# Store recent kills for killfeed: {slot: [list of recent kills]}
killfeeds = {}

# Path to populate_stats.py - adjust if needed
POPULATE_STATS_PATH = '/home/carnagereport/CarnageReport.com/populate_stats.py'

@app.route('/webhook/register', methods=['POST'])
def register():
    """HaloCaster registers its IP/port on startup"""
    global next_slot
    data = request.json
    host = data.get('host')
    port = data.get('port', '3333')

    # Check if this host already has a slot
    for slot, game in games.items():
        if game['host'] == host:
            games[slot]['port'] = port
            games[slot]['last_seen'] = time.time()
            print(f"[REGISTER] Updated slot {slot} for {host}:{port}")
            return jsonify({'slot': slot, 'status': 'updated'})

    # Assign new slot
    slot = str(next_slot)
    next_slot += 1
    games[slot] = {
        'host': host,
        'port': port,
        'player_names': [],
        'map': '',
        'label': f'Game {slot}',
        'last_seen': time.time()
    }
    print(f"[REGISTER] New slot {slot} for {host}:{port}")
    return jsonify({'slot': slot, 'status': 'registered'})

@app.route('/webhook/scoreboard', methods=['POST'])
def update_scoreboard():
    """HaloCaster pushes live scoreboard data"""
    data = request.json
    host = request.remote_addr

    # Find the slot for this host
    slot = None
    for s, game in games.items():
        if game['host'] == host or game['host'] == data.get('host'):
            slot = s
            break

    # If not registered, auto-register
    if not slot:
        global next_slot
        slot = str(next_slot)
        next_slot += 1
        games[slot] = {
            'host': host,
            'port': '3333',
            'player_names': [],
            'map': '',
            'label': f'Game {slot}',
            'last_seen': time.time()
        }
        print(f"[SCOREBOARD] Auto-registered slot {slot} for {host}")

    # Store the scoreboard data
    scoreboards[slot] = {
        'red_team': data.get('red_team', {}),
        'blue_team': data.get('blue_team', {}),
        'game_type': data.get('game_type', ''),
        'map_name': data.get('map_name', ''),
        'last_updated': time.time()
    }

    # Update game info
    games[slot]['last_seen'] = time.time()
    games[slot]['map'] = data.get('map_name', '')

    # Update label with player names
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
    """HaloCaster calls this after game ends and stats are uploaded"""
    print(f"[WEBHOOK] Game end webhook received from {request.remote_addr}")

    # Run populate_stats.py
    if os.path.exists(POPULATE_STATS_PATH):
        try:
            print(f"[WEBHOOK] Running {POPULATE_STATS_PATH}")
            result = subprocess.run(
                ['python3', POPULATE_STATS_PATH],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=os.path.dirname(POPULATE_STATS_PATH)
            )
            if result.returncode == 0:
                print(f"[WEBHOOK] populate_stats.py completed successfully")
                print(f"[WEBHOOK] Output: {result.stdout[:500] if result.stdout else 'none'}")
                return jsonify({'status': 'ok', 'message': 'Stats populated'})
            else:
                print(f"[WEBHOOK] populate_stats.py failed: {result.stderr}")
                return jsonify({'status': 'error', 'message': result.stderr}), 500
        except subprocess.TimeoutExpired:
            print("[WEBHOOK] populate_stats.py timed out")
            return jsonify({'status': 'error', 'message': 'Script timed out'}), 500
        except Exception as e:
            print(f"[WEBHOOK] Error running populate_stats.py: {e}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    else:
        print(f"[WEBHOOK] Script not found: {POPULATE_STATS_PATH}")
        return jsonify({'status': 'error', 'message': 'populate_stats.py not found'}), 404

@app.route('/api/halocaster', methods=['GET'])
def get_all_games():
    """Overlays fetch list of all active games"""
    # Clean up stale games (not seen in 5 min)
    now = time.time()
    active = {k: v for k, v in games.items() if now - v['last_seen'] < 300}
    return jsonify(active)

@app.route('/api/halocaster/<slot>', methods=['GET'])
def get_game(slot):
    """Overlays fetch specific game connection info"""
    if slot in games:
        return jsonify(games[slot])
    return jsonify({'error': 'not found'}), 404

@app.route('/api/scoreboard/<slot>', methods=['GET'])
def get_scoreboard(slot):
    """Overlays fetch live scoreboard data"""
    if slot in scoreboards:
        # Check if data is stale (older than 30 seconds)
        if time.time() - scoreboards[slot].get('last_updated', 0) > 30:
            return jsonify({'status': 'stale', 'data': scoreboards[slot]})
        return jsonify({'status': 'ok', 'data': scoreboards[slot]})
    return jsonify({'status': 'no_data'}), 404

@app.route('/api/scoreboard', methods=['GET'])
def get_all_scoreboards():
    """Get all active scoreboards"""
    now = time.time()
    active = {}
    for slot, data in scoreboards.items():
        if now - data.get('last_updated', 0) < 300:  # 5 min timeout
            active[slot] = data
    return jsonify(active)

@app.route('/webhook/killfeed', methods=['POST'])
def update_killfeed():
    """HaloCaster pushes kill events"""
    data = request.json
    host = request.remote_addr

    # Find the slot for this host
    slot = None
    for s, game in games.items():
        if game['host'] == host or game['host'] == data.get('host'):
            slot = s
            break

    if not slot:
        slot = '1'  # Default slot

    # Initialize killfeed for slot if needed
    if slot not in killfeeds:
        killfeeds[slot] = []

    # Add new kill to the feed
    kill = {
        'killer': data.get('killer', ''),
        'killer_team': data.get('killer_team', ''),
        'victim': data.get('victim', ''),
        'victim_team': data.get('victim_team', ''),
        'weapon': data.get('weapon', ''),
        'timestamp': time.time(),
        'id': f"{time.time()}_{data.get('killer', '')}_{data.get('victim', '')}"
    }
    killfeeds[slot].append(kill)

    # Keep only last 20 kills
    killfeeds[slot] = killfeeds[slot][-20:]

    return jsonify({'status': 'ok'})

@app.route('/api/killfeed/<slot>', methods=['GET'])
def get_killfeed(slot):
    """Overlays fetch recent kills"""
    since = request.args.get('since', 0, type=float)

    if slot not in killfeeds:
        return jsonify({'status': 'ok', 'kills': []})

    # Return kills newer than 'since' timestamp, or all if since=0
    if since > 0:
        kills = [k for k in killfeeds[slot] if k['timestamp'] > since]
    else:
        kills = killfeeds[slot]

    return jsonify({'status': 'ok', 'kills': kills})

if __name__ == '__main__':
    print("[SERVER] HaloCaster webhook server starting on port 8085")
    print(f"[SERVER] populate_stats.py path: {POPULATE_STATS_PATH}")
    app.run(host='0.0.0.0', port=8085)
