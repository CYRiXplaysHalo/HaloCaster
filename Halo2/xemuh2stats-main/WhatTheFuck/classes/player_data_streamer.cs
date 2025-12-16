using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Numerics;
using System.Text;
using System.Threading;
using xemuh2stats;
using xemuh2stats.objects;
using WhatTheFuck.objects;

namespace WhatTheFuck.classes
{
    /// <summary>
    /// Full spectator mode - streams comprehensive player data over TCP (as client)
    /// </summary>
    public static class player_data_streamer
    {
        private static TcpClient _tcpClient;
        private static NetworkStream _tcpStream;
        private static UdpClient _udpClient;
        private static readonly object _sendLock = new object();
        private static bool _isRunning = false;
        private static bool _debugOutput = false;

        // CSV file output
        private static StreamWriter _csvWriter;
        private static string _csvFilePath;

        // Configurable settings
        private static string _targetIp = "127.0.0.1";
        private static int _port = 2222;

        // Debug output control
        public static void set_debug_output(bool enabled) => _debugOutput = enabled;
        public static bool get_debug_output() => _debugOutput;

        // State tracking for event detection
        private static Dictionary<string, PlayerState> _previousStates = new Dictionary<string, PlayerState>();

        private class PlayerState
        {
            public ushort ShotsFired;
            public bool WasAirborne;
            public bool WasDead; // Track death state transitions
            public byte FragGrenades;
            public byte PlasmaGrenades;
            public string Weapon;
            public byte WeaponSlot;
            public int Kills;
            public int Deaths;
            // Aim tracking - keep last valid values to filter head bob
            public float LastValidYaw;
            public float LastValidPitch;
            // Medal tracking
            public ushort DoubleKill;
            public ushort TripleKill;
            public ushort Killtacular;
            public ushort KillFrenzy;
            public ushort Killtrocity;
            public ushort Killamanjaro;
            public ushort SniperKill;
            public ushort Assassin;
            public ushort StickIt;
            public ushort KillingSpree;
            public ushort RunningRiot;
            public ushort Rampage;
            public ushort Overkill;
        }

        /// <summary>
        /// CSV Header with all spectator data fields (for network streaming)
        /// </summary>
        private static readonly string CSV_HEADER =
            "Timestamp,MapName,GameType,PlayerName,Team,XboxId,MachineId," +
            "EmblemFg,EmblemBg,ColorPrimary,ColorSecondary,ColorTertiary,ColorQuaternary," +
            "PosX,PosY,PosZ,VelX,VelY,VelZ,Speed," +
            "Yaw,Pitch,YawDeg,PitchDeg," +
            "Health,Shield," +
            "IsDead,RespawnTimer," +
            "IsCrouching,CrouchBlend,IsAirborne,AirborneTicks," +
            "WeaponSlot,CurrentWeapon,FragGrenades,PlasmaGrenades," +
            "Kills,Deaths,Assists," +
            "Score,RedTeamScore,BlueTeamScore," +
            "Event";

        /// <summary>
        /// CSV Header for file output (no XboxId/MachineId for privacy)
        /// </summary>
        private static readonly string CSV_FILE_HEADER =
            "Timestamp,MapName,GameType,PlayerName,Team," +
            "EmblemFg,EmblemBg,ColorPrimary,ColorSecondary,ColorTertiary,ColorQuaternary," +
            "PosX,PosY,PosZ,VelX,VelY,VelZ,Speed," +
            "Yaw,Pitch,YawDeg,PitchDeg," +
            "Health,Shield," +
            "IsDead,RespawnTimer," +
            "IsCrouching,CrouchBlend,IsAirborne,AirborneTicks," +
            "WeaponSlot,CurrentWeapon,FragGrenades,PlasmaGrenades," +
            "Kills,Deaths,Assists," +
            "Score,RedTeamScore,BlueTeamScore," +
            "Event";

        public static void set_bind_ip(string ip) => _targetIp = ip;
        public static void set_port(int port) => _port = port;
        public static string get_bind_ip() => _targetIp;
        public static int get_port() => _port;

        public static void start_server() => start_server(_targetIp, _port);

        public static void start_server(string targetIp, int port)
        {
            if (_isRunning) return;

            _targetIp = targetIp;
            _port = port;
            _previousStates.Clear();

            // Always mark as running - streaming works locally even without a remote listener
            _isRunning = true;

            // Try to connect to remote listener (optional - will retry on each broadcast)
            try_connect();
        }

        /// <summary>
        /// Attempt to connect to the remote listener. Called on start and retried during broadcast.
        /// Uses 100ms timeout to avoid blocking the main timer tick.
        /// </summary>
        private static void try_connect()
        {
            // Already connected
            if (_tcpClient != null && _tcpClient.Connected) return;

            try
            {
                // Clean up old connections
                try { _tcpStream?.Close(); } catch { }
                try { _tcpClient?.Close(); } catch { }
                try { _udpClient?.Close(); } catch { }

                // Connect as TCP client to the receiver with 100ms timeout
                // This prevents blocking the main timer tick if no listener is available
                _tcpClient = new TcpClient();
                var connectTask = _tcpClient.ConnectAsync(_targetIp, _port);
                if (!connectTask.Wait(100)) // 100ms timeout
                {
                    // Connection timed out - clean up and return
                    try { _tcpClient?.Close(); } catch { }
                    _tcpClient = null;
                    return;
                }
                _tcpStream = _tcpClient.GetStream();

                // Also set up UDP for broadcast
                _udpClient = new UdpClient();
                _udpClient.Connect(_targetIp, _port);

                // Send CSV header on connection
                string header = CSV_HEADER + "\n";
                byte[] headerBytes = Encoding.UTF8.GetBytes(header);
                _tcpStream.Write(headerBytes, 0, headerBytes.Length);
                _udpClient.Send(headerBytes, headerBytes.Length);

            }
            catch
            {
                // Clean up on failure - will retry next broadcast
                try { _tcpClient?.Close(); } catch { }
                try { _udpClient?.Close(); } catch { }
                _tcpClient = null;
                _tcpStream = null;
                _udpClient = null;
            }
        }

        public static void start_server(int port) => start_server("127.0.0.1", port);

        public static void stop_server()
        {
            _isRunning = false;
            _previousStates.Clear();

            lock (_sendLock)
            {
                try { _tcpStream?.Close(); } catch { }
                try { _tcpClient?.Close(); } catch { }
                try { _udpClient?.Close(); } catch { }
                _tcpStream = null;
                _tcpClient = null;
                _udpClient = null;
            }

            stop_csv_logging();
            Console.WriteLine("Telemetry client disconnected");
        }

        public static void start_csv_logging(string timestamp)
        {
            try
            {
                string outputDir = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "output");
                if (!Directory.Exists(outputDir))
                    Directory.CreateDirectory(outputDir);

                _csvFilePath = Path.Combine(outputDir, $"{timestamp}_spectator.csv");
                _csvWriter = new StreamWriter(_csvFilePath, false, Encoding.UTF8);
                _csvWriter.WriteLine(CSV_FILE_HEADER);
                _csvWriter.Flush();
                _previousStates.Clear();

                Console.WriteLine($"Started spectator CSV logging to: {_csvFilePath}");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Failed to start CSV logging: {ex.Message}");
            }
        }

        public static void stop_csv_logging()
        {
            try
            {
                _csvWriter?.Flush();
                _csvWriter?.Close();
                _csvWriter?.Dispose();
                _csvWriter = null;

                if (!string.IsNullOrEmpty(_csvFilePath))
                {
                    Console.WriteLine($"Stopped CSV logging: {_csvFilePath}");
                    _csvFilePath = null;
                }
            }
            catch { }
        }

        public static string get_csv_path() => _csvFilePath;

        /// <summary>
        /// Broadcast full spectator data for all players via TCP
        /// </summary>
        public static void broadcast_player_data()
        {
            if (!_isRunning) return;

            // Try to connect/reconnect if not connected
            if (_tcpClient == null || !_tcpClient.Connected)
            {
                try_connect();
            }

            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                string timestamp = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff");

                // Get map and game type info
                string mapName = "";
                string gameType = "";
                try
                {
                    var variant = Program.variant_details_cache;
                    mapName = variant.map_name ?? "";
                    gameType = variant.game_type_name ?? "";
                }
                catch { }

                StringBuilder dataBuilder = new StringBuilder();

                for (int i = 0; i < playerCount; i++)
                {
                    try
                    {
                        string line = BuildPlayerDataLine(i, timestamp, mapName, gameType);
                        if (!string.IsNullOrEmpty(line))
                            dataBuilder.AppendLine(line);
                    }
                    catch { }
                }

                if (dataBuilder.Length > 0)
                {
                    string data = dataBuilder.ToString();
                    byte[] dataBytes = Encoding.UTF8.GetBytes(data);

                    // Debug output to console if enabled
                    if (_debugOutput)
                    {
                        Console.WriteLine("=== TELEMETRY OUTPUT ===");
                        Console.Write(data);
                        Console.WriteLine("========================");
                    }

                    // Send via TCP and UDP to the receiver
                    lock (_sendLock)
                    {
                        // Send via TCP
                        try
                        {
                            if (_tcpClient != null && _tcpClient.Connected && _tcpStream != null)
                            {
                                _tcpStream.Write(dataBytes, 0, dataBytes.Length);
                            }
                        }
                        catch
                        {
                            // Mark as disconnected - will reconnect on next broadcast via try_connect()
                            try { _tcpStream?.Close(); } catch { }
                            try { _tcpClient?.Close(); } catch { }
                            _tcpClient = null;
                            _tcpStream = null;
                        }

                        // Also send via UDP
                        try
                        {
                            _udpClient?.Send(dataBytes, dataBytes.Length);
                        }
                        catch { }
                    }

                    // Write to CSV file (strip XboxId and MachineId columns for privacy)
                    if (_csvWriter != null)
                    {
                        try
                        {
                            _csvWriter.Write(StripIdColumns(data));
                            _csvWriter.Flush();
                        }
                        catch { }
                    }
                }
            }
            catch { }
        }

        private static string BuildPlayerDataLine(int playerIndex, string timestamp, string mapName, string gameType)
        {
            var gameStatePlayer = game_state_player.get(playerIndex);
            string playerName = game_state_player.name(playerIndex);

            // Skip invalid players - clean up the name and check properly
            if (string.IsNullOrEmpty(playerName)) return null;

            // Trim null characters and whitespace
            playerName = playerName.Trim('\0', ' ', '\t', '\n', '\r');

            // Skip if name is empty after trimming or contains only invalid chars
            if (string.IsNullOrWhiteSpace(playerName) || playerName.Length == 0) return null;
            if (gameStatePlayer.identifier == 0) return null; // Skip players with no identifier

            // Player is dead when unit_index is invalid (MaxValue)
            bool isDead = gameStatePlayer.unit_index == uint.MaxValue;

            // Get Xbox ID and Machine ID
            string xboxId = gameStatePlayer.identifier.ToString("X16");
            string machineId;
            unsafe
            {
                byte[] machineIdBytes = new byte[6];
                for (int j = 0; j < 6; j++)
                    machineIdBytes[j] = gameStatePlayer.machine_identifier[j];

                // Use fallback MAC if machine_identifier is empty
                machineId = player_tracker.GetMacAddressWithFallback(machineIdBytes, gameStatePlayer.identifier, playerName);
            }

            // Get profile data
            var realTimePlayer = real_time_player_stats.get(playerIndex);
            int team = (int)realTimePlayer.player.team_index;

            // Get emblem and color codes for http://104.207.143.249:3001/
            var profile = realTimePlayer.player.profile_traits.profile;
            int emblemFg = (int)profile.emblem_info.foreground_emblem;
            int emblemBg = (int)profile.emblem_info.background_emblem;
            int colorPrimary = (int)profile.primary_color;
            int colorSecondary = (int)profile.secondary_color;
            int colorTertiary = (int)profile.tertiary_color;
            int colorQuaternary = (int)profile.quaternary_color;

            // Get respawn timer (only valid when dead)
            int respawnTimer = isDead ? gameStatePlayer.field_160 : 0;

            // Get score stats
            int kills = realTimePlayer.game_stats.kills;
            int deaths = realTimePlayer.game_stats.deaths;
            int assists = realTimePlayer.game_stats.assists;

            // Get position (may be zero if dead, but still output the row)
            Vector3 position = isDead ? Vector3.Zero : game_state_object.get_object_position(gameStatePlayer.unit_index);

            // Debug: Log position issues
            if (!isDead && position == Vector3.Zero && _debugOutput)
            {
                Console.WriteLine($"[DEBUG] Player {playerName} unit_index=0x{gameStatePlayer.unit_index:X8} returned zero position");
            }

            // Get facing angles with head bob filtering
            float yaw = 0, pitch = 0;
            if (!isDead)
            {
                (yaw, pitch) = game_state_object.get_object_facing_angles(gameStatePlayer.unit_index);

                // Filter head bob and erratic values
                if (_previousStates.TryGetValue(xboxId, out PlayerState prevState))
                {
                    // If current value is 0 but we have a previous valid value, use that
                    if (yaw == 0f && prevState.LastValidYaw != 0f)
                        yaw = prevState.LastValidYaw;
                    if (pitch == 0f && prevState.LastValidPitch != 0f)
                        pitch = prevState.LastValidPitch;

                    // Filter sudden large yaw changes (> 90 degrees / ~1.57 radians)
                    // Account for wrap-around (e.g., 3.1 to -3.1 is actually small)
                    const float maxYawChange = 1.57f;
                    if (prevState.LastValidYaw != 0f)
                    {
                        float yawDelta = Math.Abs(yaw - prevState.LastValidYaw);
                        // Handle wrap-around: if delta > π, the actual change is 2π - delta
                        if (yawDelta > (float)Math.PI)
                            yawDelta = (float)(2 * Math.PI) - yawDelta;
                        if (yawDelta > maxYawChange)
                            yaw = prevState.LastValidYaw;
                    }

                    // Filter sudden large pitch changes (> 60 degrees / ~1.05 radians)
                    const float maxPitchChange = 1.05f;
                    const float extremePitch = 1.4f; // ~80 degrees - consider this "extreme"
                    if (prevState.LastValidPitch != 0f)
                    {
                        float pitchDelta = Math.Abs(pitch - prevState.LastValidPitch);
                        if (pitchDelta > maxPitchChange)
                            pitch = prevState.LastValidPitch;
                    }
                    // If stored pitch is extreme (looking straight down/up), reset it
                    if (Math.Abs(prevState.LastValidPitch) > extremePitch && Math.Abs(pitch) < extremePitch)
                        prevState.LastValidPitch = 0f; // Reset so next valid pitch gets stored

                    // Update stored values if current is valid (non-zero and not extreme)
                    if (yaw != 0f)
                        prevState.LastValidYaw = yaw;
                    if (pitch != 0f && Math.Abs(pitch) < extremePitch)
                        prevState.LastValidPitch = pitch;
                }
            }
            float yawDeg = yaw * (180f / (float)Math.PI);
            float pitchDeg = pitch * (180f / (float)Math.PI);

            // Get extended action states
            var actionStates = game_state_object.get_unit_extended_action_states(gameStatePlayer.unit_index);

            // Calculate speed from velocity
            float speed = actionStates.velocity.Length();

            // Get health and shield
            float health = isDead ? 0f : game_state_object.get_unit_health(gameStatePlayer.unit_index);
            float shield = isDead ? 0f : game_state_object.get_unit_shield(gameStatePlayer.unit_index);

            // Get medal stats
            s_medal_stats medals = new s_medal_stats();
            try { medals = medal_stats.get(playerIndex); } catch { }

            // Get weapon stats for shooting detection
            ushort totalShotsFired = 0;
            try
            {
                for (int w = 5; w < 24; w++) // Weapon indices for actual guns
                {
                    var stats = weapon_stat.get_weapon_stats(playerIndex, w);
                    totalShotsFired += stats.shots_fired;
                }
            }
            catch { }

            // Detect events by comparing to previous state
            string eventStr = DetectEvents(xboxId, actionStates, totalShotsFired, kills, deaths, medals, isDead);

            // Get player score (game-type dependent)
            int score = GetPlayerScore(realTimePlayer);

            // Get team scores
            int redTeamScore = 0, blueTeamScore = 0;
            GetTeamScores(out redTeamScore, out blueTeamScore);

            // Build CSV line
            return string.Format(
                "{0},{1},{2},{3},{4},{5},{6}," +      // Timestamp, Map, GameType, Name, Team, XboxId, MachineId
                "{7},{8},{9},{10},{11},{12}," +       // EmblemFg, EmblemBg, ColorPrimary, ColorSecondary, ColorTertiary, ColorQuaternary
                "{13:F4},{14:F4},{15:F4},{16:F4},{17:F4},{18:F4},{19:F4}," + // Position, Velocity, Speed
                "{20:F4},{21:F4},{22:F2},{23:F2}," +  // Yaw, Pitch (rad and deg)
                "{24:F3},{25:F3}," +                  // Health, Shield
                "{26},{27}," +                        // IsDead, RespawnTimer
                "{28},{29:F3},{30},{31}," +           // Crouch, CrouchBlend, Airborne, AirborneTicks
                "{32},{33},{34},{35}," +              // WeaponSlot, Weapon, Frags, Plasmas
                "{36},{37},{38}," +                   // Kills, Deaths, Assists
                "{39},{40},{41}," +                   // Score, RedTeamScore, BlueTeamScore
                "{42}",                               // Event
                timestamp, Escape(mapName), Escape(gameType), Escape(playerName), team, xboxId, machineId,
                emblemFg, emblemBg, colorPrimary, colorSecondary, colorTertiary, colorQuaternary,
                position.X, position.Y, position.Z,
                actionStates.velocity.X, actionStates.velocity.Y, actionStates.velocity.Z, speed,
                yaw, pitch, yawDeg, pitchDeg,
                health, shield,
                isDead, respawnTimer,
                actionStates.isCrouching, actionStates.crouchBlend,
                actionStates.isAirborne, actionStates.airborneTicks,
                actionStates.weaponSlot, Escape(actionStates.currentWeapon),
                actionStates.fragGrenades, actionStates.plasmaGrenades,
                kills, deaths, assists,
                score, redTeamScore, blueTeamScore,
                eventStr);
        }

        /// <summary>
        /// Get player score based on game type
        /// </summary>
        private static int GetPlayerScore(real_time_player_stats player)
        {
            try
            {
                var gameType = Program.variant_details_cache.game_type_name?.ToLower() ?? "";

                if (gameType.Contains("ctf") || gameType.Contains("capture"))
                    return player.game_stats.ctf_scores;
                if (gameType.Contains("assault") || gameType.Contains("bomb"))
                    return player.game_stats.assault_score;
                if (gameType.Contains("oddball") || gameType.Contains("ball"))
                    return (int)player.game_stats.oddball_score;
                if (gameType.Contains("king") || gameType.Contains("koth"))
                    return player.game_stats.koth_kills_as_king;
                if (gameType.Contains("territories"))
                    return player.game_stats.territories_taken;
                if (gameType.Contains("juggernaut"))
                    return player.game_stats.juggernaut_time;

                // Default to kills for slayer and other modes
                return player.game_stats.kills;
            }
            catch
            {
                return player.game_stats.kills;
            }
        }

        /// <summary>
        /// Get team scores for Red (team 0) and Blue (team 1)
        /// </summary>
        private static void GetTeamScores(out int redScore, out int blueScore)
        {
            redScore = 0;
            blueScore = 0;

            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);

                for (int i = 0; i < playerCount; i++)
                {
                    string playerName = game_state_player.name(i);
                    if (string.IsNullOrEmpty(playerName)) continue;

                    var player = real_time_player_stats.get(i);
                    int playerScore = GetPlayerScore(player);

                    if (player.player.team_index == e_game_team._game_team_red)
                        redScore += playerScore;
                    else if (player.player.team_index == e_game_team._game_team_blue)
                        blueScore += playerScore;
                }
            }
            catch { }
        }

        private static string DetectEvents(string playerId,
            (bool isCrouching, bool isAirborne, short airborneTicks, float crouchBlend,
            Vector3 velocity, byte weaponSlot, byte fragGrenades, byte plasmaGrenades,
            string currentWeapon) current, ushort totalShotsFired, int kills, int deaths, s_medal_stats medals, bool isDead)
        {
            List<string> events = new List<string>();

            if (!_previousStates.TryGetValue(playerId, out PlayerState prev))
            {
                // First time seeing this player
                _previousStates[playerId] = new PlayerState
                {
                    ShotsFired = totalShotsFired,
                    WasAirborne = current.isAirborne,
                    WasDead = isDead,
                    FragGrenades = current.fragGrenades,
                    PlasmaGrenades = current.plasmaGrenades,
                    Weapon = current.currentWeapon,
                    WeaponSlot = current.weaponSlot,
                    Kills = kills,
                    Deaths = deaths,
                    DoubleKill = medals.double_kill,
                    TripleKill = medals.triple_kill,
                    Killtacular = medals.killtacular,
                    KillFrenzy = medals.kill_frenzy,
                    Killtrocity = medals.killtrocity,
                    Killamanjaro = medals.killamanjaro,
                    SniperKill = medals.sniper_kill,
                    Assassin = medals.assassin,
                    StickIt = medals.stick_it,
                    KillingSpree = medals.killing_spree,
                    RunningRiot = medals.running_riot,
                    Rampage = medals.rampage,
                    Overkill = medals.over_kill
                };
                return "";
            }

            // Detect kill (with weapon info)
            if (kills > prev.Kills)
                events.Add($"KILL:{current.currentWeapon}");

            // Detect death (transition from alive to dead)
            if (isDead && !prev.WasDead)
                events.Add("DEATH");

            // Detect respawn (transition from dead to alive)
            if (!isDead && prev.WasDead)
                events.Add("RESPAWN");

            // Detect shooting (shots_fired increased)
            if (totalShotsFired > prev.ShotsFired)
                events.Add("SHOOT");

            // Detect jump (was grounded, now airborne)
            if (current.isAirborne && !prev.WasAirborne)
                events.Add("JUMP");

            // Detect landing (was airborne, now grounded)
            if (!current.isAirborne && prev.WasAirborne)
                events.Add("LAND");

            // Detect frag grenade throw (count decreased)
            if (current.fragGrenades < prev.FragGrenades)
                events.Add("THROW_FRAG");

            // Detect plasma grenade throw (count decreased)
            if (current.plasmaGrenades < prev.PlasmaGrenades)
                events.Add("THROW_PLASMA");

            // Detect weapon switch
            if (current.weaponSlot != prev.WeaponSlot || current.currentWeapon != prev.Weapon)
                events.Add($"WEAPON_SWITCH:{current.currentWeapon}");

            // Detect grenade pickup
            if (current.fragGrenades > prev.FragGrenades)
                events.Add("PICKUP_FRAG");
            if (current.plasmaGrenades > prev.PlasmaGrenades)
                events.Add("PICKUP_PLASMA");

            // Detect medals
            if (medals.double_kill > prev.DoubleKill) events.Add("MEDAL:DOUBLE_KILL");
            if (medals.triple_kill > prev.TripleKill) events.Add("MEDAL:TRIPLE_KILL");
            if (medals.killtacular > prev.Killtacular) events.Add("MEDAL:KILLTACULAR");
            if (medals.kill_frenzy > prev.KillFrenzy) events.Add("MEDAL:KILL_FRENZY");
            if (medals.killtrocity > prev.Killtrocity) events.Add("MEDAL:KILLTROCITY");
            if (medals.killamanjaro > prev.Killamanjaro) events.Add("MEDAL:KILLAMANJARO");
            if (medals.sniper_kill > prev.SniperKill) events.Add("MEDAL:SNIPER_KILL");
            if (medals.assassin > prev.Assassin) events.Add("MEDAL:ASSASSIN");
            if (medals.stick_it > prev.StickIt) events.Add("MEDAL:STICK_IT");
            if (medals.killing_spree > prev.KillingSpree) events.Add("MEDAL:KILLING_SPREE");
            if (medals.running_riot > prev.RunningRiot) events.Add("MEDAL:RUNNING_RIOT");
            if (medals.rampage > prev.Rampage) events.Add("MEDAL:RAMPAGE");
            if (medals.over_kill > prev.Overkill) events.Add("MEDAL:OVERKILL");

            // Update previous state
            prev.ShotsFired = totalShotsFired;
            prev.WasAirborne = current.isAirborne;
            prev.WasDead = isDead;
            prev.FragGrenades = current.fragGrenades;
            prev.PlasmaGrenades = current.plasmaGrenades;
            prev.Weapon = current.currentWeapon;
            prev.WeaponSlot = current.weaponSlot;
            prev.Kills = kills;
            prev.Deaths = deaths;
            prev.DoubleKill = medals.double_kill;
            prev.TripleKill = medals.triple_kill;
            prev.Killtacular = medals.killtacular;
            prev.KillFrenzy = medals.kill_frenzy;
            prev.Killtrocity = medals.killtrocity;
            prev.Killamanjaro = medals.killamanjaro;
            prev.SniperKill = medals.sniper_kill;
            prev.Assassin = medals.assassin;
            prev.StickIt = medals.stick_it;
            prev.KillingSpree = medals.killing_spree;
            prev.RunningRiot = medals.running_riot;
            prev.Rampage = medals.rampage;
            prev.Overkill = medals.over_kill;

            return events.Count > 0 ? string.Join("|", events) : "";
        }

        public static bool is_running() => _isRunning;

        public static bool is_connected() => _tcpClient != null && _tcpClient.Connected;

        public static int get_client_count()
        {
            // Returns 1 if connected to receiver, 0 otherwise
            return is_connected() ? 1 : 0;
        }

        public static string get_connection_status()
        {
            if (!_isRunning) return "Stopped";
            if (is_connected()) return $"Connected to {_targetIp}:{_port}";
            return $"Streaming (no listener at {_targetIp}:{_port})";
        }

        /// <summary>
        /// Get a snapshot of current telemetry data (for debugging)
        /// </summary>
        public static string get_telemetry_snapshot()
        {
            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                string timestamp = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff");

                string mapName = "";
                string gameType = "";
                try
                {
                    var variant = Program.variant_details_cache;
                    mapName = variant.map_name ?? "";
                    gameType = variant.game_type_name ?? "";
                }
                catch { }

                StringBuilder sb = new StringBuilder();
                sb.AppendLine($"=== TELEMETRY SNAPSHOT ({timestamp}) ===");
                sb.AppendLine($"Map: {mapName}, GameType: {gameType}, Players: {playerCount}");
                sb.AppendLine(CSV_HEADER);

                for (int i = 0; i < playerCount; i++)
                {
                    try
                    {
                        string line = BuildPlayerDataLine(i, timestamp, mapName, gameType);
                        if (!string.IsNullOrEmpty(line))
                            sb.AppendLine(line);
                    }
                    catch { }
                }

                sb.AppendLine("=====================================");
                return sb.ToString();
            }
            catch (Exception ex)
            {
                return $"Error getting snapshot: {ex.Message}";
            }
        }

        // Halo 2 special character code translations (Private Use Area Unicode)
        private static readonly Dictionary<char, string> _specialCharMap = new Dictionary<char, string>
        {
            // Keyboard/Emoticons
            {'\uE000', ";)"}, {'\uE002', ":|"}, {'\uE001', ":D"}, {'\uE004', ":P"},
            {'\u2605', "[Star]"}, {'\u2691', "[Flag]"}, {'\u2713', "[Check]"}, {'\u2717', "[X]"},
            // Misc
            {'\uE005', "[Camera]"}, {'\uE006', "[Guest]"}, {'\uE007', "[DLC]"}, {'\uE008', "[Lock]"},
            // In-game Medals
            {'\uE033', "[KillingSpree]"}, {'\uE034', "[RunningRiot]"}, {'\uE035', "[Rampage]"},
            {'\uE036', "[Beserker]"}, {'\uE037', "[Overkill]"}, {'\uE038', "[DoubleKill]"},
            {'\uE039', "[TripleKill]"}, {'\uE040', "[Killtacular]"}, {'\uE041', "[KillFrenzy]"},
            {'\uE042', "[Killtrocity]"}, {'\uE043', "[Killamanjaro]"}, {'\uE044', "[SniperKill]"},
            {'\uE045', "[Roadkill]"}, {'\uE046', "[Bonecracker]"}, {'\uE047', "[Assassin]"},
            {'\uE048', "[StickIt]"}, {'\uE049', "[FlagCarrierKill]"}, {'\uE050', "[OddballKill]"},
            {'\uE051', "[BombCarrierKill]"}, {'\uE053', "[Carjacking]"}, {'\uE054', "[FlagTaken]"},
            {'\uE055', "[BombTaken]"}, {'\uE056', "[FlagCaptured]"}, {'\uE057', "[BombPlanted]"},
            {'\uE058', "[FlagReturned]"}, {'\uE059', "[BombReturned]"}, {'\uE060', "[?]"},
            // Buttons
            {'\uE100', "[A]"}, {'\uE101', "[B]"}, {'\uE102', "[X]"}, {'\uE103', "[Y]"},
            {'\uE104', "[Black]"}, {'\uE105', "[White]"}, {'\uE10C', "[Start]"}, {'\uE10D', "[Back]"},
            {'\uE106', "[LT]"}, {'\uE107', "[RT]"}, {'\uE108', "[Up]"}, {'\uE109', "[Down]"},
            {'\uE10A', "[Left]"}, {'\uE10B', "[Right]"}, {'\uE12D', "[LS]"}, {'\uE130', "[RS]"},
            // Weapons
            {'\uE116', "[Flag]"}, {'\uE113', "[Bomb]"}, {'\uE11C', "[Oddball]"},
            {'\uE11A', "[Magnum]"}, {'\uE122', "[SMG]"}, {'\uE112', "[BR]"}, {'\uE121', "[Shotgun]"},
            {'\uE123', "[Sniper]"}, {'\uE120', "[Rockets]"}, {'\uE11D', "[PlasmaPistol]"},
            {'\uE11E', "[PlasmaRifle]"}, {'\uE11B', "[Needler]"}, {'\uE115', "[Carbine]"},
            {'\uE114', "[BruteShot]"}, {'\uE11F', "[Sword]"}, {'\uE124', "[BeamRifle]"},
            {'\uE117', "[FuelRod]"}, {'\uE126', "[Sentinel]"},
            // Colors
            {'\uE010', "[White]"}, {'\uE011', "[Steel]"}, {'\uE012', "[Red]"}, {'\uE013', "[Orange]"},
            {'\uE014', "[Gold]"}, {'\uE015', "[Olive]"}, {'\uE016', "[Green]"}, {'\uE017', "[Sage]"},
            {'\uE018', "[Cyan]"}, {'\uE027', "[Teal]"}, {'\uE019', "[Cobalt]"}, {'\uE01F', "[Blue]"},
            {'\uE020', "[Violet]"}, {'\uE022', "[Purple]"}, {'\uE023', "[Pink]"}, {'\uE024', "[Crimson]"},
            {'\uE025', "[Brown]"}, {'\uE026', "[Tan]"}
        };

        /// <summary>
        /// Translates Halo 2 special character codes to readable text
        /// </summary>
        private static string TranslateSpecialChars(string input)
        {
            if (string.IsNullOrEmpty(input)) return input;

            var result = new StringBuilder(input.Length);
            foreach (char c in input)
            {
                if (_specialCharMap.TryGetValue(c, out string replacement))
                    result.Append(replacement);
                else if (c >= '\uE000' && c <= '\uE4FF')
                    result.Append($"[0x{((int)c):X4}]"); // Unknown special char - show hex
                else
                    result.Append(c);
            }
            return result.ToString();
        }

        private static string Escape(string field)
        {
            if (string.IsNullOrEmpty(field)) return "";
            // Translate special Halo 2 characters first
            field = TranslateSpecialChars(field);
            if (field.Contains(",") || field.Contains("\"") || field.Contains("\n") || field.Contains("\r"))
                return "\"" + field.Replace("\"", "\"\"") + "\"";
            return field;
        }

        /// <summary>
        /// Strip XboxId and MachineId columns (indices 5 and 6) from CSV data for file output
        /// </summary>
        private static string StripIdColumns(string data)
        {
            if (string.IsNullOrEmpty(data)) return data;

            var lines = data.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            var result = new StringBuilder();

            foreach (var line in lines)
            {
                var cols = line.Split(',');
                if (cols.Length > 7)
                {
                    // Remove columns 5 (XboxId) and 6 (MachineId)
                    var filtered = cols.Take(5).Concat(cols.Skip(7));
                    result.AppendLine(string.Join(",", filtered));
                }
                else
                {
                    result.AppendLine(line);
                }
            }

            return result.ToString();
        }
    }
}
