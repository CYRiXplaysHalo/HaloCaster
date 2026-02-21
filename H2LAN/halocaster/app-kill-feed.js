let client = new websocket_client();
let current_id = 0;
const urlParams = new URLSearchParams(window.location.search);
let currentGame = urlParams.get('game') || '1';

// Team color mapping (for player name text colors)
const teamColors = {
    '_game_team_red': '#FF4444',
    '_game_team_blue': '#4488FF',
    '_game_team_yellow': '#FFFF44',
    '_game_team_green': '#44FF44',
    '_game_team_purple': '#AA44AA',
    '_game_team_orange': '#FF8844',
    '_game_team_brown': '#8B4513',
    '_game_team_pink': '#FF69B4',
    '_game_team_neutral': '#AAAAAA'
};

// Team display names
const teamNames = {
    '_game_team_red': 'Red Team',
    '_game_team_blue': 'Blue Team',
    '_game_team_yellow': 'Yellow Team',
    '_game_team_green': 'Green Team',
    '_game_team_purple': 'Purple Team',
    '_game_team_orange': 'Orange Team',
    '_game_team_brown': 'Brown Team',
    '_game_team_pink': 'Pink Team',
    '_game_team_neutral': 'Neutral'
};

// Weapon name to icon file mapping
const weaponIcons = {
    'Guardians': 'Guardians.png',
    'FallingDamage': 'Guardians.png',
    'GenericCollisionDamage': 'Guardians.png',
    'GenericMeleeDamage': 'Guardians.png',
    'GenericExplosion': 'Guardians.png',
    'Magnum': 'Magnum.png',
    'PlasmaPistol': 'PlasmaPistol.png',
    'Needler': 'Needler.png',
    'SMG': 'SmG.png',
    'PlasmaRifle': 'PlasmaRifle.png',
    'BattleRifle': 'BattleRifle.png',
    'Carbine': 'Carbine.png',
    'Shotgun': 'Shotgun.png',
    'SniperRifle': 'SniperRifle.png',
    'BeamRifle': 'BeamRifle.png',
    'BrutePlasmaRifle': 'BrutePlasmaRifle.png',
    'RocketLauncher': 'RocketLauncher.png',
    'FlakCannon': 'FuelRod.png',
    'BruteShot': 'BruteShot.png',
    'Disintegrator': 'Guardians.png',
    'SentinelBeam': 'SentinelBeam.png',
    'SentinelRPG': 'RocketLauncher.png',
    'EnergySword': 'EnergySword.png',
    'FragGrenade': 'Guardians.png',
    'PlasmaGrenade': 'Guardians.png',
    'FlagMeleeDamage': 'Flag.png',
    'BombMeleeDamage': 'AssaultBomb.png',
    'BallMeleeDamage': 'OddBall.png',
    'HumanTurret': 'Guardians.png',
    'PlasmaTurret': 'Guardians.png',
    'Banshee': 'Guardians.png',
    'Ghost': 'Guardians.png',
    'Mongoose': 'Guardians.png',
    'Scorpion': 'Guardians.png',
    'SpectreDriver': 'Guardians.png',
    'SpectreGunner': 'Guardians.png',
    'WarthogDriver': 'Guardians.png',
    'WarthogGunner': 'Guardians.png',
    'Wraith': 'Guardians.png',
    'Tank': 'Guardians.png',
    'BombExplosionDamage': 'AssaultBomb.png'
};

function fadeOutAndRemove(element, duration, delay) {
    setTimeout(function() {
        let startTime = null;

        function fade(timestamp) {
            if (!startTime) startTime = timestamp;
            const elapsed = timestamp - startTime;
            const progress = elapsed / duration;
            const opacity = Math.max(1 - progress, 0);
            element.style.opacity = opacity;

            if (opacity > 0) {
                requestAnimationFrame(fade);
            } else {
                if (element.parentNode) {
                    element.parentNode.removeChild(element);
                }
            }
        }

        requestAnimationFrame(fade);
    }, delay);
}

function start() {
    client.request_feature_enable("kills_push");
    client.request_feature_enable("flag_push");
    client.request_feature_enable("bomb_push");
}

// Fetch HaloCaster connection info from VPS API for specific game
async function getHaloCasterHost(gameSlot) {
    // Allow URL param override for local testing
    const urlHost = urlParams.get('host');
    const urlPort = urlParams.get('port');
    if (urlHost) {
        return { host: urlHost, port: urlPort || '3333' };
    }

    try {
        const response = await fetch(`/api/halocaster/${gameSlot}`);
        if (response.ok) {
            const data = await response.json();
            if (data.host) {
                return { host: data.host, port: data.port || '3333' };
            }
        }
    } catch (e) {
        console.log('Could not fetch from VPS API, falling back to config.js');
    }

    // Fall back to config.js for local use
    return { host: window.config.host, port: window.config.port };
}

// Switch to a different game
async function switchGame() {
    client.disconnect();

    // Clear kill feed
    document.getElementById('kill-feed-container').innerHTML = '';

    // Create new client and reconnect
    client = new websocket_client();

    // Re-add callbacks for new client
    client.add_message_recieved_callback('kill_feed_push', handleKillFeed);
    client.add_message_recieved_callback('flag_capture_push', handleFlagCapture);
    client.add_message_recieved_callback('bomb_plant_push', handleBombPlant);

    await connectToGame();
}

async function connectToGame() {
    const { host: wsHost, port: wsPort } = await getHaloCasterHost(currentGame);

    client.connect(`ws://${wsHost}:${wsPort}`).then(() => {
        start();
    }).catch((error) => {
        console.error("Connection Error:", error);
        // Retry after 3 seconds
        setTimeout(connectToGame, 3000);
    });
}

// Add a feed entry to the container
function addFeedEntry(innerHTML) {
    const entry = document.createElement('div');
    entry.className = 'feed-entry';
    entry.id = 'feed_' + current_id;
    entry.innerHTML = innerHTML;

    const container = document.getElementById('kill-feed-container');
    container.prepend(entry);

    current_id++;

    // Fade out and remove after delay
    fadeOutAndRemove(entry, 1000, 4000);

    // Limit to 5 visible entries
    const entries = container.querySelectorAll('.feed-entry');
    if (entries.length > 5) {
        entries[entries.length - 1].remove();
    }
}

// Handle kill feed callback
function handleKillFeed(killData) {
    const killer = killData.killer;
    const killerTeam = killData.killer_team || '';
    const victim = killData.victim;
    const victimTeam = killData.victim_team || '';
    const weapon = killData.weapon;

    // Get team colors (default to white for FFA)
    const killerColor = teamColors[killerTeam] || '#FFFFFF';
    const victimColor = teamColors[victimTeam] || '#FFFFFF';

    // Get weapon icon
    const weaponIcon = weaponIcons[weapon] || 'Guardians.png';

    // Format: {killer} {weapon icon} {victim}
    const html = `
        <span class="player-name" style="color: ${killerColor};">${killer}</span>
        <img class="weapon-icon" src="Weapons/${weaponIcon}" alt="${weapon}" />
        <span class="player-name" style="color: ${victimColor};">${victim}</span>
    `;

    addFeedEntry(html);
}

// Handle flag capture
function handleFlagCapture(data) {
    const player = data.player;
    const playerTeam = data.player_team || '';

    // Get team color (default to white for FFA)
    const playerColor = teamColors[playerTeam] || '#FFFFFF';
    const teamName = teamNames[playerTeam] || 'their team';

    // Format: {player} captured a flag for {team}
    const html = `
        <span class="player-name" style="color: ${playerColor};">${player}</span>
        <span class="action-text">captured a flag for</span>
        <span class="team-name" style="color: ${playerColor};">${teamName}</span>
    `;

    addFeedEntry(html);
}

// Handle bomb plant
function handleBombPlant(data) {
    const player = data.player;
    const playerTeam = data.player_team || '';

    // Get team color (default to white for FFA)
    const playerColor = teamColors[playerTeam] || '#FFFFFF';
    const teamName = teamNames[playerTeam] || 'their team';

    // Format: {player} planted the bomb for {team}
    const html = `
        <span class="player-name" style="color: ${playerColor};">${player}</span>
        <span class="action-text">planted the bomb for</span>
        <span class="team-name" style="color: ${playerColor};">${teamName}</span>
    `;

    addFeedEntry(html);
}

// Populate game selector from VPS API
let gameSelectorInitialized = false;
async function populateGameSelector() {
    const gameSelect = document.getElementById('game-select');
    if (!gameSelect) return;

    const previousValue = gameSelect.value;

    try {
        const response = await fetch('/api/halocaster');
        if (response.ok) {
            const games = await response.json();
            gameSelect.innerHTML = '';

            const slots = Object.keys(games).sort();
            if (slots.length === 0) {
                gameSelect.innerHTML = '<option value="">No games available</option>';
                return;
            }

            slots.forEach(slot => {
                const game = games[slot];
                const option = document.createElement('option');
                option.value = slot;
                // Show game info: map, players, or just host
                const label = game.label || game.map || `${game.host}`;
                option.textContent = label;
                gameSelect.appendChild(option);
            });

            // Keep current selection or pick first
            if (games[previousValue]) {
                gameSelect.value = previousValue;
            } else if (games[currentGame]) {
                gameSelect.value = currentGame;
            } else if (slots.length > 0) {
                currentGame = slots[0];
                gameSelect.value = currentGame;
            }
        }
    } catch (e) {
        console.log('Could not fetch games list');
        if (!gameSelectorInitialized) {
            gameSelect.innerHTML = '<option value="1">Default</option>';
        }
    }

    // Only add listener once
    if (!gameSelectorInitialized) {
        gameSelectorInitialized = true;
        gameSelect.addEventListener('change', (e) => {
            currentGame = e.target.value;
            switchGame();
        });
    }
}

document.addEventListener("DOMContentLoaded", async function() {
    // Populate game selector
    await populateGameSelector();
    // Refresh game list every 30 seconds
    setInterval(populateGameSelector, 30000);

    // Add callbacks and connect
    client.add_message_recieved_callback('kill_feed_push', handleKillFeed);
    client.add_message_recieved_callback('flag_capture_push', handleFlagCapture);
    client.add_message_recieved_callback('bomb_plant_push', handleBombPlant);
    await connectToGame();
});
