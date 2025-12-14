using System;
using System.Collections.Generic;
using System.Linq;
using xemuh2stats;
using xemuh2stats.objects;

namespace WhatTheFuck.classes
{
    /// <summary>
    /// Tracks all players throughout a game session, preserving stats for players who quit.
    /// Also provides fallback MAC address generation for players without valid machine identifiers.
    /// </summary>
    public static class player_tracker
    {
        // Cache of all players who have participated in the current game
        // Key is Xbox identifier (ulong) to uniquely identify players
        private static Dictionary<ulong, TrackedPlayer> _trackedPlayers = new Dictionary<ulong, TrackedPlayer>();

        // Cache of generated fallback MACs per Xbox ID
        private static Dictionary<ulong, string> _fallbackMacCache = new Dictionary<ulong, string>();

        /// <summary>
        /// Represents a tracked player with their stats and identity info
        /// </summary>
        public class TrackedPlayer
        {
            public string PlayerName { get; set; }
            public ulong XboxIdentifier { get; set; }
            public string MachineIdentifier { get; set; }
            public real_time_player_stats Stats { get; set; }
            public s_game_state_player GameStatePlayer { get; set; }
            public int LastKnownIndex { get; set; }
            public DateTime LastSeen { get; set; }
            public bool IsCurrentlyInGame { get; set; }
        }

        /// <summary>
        /// Generates a fallback MAC address starting with "H2CR" (Halo 2 Carnage Report)
        /// Format: H2CR + first letters of player name (uppercase, alphanumeric) + padded with 0s
        /// </summary>
        public static string GenerateFallbackMac(string playerName)
        {
            // H2CR = 4 chars, need 8 more chars to make 12 char MAC
            string namePart = "";
            if (!string.IsNullOrEmpty(playerName))
            {
                foreach (char c in playerName.ToUpperInvariant())
                {
                    if (char.IsLetterOrDigit(c))
                    {
                        namePart += c;
                        if (namePart.Length >= 8)
                            break;
                    }
                }
            }
            return "H2CR" + namePart.PadRight(8, '0');
        }

        /// <summary>
        /// Gets or generates a fallback MAC for a given Xbox ID.
        /// </summary>
        public static string GetOrCreateFallbackMac(ulong xboxId, string playerName)
        {
            if (!_fallbackMacCache.TryGetValue(xboxId, out string fallbackMac))
            {
                fallbackMac = GenerateFallbackMac(playerName);
                _fallbackMacCache[xboxId] = fallbackMac;
                Console.WriteLine($"[PlayerTracker] Generated fallback MAC {fallbackMac} for {playerName} (real MAC was empty)");
            }
            return fallbackMac;
        }

        /// <summary>
        /// Checks if a MAC address is valid (not all zeros)
        /// </summary>
        public static bool IsMacValid(byte[] machineId)
        {
            if (machineId == null || machineId.Length != 6)
                return false;

            // Check if all bytes are zero
            for (int i = 0; i < 6; i++)
            {
                if (machineId[i] != 0)
                    return true;
            }
            return false;
        }

        /// <summary>
        /// Gets the MAC address string, using fallback if the original is empty
        /// </summary>
        public static string GetMacAddressWithFallback(byte[] machineId, ulong xboxId, string playerName)
        {
            if (IsMacValid(machineId))
            {
                return BitConverter.ToString(machineId).Replace("-", "");
            }

            // MAC is empty/invalid, use or generate fallback
            return GetOrCreateFallbackMac(xboxId, playerName);
        }

        /// <summary>
        /// Updates the tracked players list with current game state.
        /// Call this during the game to track players who might quit.
        /// </summary>
        public static void UpdateTrackedPlayers()
        {
            try
            {
                int playerCount = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);

                // Mark all tracked players as not currently in game
                foreach (var player in _trackedPlayers.Values)
                {
                    player.IsCurrentlyInGame = false;
                }

                for (int i = 0; i < playerCount; i++)
                {
                    try
                    {
                        var gameStatePlayer = game_state_player.get(i);
                        string playerName = game_state_player.name(i);

                        // Skip invalid players
                        if (string.IsNullOrWhiteSpace(playerName))
                            continue;
                        if (gameStatePlayer.identifier == 0)
                            continue;

                        ulong xboxId = gameStatePlayer.identifier;

                        // Get current stats
                        var currentStats = real_time_player_stats.get(i);

                        // Get MAC address with fallback
                        byte[] machineIdBytes = new byte[6];
                        unsafe
                        {
                            for (int j = 0; j < 6; j++)
                                machineIdBytes[j] = gameStatePlayer.machine_identifier[j];
                        }
                        string machineId = GetMacAddressWithFallback(machineIdBytes, xboxId, playerName);

                        if (_trackedPlayers.TryGetValue(xboxId, out TrackedPlayer tracked))
                        {
                            // Update existing player - always keep the latest stats
                            tracked.Stats = currentStats;
                            tracked.GameStatePlayer = gameStatePlayer;
                            tracked.LastKnownIndex = i;
                            tracked.LastSeen = DateTime.Now;
                            tracked.IsCurrentlyInGame = true;
                            tracked.PlayerName = playerName;
                            tracked.MachineIdentifier = machineId;
                        }
                        else
                        {
                            // New player - add to tracking
                            _trackedPlayers[xboxId] = new TrackedPlayer
                            {
                                PlayerName = playerName,
                                XboxIdentifier = xboxId,
                                MachineIdentifier = machineId,
                                Stats = currentStats,
                                GameStatePlayer = gameStatePlayer,
                                LastKnownIndex = i,
                                LastSeen = DateTime.Now,
                                IsCurrentlyInGame = true
                            };
                            Console.WriteLine($"[PlayerTracker] Now tracking player: {playerName} (Xbox: {xboxId:X16}, MAC: {machineId})");
                        }
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine($"[PlayerTracker] Error tracking player {i}: {ex.Message}");
                    }
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"[PlayerTracker] Error updating tracked players: {ex.Message}");
            }
        }

        /// <summary>
        /// Gets all tracked players, including those who have quit.
        /// </summary>
        public static List<TrackedPlayer> GetAllTrackedPlayers()
        {
            return _trackedPlayers.Values.ToList();
        }

        /// <summary>
        /// Gets the real_time_player_stats for all tracked players.
        /// Returns stats for all players who participated, including quit players.
        /// </summary>
        public static List<real_time_player_stats> GetAllPlayerStats()
        {
            return _trackedPlayers.Values.Select(p => p.Stats).ToList();
        }

        /// <summary>
        /// Gets the count of all tracked players (including quit players)
        /// </summary>
        public static int GetTrackedPlayerCount()
        {
            return _trackedPlayers.Count;
        }

        /// <summary>
        /// Checks if we have any tracked players
        /// </summary>
        public static bool HasTrackedPlayers()
        {
            return _trackedPlayers.Count > 0;
        }

        /// <summary>
        /// Clears all tracked players. Call this when starting a new game.
        /// </summary>
        public static void ClearTrackedPlayers()
        {
            int count = _trackedPlayers.Count;
            _trackedPlayers.Clear();
            // Note: We don't clear _fallbackMacCache so players keep consistent MACs across games
            Console.WriteLine($"[PlayerTracker] Cleared {count} tracked players");
        }

        /// <summary>
        /// Clears both tracked players and fallback MAC cache.
        /// Call this on application restart or when needed for a completely fresh start.
        /// </summary>
        public static void ClearAll()
        {
            _trackedPlayers.Clear();
            _fallbackMacCache.Clear();
            Console.WriteLine("[PlayerTracker] Cleared all tracking data and fallback MACs");
        }

        /// <summary>
        /// Gets players who quit mid-game (were tracked but are no longer in game)
        /// </summary>
        public static List<TrackedPlayer> GetQuitPlayers()
        {
            return _trackedPlayers.Values.Where(p => !p.IsCurrentlyInGame).ToList();
        }

        /// <summary>
        /// Gets players currently in game
        /// </summary>
        public static List<TrackedPlayer> GetCurrentPlayers()
        {
            return _trackedPlayers.Values.Where(p => p.IsCurrentlyInGame).ToList();
        }
    }
}
