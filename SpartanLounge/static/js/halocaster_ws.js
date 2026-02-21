/**
 * HaloCaster WebSocket Client for SpartanLounge.gg
 *
 * Connects to ws_server.py on port 9090 and receives real-time game data
 * from multiple HaloCaster dedicated servers simultaneously.
 *
 * Usage:
 *   const hc = new HaloCasterClient('ws://spartanlounge.gg:9090/ws');
 *
 *   hc.onInit = (servers) => {
 *       // servers = { "1": { host, map, player_names, scoreboard, ... }, ... }
 *       console.log('Active servers:', servers);
 *   };
 *
 *   hc.onScoreboard = (serverId, data) => {
 *       // data = { host, red_team: { players: [...], score }, blue_team: {...}, game_type, map_name }
 *       console.log(`Server ${serverId} scoreboard:`, data);
 *   };
 *
 *   hc.onKillfeed = (serverId, data) => {
 *       // data = { killer, killer_team, victim, victim_team, weapon }
 *       console.log(`Server ${serverId} kill:`, data);
 *   };
 *
 *   hc.onGameData = (serverId, data) => {
 *       // Full game state from dedi's WS server (player_names, map, scores, etc.)
 *       console.log(`Server ${serverId} game data:`, data);
 *   };
 *
 *   hc.connect();
 */
class HaloCasterClient {
    /**
     * @param {string} [url] - WebSocket URL. Defaults to ws://<current_host>:9090/ws
     */
    constructor(url) {
        this.url = url || 'ws://' + window.location.hostname + ':9090/ws';
        this.ws = null;
        this.servers = {};
        this._reconnectDelay = 1000;
        this._maxReconnectDelay = 30000;
        this._shouldReconnect = true;

        // ------ Event callbacks (assign these before calling connect) ------

        /** Called once on connect with all active servers. */
        this.onInit = null;

        /** Called when a scoreboard update arrives from a server. */
        this.onScoreboard = null;

        /** Called when a kill event arrives from a server. */
        this.onKillfeed = null;

        /** Called when full game data arrives from a server's WS feed. */
        this.onGameData = null;

        /** Called when a new server registers. */
        this.onServerAdded = null;

        /** Called when a stale server is removed. */
        this.onServerRemoved = null;

        /** Called when a dedi server's WS connection status changes. */
        this.onServerStatus = null;

        /** Called when a game ends on a server. */
        this.onGameEnd = null;

        /** Called when WebSocket connection opens. */
        this.onConnect = null;

        /** Called when WebSocket connection closes. */
        this.onDisconnect = null;
    }

    /** Open the WebSocket connection (auto-reconnects on close). */
    connect() {
        this._shouldReconnect = true;
        this._open();
    }

    /** Close the connection and stop auto-reconnect. */
    disconnect() {
        this._shouldReconnect = false;
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
    }

    /** Ask the server to resend all current server states. */
    refresh() {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ action: 'refresh' }));
        }
    }

    // ----- Internal -----

    _open() {
        try {
            this.ws = new WebSocket(this.url);
        } catch (e) {
            console.error('[HaloCaster] Failed to create WebSocket:', e);
            this._scheduleReconnect();
            return;
        }

        this.ws.onopen = () => {
            console.log('[HaloCaster] Connected to', this.url);
            this._reconnectDelay = 1000;
            if (this.onConnect) this.onConnect();
        };

        this.ws.onmessage = (event) => {
            var msg;
            try {
                msg = JSON.parse(event.data);
            } catch (e) {
                return;
            }
            this._handleMessage(msg);
        };

        this.ws.onclose = () => {
            console.log('[HaloCaster] Disconnected');
            if (this.onDisconnect) this.onDisconnect();
            this._scheduleReconnect();
        };

        this.ws.onerror = (err) => {
            console.error('[HaloCaster] WebSocket error:', err);
        };
    }

    _scheduleReconnect() {
        if (!this._shouldReconnect) return;
        var delay = this._reconnectDelay;
        console.log('[HaloCaster] Reconnecting in ' + delay + 'ms...');
        setTimeout(() => this._open(), delay);
        this._reconnectDelay = Math.min(this._reconnectDelay * 2, this._maxReconnectDelay);
    }

    _handleMessage(msg) {
        switch (msg.type) {
            case 'init':
                this.servers = msg.servers || {};
                if (this.onInit) this.onInit(this.servers);
                break;

            case 'scoreboard':
                if (this.onScoreboard) this.onScoreboard(msg.server_id, msg.data);
                break;

            case 'killfeed':
                if (this.onKillfeed) this.onKillfeed(msg.server_id, msg.data);
                break;

            case 'game_data':
                if (this.onGameData) this.onGameData(msg.server_id, msg.data);
                break;

            case 'server_added':
                this.servers[msg.server_id] = msg.server;
                if (this.onServerAdded) this.onServerAdded(msg.server_id, msg.server);
                break;

            case 'server_removed':
                delete this.servers[msg.server_id];
                if (this.onServerRemoved) this.onServerRemoved(msg.server_id);
                break;

            case 'server_status':
                if (this.servers[msg.server_id]) {
                    this.servers[msg.server_id].connected = (msg.status === 'connected');
                }
                if (this.onServerStatus) this.onServerStatus(msg.server_id, msg.status);
                break;

            case 'game_end':
                if (this.onGameEnd) this.onGameEnd(msg.server_id);
                break;
        }
    }
}
