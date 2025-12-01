from flask import Flask, request, jsonify
from flask_cors import CORS
import time

app = Flask(__name__)
CORS(app)

# Store registered HaloCaster instances: {slot: {host, port, player_names, ...}}
games = {}
next_slot = 1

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
def game_update():
    """HaloCaster sends game info (player names, map, etc.)"""
    data = request.json
    host = request.remote_addr

    # Find the slot for this host
    for slot, game in games.items():
        if game['host'] == host or data.get('source') == 'HaloCaster':
            player_names = data.get('player_names', [])
            game['player_names'] = player_names
            game['map'] = data.get('map_name', '')
            game['label'] = ', '.join(player_names[:4]) if player_names else f'Game {slot}'
            game['last_seen'] = time.time()
            return jsonify({'status': 'ok'})

    return jsonify({'status': 'not_registered'}), 404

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
    app.run(host='0.0.0.0', port=8081)
