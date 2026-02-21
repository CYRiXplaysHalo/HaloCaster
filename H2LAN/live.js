/*
 * live.js - Live Matches tab (HaloCaster integration)
 * Renders real-time scoreboards and killfeed from HaloCaster dedi servers.
 */

var liveHalocasterData = null;

function updateLiveMatches(halocaster) {
    if (!halocaster) return;
    liveHalocasterData = halocaster;

    var servers = halocaster.servers || {};
    var killfeed = halocaster.killfeed || [];

    // Update badge count on Live tab
    var activeCount = 0;
    for (var sid in servers) {
        var s = servers[sid];
        if (s.scoreboard && (s.scoreboard.red_team || s.scoreboard.blue_team)) {
            activeCount++;
        }
    }
    var badge = document.getElementById('liveMatchCount');
    if (badge) {
        if (activeCount > 0) {
            badge.textContent = activeCount;
            badge.style.display = 'inline-block';
        } else {
            badge.style.display = 'none';
        }
    }

    // Update status indicator
    var statusEl = document.getElementById('liveStatus');
    if (statusEl) {
        if (activeCount > 0) {
            statusEl.textContent = activeCount + ' active';
            statusEl.className = 'live-status live-status-active';
        } else {
            statusEl.textContent = 'No active games';
            statusEl.className = 'live-status';
        }
    }

    renderLiveServers(servers);
    renderLiveKillfeed(killfeed);
}

function renderLiveServers(servers) {
    var container = document.getElementById('liveServers');
    if (!container) return;

    var serverIds = Object.keys(servers);

    var activeIds = serverIds.filter(function(sid) {
        var s = servers[sid];
        return s.scoreboard && (s.scoreboard.red_team || s.scoreboard.blue_team);
    });

    if (activeIds.length === 0) {
        container.innerHTML = '<div class="live-empty">No active matches right now. Games will appear here when a match starts.</div>';
        return;
    }

    var html = '';
    activeIds.forEach(function(sid) {
        var s = servers[sid];
        var sb = s.scoreboard || {};
        var gd = s.game_data || {};
        var mapName = sb.map_name || s.map || gd.map_name || 'Unknown Map';
        var gameType = sb.game_type || gd.game_type_name || '';
        var redTeam = sb.red_team || { players: [], score: 0 };
        var blueTeam = sb.blue_team || { players: [], score: 0 };
        var totalPlayers = (redTeam.players || []).length + (blueTeam.players || []).length;

        var lifeCycle = gd.life_cycle_name || '';
        var duration = '';
        if (gd.variant) {
            duration = gd.variant.duration || '';
        }

        html += '<div class="live-server-card">';
        html += '<div class="live-server-header">';
        html += '<div class="live-server-info">';
        html += '<span class="live-map-name">' + _liveEsc(mapName) + '</span>';
        if (gameType) html += '<span class="live-game-type">' + _liveEsc(gameType) + '</span>';
        html += '</div>';
        html += '<div class="live-server-meta">';
        if (duration) html += '<span class="live-duration">' + _liveEsc(duration) + '</span>';
        html += '<span class="live-player-count">' + totalPlayers + ' players</span>';
        if (lifeCycle) html += '<span class="live-lifecycle">' + _liveEsc(lifeCycle) + '</span>';
        html += '</div>';
        html += '</div>';

        html += '<div class="live-scoreboard">';
        html += renderLiveTeam(redTeam, 'red');
        html += renderLiveTeam(blueTeam, 'blue');
        html += '</div>';

        var serverKills = (s.killfeed || []).slice(-5).reverse();
        if (serverKills.length > 0) {
            html += '<div class="live-server-killfeed">';
            serverKills.forEach(function(kill) {
                html += renderKillEntry(kill);
            });
            html += '</div>';
        }

        html += '</div>';
    });

    container.innerHTML = html;
}

function renderLiveTeam(team, teamColor) {
    var players = team.players || [];
    var teamScore = team.score || 0;

    if (players.length === 0) return '';

    players.sort(function(a, b) { return (b.kills || 0) - (a.kills || 0); });

    var html = '<div class="live-team live-team-' + teamColor + '">';
    html += '<div class="live-team-header">';
    html += '<span class="live-team-name">' + (teamColor === 'red' ? 'Red Team' : 'Blue Team') + '</span>';
    html += '<span class="live-team-score">' + teamScore + '</span>';
    html += '</div>';

    html += '<div class="live-team-players">';
    html += '<div class="live-player-header">';
    html += '<span class="live-col-name">Player</span>';
    html += '<span class="live-col-stat">K</span>';
    html += '<span class="live-col-stat">D</span>';
    html += '<span class="live-col-stat">A</span>';
    html += '<span class="live-col-stat">KD</span>';
    html += '</div>';

    players.forEach(function(p) {
        var kd = (p.deaths || 0) > 0 ? ((p.kills || 0) / p.deaths).toFixed(2) : (p.kills || 0).toFixed(2);
        html += '<div class="live-player-row">';
        html += '<span class="live-col-name">' + _liveEsc(p.name || 'Unknown') + '</span>';
        html += '<span class="live-col-stat">' + (p.kills || 0) + '</span>';
        html += '<span class="live-col-stat">' + (p.deaths || 0) + '</span>';
        html += '<span class="live-col-stat">' + (p.assists || 0) + '</span>';
        html += '<span class="live-col-stat live-kd">' + kd + '</span>';
        html += '</div>';
    });

    html += '</div></div>';
    return html;
}

function renderLiveKillfeed(killfeed) {
    var container = document.getElementById('liveKillfeed');
    if (!container) return;

    if (!killfeed || killfeed.length === 0) {
        container.innerHTML = '<div class="live-killfeed-empty">No recent kills</div>';
        return;
    }

    var recent = killfeed.slice(-20).reverse();
    var html = '';
    recent.forEach(function(kill) {
        html += renderKillEntry(kill);
    });
    container.innerHTML = html;
}

function renderKillEntry(kill) {
    var killer = kill.killer || '???';
    var victim = kill.victim || '???';
    var weapon = kill.weapon || '';
    var killerTeam = (kill.killer_team || '').toLowerCase();
    var victimTeam = (kill.victim_team || '').toLowerCase();

    var killerClass = killerTeam === 'red' || killerTeam === '0' ? 'live-kill-red' : 'live-kill-blue';
    var victimClass = victimTeam === 'red' || victimTeam === '0' ? 'live-kill-red' : 'live-kill-blue';

    var html = '<div class="live-kill-entry">';
    html += '<span class="live-kill-name ' + killerClass + '">' + _liveEsc(killer) + '</span>';
    if (weapon) {
        html += '<span class="live-kill-weapon">[' + _liveEsc(weapon) + ']</span>';
    } else {
        html += '<span class="live-kill-weapon">killed</span>';
    }
    html += '<span class="live-kill-name ' + victimClass + '">' + _liveEsc(victim) + '</span>';
    html += '</div>';
    return html;
}

function _liveEsc(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
