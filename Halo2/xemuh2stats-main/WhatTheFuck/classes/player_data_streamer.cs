using System;
using System.Collections.Generic;
using System.IO;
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
    /// Full spectator mode - streams comprehensive player data over TCP
    /// </summary>
    public static class player_data_streamer
    {
        private static TcpListener _tcpListener;
        private static List<TcpClient> _connectedClients = new List<TcpClient>();
        private static readonly object _clientLock = new object();
        private static Thread _acceptThread;
        private static bool _isRunning = false;

        // CSV file output
        private static StreamWriter _csvWriter;
        private static string _csvFilePath;
        private static bool _csvHeaderWritten = false;

        // Configurable settings
        private static string _bindIp = "0.0.0.0";
        private static int _port = 2222;

        // State tracking for event detection
        private static Dictionary<string, PlayerState> _previousStates = new Dictionary<string, PlayerState>();

        private class PlayerState
        {
            public ushort ShotsFired;
            public bool WasAirborne;
            public byte FragGrenades;
            public byte PlasmaGrenades;
            public string Weapon;
            public byte WeaponSlot;
        }

        /// <summary>
        /// CSV Header with all spectator data fields
        /// </summary>
        private static readonly string CSV_HEADER =
            "Timestamp,PlayerName,Team,XboxId,MachineId," +
            "EmblemFg,EmblemBg,ColorPrimary,ColorSecondary,ColorTertiary,ColorQuaternary," +
            "PosX,PosY,PosZ,VelX,VelY,VelZ,Speed," +
            "Yaw,Pitch,YawDeg,PitchDeg," +
            "IsDead,RespawnTimer," +
            "IsCrouching,CrouchBlend,IsAirborne,AirborneTicks," +
            "WeaponSlot,CurrentWeapon,FragGrenades,PlasmaGrenades," +
            "Kills,Deaths,Assists," +
            "Event";

        public static void set_bind_ip(string ip) => _bindIp = ip;
        public static void set_port(int port) => _port = port;
        public static string get_bind_ip() => _bindIp;
        public static int get_port() => _port;

        public static void start_server() => start_server(_bindIp, _port);

        public static void start_server(string bindIp, int port)
        {
            if (_isRunning) return;

            _bindIp = bindIp;
            _port = port;
            _previousStates.Clear();

            try
            {
                _tcpListener = new TcpListener(IPAddress.Parse(bindIp), port);
                _tcpListener.Start();
                _isRunning = true;

                // Start accepting clients in background thread
                _acceptThread = new Thread(AcceptClients);
                _acceptThread.IsBackground = true;
                _acceptThread.Start();

                Console.WriteLine($"TCP Telemetry server started on {bindIp}:{port}");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Failed to start telemetry server: {ex.Message}");
            }
        }

        public static void start_server(int port) => start_server("0.0.0.0", port);

        private static void AcceptClients()
        {
            while (_isRunning)
            {
                try
                {
                    TcpClient client = _tcpListener.AcceptTcpClient();
                    lock (_clientLock)
                    {
                        _connectedClients.Add(client);
                    }
                    Console.WriteLine($"Telemetry client connected: {client.Client.RemoteEndPoint}");
                }
                catch (SocketException)
                {
                    // Listener was stopped
                    break;
                }
                catch (Exception ex)
                {
                    if (_isRunning)
                        Console.WriteLine($"Error accepting client: {ex.Message}");
                }
            }
        }

        public static void stop_server()
        {
            _isRunning = false;
            _previousStates.Clear();

            try { _tcpListener?.Stop(); } catch { }
            _tcpListener = null;

            // Close all connected clients
            lock (_clientLock)
            {
                foreach (var client in _connectedClients)
                {
                    try { client.Close(); } catch { }
                }
                _connectedClients.Clear();
            }

            stop_csv_logging();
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
                _csvWriter.WriteLine(CSV_HEADER);
                _csvWriter.Flush();
                _csvHeaderWritten = true;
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
                _csvHeaderWritten = false;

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
        /// Broadcast full spectator data for all players via UDP
        /// </summary>
        public static void broadcast_player_data()
        {
            if (!_isRunning) return;

            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                string timestamp = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff");

                StringBuilder dataBuilder = new StringBuilder();

                for (int i = 0; i < playerCount; i++)
                {
                    try
                    {
                        string line = BuildPlayerDataLine(i, timestamp);
                        if (!string.IsNullOrEmpty(line))
                            dataBuilder.AppendLine(line);
                    }
                    catch { }
                }

                if (dataBuilder.Length > 0)
                {
                    string data = dataBuilder.ToString();
                    byte[] dataBytes = Encoding.UTF8.GetBytes(data);

                    // Send via TCP to all connected clients
                    List<TcpClient> disconnectedClients = new List<TcpClient>();
                    lock (_clientLock)
                    {
                        foreach (var client in _connectedClients)
                        {
                            try
                            {
                                if (client.Connected)
                                {
                                    NetworkStream stream = client.GetStream();
                                    stream.Write(dataBytes, 0, dataBytes.Length);
                                }
                                else
                                {
                                    disconnectedClients.Add(client);
                                }
                            }
                            catch
                            {
                                disconnectedClients.Add(client);
                            }
                        }

                        // Remove disconnected clients
                        foreach (var client in disconnectedClients)
                        {
                            _connectedClients.Remove(client);
                            try { client.Close(); } catch { }
                            Console.WriteLine("Telemetry client disconnected");
                        }
                    }

                    // Write to CSV file
                    if (_csvWriter != null)
                    {
                        try
                        {
                            _csvWriter.Write(data);
                            _csvWriter.Flush();
                        }
                        catch { }
                    }
                }
            }
            catch { }
        }

        private static string BuildPlayerDataLine(int playerIndex, string timestamp)
        {
            var gameStatePlayer = game_state_player.get(playerIndex);
            string playerName = game_state_player.name(playerIndex);

            if (string.IsNullOrWhiteSpace(playerName)) return null;
            if (gameStatePlayer.unit_index == uint.MaxValue) return null;

            // Get Xbox ID and Machine ID
            string xboxId = gameStatePlayer.identifier.ToString("X16");
            string machineId;
            unsafe
            {
                byte[] machineIdBytes = new byte[6];
                for (int j = 0; j < 6; j++)
                    machineIdBytes[j] = gameStatePlayer.machine_identifier[j];
                machineId = BitConverter.ToString(machineIdBytes).Replace("-", "");
            }

            // Get profile data
            var realTimePlayer = real_time_player_stats.get(playerIndex);
            int team = (int)realTimePlayer.player.team_index;
            int emblemFg = (int)realTimePlayer.player.profile_traits.profile.emblem_info.foreground_emblem;
            int emblemBg = (int)realTimePlayer.player.profile_traits.profile.emblem_info.background_emblem;
            int primaryColor = (int)realTimePlayer.player.profile_traits.profile.primary_color;
            int secondaryColor = (int)realTimePlayer.player.profile_traits.profile.secondary_color;
            int tertiaryColor = (int)realTimePlayer.player.profile_traits.profile.tertiary_color;
            int quaternaryColor = (int)realTimePlayer.player.profile_traits.profile.quaternary_color;

            // Get alive/dead state
            bool isDead = gameStatePlayer.respawn_time != 0;
            int respawnTimer = isDead ? gameStatePlayer.field_160 : 0;

            // Get score stats
            int kills = realTimePlayer.game_stats.kills;
            int deaths = realTimePlayer.game_stats.deaths;
            int assists = realTimePlayer.game_stats.assists;

            // Get position (may be zero if dead, but still output the row)
            Vector3 position = isDead ? Vector3.Zero : game_state_object.get_object_position(gameStatePlayer.unit_index);

            // Get facing angles
            float yaw = 0, pitch = 0;
            if (!isDead)
            {
                (yaw, pitch) = game_state_object.get_object_facing_angles(gameStatePlayer.unit_index);
            }
            float yawDeg = yaw * (180f / (float)Math.PI);
            float pitchDeg = pitch * (180f / (float)Math.PI);

            // Get extended action states
            var actionStates = game_state_object.get_unit_extended_action_states(gameStatePlayer.unit_index);

            // Calculate speed from velocity
            float speed = actionStates.velocity.Length();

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
            string eventStr = DetectEvents(xboxId, actionStates, totalShotsFired);

            // Build CSV line
            return string.Format(
                "{0},{1},{2},{3},{4}," +      // Timestamp, Name, Team, XboxId, MachineId
                "{5},{6},{7},{8},{9},{10}," + // Emblem and colors
                "{11:F4},{12:F4},{13:F4},{14:F4},{15:F4},{16:F4},{17:F4}," + // Position, Velocity, Speed
                "{18:F4},{19:F4},{20:F2},{21:F2}," + // Yaw, Pitch (rad and deg)
                "{22},{23}," +                // IsDead, RespawnTimer
                "{24},{25:F3},{26},{27}," +   // Crouch, CrouchBlend, Airborne, AirborneTicks
                "{28},{29},{30},{31}," +      // WeaponSlot, Weapon, Frags, Plasmas
                "{32},{33},{34}," +           // Kills, Deaths, Assists
                "{35}",                        // Event
                timestamp, Escape(playerName), team, xboxId, machineId,
                emblemFg, emblemBg, primaryColor, secondaryColor, tertiaryColor, quaternaryColor,
                position.X, position.Y, position.Z,
                actionStates.velocity.X, actionStates.velocity.Y, actionStates.velocity.Z, speed,
                yaw, pitch, yawDeg, pitchDeg,
                isDead, respawnTimer,
                actionStates.isCrouching, actionStates.crouchBlend,
                actionStates.isAirborne, actionStates.airborneTicks,
                actionStates.weaponSlot, Escape(actionStates.currentWeapon),
                actionStates.fragGrenades, actionStates.plasmaGrenades,
                kills, deaths, assists,
                eventStr);
        }

        private static string DetectEvents(string playerId,
            (bool isCrouching, bool isAirborne, short airborneTicks, float crouchBlend,
            Vector3 velocity, byte weaponSlot, byte fragGrenades, byte plasmaGrenades,
            string currentWeapon) current, ushort totalShotsFired)
        {
            List<string> events = new List<string>();

            if (!_previousStates.TryGetValue(playerId, out PlayerState prev))
            {
                // First time seeing this player
                _previousStates[playerId] = new PlayerState
                {
                    ShotsFired = totalShotsFired,
                    WasAirborne = current.isAirborne,
                    FragGrenades = current.fragGrenades,
                    PlasmaGrenades = current.plasmaGrenades,
                    Weapon = current.currentWeapon,
                    WeaponSlot = current.weaponSlot
                };
                return "";
            }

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

            // Update previous state
            prev.ShotsFired = totalShotsFired;
            prev.WasAirborne = current.isAirborne;
            prev.FragGrenades = current.fragGrenades;
            prev.PlasmaGrenades = current.plasmaGrenades;
            prev.Weapon = current.currentWeapon;
            prev.WeaponSlot = current.weaponSlot;

            return events.Count > 0 ? string.Join("|", events) : "";
        }

        public static bool is_running() => _isRunning;

        public static int get_client_count()
        {
            lock (_clientLock)
            {
                return _connectedClients.Count;
            }
        }

        private static string Escape(string field)
        {
            if (string.IsNullOrEmpty(field)) return "";
            if (field.Contains(",") || field.Contains("\"") || field.Contains("\n") || field.Contains("\r"))
                return "\"" + field.Replace("\"", "\"\"") + "\"";
            return field;
        }
    }
}
