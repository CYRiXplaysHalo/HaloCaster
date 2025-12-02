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
    /// Streams player data over TCP and saves to CSV file
    /// </summary>
    public static class player_data_streamer
    {
        private static TcpListener _listener;
        private static List<TcpClient> _connectedClients = new List<TcpClient>();
        private static bool _isRunning = false;
        private static Thread _acceptThread;
        private static readonly object _clientLock = new object();

        // CSV file output
        private static StreamWriter _csvWriter;
        private static string _csvFilePath;
        private static bool _csvHeaderWritten = false;

        // Configurable settings
        private static string _bindIp = "0.0.0.0";
        private static int _port = 2222;

        /// <summary>
        /// CSV Header line sent to new clients and written to file
        /// </summary>
        private static readonly string CSV_HEADER =
            "PlayerName,Team,XboxIdentifier,MachineIdentifier," +
            "EmblemForeground,EmblemBackground,PrimaryColor,SecondaryColor,TertiaryColor,QuaternaryColor," +
            "X,Y,Z,FacingYaw,FacingPitch," +
            "IsCrouching,IsAirborne,CurrentWeapon,Timestamp";

        /// <summary>
        /// Set the bind IP address
        /// </summary>
        public static void set_bind_ip(string ip)
        {
            _bindIp = ip;
        }

        /// <summary>
        /// Set the port
        /// </summary>
        public static void set_port(int port)
        {
            _port = port;
        }

        /// <summary>
        /// Get the current bind IP
        /// </summary>
        public static string get_bind_ip()
        {
            return _bindIp;
        }

        /// <summary>
        /// Get the current port
        /// </summary>
        public static int get_port()
        {
            return _port;
        }

        /// <summary>
        /// Start the TCP server
        /// </summary>
        public static void start_server()
        {
            start_server(_bindIp, _port);
        }

        /// <summary>
        /// Start the TCP server on specified IP and port
        /// </summary>
        public static void start_server(string bindIp, int port)
        {
            if (_isRunning)
                return;

            _bindIp = bindIp;
            _port = port;

            try
            {
                IPAddress ipAddr = bindIp == "0.0.0.0" ? IPAddress.Any : IPAddress.Parse(bindIp);
                _listener = new TcpListener(ipAddr, port);
                _listener.Start();
                _isRunning = true;

                // Start accepting clients in a background thread
                _acceptThread = new Thread(AcceptClients);
                _acceptThread.IsBackground = true;
                _acceptThread.Start();

                Console.WriteLine($"Player data streamer started on {bindIp}:{port}");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Failed to start player data streamer: {ex.Message}");
            }
        }

        /// <summary>
        /// Start the TCP server (legacy overload)
        /// </summary>
        public static void start_server(int port)
        {
            start_server("0.0.0.0", port);
        }

        /// <summary>
        /// Stop the TCP server and close CSV file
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

            // Close CSV file
            stop_csv_logging();
        }

        /// <summary>
        /// Start logging to a new CSV file
        /// </summary>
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

                Console.WriteLine($"Started CSV logging to: {_csvFilePath}");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Failed to start CSV logging: {ex.Message}");
            }
        }

        /// <summary>
        /// Stop CSV logging and close file
        /// </summary>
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
                    Console.WriteLine($"Stopped CSV logging. File saved to: {_csvFilePath}");
                    _csvFilePath = null;
                }
            }
            catch { }
        }

        /// <summary>
        /// Get the current CSV file path
        /// </summary>
        public static string get_csv_path()
        {
            return _csvFilePath;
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
        /// Broadcast current player data to all connected clients and write to CSV
        /// </summary>
        public static void broadcast_player_data()
        {
            if (!_isRunning)
                return;

            // Skip if no clients connected and no CSV file open
            if (_connectedClients.Count == 0 && _csvWriter == null)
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

                // Broadcast to all connected clients and write to CSV
                if (dataBuilder.Length > 0)
                {
                    string data = dataBuilder.ToString();
                    byte[] dataBytes = Encoding.UTF8.GetBytes(data);
                    BroadcastToClients(dataBytes);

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
