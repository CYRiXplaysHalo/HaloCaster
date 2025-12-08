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
    return jsonify({'slot': slot, 'status': 'registered'})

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

if __name__ == '__main__':
    print("[SERVER] HaloCaster webhook server starting on port 8085")
    print(f"[SERVER] populate_stats.py path: {POPULATE_STATS_PATH}")
    app.run(host='0.0.0.0', port=8085)
