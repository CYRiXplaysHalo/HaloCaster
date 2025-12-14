using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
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

        // Stats
        public int Kills { get; set; }
        public int Deaths { get; set; }

        // Event (e.g., "KILL:Killer:Victim:Weapon")
        public string Event { get; set; }

        public MovementRecord(DateTime timestamp, int gameTimeTicks, Vector3 position, float facingYaw, float facingPitch,
            bool isCrouching, bool isAirborne, string currentWeapon, int kills, int deaths, string eventStr)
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
            Kills = kills;
            Deaths = deaths;
            Event = eventStr;
        }
    }

    /// <summary>
    /// Stores player identity and all movement records for a single player
    /// </summary>
    public class PlayerMovementData
    {
        public string PlayerName { get; set; }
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

        // Previous state for event detection
        public int PreviousKills { get; set; }
        public int PreviousDeaths { get; set; }
        public s_medal_stats PreviousMedals { get; set; }

        public List<MovementRecord> MovementRecords { get; set; }

        public PlayerMovementData(int playerIndex, string playerName, string team,
            int emblemFg, int emblemBg, int primaryColor, int secondaryColor, int tertiaryColor, int quaternaryColor)
        {
            PlayerIndex = playerIndex;
            PlayerName = playerName;
            Team = team;
            EmblemForeground = emblemFg;
            EmblemBackground = emblemBg;
            PrimaryColor = primaryColor;
            SecondaryColor = secondaryColor;
            TertiaryColor = tertiaryColor;
            QuaternaryColor = quaternaryColor;
            PreviousKills = 0;
            PreviousDeaths = 0;
            MovementRecords = new List<MovementRecord>();
        }

        public void AddMovement(DateTime timestamp, int gameTimeTicks, Vector3 position, float facingYaw, float facingPitch,
            bool isCrouching, bool isAirborne, string currentWeapon, int kills, int deaths, string eventStr)
        {
            MovementRecords.Add(new MovementRecord(timestamp, gameTimeTicks, position, facingYaw, facingPitch,
                isCrouching, isAirborne, currentWeapon, kills, deaths, eventStr));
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
        private static string _mapName = "";

        /// <summary>
        /// Start logging player movements for a new game
        /// </summary>
        public static void start_logging()
        {
            _playerMovements.Clear();
            _recentKillsByKiller.Clear();
            _isLogging = true;
            _gameStartTime = DateTime.Now;
            _gameStartTick = 0;

            // Register killfeed callback for victim tracking
            RegisterKillfeedCallback();

            // Capture map info
            _mapName = "";
            try
            {
                var variant = Program.variant_details_cache;
                _mapName = variant.map_name ?? "";
            }
            catch { }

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

                // Skip invalid players
                if (string.IsNullOrWhiteSpace(playerName))
                    return;
                if (gameStatePlayer.identifier == 0)
                    return;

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
                    playerIndex, playerName, team,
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

                        // Get kills and deaths
                        var realTimePlayer = real_time_player_stats.get(i);
                        int kills = realTimePlayer.game_stats.kills;
                        int deaths = realTimePlayer.game_stats.deaths;

                        // Get current medal stats
                        var currentMedals = medal_stats.get(i);

                        // Detect events
                        string eventStr = "";
                        var playerData = _playerMovements[i];

                        if (kills > playerData.PreviousKills)
                        {
                            // Try to get victim name from recent kills
                            string victim = GetRecentVictim(playerData.PlayerName);
                            if (!string.IsNullOrEmpty(victim))
                                eventStr = $"KILL:{playerData.PlayerName}:{victim}:{currentWeapon}";
                            else
                                eventStr = $"KILL:{playerData.PlayerName}::{currentWeapon}";
                        }
                        if (deaths > playerData.PreviousDeaths)
                        {
                            eventStr = string.IsNullOrEmpty(eventStr) ? "DEATH" : eventStr + "|DEATH";
                        }

                        // Detect medal events
                        var newMedals = DetectMedalChanges(currentMedals, playerData.PreviousMedals);
                        foreach (var medal in newMedals)
                        {
                            string medalEvent = $"MEDAL:{playerData.PlayerName}:{medal}";
                            eventStr = string.IsNullOrEmpty(eventStr) ? medalEvent : eventStr + "|" + medalEvent;
                        }

                        // Update previous state
                        playerData.PreviousKills = kills;
                        playerData.PreviousDeaths = deaths;
                        playerData.PreviousMedals = currentMedals;

                        // Only record if position is valid (not zero vector)
                        if (position != Vector3.Zero)
                        {
                            _playerMovements[i].AddMovement(now, currentTick, position, facingYaw, facingPitch,
                                isCrouching, isAirborne, currentWeapon, kills, deaths, eventStr);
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

        // Killfeed tracking for victim lookup
        private static Dictionary<string, Queue<(string victim, string weapon, DateTime time)>> _recentKillsByKiller
            = new Dictionary<string, Queue<(string, string, DateTime)>>();
        private static bool _killfeedCallbackRegistered = false;

        /// <summary>
        /// Register callback for kill events (call once at startup)
        /// </summary>
        public static void RegisterKillfeedCallback()
        {
            if (!_killfeedCallbackRegistered)
            {
                game_event_monitor.add_raw_event_callback(OnGameEvent);
                _killfeedCallbackRegistered = true;
            }
        }

        private static void OnGameEvent(s_game_result_event gameEvent)
        {
            if (gameEvent.type != e_game_results_event_type._game_results_event_type_kill)
                return;

            try
            {
                string killer = real_time_player_stats.GetPlayerNameExplicit(gameEvent.source_player_index);
                string victim = real_time_player_stats.GetPlayerNameExplicit(gameEvent.effected_player_index);
                string weapon = gameEvent.data.kill_event.statistic_index.ToString();

                if (!_recentKillsByKiller.ContainsKey(killer))
                    _recentKillsByKiller[killer] = new Queue<(string, string, DateTime)>();

                _recentKillsByKiller[killer].Enqueue((victim, weapon, DateTime.Now));

                while (_recentKillsByKiller[killer].Count > 10)
                    _recentKillsByKiller[killer].Dequeue();
            }
            catch { }
        }

        private static string GetRecentVictim(string killerName)
        {
            if (!_recentKillsByKiller.TryGetValue(killerName, out var kills) || kills.Count == 0)
                return null;

            var recent = kills.LastOrDefault(k => (DateTime.Now - k.time).TotalSeconds < 2);
            return recent.victim;
        }

        /// <summary>
        /// Detect medal changes and return list of newly awarded medals
        /// </summary>
        private static List<string> DetectMedalChanges(s_medal_stats current, s_medal_stats previous)
        {
            var newMedals = new List<string>();

            if (current.double_kill > previous.double_kill) newMedals.Add("DoubleKill");
            if (current.triple_kill > previous.triple_kill) newMedals.Add("TripleKill");
            if (current.killtacular > previous.killtacular) newMedals.Add("Killtacular");
            if (current.kill_frenzy > previous.kill_frenzy) newMedals.Add("KillFrenzy");
            if (current.killtrocity > previous.killtrocity) newMedals.Add("Killtrocity");
            if (current.killamanjaro > previous.killamanjaro) newMedals.Add("Killamanjaro");
            if (current.sniper_kill > previous.sniper_kill) newMedals.Add("SniperKill");
            if (current.road_kill > previous.road_kill) newMedals.Add("RoadKill");
            if (current.bone_cracker > previous.bone_cracker) newMedals.Add("BoneCracker");
            if (current.assassin > previous.assassin) newMedals.Add("Assassin");
            if (current.vehicle_destroyed > previous.vehicle_destroyed) newMedals.Add("VehicleDestroyed");
            if (current.car_jacking > previous.car_jacking) newMedals.Add("CarJacking");
            if (current.stick_it > previous.stick_it) newMedals.Add("StickIt");
            if (current.killing_spree > previous.killing_spree) newMedals.Add("KillingSpree");
            if (current.running_riot > previous.running_riot) newMedals.Add("RunningRiot");
            if (current.rampage > previous.rampage) newMedals.Add("Rampage");
            if (current.beserker > previous.beserker) newMedals.Add("Beserker");
            if (current.over_kill > previous.over_kill) newMedals.Add("OverKill");
            if (current.flag_taken > previous.flag_taken) newMedals.Add("FlagTaken");
            if (current.flag_carrier_kill > previous.flag_carrier_kill) newMedals.Add("FlagCarrierKill");
            if (current.flag_returned > previous.flag_returned) newMedals.Add("FlagReturned");
            if (current.bomb_planted > previous.bomb_planted) newMedals.Add("BombPlanted");
            if (current.bomb_carrier_kill > previous.bomb_carrier_kill) newMedals.Add("BombCarrierKill");
            if (current.bomb_returned > previous.bomb_returned) newMedals.Add("BombReturned");

            return newMedals;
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
                // Write header for player movements (emblem, colors, position, look direction, actions, stats, events)
                // Note: Xbox/Machine identifiers removed for privacy
                writer.WriteLine("MapName,PlayerName,Team," +
                    "EmblemForeground,EmblemBackground,PrimaryColor,SecondaryColor,TertiaryColor,QuaternaryColor," +
                    "Timestamp,GameTimeMs,X,Y,Z,FacingYaw,FacingPitch," +
                    "IsCrouching,IsAirborne,CurrentWeapon,Kills,Deaths,Event");

                foreach (var kvp in movementData)
                {
                    var playerData = kvp.Value;

                    // Write each movement record with player identification, emblem, color data, actions, and events
                    foreach (var record in playerData.MovementRecords)
                    {
                        writer.WriteLine(
                            $"{EscapeCsvField(_mapName)}," +
                            $"{EscapeCsvField(playerData.PlayerName)}," +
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
                            $"{EscapeCsvField(record.CurrentWeapon)}," +
                            $"{record.Kills}," +
                            $"{record.Deaths}," +
                            $"{EscapeCsvField(record.Event)}");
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

