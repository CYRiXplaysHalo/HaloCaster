from flask import Flask, request, jsonify, Response, send_file
from flask_cors import CORS
import time
import requests
import hashlib
import os

app = Flask(__name__)
CORS(app)

# Emblem PNG cache directory
EMBLEM_CACHE_DIR = '/tmp/emblem_cache'
os.makedirs(EMBLEM_CACHE_DIR, exist_ok=True)

# Try to import playwright for PNG rendering
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    print("Playwright not available - emblem PNG caching disabled")
    print("Install with: pip install playwright && playwright install chromium")

@app.route('/emblem.png')
def emblem_png():
    """Render emblem to PNG and cache it"""
    if not PLAYWRIGHT_AVAILABLE:
        return Response('Playwright not installed', status=503)

    params = request.args.to_dict()

    # Create cache key from params
    cache_key = hashlib.md5(str(sorted(params.items())).encode()).hexdigest()
    cache_path = os.path.join(EMBLEM_CACHE_DIR, f'{cache_key}.png')

    # Check cache first
    if os.path.exists(cache_path):
        return send_file(cache_path, mimetype='image/png')

    # Render with playwright
    try:
        url = 'https://carnagereport.com/emblem.html?' + '&'.join(f'{k}={v}' for k, v in params.items())
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 256, 'height': 256})
            page.goto(url)
            page.wait_for_timeout(1000)  # Wait for canvas to render
            png_data = page.screenshot()
            browser.close()

        # Save to cache
        with open(cache_path, 'wb') as f:
            f.write(png_data)

        return Response(png_data, content_type='image/png')
    except Exception as e:
        return Response(f'Error rendering emblem: {e}', status=500)

@app.route('/emblem.html')
def emblem_proxy():
    """Proxy emblem.html from carnagereport.com to bypass X-Frame-Options"""
    params = request.args.to_dict()
    try:
        resp = requests.get('https://carnagereport.com/emblem.html', params=params, timeout=5)
        html = resp.text
        # Rewrite JS string paths for image loading (e.g., 'emblems/emblems/' and 'emblems/backgrounds/')
        html = html.replace("'emblems/", "'https://carnagereport.com/emblems/")
        # Also handle src attributes
        html = html.replace('src="/', 'src="https://carnagereport.com/')
        html = html.replace("src='/", "src='https://carnagereport.com/")
        html = html.replace('href="/', 'href="https://carnagereport.com/')
        html = html.replace("href='/", "href='https://carnagereport.com/")
        return Response(html, content_type='text/html')
    except:
        return Response('<html><body>Error loading emblem</body></html>', content_type='text/html')

# Store game scoreboards: {slot: {red_team: {...}, blue_team: {...}, last_seen: ...}}
scoreboards = {}
next_slot = 1

@app.route('/webhook/scoreboard', methods=['POST'])
def update_scoreboard():
    """HaloCaster sends full scoreboard data here"""
    global next_slot
    data = request.json
    source_ip = request.remote_addr

    # Find or create slot for this source
    slot = None
    for s, board in scoreboards.items():
        if board.get('source_ip') == source_ip:
            slot = s
            break

    if not slot:
        slot = str(next_slot)
        next_slot += 1

    scoreboards[slot] = {
        'source_ip': source_ip,
        'red_team': data.get('red_team', {}),
        'blue_team': data.get('blue_team', {}),
        'game_type': data.get('game_type', ''),
        'map_name': data.get('map_name', ''),
        'last_seen': time.time()
    }

    return jsonify({'status': 'ok', 'slot': slot})

@app.route('/api/scoreboard', methods=['GET'])
def get_scoreboard():
    """Scoreboard.html fetches data from here"""
    # Return the first active scoreboard (or specified slot)
    slot = request.args.get('slot', '1')

    # Clean up stale scoreboards (not seen in 30 sec)
    now = time.time()
    active = {k: v for k, v in scoreboards.items() if now - v['last_seen'] < 30}

    if slot in active:
        return jsonify(active[slot])
    elif active:
        # Return first available
        first_slot = list(active.keys())[0]
        return jsonify(active[first_slot])
    else:
        return jsonify({'error': 'no active games', 'red_team': None, 'blue_team': None})

@app.route('/api/scoreboard/list', methods=['GET'])
def list_scoreboards():
    """List all active games with player names"""
    now = time.time()
    active = {}
    for k, v in scoreboards.items():
        if now - v['last_seen'] < 30:
            # Get player names from both teams
            players = []
            red_team = v.get('red_team', {})
            blue_team = v.get('blue_team', {})
            if red_team and red_team.get('players'):
                players.extend([p.get('name', '') for p in red_team['players'] if p.get('name')])
            if blue_team and blue_team.get('players'):
                players.extend([p.get('name', '') for p in blue_team['players'] if p.get('name')])

            active[k] = {
                'players': players,
                'map': v.get('map_name', ''),
                'game_type': v.get('game_type', ''),
                'last_seen': int(now - v['last_seen'])
            }
    return jsonify(active)

# Keep old endpoints for compatibility
@app.route('/webhook/game', methods=['POST'])
def game_update():
    """Legacy endpoint"""
    return jsonify({'status': 'ok'})

@app.route('/webhook/register', methods=['POST'])
def register():
    """Legacy endpoint"""
    return jsonify({'status': 'ok', 'slot': '1'})

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8081)
