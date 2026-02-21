/*
 * h2lan.js - H2LAN widget for spartanlounge.gg
 * Self-injects CSS, HTML, and handles auth/engines/WebSocket/voice/matchmaking.
 */
(function() {
    "use strict";

    var DEFAULT_EMBLEM = "/emblems/P10-S0-EP0-ES1-EF0-EB0-ET0.png";

    var PLAYLISTS = [
        "Free For All", "Team Hardcore", "Double Team", "Head to Head",
        "Big Team Battle", "Team Slayer", "Team Snipers", "Team Skirmish"
    ];

    // --- Emblem helpers ---
    function parseEmblemUrl(input) {
        if (!input) return "";
        if (input.indexOf("/emblems/") === 0) return input;
        var qIdx = input.indexOf("?");
        if (qIdx !== -1) {
            var qs = input.substring(qIdx + 1);
            var params = {};
            qs.split("&").forEach(function(pair) {
                var kv = pair.split("=");
                if (kv.length === 2) params[kv[0]] = kv[1];
            });
            if (params.P !== undefined) {
                return "/emblems/P" + params.P + "-S" + (params.S||0) + "-EP" + (params.EP||0) + "-ES" + (params.ES||0) + "-EF" + (params.EF||0) + "-EB" + (params.EB||0) + "-ET" + (params.ET||0) + ".png";
            }
        }
        var m = input.match(/P(\d+)-S(\d+)-EP(\d+)-ES(\d+)-EF(\d+)-EB(\d+)-ET(\d+)/);
        if (m) return "/emblems/" + m[0] + ".png";
        return "";
    }

    function getEmblemForId(discordId) {
        if (serverEmblems[discordId]) {
            var p0 = parseEmblemUrl(serverEmblems[discordId]);
            if (p0) return p0;
        }
        if (window.getPlayerEmblem) {
            var raw = window.getPlayerEmblem(discordId);
            if (raw) { var p = parseEmblemUrl(raw); if (p) return p; }
        }
        if (window.playerEmblems && window.playerEmblems[discordId]) {
            var raw2 = window.playerEmblems[discordId].emblem_url;
            if (raw2) { var p2 = parseEmblemUrl(raw2); if (p2) return p2; }
        }
        return DEFAULT_EMBLEM;
    }

    function getUserEmblem() {
        if (user && user.emblem_url) { var p = parseEmblemUrl(user.emblem_url); if (p) return p; }
        if (user) return getEmblemForId(user.discord_id);
        return DEFAULT_EMBLEM;
    }

    function getUserEmblemRaw() {
        if (user && user.emblem_url) return user.emblem_url;
        if (user && window.getPlayerEmblem) { var raw = window.getPlayerEmblem(user.discord_id); if (raw) return raw; }
        return "";
    }

    // --- Inject CSS ---
    var css = document.createElement("style");
    css.textContent =
        "#h2lan-widget { position:fixed; top:16px; left:16px; z-index:9999; font-family:'Overpass',sans-serif; font-size:13px; text-align:left; }" +
        "#h2lan-toggle { background:var(--card-bg); border:1px solid var(--border-color); color:var(--primary-color); padding:10px 16px; border-radius:8px; cursor:pointer; font-family:'Orbitron',sans-serif; font-size:13px; font-weight:500; letter-spacing:2px; display:flex; align-items:center; gap:8px; transition:border-color 0.3s, box-shadow 0.3s, background 0.3s; }" +
        "#h2lan-toggle:hover { border-color:var(--primary-color); box-shadow:0 0 12px rgba(0,217,255,0.3); background:var(--background-light); }" +
        "#h2lan-toggle .dot { width:8px; height:8px; border-radius:50%; background:var(--text-muted); transition:background 0.3s; }" +
        "#h2lan-toggle .dot.online { background:#2ecc71; box-shadow:0 0 6px rgba(46,204,113,0.6); }" +
        // Dropdown
        "#h2lan-dropdown { display:none; background:var(--card-bg); border:1px solid var(--border-color); border-radius:8px; margin-top:6px; min-width:420px; max-height:70vh; overflow-y:auto; box-shadow:0 4px 20px rgba(0,0,0,0.5); scrollbar-width:none; -ms-overflow-style:none; }" +
        "#h2lan-dropdown::-webkit-scrollbar { display:none; }" +
        "#h2lan-dropdown.open { display:block; }" +
        ".h2lan-section { padding:12px 16px; border-bottom:1px solid var(--border-color); }" +
        ".h2lan-section:last-child { border-bottom:none; }" +
        ".h2lan-section-title { color:var(--primary-color); font-family:'Orbitron',sans-serif; font-size:10px; font-weight:500; letter-spacing:2px; text-transform:uppercase; margin-bottom:8px; display:flex; align-items:center; }" +
        ".h2lan-section-title > span:first-child { flex:1; }" +
        ".h2lan-section-title.collapsible { cursor:pointer; user-select:none; }" +
        ".h2lan-section-title.collapsible:hover { color:var(--primary-hover); }" +
        ".h2lan-chevron { font-size:8px; margin-left:4px; transition:transform 0.2s; display:inline-block; flex:none; }" +
        ".h2lan-chevron.closed { transform:rotate(-90deg); }" +
        // Auth
        ".h2lan-user { display:flex; align-items:center; gap:10px; color:var(--text-primary); }" +
        ".h2lan-user img { width:28px; height:28px; border-radius:4px; border:1px solid var(--border-color); }" +
        ".h2lan-user span { font-family:'Overpass',sans-serif; letter-spacing:0.5px; flex:1; }" +
        ".h2lan-gear { background:none; border:none; color:var(--text-muted); cursor:pointer; font-size:14px; padding:2px 4px; transition:color 0.2s; }" +
        ".h2lan-gear:hover { color:var(--primary-color); }" +
        ".h2lan-logout { background:none; border:none; color:var(--text-muted); cursor:pointer; font-family:'Orbitron',sans-serif; font-size:10px; font-weight:400; letter-spacing:1px; transition:color 0.2s; }" +
        ".h2lan-logout:hover { color:var(--team-red); }" +
        ".h2lan-noauth { color:var(--text-secondary); font-size:12px; line-height:1.6; }" +
        ".h2lan-noauth a { color:var(--primary-color); text-decoration:none; }" +
        ".h2lan-noauth a:hover { text-decoration:underline; }" +
        // Engines
        ".h2lan-engine { display:flex; align-items:center; gap:8px; padding:5px 0; color:var(--text-primary); font-size:13px; }" +
        ".h2lan-engine img { width:22px; height:22px; border-radius:3px; border:1px solid var(--border-color); }" +
        ".h2lan-engine .ename { flex:1; font-family:'Overpass',sans-serif; letter-spacing:0.5px; }" +
        ".h2lan-badge { font-family:'Orbitron',sans-serif; font-size:9px; padding:2px 6px; border-radius:3px; font-weight:500; letter-spacing:1px; }" +
        ".h2lan-badge-xbox { background:rgba(16,124,16,0.3); color:#4caf50; border:1px solid rgba(76,175,80,0.3); }" +
        ".h2lan-badge-xbox-off { background:rgba(100,100,100,0.15); color:var(--text-muted); border:1px solid rgba(100,100,100,0.3); }" +
        ".h2lan-ping { font-family:'Orbitron',sans-serif; font-size:8px; font-weight:500; letter-spacing:0.5px; padding:1px 4px; border-radius:3px; display:inline-block; min-width:38px; text-align:right; }" +
        ".h2lan-ping-green { color:#2ecc71; }" +
        ".h2lan-ping-yellow { color:#f1c40f; }" +
        ".h2lan-ping-orange { color:#e67e22; }" +
        ".h2lan-ping-red { color:#e74c3c; }" +
        ".h2lan-empty { color:var(--text-muted); font-style:italic; font-size:12px; }" +
        // Voice rows
        ".h2lan-voice-row { display:flex; align-items:center; gap:8px; padding:4px 0; color:var(--text-primary); font-size:12px; }" +
        ".h2lan-voice-row img { width:22px; height:22px; border-radius:3px; border:1px solid var(--border-color); }" +
        ".h2lan-voice-row .vname { flex:1; font-family:'Overpass',sans-serif; letter-spacing:0.5px; transition:color 0.15s; }" +
        ".h2lan-voice-row .vname.speaking { color:#2ecc71; }" +
        ".h2lan-voice-row .vmuted { color:var(--text-muted); font-size:10px; font-family:'Orbitron',sans-serif; letter-spacing:1px; }" +
        // Voice buttons
        ".h2lan-voice-btn { width:100%; padding:8px; border-radius:6px; border:1px solid var(--border-color); font-family:'Orbitron',sans-serif; font-size:11px; letter-spacing:1px; cursor:pointer; transition:all 0.2s; margin-top:6px; }" +
        ".h2lan-voice-btn.join { background:rgba(46,204,113,0.15); color:#2ecc71; border-color:rgba(46,204,113,0.3); }" +
        ".h2lan-voice-btn.join:hover { background:rgba(46,204,113,0.25); }" +
        ".h2lan-voice-btn.leave { background:rgba(231,76,60,0.15); color:#e74c3c; border-color:rgba(231,76,60,0.3); }" +
        ".h2lan-voice-btn.leave:hover { background:rgba(231,76,60,0.25); }" +
        ".h2lan-voice-btn.mute { background:var(--card-bg); color:var(--text-secondary); border-color:var(--border-color); margin-top:4px; }" +
        ".h2lan-voice-btn.mute:hover { border-color:var(--primary-color); }" +
        ".h2lan-voice-btn.mute.active { background:rgba(231,76,60,0.15); color:#e74c3c; border-color:rgba(231,76,60,0.3); }" +
        ".h2lan-voice-btn.deafen { background:var(--card-bg); color:var(--text-secondary); border-color:var(--border-color); margin-top:4px; }" +
        ".h2lan-voice-btn.deafen:hover { border-color:var(--primary-color); }" +
        ".h2lan-voice-btn.deafen.active { background:rgba(255,165,0,0.15); color:#ffa500; border-color:rgba(255,165,0,0.3); }" +
        // Floating voice panel
        "#h2lan-voice-float { position:fixed; top:60px; left:16px; z-index:9998; background:var(--card-bg); border:1px solid var(--border-color); border-radius:8px; padding:12px 16px; min-width:220px; box-shadow:0 4px 20px rgba(0,0,0,0.5); font-family:'Overpass',sans-serif; font-size:12px; display:none; }" +
        "#h2lan-voice-float.active { display:block; }" +
        "#h2lan-voice-float .h2lan-section-title { margin-bottom:6px; }" +
        "#h2lan-voice-float .h2lan-voice-row { padding:3px 0; }" +
        ".h2lan-voice-btns { display:flex; gap:6px; margin-top:8px; }" +
        ".h2lan-voice-btns .h2lan-voice-btn { flex:1; margin-top:0; }" +
        ".h2lan-popout { background:none; border:none; color:var(--text-muted); cursor:pointer; padding:2px 4px; transition:color 0.2s; display:flex; align-items:center; }" +
        ".h2lan-popout:hover { color:var(--primary-color); }" +
        ".h2lan-popout svg { display:block; }" +
        // Device select (hidden by default)
        ".h2lan-voice-settings { display:none; }" +
        ".h2lan-voice-settings.open { display:block; }" +
        ".h2lan-device-row { margin-top:6px; }" +
        ".h2lan-device-row label { color:var(--text-muted); font-family:'Orbitron',sans-serif; font-size:8px; letter-spacing:1px; text-transform:uppercase; display:block; margin-bottom:2px; }" +
        ".h2lan-device-row select { width:100%; background:var(--background-dark); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary); font-family:'Overpass',sans-serif; font-size:11px; padding:4px 6px; outline:none; }" +
        ".h2lan-device-row select:focus { border-color:var(--primary-color); }" +
        // Profile
        ".h2lan-profile-row { display:flex; align-items:center; gap:8px; margin-bottom:8px; }" +
        ".h2lan-profile-row label { color:var(--text-secondary); font-family:'Orbitron',sans-serif; font-size:9px; font-weight:500; letter-spacing:1px; text-transform:uppercase; min-width:60px; }" +
        ".h2lan-profile-row input { flex:1; background:var(--background-dark); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary); font-family:'Overpass',sans-serif; font-size:12px; padding:5px 8px; outline:none; transition:border-color 0.2s; }" +
        ".h2lan-profile-row input:focus { border-color:var(--primary-color); }" +
        ".h2lan-profile-row input::placeholder { color:var(--text-muted); }" +
        ".h2lan-profile-save { width:100%; padding:7px; border-radius:6px; border:1px solid rgba(0,217,255,0.3); background:rgba(0,217,255,0.1); color:var(--primary-color); font-family:'Orbitron',sans-serif; font-size:10px; font-weight:500; letter-spacing:1px; cursor:pointer; transition:all 0.2s; }" +
        ".h2lan-profile-save:hover { background:rgba(0,217,255,0.2); }" +
        ".h2lan-profile-saved { color:#2ecc71; font-size:10px; font-family:'Orbitron',sans-serif; text-align:center; margin-top:6px; }" +
        // Matchmaking
        ".h2lan-mm-list { display:flex; flex-direction:column; gap:6px; }" +
        ".h2lan-mm-item { border-radius:6px; border:1px solid var(--border-color); background:var(--card-bg); transition:all 0.2s; overflow:hidden; }" +
        ".h2lan-mm-item.queued { background:rgba(46,204,113,0.15); border-color:rgba(46,204,113,0.3); }" +
        ".h2lan-mm-header { padding:8px 10px; cursor:pointer; display:flex; align-items:center; gap:6px; }" +
        ".h2lan-mm-header:hover { background:rgba(255,255,255,0.03); }" +
        ".h2lan-mm-name { font-family:'Orbitron',sans-serif; font-size:9px; font-weight:500; letter-spacing:0.5px; color:var(--text-secondary); flex:1; }" +
        ".h2lan-mm-item.queued .h2lan-mm-name { color:#2ecc71; }" +
        ".h2lan-mm-badge { font-family:'Overpass',sans-serif; font-size:9px; color:var(--text-muted); background:rgba(255,255,255,0.06); padding:1px 6px; border-radius:8px; }" +
        ".h2lan-mm-item.queued .h2lan-mm-badge { color:#2ecc71; background:rgba(46,204,113,0.15); }" +
        ".h2lan-mm-chevron { font-size:8px; color:var(--text-muted); transition:transform 0.2s; display:inline-block; flex:none; }" +
        ".h2lan-mm-chevron.open { transform:rotate(0deg); }" +
        ".h2lan-mm-chevron.closed { transform:rotate(-90deg); }" +
        ".h2lan-mm-body { padding:0 10px 8px; display:none; }" +
        ".h2lan-mm-body.open { display:block; }" +
        ".h2lan-mm-body .h2lan-voice-row { padding:3px 0; }" +
        ".h2lan-mm-join { width:100%; padding:6px; margin-top:6px; border-radius:4px; border:1px solid rgba(46,204,113,0.3); background:rgba(46,204,113,0.1); color:#2ecc71; font-family:'Orbitron',sans-serif; font-size:9px; font-weight:500; letter-spacing:1px; cursor:pointer; transition:all 0.2s; }" +
        ".h2lan-mm-join:hover { background:rgba(46,204,113,0.25); }" +
        ".h2lan-mm-leave, .h2lan-pm-leave { width:100%; padding:6px; margin-top:6px; border-radius:4px; border:1px solid rgba(231,76,60,0.3); background:rgba(231,76,60,0.1); color:#e74c3c; font-family:'Orbitron',sans-serif; font-size:9px; font-weight:500; letter-spacing:1px; cursor:pointer; transition:all 0.2s; }" +
        ".h2lan-mm-leave:hover, .h2lan-pm-leave:hover { background:rgba(231,76,60,0.25); }" +
        ".h2lan-pm-actions { display:flex; gap:6px; margin-top:6px; }" +
        ".h2lan-pm-actions button { flex:1; padding:6px; border-radius:4px; font-family:'Orbitron',sans-serif; font-size:9px; font-weight:500; letter-spacing:1px; cursor:pointer; transition:all 0.2s; }" +
        ".h2lan-pm-actions .h2lan-pm-leave { margin-top:0; border:1px solid rgba(0,217,255,0.3); background:rgba(0,217,255,0.1); color:var(--primary-color); }" +
        ".h2lan-pm-actions .h2lan-pm-leave:hover { background:rgba(0,217,255,0.25); }" +
        ".h2lan-pm-destroy { border:1px solid rgba(231,76,60,0.3); background:rgba(231,76,60,0.1); color:#e74c3c; }" +
        ".h2lan-pm-destroy:hover { background:rgba(231,76,60,0.25); }" +
        ".h2lan-mm-empty { color:var(--text-muted); font-size:11px; font-style:italic; padding:4px 0; }" +
        ".h2lan-mm-pw { display:flex; gap:6px; margin-top:6px; }" +
        ".h2lan-mm-pw input { flex:1; background:var(--background-dark); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary); font-family:'Overpass',sans-serif; font-size:11px; padding:5px 8px; outline:none; }" +
        ".h2lan-mm-pw input:focus { border-color:var(--primary-color); }" +
        ".h2lan-mm-pw input::placeholder { color:var(--text-muted); }" +
        ".h2lan-mm-create { padding:5px 12px; border-radius:4px; border:1px solid rgba(0,217,255,0.3); background:rgba(0,217,255,0.1); color:var(--primary-color); font-family:'Orbitron',sans-serif; font-size:9px; font-weight:500; letter-spacing:1px; cursor:pointer; transition:all 0.2s; white-space:nowrap; }" +
        ".h2lan-mm-create:hover { background:rgba(0,217,255,0.25); }" +
        ".h2lan-lobby { border:1px solid var(--border-color); border-radius:4px; padding:6px 8px; margin-top:6px; background:rgba(255,255,255,0.02); }" +
        ".h2lan-lobby-host { font-family:'Orbitron',sans-serif; font-size:9px; color:var(--text-secondary); letter-spacing:0.5px; display:flex; align-items:center; gap:6px; cursor:pointer; }" +
        ".h2lan-lobby-host:hover { color:var(--text-primary); }" +
        ".h2lan-lobby-host .h2lan-mm-badge { margin-left:auto; }" +
        ".h2lan-lobby-host .h2lan-lobby-chevron { font-size:8px; color:var(--text-muted); transition:transform 0.2s; display:inline-block; flex:none; }" +
        ".h2lan-lobby-host .h2lan-lobby-chevron.open { transform:rotate(0deg); }" +
        ".h2lan-lobby-host .h2lan-lobby-chevron.closed { transform:rotate(-90deg); }" +
        ".h2lan-lobby-players { margin-top:4px; }" +
        ".h2lan-lobby-players.collapsed { display:none; }" +
        ".h2lan-lobby-emblems { display:flex; flex-wrap:wrap; gap:4px; margin-top:4px; }" +
        ".h2lan-lobby-emblems.hidden { display:none; }" +
        ".h2lan-lobby-emblems img { width:22px; height:22px; border-radius:3px; border:1px solid var(--border-color); }" +
        ".h2lan-lobby-lock { font-size:10px; }" +
        ".h2lan-lobby-pw { display:flex; gap:6px; margin-top:4px; }" +
        ".h2lan-lobby-pw input { flex:1; background:var(--background-dark); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary); font-family:'Overpass',sans-serif; font-size:10px; padding:4px 6px; outline:none; }" +
        ".h2lan-lobby-pw input:focus { border-color:var(--primary-color); }" +
        ".h2lan-lobby-pw button { padding:4px 10px; border-radius:4px; border:1px solid rgba(46,204,113,0.3); background:rgba(46,204,113,0.1); color:#2ecc71; font-family:'Orbitron',sans-serif; font-size:8px; font-weight:500; letter-spacing:1px; cursor:pointer; }" +
        ".h2lan-lobby-pw input.pw-flash { animation:h2lan-pw-flash 0.15s ease-in-out 6; }" +
        "@keyframes h2lan-pw-flash { 0%,100% { border-color:var(--border-color); background:var(--background-dark); } 50% { border-color:var(--team-red); background:rgba(231,76,60,0.15); } }" +
        // Per-user mute
        ".h2lan-voice-row .vname, .h2lan-engine .ename { cursor:pointer; }" +
        ".h2lan-voice-row .vname:hover, .h2lan-engine .ename:hover { color:var(--primary-color); }" +
        ".h2lan-voice-row .vname.user-muted, .h2lan-engine .ename.user-muted { color:var(--team-red); text-decoration:line-through; }" +
        ".h2lan-voice-row .vname.self-muted { color:var(--team-red); }" +
        // Live Matches
        ".h2lan-live-badge { background:var(--team-red); color:#fff; font-family:'Orbitron',sans-serif; font-size:8px; font-weight:700; padding:1px 5px; border-radius:8px; margin-left:6px; animation:h2lan-pulse 2s ease-in-out infinite; }" +
        "@keyframes h2lan-pulse { 0%,100%{opacity:1} 50%{opacity:0.5} }" +
        ".h2lan-live-card { background:rgba(0,0,0,0.2); border:1px solid var(--border-color); border-radius:6px; margin-bottom:8px; overflow:hidden; }" +
        ".h2lan-live-card:last-child { margin-bottom:0; }" +
        ".h2lan-live-hdr { display:flex; align-items:center; justify-content:space-between; padding:8px 10px; border-bottom:1px solid var(--border-color); background:rgba(0,217,255,0.04); }" +
        ".h2lan-live-map { font-family:'Orbitron',sans-serif; font-size:11px; font-weight:700; letter-spacing:1px; color:var(--text-primary); }" +
        ".h2lan-live-gt { font-size:10px; color:var(--primary-color); padding:1px 6px; border:1px solid rgba(0,217,255,0.25); border-radius:3px; font-family:'Overpass',sans-serif; }" +
        ".h2lan-live-meta { display:flex; align-items:center; gap:8px; }" +
        ".h2lan-live-players { font-size:10px; color:var(--text-muted); }" +
        ".h2lan-live-lc { font-family:'Orbitron',sans-serif; font-size:8px; letter-spacing:1px; color:#2ecc71; padding:1px 5px; border:1px solid rgba(46,204,113,0.3); border-radius:3px; }" +
        ".h2lan-live-sb { display:grid; grid-template-columns:1fr 1fr; }" +
        ".h2lan-live-team { padding:8px 10px; }" +
        ".h2lan-live-team-red { border-right:1px solid var(--border-color); }" +
        ".h2lan-live-th { display:flex; justify-content:space-between; align-items:center; padding-bottom:4px; margin-bottom:4px; }" +
        ".h2lan-live-team-red .h2lan-live-th { border-bottom:1px solid rgba(220,20,60,0.25); }" +
        ".h2lan-live-team-blue .h2lan-live-th { border-bottom:1px solid rgba(0,100,255,0.25); }" +
        ".h2lan-live-tn { font-family:'Orbitron',sans-serif; font-size:9px; font-weight:700; letter-spacing:1.5px; text-transform:uppercase; }" +
        ".h2lan-live-team-red .h2lan-live-tn { color:var(--team-red); }" +
        ".h2lan-live-team-blue .h2lan-live-tn { color:#4a9eff; }" +
        ".h2lan-live-ts { font-family:'Orbitron',sans-serif; font-size:16px; font-weight:900; }" +
        ".h2lan-live-team-red .h2lan-live-ts { color:var(--team-red); }" +
        ".h2lan-live-team-blue .h2lan-live-ts { color:#4a9eff; }" +
        ".h2lan-live-ph { display:grid; grid-template-columns:1fr 28px 28px 28px 36px; gap:2px; padding:2px 0; font-family:'Orbitron',sans-serif; font-size:7px; font-weight:500; letter-spacing:0.5px; color:var(--text-muted); text-transform:uppercase; }" +
        ".h2lan-live-pr { display:grid; grid-template-columns:1fr 28px 28px 28px 36px; gap:2px; padding:3px 0; font-size:11px; border-bottom:1px solid rgba(168,212,255,0.04); }" +
        ".h2lan-live-pr:last-child { border-bottom:none; }" +
        ".h2lan-live-pn { color:var(--text-primary); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:11px; }" +
        ".h2lan-live-ps { text-align:center; color:var(--text-secondary); font-family:'Share Tech Mono',monospace; font-size:11px; }" +
        ".h2lan-live-kd { color:var(--primary-color); }" +
        ".h2lan-live-kf { padding:6px 10px; border-top:1px solid var(--border-color); background:rgba(0,0,0,0.15); }" +
        ".h2lan-live-ke { display:flex; align-items:center; gap:5px; padding:2px 0; font-size:11px; }" +
        ".h2lan-live-kn { font-weight:600; }" +
        ".h2lan-live-kr { color:var(--team-red); }" +
        ".h2lan-live-kb { color:#4a9eff; }" +
        ".h2lan-live-kw { color:var(--text-muted); font-family:'Share Tech Mono',monospace; font-size:9px; }" +
        ".h2lan-live-empty { color:var(--text-muted); font-style:italic; font-size:11px; text-align:center; padding:8px 0; }";
    document.head.appendChild(css);

    // --- Inject HTML ---
    // Order: auth > profile (hidden) > voice > matchmaking > online players
    var widget = document.createElement("div");
    widget.id = "h2lan-widget";
    widget.innerHTML =
        '<button id="h2lan-toggle">' +
            '<span class="dot" id="h2lan-dot"></span>' +
            'H2LAN <span id="h2lan-count"></span>' +
        '</button>' +
        '<div id="h2lan-dropdown">' +
            '<div class="h2lan-section" id="h2lan-auth-section"></div>' +
            '<div class="h2lan-section" id="h2lan-profile-section" style="display:none">' +
                '<div class="h2lan-section-title"><span>Profile Settings</span></div>' +
                '<div id="h2lan-profile-content"></div>' +
            '</div>' +
            '<div class="h2lan-section">' +
                '<div class="h2lan-section-title collapsible" id="h2lan-engines-toggle"><span>Online Players<span id="h2lan-engines-count"></span></span><span class="h2lan-chevron" id="h2lan-engines-chevron">&#9660;</span></div>' +
                '<div id="h2lan-engines"></div>' +
            '</div>' +
            '<div class="h2lan-section" id="h2lan-voice-section" style="display:none">' +
                '<div class="h2lan-section-title"><span>Voice Lounge</span><button class="h2lan-gear" id="h2lan-voice-gear" title="Voice Settings">&#9881;</button></div>' +
                '<div id="h2lan-voice-list"></div>' +
                '<div id="h2lan-voice-controls"></div>' +
                '<div class="h2lan-voice-settings" id="h2lan-voice-settings-dd"></div>' +
            '</div>' +
            '<div class="h2lan-section" id="h2lan-pm-section" style="display:none">' +
                '<div class="h2lan-section-title"><span>Private Match</span></div>' +
                '<div id="h2lan-pm-content"></div>' +
            '</div>' +
            '<div class="h2lan-section" id="h2lan-mm-section" style="display:none">' +
                '<div class="h2lan-section-title"><span>Matchmaking</span></div>' +
                '<div id="h2lan-mm-content"></div>' +
            '</div>' +
            '<div class="h2lan-section" id="h2lan-live-section" style="display:none">' +
                '<div class="h2lan-section-title collapsible" id="h2lan-live-toggle"><span>Live Matches<span id="h2lan-live-count"></span></span><span class="h2lan-chevron" id="h2lan-live-chevron">&#9660;</span></div>' +
                '<div id="h2lan-live-content"></div>' +
            '</div>' +
        '</div>';
    document.body.insertBefore(widget, document.body.firstChild);

    // Floating voice panel
    var voiceFloat = document.createElement("div");
    voiceFloat.id = "h2lan-voice-float";
    voiceFloat.innerHTML =
        '<div class="h2lan-section-title"><span>Voice Lounge</span>' +
            '<button class="h2lan-gear" id="h2lan-vf-gear" title="Voice Settings">&#9881;</button>' +
            '<button class="h2lan-popout" id="h2lan-vf-popout" title="Pop out"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 2H2v12h12v-4"/><path d="M9 1h6v6"/><path d="M15 1L7 9"/></svg></button>' +
        '</div>' +
        '<div id="h2lan-vf-list"></div>' +
        '<div class="h2lan-voice-btns">' +
            '<button class="h2lan-voice-btn mute" id="h2lan-vf-mute">MUTE</button>' +
            '<button class="h2lan-voice-btn deafen" id="h2lan-vf-deafen">DEAFEN</button>' +
            '<button class="h2lan-voice-btn leave" id="h2lan-vf-leave">LEAVE</button>' +
        '</div>' +
        '<div class="h2lan-voice-settings" id="h2lan-vf-settings">' +
            '<div class="h2lan-device-row"><label>Mic</label><select id="h2lan-mic-select"></select></div>' +
            '<div class="h2lan-device-row"><label>Speaker</label><select id="h2lan-spk-select"></select></div>' +
        '</div>';
    document.body.appendChild(voiceFloat);

    // --- State ---
    var user = null;
    var onlineUsers = [];
    var ws = null;
    var dropdownOpen = false;
    var profileOpen = false;
    var profileLoaded = false;
    var voiceSettingsOpen = false;

    // Voice
    var voiceWs = null;
    var voiceJoined = false;
    var voiceMuted = false;
    var voiceDeafened = false;
    var localStream = null;
    var peerConnections = {};
    var voiceParticipants = [];
    var remoteAnalysers = {};
    var localAnalyser = null;
    var speakingState = {};
    var speakingRAF = null;

    // Per-user muting (click name to mute/unmute)
    var mutedUsers = {};  // discord_id -> true

    // Server-provided emblems (from engine/voice/queue data)
    var serverEmblems = {};  // discord_id -> emblem_url

    // Anti-flicker: keep last non-empty users + timestamp
    var lastNonEmptyUsers = [];
    var lastNonEmptyTime = 0;

    // Collapsible sections
    var enginesOpen = true;
    var liveOpen = true;

    // Live matches
    var halocasterData = null;

    // Matchmaking
    var queues = {};
    var myQueues = {};  // playlist -> true for each queue we're in
    var mmExpanded = null;
    var privateLobbies = [];
    var myLobbyId = null;  // lobby ID if we're in one
    var lobbyPlayersExpanded = {};  // lobby_id -> true/false
    var lastJoinLobbyId = null;  // track last lobby join attempt for error flash

    // --- Toggle ---
    document.getElementById("h2lan-toggle").addEventListener("click", function() {
        dropdownOpen = !dropdownOpen;
        document.getElementById("h2lan-dropdown").className = dropdownOpen ? "open" : "";
    });
    document.addEventListener("click", function(e) {
        if (!document.getElementById("h2lan-widget").contains(e.target)) {
            dropdownOpen = false;
            document.getElementById("h2lan-dropdown").className = "";
        }
    });

    // Floating panel buttons
    document.getElementById("h2lan-vf-mute").addEventListener("click", function() { toggleMute(); });
    document.getElementById("h2lan-vf-deafen").addEventListener("click", function() { toggleDeafen(); });
    document.getElementById("h2lan-vf-leave").addEventListener("click", function() { leaveVoice(); });
    document.getElementById("h2lan-vf-popout").addEventListener("click", function() {
        leaveVoice();
        window.open("/h2lan-voice.html", "h2lan_voice", "width=320,height=420,menubar=no,toolbar=no,location=no,status=no");
    });
    document.getElementById("h2lan-vf-gear").addEventListener("click", function(e) {
        e.stopPropagation();
        voiceSettingsOpen = !voiceSettingsOpen;
        document.getElementById("h2lan-vf-settings").className = "h2lan-voice-settings" + (voiceSettingsOpen ? " open" : "");
        document.getElementById("h2lan-voice-settings-dd").className = "h2lan-voice-settings" + (voiceSettingsOpen ? " open" : "");
    });
    document.getElementById("h2lan-voice-gear").addEventListener("click", function(e) {
        e.stopPropagation();
        voiceSettingsOpen = !voiceSettingsOpen;
        document.getElementById("h2lan-vf-settings").className = "h2lan-voice-settings" + (voiceSettingsOpen ? " open" : "");
        document.getElementById("h2lan-voice-settings-dd").className = "h2lan-voice-settings" + (voiceSettingsOpen ? " open" : "");
    });
    document.getElementById("h2lan-mic-select").addEventListener("change", function() { switchMicDevice(this.value); });
    document.getElementById("h2lan-spk-select").addEventListener("change", function() { switchSpeakerDevice(this.value); });

    document.getElementById("h2lan-engines-toggle").addEventListener("click", function() {
        enginesOpen = !enginesOpen;
        document.getElementById("h2lan-engines").style.display = enginesOpen ? "" : "none";
        document.getElementById("h2lan-engines-chevron").className = "h2lan-chevron" + (enginesOpen ? "" : " closed");
        var engCount = document.getElementById("h2lan-engines-count");
        if (engCount) engCount.textContent = !enginesOpen && onlineUsers.length > 0 ? " (" + onlineUsers.length + ")" : "";
    });

    document.getElementById("h2lan-live-toggle").addEventListener("click", function() {
        liveOpen = !liveOpen;
        document.getElementById("h2lan-live-content").style.display = liveOpen ? "" : "none";
        document.getElementById("h2lan-live-chevron").className = "h2lan-chevron" + (liveOpen ? "" : " closed");
    });

    window.h2lanVoicePopped = function() { leaveVoice(); };

    // --- Helpers ---
    function esc(s) {
        if (!s) return "";
        var d = document.createElement("div");
        d.textContent = s;
        return d.innerHTML;
    }

    function toggleUserMute(discordId) {
        if (user && discordId === user.discord_id) return; // don't mute yourself
        mutedUsers[discordId] = !mutedUsers[discordId];
        // Mute/unmute their audio element if it exists
        var audio = document.getElementById("h2lan-audio-" + discordId);
        if (audio) audio.muted = mutedUsers[discordId] || voiceDeafened;
        // Re-render to show visual indicator
        renderVoice();
        renderEngines();
        renderPrivateMatch();
        renderMatchmaking();
    }

    function storeEmblems(items) {
        for (var i = 0; i < items.length; i++) {
            var item = items[i];
            var id = item.discord_id || item.user_id;
            if (id && item.emblem_url) serverEmblems[id] = item.emblem_url;
        }
    }

    function storeQueueEmblems(queueData) {
        for (var ptype in queueData) {
            var players = queueData[ptype].players || [];
            storeEmblems(players);
        }
    }

    // --- Voice notification sounds ---
    var voiceInitialized = false;

    function playTone(freq, dur) {
        try {
            var ctx = new (window.AudioContext || window.webkitAudioContext)();
            var osc = ctx.createOscillator();
            var gain = ctx.createGain();
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.type = "sine";
            osc.frequency.value = freq;
            gain.gain.value = 0.15;
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + dur);
            osc.start();
            osc.stop(ctx.currentTime + dur);
        } catch(e) {}
    }

    function playJoinSound() {
        playTone(440, 0.12);
        setTimeout(function() { playTone(587, 0.12); }, 80);
    }

    function playLeaveSound() {
        playTone(587, 0.12);
        setTimeout(function() { playTone(370, 0.15); }, 80);
    }

    function checkVoiceChanges(newParticipants) {
        if (!voiceInitialized) {
            voiceInitialized = true;
            return;
        }
        var oldIds = {};
        for (var i = 0; i < voiceParticipants.length; i++) {
            oldIds[voiceParticipants[i].discord_id] = true;
        }
        var newIds = {};
        for (var j = 0; j < newParticipants.length; j++) {
            newIds[newParticipants[j].discord_id] = true;
        }
        var joined = false, left = false;
        for (var id in newIds) { if (!oldIds[id]) joined = true; }
        for (var id2 in oldIds) { if (!newIds[id2]) left = true; }
        if (joined) playJoinSound();
        else if (left) playLeaveSound();
    }

    // --- Auth ---
    var voiceAutoRejoinChecked = false;

    function checkAuth() {
        fetch("/auth/me").then(function(r) {
            if (r.ok) return r.json();
            throw new Error();
        }).then(function(d) {
            user = d;
            renderAuth();
            if (!voiceAutoRejoinChecked) {
                voiceAutoRejoinChecked = true;
                if (!voiceJoined && shouldAutoRejoinVoice()) {
                    joinVoice();
                }
            }
        }).catch(function() {
            user = null;
            renderAuth();
        });
    }

    function renderAuth() {
        var el = document.getElementById("h2lan-auth-section");
        if (user) {
            var emblem = getUserEmblem();
            var pingHtml = '<span id="h2lan-my-ping" class="h2lan-ping" style="display:none"></span>';
            el.innerHTML =
                '<div class="h2lan-user">' +
                '<img src="' + esc(emblem) + '">' +
                '<span>' + esc(user.display_name || user.username) + '</span>' +
                pingHtml +
                '<button class="h2lan-gear" id="h2lan-gear-btn" title="Profile Settings">&#9881;</button>' +
                '<button class="h2lan-logout" onclick="window.location=\'/auth/logout\'">Logout</button>' +
                '</div>';
            document.getElementById("h2lan-gear-btn").addEventListener("click", function(e) {
                e.stopPropagation();
                profileOpen = !profileOpen;
                renderProfile();
            });
        } else {
            var isMobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
            if (isMobile) {
                el.innerHTML = '<div class="h2lan-noauth"><a href="/auth/web-login">Login with Discord</a></div>';
            } else {
                el.innerHTML = '<div class="h2lan-noauth"><a href="https://spartanlounge.gg/downloads/H2LAN.exe">Download H2LAN.exe</a> to log in</div>';
            }
        }
        renderVoice();
        renderEngines();
        renderPrivateMatch();
        renderMatchmaking();
        renderProfile();
    }

    function updateAuthPing() {
        var el = document.getElementById("h2lan-my-ping");
        if (!el || !user) return;
        var myPing = 0;
        for (var i = 0; i < onlineUsers.length; i++) {
            if (onlineUsers[i].discord_id === user.discord_id) {
                myPing = Math.min(onlineUsers[i].ping || 0, 8888);
                break;
            }
        }
        if (myPing > 0) {
            var cls = myPing < 60 ? 'h2lan-ping-green' : myPing < 100 ? 'h2lan-ping-yellow' : myPing < 150 ? 'h2lan-ping-orange' : 'h2lan-ping-red';
            el.className = 'h2lan-ping ' + cls;
            el.textContent = myPing + 'ms';
            el.style.display = '';
        } else {
            el.style.display = 'none';
        }
    }

    // --- Online Users ---
    function fetchOnlineUsers() {
        fetch("/api/online-users").then(function(r) {
            if (r.ok) return r.json();
            throw new Error();
        }).then(function(d) {
            onlineUsers = d;
            storeEmblems(d);
            renderEngines();
        }).catch(function() {
            // Fallback to /api/engines if /api/online-users not available
            fetch("/api/engines").then(function(r) {
                if (r.ok) return r.json();
                throw new Error();
            }).then(function(d) {
                storeEmblems(d);
                onlineUsers = [];
                for (var i = 0; i < d.length; i++) {
                    onlineUsers.push({discord_id: d[i].discord_id, username: d[i].username, emblem_url: d[i].emblem_url, engine: true, state: d[i].state});
                }
                renderEngines();
            }).catch(function() {});
        });
    }

    function renderEngines() {
        var el = document.getElementById("h2lan-engines");
        var dot = document.getElementById("h2lan-dot");
        var count = document.getElementById("h2lan-count");

        // Anti-flicker: if we suddenly get 0 users but had users recently, keep showing them
        var displayUsers = onlineUsers;
        if (onlineUsers.length > 0) {
            lastNonEmptyUsers = onlineUsers;
            lastNonEmptyTime = Date.now();
        } else if (lastNonEmptyUsers.length > 0 && (Date.now() - lastNonEmptyTime) < 5000) {
            displayUsers = lastNonEmptyUsers;
        }

        count.textContent = displayUsers.length > 0 ? "(" + displayUsers.length + ")" : "";
        dot.className = displayUsers.length > 0 ? "dot online" : "dot";

        var engCount = document.getElementById("h2lan-engines-count");
        if (engCount) engCount.textContent = !enginesOpen && displayUsers.length > 0 ? " (" + displayUsers.length + ")" : "";

        if (displayUsers.length === 0) {
            el.innerHTML = '<div class="h2lan-empty">No players online</div>';
            return;
        }

        var html = "";
        for (var j = 0; j < displayUsers.length; j++) {
            var p = displayUsers[j];
            var emblem;
            if (user && p.discord_id === user.discord_id) {
                emblem = getUserEmblem();
            } else if (p.emblem_url) {
                emblem = parseEmblemUrl(p.emblem_url) || getEmblemForId(p.discord_id);
            } else {
                emblem = getEmblemForId(p.discord_id);
            }
            var nameClass = "ename" + (mutedUsers[p.discord_id] ? " user-muted" : "");

            var ping = Math.min(p.ping || 0, 8888);
            var pingCls = ping < 60 ? 'h2lan-ping-green' : ping < 100 ? 'h2lan-ping-yellow' : ping < 150 ? 'h2lan-ping-orange' : 'h2lan-ping-red';

            html += '<div class="h2lan-engine">';
            html += '<img src="' + esc(emblem) + '">';
            html += '<span class="' + nameClass + '" data-uid="' + esc(p.discord_id) + '">' + esc(p.username) + '</span>';
            if (ping > 0) html += '<span class="h2lan-ping ' + pingCls + '">' + ping + 'ms</span>';
            if (p.engine) {
                var st = p.state || {};
                var conn = st.connection || {};
                var xbox = conn.xbox_detected;
                html += '<span class="h2lan-badge ' + (xbox ? 'h2lan-badge-xbox' : 'h2lan-badge-xbox-off') + '">XBOX</span>';
            }
            html += '</div>';
        }
        el.innerHTML = html;

        var names = el.querySelectorAll(".ename[data-uid]");
        for (var n = 0; n < names.length; n++) {
            names[n].addEventListener("click", function(e) {
                e.stopPropagation();
                toggleUserMute(this.getAttribute("data-uid"));
            });
        }
    }

    // --- Live Matches ---
    function renderLiveMatches() {
        var section = document.getElementById("h2lan-live-section");
        var container = document.getElementById("h2lan-live-content");
        var countEl = document.getElementById("h2lan-live-count");
        if (!section || !container) return;

        if (!halocasterData) {
            section.style.display = "none";
            return;
        }

        var servers = halocasterData.servers || {};
        var killfeed = halocasterData.killfeed || [];
        var activeIds = [];
        for (var sid in servers) {
            var sv = servers[sid];
            if (sv.scoreboard && (sv.scoreboard.red_team || sv.scoreboard.blue_team)) {
                activeIds.push(sid);
            }
        }

        if (activeIds.length === 0) {
            section.style.display = "none";
            return;
        }

        section.style.display = "";
        if (countEl) countEl.textContent = liveOpen ? "" : " (" + activeIds.length + ")";

        var html = "";
        for (var i = 0; i < activeIds.length; i++) {
            var s = servers[activeIds[i]];
            var sb = s.scoreboard || {};
            var gd = s.game_data || {};
            var mapName = sb.map_name || s.map || gd.map_name || "Unknown Map";
            var gameType = sb.game_type || gd.game_type_name || "";
            var redTeam = sb.red_team || { players: [], score: 0 };
            var blueTeam = sb.blue_team || { players: [], score: 0 };
            var totalPlayers = (redTeam.players || []).length + (blueTeam.players || []).length;
            var lifeCycle = gd.life_cycle_name || "";

            html += '<div class="h2lan-live-card">';
            html += '<div class="h2lan-live-hdr">';
            html += '<div><span class="h2lan-live-map">' + esc(mapName) + '</span>';
            if (gameType) html += ' <span class="h2lan-live-gt">' + esc(gameType) + '</span>';
            html += '</div>';
            html += '<div class="h2lan-live-meta">';
            html += '<span class="h2lan-live-players">' + totalPlayers + 'p</span>';
            if (lifeCycle) html += '<span class="h2lan-live-lc">' + esc(lifeCycle) + '</span>';
            html += '</div></div>';

            html += '<div class="h2lan-live-sb">';
            html += _renderLiveTeam(redTeam, "red");
            html += _renderLiveTeam(blueTeam, "blue");
            html += '</div>';

            var sKills = (s.killfeed || []).slice(-3).reverse();
            if (sKills.length > 0) {
                html += '<div class="h2lan-live-kf">';
                for (var k = 0; k < sKills.length; k++) {
                    html += _renderKillEntry(sKills[k]);
                }
                html += '</div>';
            }

            html += '</div>';
        }

        container.innerHTML = html;
    }

    function _renderLiveTeam(team, color) {
        var players = team.players || [];
        var score = team.score || 0;
        if (players.length === 0) return "";

        players.sort(function(a, b) { return (b.kills || 0) - (a.kills || 0); });

        var cls = color === "red" ? "h2lan-live-team h2lan-live-team-red" : "h2lan-live-team h2lan-live-team-blue";
        var label = color === "red" ? "RED" : "BLUE";

        var html = '<div class="' + cls + '">';
        html += '<div class="h2lan-live-th">';
        html += '<span class="h2lan-live-tn">' + label + '</span>';
        html += '<span class="h2lan-live-ts">' + score + '</span>';
        html += '</div>';

        html += '<div class="h2lan-live-ph"><span>Player</span><span style="text-align:center">K</span><span style="text-align:center">D</span><span style="text-align:center">A</span><span style="text-align:center">KD</span></div>';

        for (var i = 0; i < players.length; i++) {
            var p = players[i];
            var kd = (p.deaths || 0) > 0 ? ((p.kills || 0) / p.deaths).toFixed(1) : (p.kills || 0).toFixed(1);
            html += '<div class="h2lan-live-pr">';
            html += '<span class="h2lan-live-pn">' + esc(p.name || "?") + '</span>';
            html += '<span class="h2lan-live-ps">' + (p.kills || 0) + '</span>';
            html += '<span class="h2lan-live-ps">' + (p.deaths || 0) + '</span>';
            html += '<span class="h2lan-live-ps">' + (p.assists || 0) + '</span>';
            html += '<span class="h2lan-live-ps h2lan-live-kd">' + kd + '</span>';
            html += '</div>';
        }

        html += '</div>';
        return html;
    }

    function _renderKillEntry(kill) {
        var killer = kill.killer || "???";
        var victim = kill.victim || "???";
        var weapon = kill.weapon || "";
        var kt = (kill.killer_team || "").toLowerCase();
        var vt = (kill.victim_team || "").toLowerCase();
        var kc = (kt === "red" || kt === "0") ? "h2lan-live-kr" : "h2lan-live-kb";
        var vc = (vt === "red" || vt === "0") ? "h2lan-live-kr" : "h2lan-live-kb";

        var html = '<div class="h2lan-live-ke">';
        html += '<span class="h2lan-live-kn ' + kc + '">' + esc(killer) + '</span>';
        html += weapon ? '<span class="h2lan-live-kw">[' + esc(weapon) + ']</span>' : '<span class="h2lan-live-kw">killed</span>';
        html += '<span class="h2lan-live-kn ' + vc + '">' + esc(victim) + '</span>';
        html += '</div>';
        return html;
    }

    // --- WebSocket ---
    function connectWS() {
        var proto = location.protocol === "https:" ? "wss:" : "ws:";
        ws = new WebSocket(proto + "//" + location.host + "/ws/");
        ws.onopen = function() {};
        ws.onmessage = function(e) {
            var msg = JSON.parse(e.data);
            if (msg.event === "error") {
                var errMsg = (msg.data && msg.data.message) || "Error";
                if (errMsg === "Wrong password" && lastJoinLobbyId) {
                    var pwField = document.querySelector('.h2lan-lobby-pw input[data-lobby="' + lastJoinLobbyId + '"]');
                    if (pwField) {
                        pwField.classList.remove("pw-flash");
                        void pwField.offsetWidth;
                        pwField.classList.add("pw-flash");
                        pwField.addEventListener("animationend", function() { pwField.classList.remove("pw-flash"); }, {once: true});
                    }
                    lastJoinLobbyId = null;
                } else {
                    alert(errMsg);
                }
            } else if (msg.event === "state") {
                var d = msg.data || {};
                if (d.online_users) {
                    onlineUsers = d.online_users;
                    storeEmblems(onlineUsers);
                    renderEngines();
                    updateAuthPing();
                }
                if (d.voice_participants) {
                    var newP = d.voice_participants;
                    storeEmblems(newP);
                    checkVoiceChanges(newP);
                    voiceParticipants = newP;
                    renderVoice();
                }
                if (d.queues) {
                    queues = d.queues;
                    storeQueueEmblems(queues);
                    updateMyQueues();
                }
                if (d.private_lobbies) {
                    privateLobbies = d.private_lobbies;
                    updateMyLobby();
                }
                if (d.halocaster) {
                    halocasterData = d.halocaster;
                    renderLiveMatches();
                }
                renderPrivateMatch();
                renderMatchmaking();
            }
        };
        ws.onclose = function() { setTimeout(connectWS, 3000); };
        ws.onerror = function() { try { ws.close(); } catch(e) {} };
    }

    // --- Matchmaking ---
    function fetchQueues() {
        fetch("/api/queues").then(function(r) {
            if (r.ok) return r.json();
            throw new Error();
        }).then(function(d) {
            queues = d.queues || {};
            storeQueueEmblems(queues);
            updateMyQueues();
            renderMatchmaking();
        }).catch(function() {});
    }

    function updateMyQueues() {
        myQueues = {};
        if (!user) return;
        for (var ptype in queues) {
            var q = queues[ptype];
            var players = q.players || [];
            for (var i = 0; i < players.length; i++) {
                if (players[i].user_id === user.discord_id) {
                    myQueues[ptype] = true;
                }
            }
        }
    }

    function joinQueue(playlist) {
        fetch("/api/queue/join", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({playlist: playlist})
        }).then(function(r) { return r.json(); }).then(function(d) {
            if (d.ok) {
                myQueues[playlist] = true;
                renderMatchmaking();
                fetchQueues();
            }
        }).catch(function() {});
    }

    function leaveQueue(playlist) {
        fetch("/api/queue/leave", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({playlist: playlist})
        }).then(function(r) { return r.json(); }).then(function(d) {
            if (d.ok) {
                delete myQueues[playlist];
                renderMatchmaking();
                fetchQueues();
            }
        }).catch(function() {});
    }

    function updateMyLobby() {
        myLobbyId = null;
        if (!user) return;
        for (var i = 0; i < privateLobbies.length; i++) {
            var lb = privateLobbies[i];
            for (var j = 0; j < lb.players.length; j++) {
                if (lb.players[j].user_id === user.discord_id) {
                    myLobbyId = lb.id;
                    return;
                }
            }
        }
    }

    function wsSend(obj) {
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify(obj));
        }
    }

    function createPrivateMatch(password) {
        wsSend({type: "private_lobby_create", password: password});
    }

    function joinPrivateLobby(lobbyId, password) {
        lastJoinLobbyId = lobbyId;
        wsSend({type: "private_lobby_join", lobby_id: lobbyId, password: password});
    }

    function leavePrivateLobby() {
        wsSend({type: "private_lobby_leave"});
    }

    function destroyPrivateLobby(lobbyId) {
        if (!confirm("Are you sure you want to destroy this lobby?")) return;
        wsSend({type: "private_lobby_destroy", lobby_id: lobbyId});
    }

    function renderPrivateMatch() {
        var section = document.getElementById("h2lan-pm-section");
        if (!user) { section.style.display = "none"; return; }
        section.style.display = "";

        var el = document.getElementById("h2lan-pm-content");

        // Preserve password input state across re-renders
        var oldPw = document.getElementById("h2lan-pm-password");
        var savedPwValue = oldPw ? oldPw.value : "";
        var savedPwFocused = oldPw && document.activeElement === oldPw;
        var savedLobbyPw = {};
        var oldLobbyPwInputs = el.querySelectorAll(".h2lan-lobby-pw input[data-lobby]");
        for (var lpi = 0; lpi < oldLobbyPwInputs.length; lpi++) {
            var lobbyId = oldLobbyPwInputs[lpi].getAttribute("data-lobby");
            savedLobbyPw[lobbyId] = {
                value: oldLobbyPwInputs[lpi].value,
                focused: document.activeElement === oldLobbyPwInputs[lpi]
            };
        }

        var html = '';

        // Create form (only if not already in a lobby)
        if (!myLobbyId) {
            html += '<div class="h2lan-mm-pw">';
            html += '<input type="text" id="h2lan-pm-password" placeholder="Set password">';
            html += '<button type="button" class="h2lan-mm-create" id="h2lan-pm-create">CREATE</button>';
            html += '</div>';
        }

        // Active lobbies
        for (var li = 0; li < privateLobbies.length; li++) {
            var lb = privateLobbies[li];
            var isMyLobby = (myLobbyId === lb.id);
            var isHost = (user && lb.host_id === user.discord_id);
            // Default to expanded if no preference set
            if (lobbyPlayersExpanded[lb.id] === undefined) lobbyPlayersExpanded[lb.id] = true;
            var expanded = lobbyPlayersExpanded[lb.id];

            html += '<div class="h2lan-lobby">';

            // Clickable header with chevron
            html += '<div class="h2lan-lobby-host" data-lobby-toggle="' + esc(lb.id) + '">';
            html += '<span class="h2lan-lobby-chevron ' + (expanded ? 'open' : 'closed') + '">&#9660;</span>';
            html += esc(lb.host_name) + "'s Lobby";
            html += '<span class="h2lan-mm-badge">' + lb.players.length + '</span>';
            html += '</div>';

            if (isMyLobby) {
                // Expanded: full player rows in a column
                html += '<div class="h2lan-lobby-players' + (expanded ? '' : ' collapsed') + '">';
                for (var lp = 0; lp < lb.players.length; lp++) {
                    var lpl = lb.players[lp];
                    var lemb = getEmblemForId(lpl.user_id);
                    html += '<div class="h2lan-voice-row">';
                    html += '<img src="' + esc(lemb) + '">';
                    html += '<span class="vname">' + esc(lpl.username) + '</span>';
                    html += '</div>';
                }
                html += '<div class="h2lan-pm-actions">';
                html += '<button type="button" class="h2lan-pm-leave" data-lobby="' + esc(lb.id) + '">LEAVE</button>';
                html += '<button type="button" class="h2lan-pm-destroy" data-lobby="' + esc(lb.id) + '">DESTROY</button>';
                html += '</div>';
                html += '</div>';

                // Collapsed: just emblems in a row
                html += '<div class="h2lan-lobby-emblems' + (expanded ? ' hidden' : '') + '">';
                for (var le = 0; le < lb.players.length; le++) {
                    var lpe = lb.players[le];
                    var leme = getEmblemForId(lpe.user_id);
                    html += '<img src="' + esc(leme) + '" title="' + esc(lpe.username) + '">';
                }
                html += '</div>';
            } else {
                // Not in this lobby — still show players
                // Expanded: full player rows
                html += '<div class="h2lan-lobby-players' + (expanded ? '' : ' collapsed') + '">';
                for (var lp2 = 0; lp2 < lb.players.length; lp2++) {
                    var lpl2 = lb.players[lp2];
                    var lemb2 = getEmblemForId(lpl2.user_id);
                    html += '<div class="h2lan-voice-row">';
                    html += '<img src="' + esc(lemb2) + '">';
                    html += '<span class="vname">' + esc(lpl2.username) + '</span>';
                    html += '</div>';
                }
                html += '</div>';

                // Collapsed: just emblems
                html += '<div class="h2lan-lobby-emblems' + (expanded ? ' hidden' : '') + '">';
                for (var le2 = 0; le2 < lb.players.length; le2++) {
                    var lpe2 = lb.players[le2];
                    var leme2 = getEmblemForId(lpe2.user_id);
                    html += '<img src="' + esc(leme2) + '" title="' + esc(lpe2.username) + '">';
                }
                html += '</div>';

                // Join form (only if not already in a different lobby)
                if (!myLobbyId) {
                    html += '<div class="h2lan-lobby-pw">';
                    html += '<input type="text" placeholder="Password" data-lobby="' + esc(lb.id) + '">';
                    html += '<button type="button" data-lobby="' + esc(lb.id) + '">JOIN</button>';
                    html += '</div>';
                }
            }
            html += '</div>';
        }
        if (privateLobbies.length === 0 && myLobbyId) {
            html += '<div class="h2lan-mm-empty">Lobby closed</div>';
        }
        if (privateLobbies.length === 0 && !myLobbyId) {
            html += '<div class="h2lan-mm-empty">No active lobbies</div>';
        }

        el.innerHTML = html;

        // Restore password input state
        var newPw = document.getElementById("h2lan-pm-password");
        if (newPw && savedPwValue) newPw.value = savedPwValue;
        if (newPw && savedPwFocused) newPw.focus();
        var newLobbyPwInputs = el.querySelectorAll(".h2lan-lobby-pw input[data-lobby]");
        for (var rlpi = 0; rlpi < newLobbyPwInputs.length; rlpi++) {
            var rlid = newLobbyPwInputs[rlpi].getAttribute("data-lobby");
            if (savedLobbyPw[rlid]) {
                if (savedLobbyPw[rlid].value) newLobbyPwInputs[rlpi].value = savedLobbyPw[rlid].value;
                if (savedLobbyPw[rlid].focused) newLobbyPwInputs[rlpi].focus();
            }
        }

        // Bind lobby header toggle (expand/collapse players)
        var lobbyToggles = el.querySelectorAll(".h2lan-lobby-host[data-lobby-toggle]");
        for (var lt = 0; lt < lobbyToggles.length; lt++) {
            lobbyToggles[lt].addEventListener("click", function(e) {
                e.stopPropagation();
                var lid = this.getAttribute("data-lobby-toggle");
                lobbyPlayersExpanded[lid] = !lobbyPlayersExpanded[lid];
                renderPrivateMatch();
            });
        }

        // Bind create button
        var pmCreate = document.getElementById("h2lan-pm-create");
        if (pmCreate) {
            pmCreate.addEventListener("click", function(e) {
                e.preventDefault();
                e.stopPropagation();
                var pw = document.getElementById("h2lan-pm-password");
                var password = pw ? pw.value.trim() : "";
                if (!password) { if (pw) pw.focus(); return; }
                createPrivateMatch(password);
            });
        }

        // Enter key on create password field triggers CREATE
        var pmPwInput = document.getElementById("h2lan-pm-password");
        if (pmPwInput) {
            pmPwInput.addEventListener("keydown", function(e) {
                if (e.key === "Enter") {
                    e.preventDefault();
                    var password = this.value.trim();
                    if (!password) return;
                    createPrivateMatch(password);
                }
            });
        }

        // Bind lobby leave buttons
        var lobbyLeaveBtns = el.querySelectorAll(".h2lan-pm-leave");
        for (var ll = 0; ll < lobbyLeaveBtns.length; ll++) {
            lobbyLeaveBtns[ll].addEventListener("click", function(e) {
                e.stopPropagation();
                leavePrivateLobby();
            });
        }

        // Bind lobby destroy buttons
        var lobbyDestroyBtns = el.querySelectorAll(".h2lan-pm-destroy");
        for (var ld = 0; ld < lobbyDestroyBtns.length; ld++) {
            lobbyDestroyBtns[ld].addEventListener("click", function(e) {
                e.stopPropagation();
                destroyPrivateLobby(this.getAttribute("data-lobby"));
            });
        }

        // Bind lobby password join buttons
        var lobbyPwBtns = el.querySelectorAll(".h2lan-lobby-pw button[data-lobby]");
        for (var lpb = 0; lpb < lobbyPwBtns.length; lpb++) {
            lobbyPwBtns[lpb].addEventListener("click", function(e) {
                e.stopPropagation();
                var lid = this.getAttribute("data-lobby");
                var pwInput = el.querySelector('.h2lan-lobby-pw input[data-lobby="' + lid + '"]');
                joinPrivateLobby(lid, pwInput ? pwInput.value.trim() : "");
            });
        }

        // Enter key on lobby join password inputs triggers JOIN
        var lobbyPwInputs = el.querySelectorAll(".h2lan-lobby-pw input[data-lobby]");
        for (var lki = 0; lki < lobbyPwInputs.length; lki++) {
            lobbyPwInputs[lki].addEventListener("keydown", function(e) {
                if (e.key === "Enter") {
                    e.preventDefault();
                    var lid = this.getAttribute("data-lobby");
                    joinPrivateLobby(lid, this.value.trim());
                }
            });
        }
    }

    function renderMatchmaking() {
        var section = document.getElementById("h2lan-mm-section");
        if (!user) { section.style.display = "none"; return; }
        section.style.display = "";

        var el = document.getElementById("h2lan-mm-content");

        var html = '<div class="h2lan-mm-list">';

        for (var i = 0; i < PLAYLISTS.length; i++) {
            var pl = PLAYLISTS[i];
            var q = queues[pl] || {count: 0, max_size: 8, players: []};
            var isQueued = myQueues[pl];
            var isExpanded = (mmExpanded === pl);
            var itemCls = "h2lan-mm-item" + (isQueued ? " queued" : "");

            html += '<div class="' + itemCls + '" data-playlist="' + esc(pl) + '">';

            // Header row
            html += '<div class="h2lan-mm-header" data-playlist="' + esc(pl) + '">';
            html += '<span class="h2lan-mm-name">' + esc(pl) + '</span>';
            if (isQueued || q.count > 0) html += '<span class="h2lan-mm-badge">' + q.count + '/' + q.max_size + '</span>';
            html += '<span class="h2lan-mm-chevron ' + (isExpanded ? 'open' : 'closed') + '">&#9660;</span>';
            html += '</div>';

            // Expandable body
            html += '<div class="h2lan-mm-body' + (isExpanded ? ' open' : '') + '">';
            if (q.players && q.players.length > 0) {
                for (var k = 0; k < q.players.length; k++) {
                    var mp = q.players[k];
                    var emb = getEmblemForId(mp.user_id);
                    var mnc = "vname" + (mutedUsers[mp.user_id] ? " user-muted" : "");
                    html += '<div class="h2lan-voice-row">';
                    html += '<img src="' + esc(emb) + '">';
                    html += '<span class="' + mnc + '" data-uid="' + esc(mp.user_id) + '">' + esc(mp.username) + '</span>';
                    html += '</div>';
                }
            } else {
                html += '<div class="h2lan-mm-empty">No players searching</div>';
            }
            if (isQueued) {
                html += '<button class="h2lan-mm-leave" data-playlist="' + esc(pl) + '">LEAVE QUEUE</button>';
            } else {
                html += '<button class="h2lan-mm-join" data-playlist="' + esc(pl) + '">JOIN QUEUE</button>';
            }
            html += '</div>';

            html += '</div>';
        }
        html += '</div>';

        el.innerHTML = html;

        // Bind name click handlers for muting
        var mmNames = el.querySelectorAll(".vname[data-uid]");
        for (var mn = 0; mn < mmNames.length; mn++) {
            mmNames[mn].addEventListener("click", function(e) {
                e.stopPropagation();
                toggleUserMute(this.getAttribute("data-uid"));
            });
        }

        // Bind header click to expand/collapse
        var headers = el.querySelectorAll(".h2lan-mm-header");
        for (var h = 0; h < headers.length; h++) {
            headers[h].addEventListener("click", function(e) {
                e.stopPropagation();
                var pl2 = this.getAttribute("data-playlist");
                mmExpanded = (mmExpanded === pl2) ? null : pl2;
                renderMatchmaking();
            });
        }

        // Bind join buttons
        var joinBtns = el.querySelectorAll(".h2lan-mm-join");
        for (var j = 0; j < joinBtns.length; j++) {
            joinBtns[j].addEventListener("click", function(e) {
                e.stopPropagation();
                joinQueue(this.getAttribute("data-playlist"));
            });
        }

        // Bind leave buttons
        var leaveBtns = el.querySelectorAll(".h2lan-mm-leave");
        for (var l = 0; l < leaveBtns.length; l++) {
            leaveBtns[l].addEventListener("click", function(e) {
                e.stopPropagation();
                leaveQueue(this.getAttribute("data-playlist"));
            });
        }
    }

    // --- Voice Lounge ---
    var rtcConfig = {iceServers: [{urls: "stun:stun.l.google.com:19302"}]};

    function renderVoiceParticipantList(targetId) {
        var el = document.getElementById(targetId);
        if (!el) return;

        if (voiceParticipants.length === 0) {
            el.innerHTML = '<div class="h2lan-empty">Lounge is empty</div>';
            return;
        }

        var html = "";
        for (var i = 0; i < voiceParticipants.length; i++) {
            var vp = voiceParticipants[i];
            var isSpeaking = !vp.muted && speakingState[vp.discord_id];
            var emblem = getEmblemForId(vp.discord_id);
            var nameClass = "vname";
            if (mutedUsers[vp.discord_id]) nameClass += " user-muted";
            else if (vp.muted) nameClass += " self-muted";
            else if (isSpeaking) nameClass += " speaking";

            html += '<div class="h2lan-voice-row">';
            html += '<img src="' + esc(emblem) + '">';
            html += '<span class="' + nameClass + '" data-uid="' + esc(vp.discord_id) + '">' + esc(vp.username) + '</span>';
            html += '</div>';
        }
        el.innerHTML = html;

        var names = el.querySelectorAll(".vname[data-uid]");
        for (var n = 0; n < names.length; n++) {
            names[n].addEventListener("click", function(e) {
                e.stopPropagation();
                toggleUserMute(this.getAttribute("data-uid"));
            });
        }
    }

    function renderVoice() {
        var section = document.getElementById("h2lan-voice-section");
        var ctrlEl = document.getElementById("h2lan-voice-controls");

        if (!user) {
            section.style.display = "none";
            voiceFloat.className = "";
            return;
        }
        section.style.display = "";

        renderVoiceParticipantList("h2lan-voice-list");

        if (voiceJoined) {
            ctrlEl.innerHTML =
                '<button class="h2lan-voice-btn mute' + (voiceMuted ? ' active' : '') + '" id="h2lan-mute-btn">' +
                    (voiceMuted ? 'UNMUTE' : 'MUTE') + '</button>' +
                '<button class="h2lan-voice-btn deafen' + (voiceDeafened ? ' active' : '') + '" id="h2lan-deafen-btn">' +
                    (voiceDeafened ? 'UNDEAFEN' : 'DEAFEN') + '</button>' +
                '<button class="h2lan-voice-btn leave" id="h2lan-leave-btn">LEAVE LOUNGE</button>';
            document.getElementById("h2lan-mute-btn").addEventListener("click", toggleMute);
            document.getElementById("h2lan-deafen-btn").addEventListener("click", toggleDeafen);
            document.getElementById("h2lan-leave-btn").addEventListener("click", leaveVoice);
        } else {
            ctrlEl.innerHTML =
                '<button class="h2lan-voice-btn join" id="h2lan-join-btn">JOIN LOUNGE</button>';
            document.getElementById("h2lan-join-btn").addEventListener("click", joinVoice);
        }

        // Floating panel
        if (voiceJoined) {
            voiceFloat.className = "active";
            renderVoiceParticipantList("h2lan-vf-list");
            var mb = document.getElementById("h2lan-vf-mute");
            mb.textContent = voiceMuted ? "UNMUTE" : "MUTE";
            mb.className = "h2lan-voice-btn mute" + (voiceMuted ? " active" : "");
            var db = document.getElementById("h2lan-vf-deafen");
            db.textContent = voiceDeafened ? "UNDEAFEN" : "DEAFEN";
            db.className = "h2lan-voice-btn deafen" + (voiceDeafened ? " active" : "");
        } else {
            voiceFloat.className = "";
        }
    }

    function saveVoiceState(joined) {
        try {
            if (joined) {
                localStorage.setItem("h2lan_voice_active", Date.now().toString());
            } else {
                localStorage.removeItem("h2lan_voice_active");
            }
        } catch(e) {}
    }

    function shouldAutoRejoinVoice() {
        try {
            var ts = localStorage.getItem("h2lan_voice_active");
            if (!ts) return false;
            var elapsed = Date.now() - parseInt(ts, 10);
            return elapsed < 10 * 60 * 1000; // 10 minutes
        } catch(e) { return false; }
    }

    function joinVoice() {
        if (voiceJoined || !user) return;
        navigator.mediaDevices.getUserMedia({audio: true, video: false}).then(function(stream) {
            localStream = stream;
            voiceJoined = true;
            voiceMuted = false;
            voiceDeafened = false;
            saveVoiceState(true);
            try {
                var ctx = new (window.AudioContext || window.webkitAudioContext)();
                var src = ctx.createMediaStreamSource(stream);
                var an = ctx.createAnalyser();
                an.fftSize = 256;
                src.connect(an);
                localAnalyser = {analyser: an, dataArray: new Uint8Array(an.frequencyBinCount), ctx: ctx};
            } catch(e) {}
            renderVoice();
            connectVoiceWS();
            populateDevices();
            startSpeakingDetection();
        }).catch(function(err) {
            console.error("[h2lan] Mic access denied:", err);
        });
    }

    function leaveVoice() {
        voiceJoined = false;
        voiceMuted = false;
        voiceDeafened = false;
        saveVoiceState(false);
        if (voiceWs) { try { voiceWs.close(); } catch(e) {} voiceWs = null; }
        for (var pid in peerConnections) { try { peerConnections[pid].close(); } catch(e) {} }
        peerConnections = {};
        remoteAnalysers = {};
        if (localAnalyser) { try { localAnalyser.ctx.close(); } catch(e) {} localAnalyser = null; }
        speakingState = {};
        if (speakingRAF) { cancelAnimationFrame(speakingRAF); speakingRAF = null; }
        if (localStream) { localStream.getTracks().forEach(function(t) { t.stop(); }); localStream = null; }
        renderVoice();
    }

    function toggleMute() {
        voiceMuted = !voiceMuted;
        if (localStream) {
            localStream.getAudioTracks().forEach(function(t) { t.enabled = !voiceMuted; });
        }
        if (voiceWs && voiceWs.readyState === WebSocket.OPEN) {
            voiceWs.send(JSON.stringify({type: "mute", muted: voiceMuted}));
        }
        renderVoice();
    }

    function toggleDeafen() {
        voiceDeafened = !voiceDeafened;
        var audios = document.querySelectorAll("audio[id^='h2lan-audio-']");
        for (var i = 0; i < audios.length; i++) {
            audios[i].muted = voiceDeafened;
        }
        if (voiceDeafened && !voiceMuted) {
            voiceMuted = true;
            if (localStream) {
                localStream.getAudioTracks().forEach(function(t) { t.enabled = false; });
            }
            if (voiceWs && voiceWs.readyState === WebSocket.OPEN) {
                voiceWs.send(JSON.stringify({type: "mute", muted: true}));
            }
        }
        renderVoice();
    }

    // --- Device Selection ---
    function populateDevices() {
        navigator.mediaDevices.enumerateDevices().then(function(devices) {
            var micSelect = document.getElementById("h2lan-mic-select");
            var spkSelect = document.getElementById("h2lan-spk-select");
            micSelect.innerHTML = "";
            spkSelect.innerHTML = "";
            var mc = 0, sc = 0;
            for (var i = 0; i < devices.length; i++) {
                var d = devices[i];
                var opt = document.createElement("option");
                opt.value = d.deviceId;
                if (d.kind === "audioinput") {
                    mc++;
                    opt.textContent = d.label || ("Mic " + mc);
                    if (localStream) {
                        var ct = localStream.getAudioTracks()[0];
                        if (ct && ct.getSettings().deviceId === d.deviceId) opt.selected = true;
                    }
                    micSelect.appendChild(opt);
                } else if (d.kind === "audiooutput") {
                    sc++;
                    opt.textContent = d.label || ("Speaker " + sc);
                    spkSelect.appendChild(opt);
                }
            }
            if (typeof HTMLMediaElement === "undefined" || !HTMLMediaElement.prototype.setSinkId) {
                if (spkSelect.parentNode) spkSelect.parentNode.style.display = "none";
            }
        }).catch(function() {});
    }

    function switchMicDevice(deviceId) {
        if (!voiceJoined) return;
        navigator.mediaDevices.getUserMedia({audio: {deviceId: {exact: deviceId}}, video: false}).then(function(ns) {
            if (localStream) localStream.getAudioTracks().forEach(function(t) { t.stop(); });
            localStream = ns;
            if (voiceMuted) ns.getAudioTracks().forEach(function(t) { t.enabled = false; });
            var nt = ns.getAudioTracks()[0];
            for (var pid in peerConnections) {
                var senders = peerConnections[pid].getSenders();
                for (var i = 0; i < senders.length; i++) {
                    if (senders[i].track && senders[i].track.kind === "audio") senders[i].replaceTrack(nt);
                }
            }
        }).catch(function(err) { console.error("[h2lan] Mic switch failed:", err); });
    }

    function switchSpeakerDevice(deviceId) {
        var audios = document.querySelectorAll("audio[id^='h2lan-audio-']");
        for (var i = 0; i < audios.length; i++) {
            if (audios[i].setSinkId) audios[i].setSinkId(deviceId).catch(function() {});
        }
    }

    // --- Speaking Detection ---
    function startSpeakingDetection() {
        function checkLevels() {
            var changed = false;
            for (var did in remoteAnalysers) {
                var ra = remoteAnalysers[did];
                ra.analyser.getByteFrequencyData(ra.dataArray);
                var sum = 0;
                for (var i = 0; i < ra.dataArray.length; i++) sum += ra.dataArray[i];
                var was = speakingState[did];
                speakingState[did] = (sum / ra.dataArray.length) > 15;
                if (was !== speakingState[did]) changed = true;
            }
            if (localAnalyser && user && !voiceMuted) {
                localAnalyser.analyser.getByteFrequencyData(localAnalyser.dataArray);
                var lsum = 0;
                for (var j = 0; j < localAnalyser.dataArray.length; j++) lsum += localAnalyser.dataArray[j];
                var wasLocal = speakingState[user.discord_id];
                speakingState[user.discord_id] = (lsum / localAnalyser.dataArray.length) > 15;
                if (wasLocal !== speakingState[user.discord_id]) changed = true;
            } else if (user && voiceMuted && speakingState[user.discord_id]) {
                speakingState[user.discord_id] = false;
                changed = true;
            }
            if (changed) {
                renderVoiceParticipantList("h2lan-voice-list");
                renderVoiceParticipantList("h2lan-vf-list");
            }
            if (voiceJoined) speakingRAF = requestAnimationFrame(checkLevels);
        }
        speakingRAF = requestAnimationFrame(checkLevels);
    }

    function setupRemoteAnalyser(peerId, stream) {
        try {
            var ctx = new (window.AudioContext || window.webkitAudioContext)();
            var src = ctx.createMediaStreamSource(stream);
            var an = ctx.createAnalyser();
            an.fftSize = 256;
            src.connect(an);
            remoteAnalysers[peerId] = {analyser: an, dataArray: new Uint8Array(an.frequencyBinCount), ctx: ctx};
        } catch(e) {}
    }

    // --- Voice WebSocket ---
    var voiceHeartbeatInterval = null;

    function connectVoiceWS() {
        var proto = location.protocol === "https:" ? "wss:" : "ws:";
        voiceWs = new WebSocket(proto + "//" + location.host + "/ws/voice");
        voiceWs.onopen = function() {
            console.log("[h2lan] Voice WS connected");
            voiceHeartbeatInterval = setInterval(function() { saveVoiceState(true); }, 60000);
        };
        voiceWs.onmessage = function(e) {
            var msg = JSON.parse(e.data);
            if (msg.type === "voice_peers") {
                for (var i = 0; i < msg.peers.length; i++) createPeerAndOffer(msg.peers[i].discord_id);
            } else if (msg.type === "offer") {
                handleOffer(msg.from, msg.sdp);
            } else if (msg.type === "answer") {
                var pc = peerConnections[msg.from];
                if (pc) pc.setRemoteDescription(new RTCSessionDescription({type: "answer", sdp: msg.sdp}));
            } else if (msg.type === "ice") {
                var pc2 = peerConnections[msg.from];
                if (pc2 && msg.candidate) pc2.addIceCandidate(new RTCIceCandidate(msg.candidate)).catch(function(){});
            } else if (msg.type === "voice_participants") {
                var nvp = msg.participants || [];
                storeEmblems(nvp);
                checkVoiceChanges(nvp);
                voiceParticipants = nvp;
                renderVoice();
            }
        };
        voiceWs.onclose = function() {
            console.log("[h2lan] Voice WS closed");
            if (voiceHeartbeatInterval) { clearInterval(voiceHeartbeatInterval); voiceHeartbeatInterval = null; }
            if (voiceJoined) leaveVoice();
        };
    }

    function createPeerConnection(peerId) {
        var pc = new RTCPeerConnection(rtcConfig);
        if (localStream) {
            localStream.getTracks().forEach(function(t) { pc.addTrack(t, localStream); });
        }
        pc.ontrack = function(ev) {
            var stream = ev.streams[0];
            var audio = document.createElement("audio");
            audio.srcObject = stream;
            audio.autoplay = true;
            audio.muted = voiceDeafened || !!mutedUsers[peerId];
            audio.id = "h2lan-audio-" + peerId;
            var old = document.getElementById(audio.id);
            if (old) old.remove();
            document.body.appendChild(audio);
            var spk = document.getElementById("h2lan-spk-select");
            if (spk && spk.value && audio.setSinkId) audio.setSinkId(spk.value).catch(function(){});
            setupRemoteAnalyser(peerId, stream);
        };
        pc.onicecandidate = function(ev) {
            if (ev.candidate && voiceWs && voiceWs.readyState === WebSocket.OPEN) {
                voiceWs.send(JSON.stringify({type: "ice", target: peerId, candidate: ev.candidate.toJSON()}));
            }
        };
        pc.onconnectionstatechange = function() {
            if (pc.connectionState === "disconnected" || pc.connectionState === "failed") cleanupPeer(peerId);
        };
        peerConnections[peerId] = pc;
        return pc;
    }

    function createPeerAndOffer(peerId) {
        var pc = createPeerConnection(peerId);
        pc.createOffer().then(function(o) { return pc.setLocalDescription(o); }).then(function() {
            if (voiceWs && voiceWs.readyState === WebSocket.OPEN) {
                voiceWs.send(JSON.stringify({type: "offer", target: peerId, sdp: pc.localDescription.sdp}));
            }
        }).catch(function(e) { console.error("[h2lan] Offer error:", e); });
    }

    function handleOffer(fromId, sdp) {
        var pc = createPeerConnection(fromId);
        pc.setRemoteDescription(new RTCSessionDescription({type: "offer", sdp: sdp}))
            .then(function() { return pc.createAnswer(); })
            .then(function(a) { return pc.setLocalDescription(a); })
            .then(function() {
                if (voiceWs && voiceWs.readyState === WebSocket.OPEN) {
                    voiceWs.send(JSON.stringify({type: "answer", target: fromId, sdp: pc.localDescription.sdp}));
                }
            }).catch(function(e) { console.error("[h2lan] Answer error:", e); });
    }

    function cleanupPeer(peerId) {
        if (peerConnections[peerId]) { try { peerConnections[peerId].close(); } catch(e) {} delete peerConnections[peerId]; }
        var a = document.getElementById("h2lan-audio-" + peerId);
        if (a) a.remove();
        if (remoteAnalysers[peerId]) { try { remoteAnalysers[peerId].ctx.close(); } catch(e) {} delete remoteAnalysers[peerId]; }
        delete speakingState[peerId];
    }

    // --- Profile ---
    function renderProfile() {
        var section = document.getElementById("h2lan-profile-section");
        if (!user || !profileOpen) { section.style.display = "none"; return; }
        section.style.display = "";
        if (profileLoaded) return;
        profileLoaded = true;

        var content = document.getElementById("h2lan-profile-content");
        var rawCode = getUserEmblemRaw();
        content.innerHTML =
            '<div class="h2lan-profile-row">' +
                '<label>Emblem</label>' +
                '<input id="h2lan-emblem-code" placeholder="Paste emblem URL or code" value="' + esc(rawCode) + '">' +
            '</div>' +
            '<div class="h2lan-profile-row">' +
                '<label>Name</label>' +
                '<input id="h2lan-display-name" placeholder="Display name" value="' + esc(user.display_name || user.username) + '">' +
            '</div>' +
            '<div class="h2lan-profile-row">' +
                '<label>Twitter</label>' +
                '<input id="h2lan-social-twitter" placeholder="@handle" value="' + esc(user.twitter || "") + '">' +
            '</div>' +
            '<div class="h2lan-profile-row">' +
                '<label>Twitch</label>' +
                '<input id="h2lan-social-twitch" placeholder="username" value="' + esc(user.twitch || "") + '">' +
            '</div>' +
            '<div class="h2lan-profile-row">' +
                '<label>YouTube</label>' +
                '<input id="h2lan-social-youtube" placeholder="channel" value="' + esc(user.youtube || "") + '">' +
            '</div>' +
            '<button class="h2lan-profile-save" id="h2lan-profile-save">SAVE</button>' +
            '<div id="h2lan-profile-msg"></div>';

        document.getElementById("h2lan-profile-save").addEventListener("click", saveProfile);
    }

    function saveProfile() {
        var body = {
            display_name: document.getElementById("h2lan-display-name").value.trim(),
            emblem_url: document.getElementById("h2lan-emblem-code").value.trim(),
            twitter: document.getElementById("h2lan-social-twitter").value.trim(),
            twitch: document.getElementById("h2lan-social-twitch").value.trim(),
            youtube: document.getElementById("h2lan-social-youtube").value.trim()
        };
        fetch("/api/profile", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(body)
        }).then(function(r) {
            if (r.ok) return r.json();
            throw new Error();
        }).then(function() {
            user.emblem_url = body.emblem_url;
            user.display_name = body.display_name;
            var msg = document.getElementById("h2lan-profile-msg");
            msg.innerHTML = '<div class="h2lan-profile-saved">SAVED</div>';
            setTimeout(function() { msg.innerHTML = ""; }, 2000);
            profileLoaded = false;
            renderAuth();
        }).catch(function() {
            var msg = document.getElementById("h2lan-profile-msg");
            msg.innerHTML = '<div class="h2lan-profile-saved" style="color:#e74c3c">SAVE FAILED</div>';
            setTimeout(function() { msg.innerHTML = ""; }, 2000);
        });
    }

    // --- Init ---
    checkAuth();
    fetchOnlineUsers();
    fetchQueues();
    connectWS();
    setInterval(checkAuth, 10000);
    // HTTP fallback polls (WS handles realtime at 1Hz, these are safety nets)
    setInterval(fetchOnlineUsers, 10000);
    setInterval(fetchQueues, 10000);


})();
