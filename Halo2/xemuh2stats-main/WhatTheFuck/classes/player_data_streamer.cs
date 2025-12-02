using System;
using System.Collections.Generic;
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
    /// Streams player data over TCP port 2222 in CSV format
    /// </summary>
    public static class player_data_streamer
    {
        private static TcpListener _listener;
        private static List<TcpClient> _connectedClients = new List<TcpClient>();
        private static bool _isRunning = false;
        private static Thread _acceptThread;
        private static readonly object _clientLock = new object();

        /// <summary>
        /// CSV Header line sent to new clients
        /// </summary>
        private static readonly string CSV_HEADER =
            "PlayerName,Team,XboxIdentifier,MachineIdentifier," +
            "EmblemForeground,EmblemBackground,PrimaryColor,SecondaryColor,TertiaryColor,QuaternaryColor," +
            "X,Y,Z,FacingYaw,FacingPitch," +
            "IsCrouching,IsAirborne,CurrentWeapon,Timestamp";

        /// <summary>
        /// Start the TCP server on port 2222
        /// </summary>
        public static void start_server(int port = 2222)
        {
            if (_isRunning)
                return;

            try
            {
                _listener = new TcpListener(IPAddress.Any, port);
                _listener.Start();
                _isRunning = true;

                // Start accepting clients in a background thread
                _acceptThread = new Thread(AcceptClients);
                _acceptThread.IsBackground = true;
                _acceptThread.Start();

                Console.WriteLine($"Player data streamer started on port {port}");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Failed to start player data streamer: {ex.Message}");
            }
        }

        /// <summary>
        /// Stop the TCP server
        /// </summary>
        public static void stop_server()
        {
            _isRunning = false;

            try
            {
                _listener?.Stop();
            }
            catch { }

            lock (_clientLock)
            {
                foreach (var client in _connectedClients)
                {
                    try { client.Close(); } catch { }
                }
                _connectedClients.Clear();
            }
        }

        /// <summary>
        /// Accept incoming client connections
        /// </summary>
        private static void AcceptClients()
        {
            while (_isRunning)
            {
                try
                {
                    if (_listener.Pending())
                    {
                        var client = _listener.AcceptTcpClient();
                        lock (_clientLock)
                        {
                            _connectedClients.Add(client);
                        }

                        // Send CSV header to new client
                        try
                        {
                            var stream = client.GetStream();
                            byte[] headerBytes = Encoding.UTF8.GetBytes(CSV_HEADER + "\n");
                            stream.Write(headerBytes, 0, headerBytes.Length);
                        }
                        catch { }

                        Console.WriteLine($"Client connected. Total clients: {_connectedClients.Count}");
                    }
                    else
                    {
                        Thread.Sleep(100);
                    }
                }
                catch
                {
                    if (!_isRunning) break;
                    Thread.Sleep(100);
                }
            }
        }

        /// <summary>
        /// Broadcast current player data to all connected clients
        /// </summary>
        public static void broadcast_player_data()
        {
            if (!_isRunning || _connectedClients.Count == 0)
                return;

            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                DateTime now = DateTime.Now;
                string timestamp = now.ToString("yyyy-MM-dd HH:mm:ss.fff");

                StringBuilder dataBuilder = new StringBuilder();

                for (int i = 0; i < playerCount; i++)
                {
                    try
                    {
                        var gameStatePlayer = game_state_player.get(i);
                        string playerName = game_state_player.name(i);

                        if (string.IsNullOrWhiteSpace(playerName))
                            continue;

                        // Skip if player has no valid unit (dead or not spawned)
                        if (gameStatePlayer.unit_index == uint.MaxValue)
                            continue;

                        // Get Xbox ID
                        string xboxId = gameStatePlayer.identifier.ToString("X16");

                        // Get Machine ID
                        string machineId;
                        unsafe
                        {
                            byte[] machineIdBytes = new byte[6];
                            for (int j = 0; j < 6; j++)
                                machineIdBytes[j] = gameStatePlayer.machine_identifier[j];
                            machineId = BitConverter.ToString(machineIdBytes).Replace("-", "");
                        }

                        // Get team from real time stats
                        var realTimePlayer = real_time_player_stats.get(i);
                        string team = realTimePlayer.player.team_index.ToString();

                        // Get emblem data
                        int emblemFg = (int)realTimePlayer.player.profile_traits.profile.emblem_info.foreground_emblem;
                        int emblemBg = (int)realTimePlayer.player.profile_traits.profile.emblem_info.background_emblem;

                        // Get color data
                        int primaryColor = (int)realTimePlayer.player.profile_traits.profile.primary_color;
                        int secondaryColor = (int)realTimePlayer.player.profile_traits.profile.secondary_color;
                        int tertiaryColor = (int)realTimePlayer.player.profile_traits.profile.tertiary_color;
                        int quaternaryColor = (int)realTimePlayer.player.profile_traits.profile.quaternary_color;

                        // Get position
                        Vector3 position = game_state_object.get_object_position(gameStatePlayer.unit_index);

                        // Skip if position is invalid
                        if (position == Vector3.Zero)
                            continue;

                        // Get facing angles
                        var (facingYaw, facingPitch) = game_state_object.get_object_facing_angles(gameStatePlayer.unit_index);

                        // Get action states
                        var (isCrouching, isAirborne, currentWeapon) = game_state_object.get_unit_action_states(gameStatePlayer.unit_index);

                        // Build CSV line
                        string csvLine =
                            $"{EscapeCsvField(playerName)}," +
                            $"{team}," +
                            $"{xboxId}," +
                            $"{machineId}," +
                            $"{emblemFg}," +
                            $"{emblemBg}," +
                            $"{primaryColor}," +
                            $"{secondaryColor}," +
                            $"{tertiaryColor}," +
                            $"{quaternaryColor}," +
                            $"{position.X:F4}," +
                            $"{position.Y:F4}," +
                            $"{position.Z:F4}," +
                            $"{facingYaw:F4}," +
                            $"{facingPitch:F4}," +
                            $"{isCrouching}," +
                            $"{isAirborne}," +
                            $"{EscapeCsvField(currentWeapon)}," +
                            $"{timestamp}";

                        dataBuilder.AppendLine(csvLine);
                    }
                    catch
                    {
                        // Skip this player if there's an error
                    }
                }

                // Broadcast to all connected clients
                if (dataBuilder.Length > 0)
                {
                    byte[] data = Encoding.UTF8.GetBytes(dataBuilder.ToString());
                    BroadcastToClients(data);
                }
            }
            catch
            {
                // Ignore errors during broadcast
            }
        }

        /// <summary>
        /// Send data to all connected clients, removing disconnected ones
        /// </summary>
        private static void BroadcastToClients(byte[] data)
        {
            List<TcpClient> disconnectedClients = new List<TcpClient>();

            lock (_clientLock)
            {
                foreach (var client in _connectedClients)
                {
                    try
                    {
                        if (client.Connected)
                        {
                            var stream = client.GetStream();
                            stream.Write(data, 0, data.Length);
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
                }
            }

            if (disconnectedClients.Count > 0)
            {
                Console.WriteLine($"Removed {disconnectedClients.Count} disconnected client(s). Remaining: {_connectedClients.Count}");
            }
        }

        /// <summary>
        /// Check if the server is running
        /// </summary>
        public static bool is_running()
        {
            return _isRunning;
        }

        /// <summary>
        /// Get the number of connected clients
        /// </summary>
        public static int get_client_count()
        {
            lock (_clientLock)
            {
                return _connectedClients.Count;
            }
        }

        /// <summary>
        /// Escape a field for CSV format
        /// </summary>
        private static string EscapeCsvField(string field)
        {
            if (string.IsNullOrEmpty(field))
                return "";

            if (field.Contains(",") || field.Contains("\"") || field.Contains("\n") || field.Contains("\r"))
            {
                return "\"" + field.Replace("\"", "\"\"") + "\"";
            }

            return field;
        }
    }
}
