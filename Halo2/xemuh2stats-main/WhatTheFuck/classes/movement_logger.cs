using System;
using System.Collections.Generic;
using System.IO;
using System.Numerics;
using System.Text;
using xemuh2stats;
using xemuh2stats.objects;
using WhatTheFuck.objects;

namespace WhatTheFuck.classes
{
    /// <summary>
    /// Represents a single movement record for a player at a specific point in time
    /// </summary>
    public class MovementRecord
    {
        public DateTime Timestamp { get; set; }
        public int GameTimeTicks { get; set; }
        public float X { get; set; }
        public float Y { get; set; }
        public float Z { get; set; }
        public float FacingYaw { get; set; }
        public float FacingPitch { get; set; }

        // Player action states
        public bool IsCrouching { get; set; }
        public bool IsAirborne { get; set; }
        public string CurrentWeapon { get; set; }

        public MovementRecord(DateTime timestamp, int gameTimeTicks, Vector3 position, float facingYaw, float facingPitch,
            bool isCrouching, bool isAirborne, string currentWeapon)
        {
            Timestamp = timestamp;
            GameTimeTicks = gameTimeTicks;
            X = position.X;
            Y = position.Y;
            Z = position.Z;
            FacingYaw = facingYaw;
            FacingPitch = facingPitch;
            IsCrouching = isCrouching;
            IsAirborne = isAirborne;
            CurrentWeapon = currentWeapon;
        }
    }

    /// <summary>
    /// Stores player identity and all movement records for a single player
    /// </summary>
    public class PlayerMovementData
    {
        public string PlayerName { get; set; }
        public string XboxIdentifier { get; set; }
        public string MachineIdentifier { get; set; }
        public int PlayerIndex { get; set; }
        public string Team { get; set; }

        // Emblem data
        public int EmblemForeground { get; set; }
        public int EmblemBackground { get; set; }

        // Color data
        public int PrimaryColor { get; set; }
        public int SecondaryColor { get; set; }
        public int TertiaryColor { get; set; }
        public int QuaternaryColor { get; set; }

        public List<MovementRecord> MovementRecords { get; set; }

        public PlayerMovementData(int playerIndex, string playerName, string xboxId, string machineId, string team,
            int emblemFg, int emblemBg, int primaryColor, int secondaryColor, int tertiaryColor, int quaternaryColor)
        {
            PlayerIndex = playerIndex;
            PlayerName = playerName;
            XboxIdentifier = xboxId;
            MachineIdentifier = machineId;
            Team = team;
            EmblemForeground = emblemFg;
            EmblemBackground = emblemBg;
            PrimaryColor = primaryColor;
            SecondaryColor = secondaryColor;
            TertiaryColor = tertiaryColor;
            QuaternaryColor = quaternaryColor;
            MovementRecords = new List<MovementRecord>();
        }

        public void AddMovement(DateTime timestamp, int gameTimeTicks, Vector3 position, float facingYaw, float facingPitch,
            bool isCrouching, bool isAirborne, string currentWeapon)
        {
            MovementRecords.Add(new MovementRecord(timestamp, gameTimeTicks, position, facingYaw, facingPitch,
                isCrouching, isAirborne, currentWeapon));
        }
    }

    /// <summary>
    /// Tracks and logs player movements during a game session
    /// </summary>
    public static class movement_logger
    {
        private static Dictionary<int, PlayerMovementData> _playerMovements = new Dictionary<int, PlayerMovementData>();
        private static bool _isLogging = false;
        private static DateTime _gameStartTime;
        private static int _gameStartTick = 0;

        /// <summary>
        /// Start logging player movements for a new game
        /// </summary>
        public static void start_logging()
        {
            _playerMovements.Clear();
            _isLogging = true;
            _gameStartTime = DateTime.Now;
            _gameStartTick = 0;

            // Initialize player data for all current players
            int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            for (int i = 0; i < playerCount; i++)
            {
                InitializePlayer(i);
            }
        }

        /// <summary>
        /// Initialize movement tracking for a specific player
        /// </summary>
        private static void InitializePlayer(int playerIndex)
        {
            if (_playerMovements.ContainsKey(playerIndex))
                return;

            try
            {
                var gameStatePlayer = game_state_player.get(playerIndex);
                string playerName = game_state_player.name(playerIndex);

                if (string.IsNullOrWhiteSpace(playerName))
                    return;

                string xboxId = gameStatePlayer.identifier.ToString("X16");

                string machineId;
                unsafe
                {
                    byte[] machineIdBytes = new byte[6];
                    for (int j = 0; j < 6; j++)
                        machineIdBytes[j] = gameStatePlayer.machine_identifier[j];
                    machineId = BitConverter.ToString(machineIdBytes).Replace("-", "");
                }

                var realTimePlayer = real_time_player_stats.get(playerIndex);
                string team = realTimePlayer.player.team_index.ToString();

                // Get emblem data
                int emblemFg = (int)realTimePlayer.player.profile_traits.profile.emblem_info.foreground_emblem;
                int emblemBg = (int)realTimePlayer.player.profile_traits.profile.emblem_info.background_emblem;

                // Get color data
                int primaryColor = (int)realTimePlayer.player.profile_traits.profile.primary_color;
                int secondaryColor = (int)realTimePlayer.player.profile_traits.profile.secondary_color;
                int tertiaryColor = (int)realTimePlayer.player.profile_traits.profile.tertiary_color;
                int quaternaryColor = (int)realTimePlayer.player.profile_traits.profile.quaternary_color;

                _playerMovements[playerIndex] = new PlayerMovementData(
                    playerIndex, playerName, xboxId, machineId, team,
                    emblemFg, emblemBg, primaryColor, secondaryColor, tertiaryColor, quaternaryColor);
            }
            catch
            {
                // Ignore errors during player initialization
            }
        }

        /// <summary>
        /// Record current positions for all players (call this periodically during game)
        /// </summary>
        public static void record_positions()
        {
            if (!_isLogging)
                return;

            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                DateTime now = DateTime.Now;
                int currentTick = (int)(now - _gameStartTime).TotalMilliseconds;

                for (int i = 0; i < playerCount; i++)
                {
                    // Ensure player is initialized
                    if (!_playerMovements.ContainsKey(i))
                    {
                        InitializePlayer(i);
                        if (!_playerMovements.ContainsKey(i))
                            continue;
                    }

                    try
                    {
                        var gameStatePlayer = game_state_player.get(i);

                        // Skip if player has no valid unit (dead or not spawned)
                        if (gameStatePlayer.unit_index == uint.MaxValue)
                            continue;

                        Vector3 position = game_state_object.get_object_position(gameStatePlayer.unit_index);

                        // Get both yaw (left/right) and pitch (up/down) angles
                        var (facingYaw, facingPitch) = game_state_object.get_object_facing_angles(gameStatePlayer.unit_index);

                        // Get player action states (crouching, airborne, current weapon)
                        var (isCrouching, isAirborne, currentWeapon) = game_state_object.get_unit_action_states(gameStatePlayer.unit_index);

                        // Only record if position is valid (not zero vector)
                        if (position != Vector3.Zero)
                        {
                            _playerMovements[i].AddMovement(now, currentTick, position, facingYaw, facingPitch,
                                isCrouching, isAirborne, currentWeapon);
                        }
                    }
                    catch
                    {
                        // Skip this player if there's an error reading their data
                    }
                }
            }
            catch
            {
                // Ignore errors during position recording
            }
        }

        /// <summary>
        /// Stop logging and return all collected movement data
        /// </summary>
        public static Dictionary<int, PlayerMovementData> stop_logging()
        {
            _isLogging = false;
            var result = new Dictionary<int, PlayerMovementData>(_playerMovements);
            return result;
        }

        /// <summary>
        /// Get all movement data without stopping logging
        /// </summary>
        public static Dictionary<int, PlayerMovementData> get_movement_data()
        {
            return new Dictionary<int, PlayerMovementData>(_playerMovements);
        }

        /// <summary>
        /// Check if logging is currently active
        /// </summary>
        public static bool is_logging()
        {
            return _isLogging;
        }

        /// <summary>
        /// Clear all logged data
        /// </summary>
        public static void clear()
        {
            _playerMovements.Clear();
            _isLogging = false;
        }

        /// <summary>
        /// Export all movement data to a CSV file with timestamp_theater.csv naming
        /// Each player gets their own section with identity info and movement records
        /// </summary>
        public static string export_to_csv(string timestamp)
        {
            if (!Directory.Exists($"{AppDomain.CurrentDomain.BaseDirectory}/stats/"))
                Directory.CreateDirectory($"{AppDomain.CurrentDomain.BaseDirectory}/stats/");

            string filePath = $"{AppDomain.CurrentDomain.BaseDirectory}/stats/{timestamp}_theater.csv";

            var movementData = stop_logging();

            using (StreamWriter writer = new StreamWriter(filePath, false, Encoding.UTF8))
            {
                // Write header for player movements (includes identity, emblem, colors, position, look direction, and actions)
                writer.WriteLine("PlayerName,XboxIdentifier,MachineIdentifier,Team," +
                    "EmblemForeground,EmblemBackground,PrimaryColor,SecondaryColor,TertiaryColor,QuaternaryColor," +
                    "Timestamp,GameTimeMs,X,Y,Z,FacingYaw,FacingPitch," +
                    "IsCrouching,IsAirborne,CurrentWeapon");

                foreach (var kvp in movementData)
                {
                    var playerData = kvp.Value;

                    // Write each movement record with player identification, emblem, color data, and actions
                    foreach (var record in playerData.MovementRecords)
                    {
                        writer.WriteLine(
                            $"{EscapeCsvField(playerData.PlayerName)}," +
                            $"{playerData.XboxIdentifier}," +
                            $"{playerData.MachineIdentifier}," +
                            $"{playerData.Team}," +
                            $"{playerData.EmblemForeground}," +
                            $"{playerData.EmblemBackground}," +
                            $"{playerData.PrimaryColor}," +
                            $"{playerData.SecondaryColor}," +
                            $"{playerData.TertiaryColor}," +
                            $"{playerData.QuaternaryColor}," +
                            $"{record.Timestamp:yyyy-MM-dd HH:mm:ss.fff}," +
                            $"{record.GameTimeTicks}," +
                            $"{record.X:F4}," +
                            $"{record.Y:F4}," +
                            $"{record.Z:F4}," +
                            $"{record.FacingYaw:F4}," +
                            $"{record.FacingPitch:F4}," +
                            $"{record.IsCrouching}," +
                            $"{record.IsAirborne}," +
                            $"{EscapeCsvField(record.CurrentWeapon)}");
                    }
                }
            }

            return filePath;
        }

        /// <summary>
        /// Escape a field for CSV format (handle commas, quotes, newlines)
        /// </summary>
        private static string EscapeCsvField(string field)
        {
            if (string.IsNullOrEmpty(field))
                return "";

            // If field contains comma, quote, or newline, wrap in quotes and escape existing quotes
            if (field.Contains(",") || field.Contains("\"") || field.Contains("\n") || field.Contains("\r"))
            {
                return "\"" + field.Replace("\"", "\"\"") + "\"";
            }

            return field;
        }
    }
}

