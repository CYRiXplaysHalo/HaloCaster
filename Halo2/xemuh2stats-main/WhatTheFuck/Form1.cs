using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Data;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Collections;
using System.Runtime.CompilerServices;
using OBSWebsocketDotNet;
using OBSWebsocketDotNet.Types;
using OBSWebsocketDotNet.Types.Events;
using xemuh2stats.classes;
using xemuh2stats.enums;
using xemuh2stats.objects;
using System.IO;
using DocumentFormat.OpenXml.Vml;
using Path = System.IO.Path;
using DocumentFormat.OpenXml.Office2016.Drawing.ChartDrawing;
using WhatTheFuck.classes;
using DocumentFormat.OpenXml.Spreadsheet;
using DocumentFormat.OpenXml;
using System.Numerics;
using WhatTheFuck.extensions;
using WhatTheFuck.objects;
using System.Net;
using static WhatTheFuck.classes.movement_logger;
using static WhatTheFuck.classes.player_data_streamer;


namespace xemuh2stats
{
    public partial class Form1 : Form
    {
        public static bool is_valid = false;
        public static bool real_time_lock = false;
        public static bool dump_lock = false;

        public static bool time_lock = false;
        public static DateTime StartTime;


        public static Process xemu_proccess;

        public static List<real_time_player_stats> real_time_cache = new List<real_time_player_stats>();

        // Emblem cache to avoid repeated downloads
        private static Dictionary<string, Image> emblemCache = new Dictionary<string, Image>();
        private static HashSet<string> failedEmblemRequests = new HashSet<string>();

        private Image GetEmblemImage(int primaryColor, int secondaryColor, int tertiaryColor, int quaternaryColor, int emblemForeground, int emblemBackground)
        {
            string cacheKey = $"{primaryColor}_{secondaryColor}_{tertiaryColor}_{quaternaryColor}_{emblemForeground}_{emblemBackground}";

            if (emblemCache.ContainsKey(cacheKey))
                return emblemCache[cacheKey];

            // Don't retry requests that already failed (server returns 500 for some combinations)
            if (failedEmblemRequests.Contains(cacheKey))
                return null;

            try
            {
                // Direct PNG image endpoint for emblems
                // URL format: P=Plate, S=Secondary, EP=EmblemPrimary, ES=EmblemSecondary, EF=EmblemForeground, EB=EmblemBackground, ET=Toggle
                string url = $"http://104.207.143.249:3001/P{primaryColor}-S{secondaryColor}-EP{tertiaryColor}-ES{quaternaryColor}-EF{emblemForeground}-EB{emblemBackground}-ET0.png";

                Console.WriteLine($"[Emblem] Fetching: {url}");

                using (WebClient client = new WebClient())
                {
                    client.Headers.Add("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36");
                    byte[] imageData = client.DownloadData(url);

                    if (imageData == null || imageData.Length == 0)
                    {
                        Console.WriteLine($"[Emblem] Empty response for: {url}");
                        failedEmblemRequests.Add(cacheKey);
                        return null;
                    }

                    Console.WriteLine($"[Emblem] Success: {imageData.Length} bytes");

                    using (MemoryStream ms = new MemoryStream(imageData))
                    {
                        using (Image tempImg = Image.FromStream(ms))
                        {
                            Image img = new Bitmap(tempImg);
                            emblemCache[cacheKey] = img;
                            return img;
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"[Emblem] Error for key {cacheKey}: {ex.Message}");
                failedEmblemRequests.Add(cacheKey);
                return null;
            }
        }


        public Form1()
        {
            InitializeComponent();

            // Explicitly set dedi mode to checked on startup (Designer default may not be reliable)
            profile_disabled_check_box.Checked = true;

            // Apply dark mode on startup
            ApplyTheme();

            // Set default Xemu path to Desktop
            if (string.IsNullOrEmpty(xemu_path_text_box.Text))
            {
                xemu_path_text_box.Text = Environment.GetFolderPath(Environment.SpecialFolder.Desktop);
            }

            for (int i = 0; i < 16; i++)
            {
                players_table.Rows.Add();
                identity_table.Rows.Add();
                debug_table.Rows.Add();
            }

            for (int i = 0; i < weapon_stat.weapon_list.Count; i++)
            {
                weapon_stat_table.Rows.Add();
                weapon_stat_table.Rows[i].Cells[0].Value = weapon_stat.weapon_list[i];
            }

            for (int i = 0; i < 8; i++)
            {
                obs_scene_link_table.Rows.Add();
            }

            foreach (configuration configuration in Program.configurations.AsList)
            {
                configuration_combo_box.Items.Add(configuration.name);
            }

            main_tab_control.TabPages.RemoveAt(1);  // Remove players_tab_page
            main_tab_control.TabPages.RemoveAt(1);  // Remove identity_tab_page
            main_tab_control.TabPages.RemoveAt(1);  // Remove weapon_stats_tab

            weapon_player_select.Tag = 0;

            game_event_monitor.add_event_callbaack(add_event_text);
        }

        private void main_timer_Tick(object sender, EventArgs e)
        {
            if (xemu_proccess != null)
            {
                try
                {
                    if (xemu_proccess.HasExited)
                    {
                        is_valid = false;
                        configuration_combo_box.Enabled = true;
                        settings_group_box.Enabled = true;
                        xemu_launch_button.Enabled = true;
                        xemu_proccess = null;
                    }
                }
                catch (System.ComponentModel.Win32Exception)
                {
                    // Access denied - process handle doesn't have query rights
                    // This can happen when using Hook Only with a process we didn't start
                    // Just ignore and assume process is still running
                }
            }

            if (is_valid)
            {
                var game_ending = Program.memory.ReadBool(Program.game_state_resolver["game_ending"].address);

                if (game_ending)
                {
                    if (!real_time_lock)
                    {
                        Program.variant_details_cache.end_time = DateTime.Now;

                        // Do one final update of tracked players before game ends
                        player_tracker.UpdateTrackedPlayers();

                        // Use tracked players (includes quit players) instead of just current memory state
                        real_time_cache.Clear();
                        if (player_tracker.HasTrackedPlayers())
                        {
                            // Get all player stats from tracker (includes quit players)
                            real_time_cache.AddRange(player_tracker.GetAllPlayerStats());
                            Console.WriteLine($"[Form1] Cached {real_time_cache.Count} players (including quit players)");
                        }
                        else
                        {
                            // Fallback to reading from memory directly if tracker is empty
                            int player_count =
                                Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                            for (int i = 0; i < player_count; i++)
                            {
                                real_time_cache.Add(objects.real_time_player_stats.get(i));
                            }
                            Console.WriteLine($"[Form1] Cached {real_time_cache.Count} players from memory (no tracker data)");
                        }


                        real_time_lock = true;
                    }
                }
                else
                {
                    real_time_lock = false;
                }

                var cycle = (life_cycle) Program.memory.ReadInt(Program.exec_resolver["life_cycle"].address);

                life_cycle_status_label.Text = $@"Life Cycle: {cycle.ToString()} |";

                if (cycle == life_cycle.in_lobby)
                {
                    Program.memory.WriteBool(Program.exec_resolver["profile_enabled"].address,
                        !profile_disabled_check_box.Checked, false);
                }

                if (cycle == life_cycle.in_game)
                {
                    var variant = variant_details.get();
                    variant_status_label.Text = $@"Variant: {variant.name} |";
                    game_type_status_label.Text = $@"Game Type: {variant.game_type.ToString()} |";
                    map_status_label.Text = $@"Map: {variant.map_name} |";
                    game_event_monitor.read_events();
                    if (!time_lock && !string.IsNullOrEmpty(variant.name))
                    {
                        Program.variant_details_cache = variant_details.get();
                        Program.variant_details_cache.start_time = DateTime.Now;
                        time_lock = true;

                        // Clear tracked players for new game
                        player_tracker.ClearTrackedPlayers();

                        // Start movement logging when game begins
                        movement_logger.start_logging();

                        // Start spectator CSV logging when game begins
                        string timestamp = DateTime.Now.ToString("yyyyMMdd_HHmmss");
                        player_data_streamer.start_csv_logging(timestamp);
                    }

                    // Track all players during the game (captures quit players too)
                    player_tracker.UpdateTrackedPlayers();

                    // Record player positions during game
                    if (movement_logger.is_logging())
                    {
                        movement_logger.record_positions();
                    }

                    // Broadcast player data to connected TCP clients
                    if (player_data_streamer.is_running())
                    {
                        player_data_streamer.broadcast_player_data();
                    }

                    // Push scoreboard to VPS for remote viewers
                    websocket_communicator.push_scoreboard_to_vps();
                }
                else
                {
                    time_lock = false;
                }

                if (cycle == life_cycle.post_game)
                {
                    if (!dump_lock)
                    {
                        game_state_object.clear_cache();
                        cache_file_tags.clear_cache();
                        net_game_equipment.clear_cache();
                        game_event_monitor.reset();

                        string timestamp = DateTime.Now.ToString("yyyyMMdd_HHmmss");
                        List<s_post_game_player> post_game_ = new List<s_post_game_player>();

                        for (int i = 0; i < real_time_cache.Count; i++)
                        {
                            post_game_.Add(post_game_report.get(i));
                        }

                        string statsFilePath = xls_generator.dump_game_to_sheet($"{timestamp}", real_time_cache, post_game_, Program.variant_details_cache);
                        string identityFilePath = xls_generator.dump_identity_to_sheet($"{timestamp}", real_time_cache.Count);

                        // Export movement theater data to CSV
                        string theaterFilePath = movement_logger.export_to_csv(timestamp);

                        // Stop spectator CSV logging
                        player_data_streamer.stop_csv_logging();

                        // Upload stats via SFTP
                        sftp_uploader.upload_stats(statsFilePath, identityFilePath);

                        // Upload theater file via SFTP
                        sftp_uploader.upload_theater(theaterFilePath);

                        // Send webhook notification after stats are exported
                        string[] playerNames = real_time_cache.Select(p => p.GetPlayerName()).ToArray();
                        webhook_sender.NotifyStatsExported(
                            timestamp,
                            real_time_cache.Count,
                            Program.variant_details_cache.map_name,
                            Program.variant_details_cache.game_type.ToString(),
                            playerNames
                        );

                        dump_lock = true;
                    }
                }
                else
                {
                    dump_lock = false;
                }

                // Update spectator mode status and telemetry display
                if (player_data_streamer.is_running())
                {
                    spectator_status_label.Text = $"Status: {player_data_streamer.get_connection_status()}";
                    spectator_clients_label.Text = $"Connected: {(player_data_streamer.is_connected() ? "Yes" : "No")}";
                }

                // Always update telemetry display when spectator tab is active (regardless of connection)
                if (main_tab_control.SelectedTab == spectator_tab_page)
                {
                    update_telemetry_display();
                }

                switch (main_tab_control.SelectedTab.Text)
                {
                    case "Players":
                    {
                        render_players_tab();
                        break;
                    }
                    case "Identity":
                    {
                        render_identity_tab();
                        break;
                    }
                    case "Weapon Stats":
                    {
                        render_weapon_stat_tab();
                        break;
                    }
                    case "debug":
                    {
                        render_debug_tab();
                        break;
                    }
                    case "game events":
                    {
                        render_game_events_tab();
                        break;
                    }
                }

                if (cycle == life_cycle.in_game)
                {
                    //weapon_stat.s_weapon_stat astat = weapon_stat.get_weapon_stats(0, 5);

                    //if (astat.shots_fired != 0 && astat.shots_hit != 0)
                    //{
                    //    double accuracy = (double)astat.shots_hit / astat.shots_fired;
                    //    accuracy = Math.Round(accuracy * 100, 2);
                    //    obs_communicator.update_text("accuracy", $"Accuracy: {accuracy}%");
                    //}
                    //else
                    //{
                    //    obs_communicator.update_text("accuracy", $"Accuracy: 0%");
                    //}

                    //obs_communicator.update_text("kills", $"Kills: {astat.kills}");

                    if(!string.IsNullOrEmpty(obs_communicator.current_scene))
                    {
                        for (var i = 0; i < obs_scene_link_table.Rows.Count; i++)
                        {
                            if(((DataGridViewComboBoxCell)obs_scene_link_table.Rows[i].Cells[0]).Value == null)
                                continue;

                            if (((DataGridViewComboBoxCell) obs_scene_link_table.Rows[i].Cells[0]).Value.ToString() ==
                                obs_communicator.current_scene)
                            {
                                for (var j = 0; j < 16; j++)
                                {
                                    if(((DataGridViewComboBoxCell)obs_scene_link_table.Rows[i].Cells[1]).Value == null)
                                        continue;

                                    string name = Program.memory.ReadStringUnicode(
                                        Program.exec_resolver["session_players"].address + (j * 0xA4), 16, false);

                                    if (((DataGridViewComboBoxCell) obs_scene_link_table.Rows[i].Cells[1]).Value.ToString() == name)
                                    {
                                        weapon_stat.s_weapon_stat astat = weapon_stat.get_weapon_stats(j, 5);

                                        if (astat.shots_fired != 0 && astat.shots_hit != 0)
                                        {
                                            double accuracy = (double) astat.shots_hit / astat.shots_fired;
                                            accuracy = Math.Round(accuracy * 100, 2);
                                            obs_communicator.update_text("accuracy", $"Accuracy: {accuracy}%");
                                        }
                                        else
                                        {
                                            obs_communicator.update_text("accuracy", $"Accuracy: 0%");
                                        }

                                        obs_communicator.update_text("kills", $"Kills: {astat.kills}");

                                        break;
                                    }
                                }

                                break;
                            }
                        }
                    }
                }
            }
        }

        private void add_event_text(string event_record)
        {
            game_events_text_box.Text += event_record + "\n";
            game_events_text_box.ScrollToCaret();
        }

        // private uint last_event = 0; // Unused - code using this is commented out
        private void render_game_events_tab()
        {
            //uint out_index = 0;
            //var events = game_event_monitor.get_new_events(last_event, out out_index);

            //if (events.Any())
            //{
            //    foreach (var game_event in events)
            //    {
            //        game_events_text_box.Text += game_event_monitor.format_event(game_event) + "\n";
            //    }

            //    last_event = out_index;
            //}
            //game_events_text_box.SelectionStart = game_events_text_box.Text.Length;
            // scroll it automatically
            //game_events_text_box.ScrollToCaret();
        }

        /// <summary>
        /// Update the telemetry display in the spectator tab.
        /// Preserves scroll position - does NOT auto-scroll when user is reading.
        /// </summary>
        private void update_telemetry_display()
        {
            try
            {
                // Get current scroll position before updating
                int selectionStart = spectator_telemetry_text_box.SelectionStart;
                int selectionLength = spectator_telemetry_text_box.SelectionLength;

                // Check if user is at the bottom (auto-scroll should happen)
                // GetFirstCharIndexFromLine returns -1 for lines past the end
                int firstVisibleChar = spectator_telemetry_text_box.GetCharIndexFromPosition(new System.Drawing.Point(0, 0));
                int lastVisibleChar = spectator_telemetry_text_box.GetCharIndexFromPosition(
                    new System.Drawing.Point(0, spectator_telemetry_text_box.ClientSize.Height - 1));
                bool wasAtBottom = lastVisibleChar >= spectator_telemetry_text_box.TextLength - 1 ||
                                   spectator_telemetry_text_box.TextLength == 0;

                // Get new telemetry snapshot
                string newText = player_data_streamer.get_telemetry_snapshot();

                // Update the text
                spectator_telemetry_text_box.Text = newText;

                // Restore scroll position or scroll to bottom
                if (wasAtBottom)
                {
                    // User was at bottom, scroll to end
                    spectator_telemetry_text_box.SelectionStart = spectator_telemetry_text_box.TextLength;
                    spectator_telemetry_text_box.ScrollToCaret();
                }
                else
                {
                    // User was reading, preserve position
                    // Clamp selection to valid range
                    if (selectionStart <= spectator_telemetry_text_box.TextLength)
                    {
                        spectator_telemetry_text_box.SelectionStart = selectionStart;
                        spectator_telemetry_text_box.SelectionLength = Math.Min(selectionLength,
                            spectator_telemetry_text_box.TextLength - selectionStart);
                        spectator_telemetry_text_box.ScrollToCaret();
                    }
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Error updating telemetry display: {ex.Message}");
            }
        }

        private void render_weapon_stat_tab()
        {
            int test_player_count =
                Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);

            if ((int) weapon_player_select.Tag != test_player_count)
            {
                weapon_player_select.Items.Clear();
                weapon_player_select.Tag = test_player_count;
                var cur = weapon_player_select.SelectedText;
                var ncur = -1;
                for (int i = 0; i < test_player_count; i++)
                {
                    var name = game_state_player.name(i);
                    if (name == String.Empty && i == 0)
                    {
                        weapon_player_select.Tag = 0;
                        break;
                    }

                    weapon_player_select.Items.Add(name);
                    if (cur == name)
                        ncur = i;
                }

                weapon_player_select.SelectedIndex = ncur;

            }

            if (weapon_player_select.SelectedIndex != -1)
            {
                for (int i = 0; i < weapon_stat.weapon_list.Count && i < weapon_stat_table.Rows.Count; i++)
                {
                    weapon_stat.s_weapon_stat
                        stat = weapon_stat.get_weapon_stats(weapon_player_select.SelectedIndex, i);
                    weapon_stat_table.Rows[i].Cells[1].Value = stat.kills;
                    weapon_stat_table.Rows[i].Cells[2].Value = stat.head_shots;
                    weapon_stat_table.Rows[i].Cells[3].Value = stat.deaths;
                    weapon_stat_table.Rows[i].Cells[4].Value = stat.suicide;
                    weapon_stat_table.Rows[i].Cells[5].Value = stat.shots_fired;
                    weapon_stat_table.Rows[i].Cells[6].Value = stat.shots_hit;
                }
            }
        }

        private void render_players_tab()
        {
            // During post_game or when game is ending, use cached data to avoid reading invalid memory
            var cycle = (life_cycle)Program.memory.ReadInt(Program.exec_resolver["life_cycle"].address);
            bool useCache = (cycle == life_cycle.post_game || real_time_lock) && real_time_cache.Count > 0;

            int player_count;
            if (useCache)
            {
                player_count = real_time_cache.Count;
            }
            else
            {
                player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            }

            var variant = useCache ? Program.variant_details_cache : variant_details.get();

            // Collect all players with their data
            var playerDataList = new List<(real_time_player_stats player, int score, int index)>();
            for (int i = 0; i < player_count; i++)
            {
                var player = useCache ? real_time_cache[i] : real_time_player_stats.get(i);
                int score = GetPlayerScore(player, variant.game_type);
                playerDataList.Add((player, score, i));
            }

            // Determine if FFA (more than 2 unique teams)
            var uniqueTeams = playerDataList.Select(p => p.player.player.team_index).Distinct().ToList();
            bool isFFA = uniqueTeams.Count > 2;

            // Sort players
            List<(real_time_player_stats player, int score, int index)> sortedPlayers;
            if (isFFA)
            {
                // FFA: Sort by score descending
                sortedPlayers = playerDataList.OrderByDescending(p => p.score).ToList();
            }
            else
            {
                // Team game: Red first, then Blue, sorted by score within teams
                sortedPlayers = playerDataList
                    .OrderBy(p => p.player.player.team_index == e_game_team._game_team_red ? 0 : 1)
                    .ThenByDescending(p => p.score)
                    .ToList();
            }

            // Define team colors
            System.Drawing.Color redTeamBg = System.Drawing.Color.FromArgb(139, 0, 0);      // Dark red
            System.Drawing.Color blueTeamBg = System.Drawing.Color.FromArgb(0, 0, 139);     // Dark blue
            System.Drawing.Color ffaBg = System.Drawing.Color.White;
            System.Drawing.Color teamTextColor = System.Drawing.Color.White;
            System.Drawing.Color ffaTextColor = System.Drawing.Color.Black;

            // Render sorted players
            for (int rowIndex = 0; rowIndex < sortedPlayers.Count && rowIndex < players_table.Rows.Count; rowIndex++)
            {
                var (player, score, originalIndex) = sortedPlayers[rowIndex];
                var row = players_table.Rows[rowIndex];

                // Set row colors based on team/FFA
                System.Drawing.Color bgColor;
                System.Drawing.Color textColor;
                if (isFFA)
                {
                    bgColor = ffaBg;
                    textColor = ffaTextColor;
                }
                else
                {
                    bgColor = player.player.team_index == e_game_team._game_team_red ? redTeamBg : blueTeamBg;
                    textColor = teamTextColor;
                }

                // Apply colors to row
                row.DefaultCellStyle.BackColor = bgColor;
                row.DefaultCellStyle.ForeColor = textColor;

                // Load emblem image (wrapped in try-catch to prevent crashes)
                try
                {
                    int primaryColor = (int)player.player.profile_traits.profile.primary_color;
                    int secondaryColor = (int)player.player.profile_traits.profile.secondary_color;
                    int tertiaryColor = (int)player.player.profile_traits.profile.tertiary_color;
                    int quaternaryColor = (int)player.player.profile_traits.profile.quaternary_color;
                    int emblemForeground = (int)player.player.profile_traits.profile.emblem_info.foreground_emblem;
                    int emblemBackground = (int)player.player.profile_traits.profile.emblem_info.background_emblem;

                    Image emblem = GetEmblemImage(primaryColor, secondaryColor, tertiaryColor, quaternaryColor, emblemForeground, emblemBackground);
                    if (emblem != null)
                    {
                        row.Cells[0].Value = emblem;
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"Error setting emblem for player {originalIndex}: {ex.Message}");
                }

                row.Cells[1].Value = player.GetPlayerName();
                row.Cells[2].Value = player.player.team_index.GetDisplayName();

                // Set score display based on game type
                switch (variant.game_type)
                {
                    case game_type.capture_the_flag:
                        row.Cells[3].Value = player.game_stats.ctf_scores;
                        break;
                    case game_type.slayer:
                        row.Cells[3].Value = player.game_stats.kills;
                        break;
                    case game_type.oddball:
                        if (player.game_stats.oddball_score > 0)
                        {
                            try
                            {
                                row.Cells[3].Value =
                                    TimeSpan.FromSeconds(player.game_stats.oddball_score).ToString("mm:ss");
                            }
                            catch (Exception)
                            {
                                row.Cells[3].Value = player.game_stats.oddball_score;
                            }
                        }
                        break;
                    case game_type.king_of_the_hill:
                        try
                        {
                            row.Cells[3].Value =
                                TimeSpan.FromSeconds(player.game_stats.oddball_score).ToString("mm:ss");
                        }
                        catch (Exception)
                        {
                            row.Cells[3].Value = player.game_stats.oddball_score;
                        }
                        break;
                    case game_type.juggernaut:
                        row.Cells[3].Value = player.game_stats.kills_as_juggernaut;
                        break;
                    case game_type.territories:
                        try
                        {
                            row.Cells[3].Value =
                                TimeSpan.FromSeconds(player.game_stats.oddball_score).ToString("mm:ss");
                        }
                        catch (Exception)
                        {
                            row.Cells[3].Value = player.game_stats.oddball_score;
                        }
                        break;
                    case game_type.assault:
                        row.Cells[3].Value = player.game_stats.assault_score;
                        break;
                    default:
                        row.Cells[3].Value = player.game_stats.kills;
                        break;
                }

                row.Cells[4].Value = player.game_stats.kills;
                row.Cells[5].Value = player.game_stats.deaths;
                row.Cells[6].Value = player.game_stats.assists;
                if (player.game_stats.deaths > 0)
                {
                    float kda = (float)(player.game_stats.kills + player.game_stats.assists) /
                                player.game_stats.deaths;
                    row.Cells[7].Value = Math.Round(kda, 3);
                }
                else
                {
                    row.Cells[7].Value = player.game_stats.kills + player.game_stats.assists;
                }
            }

            // Clear any remaining rows
            for (int rowIndex = sortedPlayers.Count; rowIndex < players_table.Rows.Count; rowIndex++)
            {
                var row = players_table.Rows[rowIndex];
                row.DefaultCellStyle.BackColor = System.Drawing.Color.White;
                row.DefaultCellStyle.ForeColor = System.Drawing.Color.Black;
                for (int col = 0; col < row.Cells.Count; col++)
                {
                    row.Cells[col].Value = null;
                }
            }
        }

        /// <summary>
        /// Get the score for a player based on game type (for sorting)
        /// </summary>
        private int GetPlayerScore(real_time_player_stats player, game_type gameType)
        {
            switch (gameType)
            {
                case game_type.capture_the_flag:
                    return player.game_stats.ctf_scores;
                case game_type.slayer:
                    return player.game_stats.kills;
                case game_type.oddball:
                case game_type.king_of_the_hill:
                case game_type.territories:
                    return (int)player.game_stats.oddball_score;
                case game_type.juggernaut:
                    return player.game_stats.kills_as_juggernaut;
                case game_type.assault:
                    return player.game_stats.assault_score;
                default:
                    return player.game_stats.kills;
            }
        }

        private void render_identity_tab()
        {
            int test_player_count =
                Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);

            for (int i = 0; i < test_player_count && i < identity_table.Rows.Count; i++)
            {
                var gameStatePlayer = game_state_player.get(i);
                // Try direct memory read instead of struct field
                string playerName = game_state_player.name(i);

                if (string.IsNullOrWhiteSpace(playerName))
                    continue;

                identity_table.Rows[i].Cells[0].Value = playerName;
                identity_table.Rows[i].Cells[1].Value = gameStatePlayer.identifier.ToString("X16");

                unsafe
                {
                    byte[] machineId = new byte[6];
                    for (int j = 0; j < 6; j++)
                        machineId[j] = gameStatePlayer.machine_identifier[j];

                    // Use fallback MAC if machine_identifier is empty
                    string machineIdStr = player_tracker.GetMacAddressWithFallback(machineId, gameStatePlayer.identifier, playerName);
                    identity_table.Rows[i].Cells[2].Value = machineIdStr;
                }
            }
        }

        private void identity_table_CellClick(object sender, DataGridViewCellEventArgs e)
        {
            if (e.RowIndex >= 0 && e.ColumnIndex >= 0)
            {
                var cellValue = identity_table.Rows[e.RowIndex].Cells[e.ColumnIndex].Value;
                if (cellValue != null && !string.IsNullOrEmpty(cellValue.ToString()))
                {
                    Clipboard.SetText(cellValue.ToString());
                    UpdateHookStatus($"Copied: {cellValue}");
                }
            }
        }

        private void render_debug_tab()
        {

            //0xE1780003 beaver creek scenario datum

            var a = cache_file_tags.get_tag_address(0xE1780003);
            var b = a;

            //int test_player_count =
            //    Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            //for (int i = 0; i < test_player_count; i++)
            //{
            //    var player = real_time_player_stats.get(i);
            //    var g_player = game_state_player.get(i);
            //    var g_player_object = game_state_player.get_player_object(i);

            //    var weapon = game_state_object.unit_object_get_weapon_type(game_state_player.get_player_unit_index(i));
            //    var stat = weapon_stat.get_weapon_stats(i, weapon_stat.damage_reporting_type_to_results_index(weapon));
            //    //var biped_datum = Program.memory.ReadUInt((long)g_player_object);
            //    //var biped_tag = cache_file_tags.get_tag_address(biped_datum);

            //    debug_table.Rows[i].Cells[0].Value = stat.shots_fired;

            //    debug_table.Rows[i].Cells[1].Value = weapon.ToString();
            //    debug_table.Rows[i].Cells[2].Value = player.game_addr.ToString("X");
            //    debug_table.Rows[i].Cells[3].Value = player.medal_addr.ToString("X");
            //    debug_table.Rows[i].Cells[4].Value = player.weapon_addr.ToString("X");
            //}
        }

        private void xemu_browse_button_Click(object sender, EventArgs e)
        {
            using (var dialog = new System.Windows.Forms.FolderBrowserDialog())
            {
                System.Windows.Forms.DialogResult result = dialog.ShowDialog();
                if (result == DialogResult.OK)
                {
                    xemu_path_text_box.Text = dialog.SelectedPath;
                }
            }
        }

        private string FindFileInDirectory(string folderPath, string fileNameToFind)
        {
            try
            {
                // Search in the current directory
                foreach (var file in Directory.GetFiles(folderPath))
                {
                    if (Path.GetFileName(file).Equals(fileNameToFind, StringComparison.OrdinalIgnoreCase))
                    {
                        return file; // Return the full path of the file if found
                    }
                }
            }
            catch (UnauthorizedAccessException)
            {
                return "";
            }
            catch
            {
                return "";
            }

            return null; // Return null if the file is not found
        }

        private void resolve_addresses()
        {
            UpdateHookStatus("Step 5a: Setting up offset resolvers...");

            // offsets are host (host virtual address - host_base_executable_address)
            Program.exec_resolver.Add(new offset_resolver_item("game_stats", 0x35ADF02, ""));
            Program.exec_resolver.Add(new offset_resolver_item("weapon_stats", 0x35ADFE0, ""));
            Program.exec_resolver.Add(new offset_resolver_item("medal_stats", 0x35ADF4E, ""));
            Program.exec_resolver.Add(new offset_resolver_item("life_cycle", 0x35E4F04, ""));
            Program.exec_resolver.Add(new offset_resolver_item("post_game_report", 0x363A990, ""));
            Program.exec_resolver.Add(new offset_resolver_item("session_players", 0x35AD344, ""));
            Program.exec_resolver.Add(new offset_resolver_item("variant_info", 0x35AD0EC, ""));
            Program.exec_resolver.Add(new offset_resolver_item("profile_enabled", 0x3569128, ""));
            Program.exec_resolver.Add(new offset_resolver_item("game_engine_globals", 0x35A53B8, ""));
            Program.exec_resolver.Add(new offset_resolver_item("players", 0x35A44F4, ""));
            Program.exec_resolver.Add(new offset_resolver_item("objects", 0x35BBBD0, ""));
            Program.exec_resolver.Add(new offset_resolver_item("game_results_globals", 0x35ACFB0, ""));
            Program.exec_resolver.Add(new offset_resolver_item("game_results_globals_extra", 0x35CF014, ""));
            Program.exec_resolver.Add(new offset_resolver_item("disable_rendering", 0x3520E22, ""));
            Program.exec_resolver.Add(new offset_resolver_item("lobby_players", 0x35CC008, ""));
            Program.exec_resolver.Add(new offset_resolver_item("tags", 0x360558C, ""));

            Program.game_state_resolver.Add(new offset_resolver_item("game_state_players", 0, "players"));
            Program.game_state_resolver.Add(new offset_resolver_item("game_state_objects", 0, "object"));
            Program.game_state_resolver.Add(new offset_resolver_item("game_state_tags", 0, "sgat"));
            Program.game_state_resolver.Add(new offset_resolver_item("game_ending", 0, ""));
            Program.game_state_resolver.Add(new offset_resolver_item("game_engine", 0, ""));

            UpdateHookStatus("Step 5b: Translating addresses...");

            // Try linear mapping first (works on some XEMU versions)
            var host_base_executable_address = (long)Program.qmp.Translate(0x80000000) + 0x5C000;

            foreach (offset_resolver_item offsetResolverItem in Program.exec_resolver)
            {
                offsetResolverItem.address = host_base_executable_address + offsetResolverItem.offset;
            }

            // Test if linear mapping works by reading the tags address
            var test_tags_value = Program.memory.ReadUInt(Program.exec_resolver["tags"].address);
            var usedLinearMapping = true;

            // If linear mapping returns 0, try per-address translation (for non-linear page tables)
            if (test_tags_value == 0)
            {
                usedLinearMapping = false;
                UpdateHookStatus("Step 5b: Linear mapping failed, trying per-address translation...");

                // Clear any cached translations
                QmpProxy.ClearCaches();

                const ulong XBE_BASE = 0x8005C000;

                foreach (offset_resolver_item offsetResolverItem in Program.exec_resolver)
                {
                    try
                    {
                        ulong xbox_virtual_address = XBE_BASE + (ulong)offsetResolverItem.offset;
                        offsetResolverItem.address = (long)Program.qmp.Translate(xbox_virtual_address);
                    }
                    catch
                    {
                        // If per-address translation fails, keep the linear address
                    }
                }

                // Re-test with per-address translation
                test_tags_value = Program.memory.ReadUInt(Program.exec_resolver["tags"].address);
            }

            string translationMethod = usedLinearMapping ? "linear" : "per-address";
            long tagsAddr = Program.exec_resolver["tags"].address;
            UpdateHookStatus($"Step 5c: Using {translationMethod} mapping (tags@0x{tagsAddr:X}={test_tags_value:X})");

            var game_state_players_addr = Program.qmp.Translate(Program.memory.ReadUInt(Program.exec_resolver["players"].address));
            var game_state_objects_addr = Program.qmp.Translate(Program.memory.ReadUInt(Program.exec_resolver["objects"].address));
            var game_engine_addr = Program.qmp.Translate(Program.memory.ReadUInt(Program.exec_resolver["game_engine_globals"].address));
            var game_state_offset = Program.memory.ReadUInt(Program.exec_resolver["tags"].address);

            Console.WriteLine($"DEBUG: game_state_offset (tags value) = 0x{game_state_offset:X}");

            UpdateHookStatus($"Step 5d: Waiting for game to load... (tags=0x{game_state_offset:X})");

            int waitAttempts = 0;
            while (game_state_offset == 0)
            {
                System.Threading.Thread.Sleep(100);
                Application.DoEvents();
                game_state_offset = Program.memory.ReadUInt(Program.exec_resolver["tags"].address);
                waitAttempts++;
                if (waitAttempts % 50 == 0) // Update status every 5 seconds
                {
                    UpdateHookStatus($"Step 5d: Waiting... ({translationMethod}, tags@0x{tagsAddr:X}=0x{game_state_offset:X})");
                }
                if (waitAttempts > 600) // 60 second timeout
                {
                    UpdateHookStatus($"Timeout ({translationMethod})");
                    MessageBox.Show($"Timeout waiting for game to load.\n\n" +
                        $"Translation method: {translationMethod}\n" +
                        $"Tags address: 0x{tagsAddr:X}\n" +
                        $"Tags value: 0x{game_state_offset:X}\n\n" +
                        "Make sure Halo 2 is loaded to the main menu before clicking Launch.",
                        "Timeout", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
            }

            UpdateHookStatus("Step 5e: Finalizing game state addresses...");
            var game_state_tags_addr = Program.qmp.Translate(game_state_offset);

            Program.game_state_resolver["game_state_players"].address = (long) game_state_players_addr;
            Program.game_state_resolver["game_state_objects"].address = (long) game_state_objects_addr;
            Program.game_state_resolver["game_state_tags"].address = (long) game_state_tags_addr;
            Program.game_state_resolver["game_engine"].address = (long) game_engine_addr;
            Program.game_state_resolver["game_ending"].address = (long)game_state_players_addr - 0x1E8;

            // Add tabs only if they don't already exist
            if (!main_tab_control.TabPages.Contains(players_tab_page))
                main_tab_control.TabPages.Add(players_tab_page);
            if (!main_tab_control.TabPages.Contains(identity_tab_page))
                main_tab_control.TabPages.Add(identity_tab_page);
            if (!main_tab_control.TabPages.Contains(weapon_stats_tab))
                main_tab_control.TabPages.Add(weapon_stats_tab);
        }

        private void UpdateHookStatus(string status)
        {
            hook_status_label.Text = status;
            Application.DoEvents();
        }

        private void xemu_launch_button_Click(object sender, EventArgs e)
        {
            if (!string.IsNullOrEmpty(xemu_path_text_box.Text))
            {
                var xemu_path = FindFileInDirectory(xemu_path_text_box.Text, "xemu.exe");
                if (!string.IsNullOrEmpty(xemu_path))
                {
                    int port = int.Parse(xemu_port_text_box.Text);
                    try
                    {
                        UpdateHookStatus("Step 1: Launching XEMU...");

                        // Kill any existing XEMU processes first to avoid connecting to wrong instance
                        foreach (var proc in Process.GetProcessesByName("xemu"))
                        {
                            try
                            {
                                proc.Kill();
                                proc.WaitForExit(3000);
                            }
                            catch { /* Ignore errors killing old process */ }
                        }

                        // Get the directory where xemu.exe is located
                        string xemuDirectory = System.IO.Path.GetDirectoryName(xemu_path);
                        string qmpArgs = $"-qmp tcp:localhost:{port},server,nowait";

                        // Check if a snapshot is configured to load on startup
                        string snapshot = sftp_uploader.get_snapshot();
                        string snapshotArgs = string.IsNullOrWhiteSpace(snapshot) ? "" : $" -loadvm \"{snapshot}\"";

                        string fullCommand = $"\"{xemu_path}\" {qmpArgs}{snapshotArgs}";

                        // Use cmd.exe /c to ensure arguments are passed exactly as specified
                        ProcessStartInfo startInfo = new ProcessStartInfo
                        {
                            FileName = "cmd.exe",
                            Arguments = $"/c {fullCommand}",
                            WorkingDirectory = xemuDirectory,
                            UseShellExecute = false,
                            CreateNoWindow = true,
                        };
                        Process.Start(startInfo);

                        UpdateHookStatus("Step 2: Waiting for XEMU startup...");
                        System.Threading.Thread.Sleep(5000);

                        // Find the XEMU process after it starts
                        var xemuProcesses = Process.GetProcessesByName("xemu");
                        if (xemuProcesses.Length > 0)
                        {
                            xemu_proccess = xemuProcesses[0];
                        }
                        else
                        {
                            UpdateHookStatus("Error: XEMU process not found");
                            MessageBox.Show("XEMU was launched but process not found.\nTry clicking Hook Only instead.",
                                "XEMU Launch Issue", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                            return;
                        }

                        System.Threading.Thread.Sleep(2000);

                        // Validate that XEMU actually started
                        if (xemu_proccess == null || xemu_proccess.HasExited)
                        {
                            string exitInfo = xemu_proccess?.ExitCode.ToString() ?? "unknown";
                            UpdateHookStatus("Error: XEMU failed to start");
                            MessageBox.Show($"XEMU process failed to start or crashed immediately.\nExit code: {exitInfo}\n\nPlease check:\n- XEMU path is correct\n- XEMU is not already running\n- You have required permissions",
                                "XEMU Launch Failed", MessageBoxButtons.OK, MessageBoxIcon.Error);
                            return;
                        }

                        UpdateHookStatus("Step 3: Connecting to QMP...");
                        // QmpProxy constructor has built-in retry logic
                        Program.qmp = new QmpProxy(port);

                        UpdateHookStatus("Step 4: Attaching to process memory...");
                        Program.memory = new MemoryHandler(xemu_proccess);

                        UpdateHookStatus("Step 5: Resolving addresses...");
                        resolve_addresses();

                        UpdateHookStatus("Hooked successfully!");
                        is_valid = true;

                        // Dedi mode will be applied by the timer when game enters lobby state
                        // (writing at wrong game state can cause ghost player issues)

                        configuration_combo_box.Enabled = false;
                        settings_group_box.Enabled = false;
                        xemu_launch_button.Enabled = false;

                        UpdateHookStatus("Step 6: Starting WebSocket server...");
                        websocket_communicator.start(websocket_bind_text_box.Text, websocket_bind_port_text_box.Text);

                        UpdateHookStatus("Step 7: Starting UDP player data streamer...");
                        // Auto-start streamer with settings from Spectator Mode tab
                        string targetIp = spectator_ip_text_box.Text;
                        int streamerPort;
                        if (!int.TryParse(spectator_port_text_box.Text, out streamerPort))
                            streamerPort = 2222;
                        player_data_streamer.start_server(targetIp, streamerPort);

                        // Streamer always starts now (works locally even without listener)
                        spectator_start_button.Text = "Stop Streaming";
                        spectator_status_label.Text = $"Status: {player_data_streamer.get_connection_status()}";
                        spectator_ip_text_box.Enabled = false;
                        spectator_port_text_box.Enabled = false;

                        UpdateHookStatus("Ready - Hooked");
                    }
                    catch (Exception ex)
                    {
                        UpdateHookStatus($"Error: {ex.Message}");

                        // Provide detailed error information
                        string processStatus = "Unknown";
                        if (xemu_proccess != null)
                        {
                            processStatus = xemu_proccess.HasExited ? $"Exited (code: {xemu_proccess.ExitCode})" : "Still running";
                        }

                        string errorDetails = $"Hook failed: {ex.Message}\n\n" +
                            $"XEMU Status: {processStatus}\n" +
                            $"QMP Port: {port}\n\n" +
                            "Possible causes:\n" +
                            "- XEMU is still starting up (try again)\n" +
                            "- Another process is using port " + port + "\n" +
                            "- Firewall blocking connection\n" +
                            "- XEMU crashed during startup";

                        MessageBox.Show(errorDetails, "Error", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    }
                }
            }
        }

        private void dump_stats_to_binary_button_Click(object sender, EventArgs e)
        {
            var mem = Program.memory.ReadMemory(false, Program.exec_resolver["game_results_globals"].address, 0xDD8C);
            var mem2 = Program.memory.ReadMemory(false, Program.exec_resolver["game_results_globals_extra"].address,
                0x1980);

            IEnumerable<byte> rv = mem.Concat(mem2);
            File.WriteAllBytes("dump.bin", rv.ToArray());

        }

        private void disable_rendering_check_box_CheckedChanged(object sender, EventArgs e)
        {
            Program.memory.WriteBool(Program.exec_resolver["disable_rendering"].address,
                !disable_rendering_check_box.Checked, false);
        }

        private void profile_disabled_check_box_CheckedChanged(object sender, EventArgs e)
        {
            // Apply dedi mode immediately when checkbox is toggled (only if hooked AND in lobby)
            if (is_valid && Program.memory != null)
            {
                try
                {
                    var cycle = (life_cycle)Program.memory.ReadInt(Program.exec_resolver["life_cycle"].address);
                    if (cycle == life_cycle.in_lobby)
                    {
                        Program.memory.WriteBool(Program.exec_resolver["profile_enabled"].address,
                            !profile_disabled_check_box.Checked, false);
                    }
                    // If not in lobby, the timer will apply it when we return to lobby
                }
                catch { /* Ignore errors */ }
            }
        }

        private void configuration_save_button_Click(object sender, EventArgs e)
        {
            if (configuration_combo_box.SelectedIndex == -1)
            {
                configuration config = Program.configurations.add(instance_name_text_box.Text);
                config.set("instance_name", instance_name_text_box.Text);
                config.set("xemu_path", xemu_path_text_box.Text);
                config.set("dedi_mode", profile_disabled_check_box.Checked.ToString());
                config.set("xemu_port", xemu_port_text_box.Text);
                config.set("websocket_bind", websocket_bind_text_box.Text);
                config.set("websocket_port", websocket_bind_port_text_box.Text);
                config.save();


                configuration_combo_box.Items.Clear();
                foreach (configuration configuration in Program.configurations.AsList)
                {
                    configuration_combo_box.Items.Add(configuration.name);
                }

                for (var i = 0; i < configuration_combo_box.Items.Count; i++)
                {
                    if (configuration_combo_box.Items[i].ToString() == instance_name_text_box.Text)
                    {
                        configuration_combo_box.SelectedIndex = i;
                        break;
                    }
                }
            }
            else
            {
                configuration config = Program.configurations[(string) configuration_combo_box.SelectedItem];
                config.set("instance_name", instance_name_text_box.Text);
                config.set("xemu_path", xemu_path_text_box.Text);
                config.set("dedi_mode", profile_disabled_check_box.Checked.ToString());
                config.set("xemu_port", xemu_port_text_box.Text);
                config.set("websocket_bind", websocket_bind_text_box.Text);
                config.set("websocket_port", websocket_bind_port_text_box.Text);
                config.save();
            }
        }

        private void configuration_combo_box_SelectedIndexChanged(object sender, EventArgs e)
        {
            if (configuration_combo_box.SelectedIndex != -1)
            {
                configuration config = Program.configurations[(string) configuration_combo_box.SelectedItem];

                instance_name_text_box.Text = config.get("instance_name", "");
                xemu_path_text_box.Text = config.get("xemu_path", "");
                profile_disabled_check_box.Checked = config.get("dedi_mode", "True") == "True";
                xemu_port_text_box.Text = config.get("xemu_port", "4444");
                websocket_bind_text_box.Text = config.get("websocket_bind", "127.0.0.1");
                websocket_bind_port_text_box.Text = config.get("websocket_port", "3333");
            }
        }

        private void new_configuration_button_Click(object sender, EventArgs e)
        {
            configuration_combo_box.SelectedIndex = -1;
            instance_name_text_box.Text = "";
            xemu_path_text_box.Text = "";
            profile_disabled_check_box.Checked = true;
            xemu_port_text_box.Text = "4444";
        }

        private void Form1_FormClosing(object sender, FormClosingEventArgs e)
        {
            // Stop the player data streamer
            player_data_streamer.stop_server();

            // Stop the websocket server to release the port
            websocket_communicator.stop();

            if(xemu_proccess?.HasExited == false)
                xemu_proccess.Kill();
        }

        private void obs_connect_button_Click(object sender, EventArgs e)
        {

            if (!obs_communicator.connected)
            {
                obs_communicator.connect($"ws://{obs_host_text_box.Text}:{obs_port_text_box.Text}",
                    obs_password_text_box.Text);

                System.Threading.Thread.Sleep(200);

                obs_status_label.Text = obs_communicator.connected ? "Connected!" : "Failed to Connect!";

                obs_connect_button.Text = "Disconnect";

                for (var i = 0; i < obs_scene_link_table.Rows.Count; i++)
                {
                    ((DataGridViewComboBoxCell) obs_scene_link_table.Rows[i].Cells[0]).Items.Clear();
                    foreach (var sceneBasicInfo in obs_communicator.Scenes)
                    {
                        ((DataGridViewComboBoxCell) obs_scene_link_table.Rows[i].Cells[0]).Items.Add(
                            sceneBasicInfo.Name);
                    }
                }
            }
            else
            {
                obs_communicator.disconnect();

                obs_status_label.Text = "Disconnected";

                obs_connect_button.Text = "Connect";
            }
        }

        private void obs_scene_link_refresh_players_button_Click(object sender, EventArgs e)
        {
            for (var i = 0; i < obs_scene_link_table.Rows.Count; i++)
            {
                ((DataGridViewComboBoxCell) obs_scene_link_table.Rows[i].Cells[1]).Items.Clear();
                for (var j = 0; j < 16; j++)
                {
                    string player_name =
                        Program.memory.ReadStringUnicode(Program.exec_resolver["lobby_players"].address + (j * 0x10c),
                            16, false);

                    if (!string.IsNullOrEmpty(player_name))
                        ((DataGridViewComboBoxCell) obs_scene_link_table.Rows[i].Cells[1]).Items.Add(player_name);

                }
            }
        }

        private void websocket_bind_link_label_LinkClicked(object sender, LinkLabelLinkClickedEventArgs e)
        {
            Process.Start("https://networkengineering.stackexchange.com/a/59838");
        }

        private void spectator_start_button_Click(object sender, EventArgs e)
        {
            if (!player_data_streamer.is_running())
            {
                // Start the streamer with configured target IP and port
                string targetIp = spectator_ip_text_box.Text;
                int port;
                if (!int.TryParse(spectator_port_text_box.Text, out port))
                    port = 2222;

                player_data_streamer.start_server(targetIp, port);

                // Streamer always starts now (works locally even without listener)
                spectator_start_button.Text = "Stop Streaming";
                spectator_status_label.Text = $"Status: {player_data_streamer.get_connection_status()}";
                spectator_ip_text_box.Enabled = false;
                spectator_port_text_box.Enabled = false;
            }
            else
            {
                // Stop the streamer
                player_data_streamer.stop_server();
                spectator_start_button.Text = "Start Streaming";
                spectator_status_label.Text = "Status: Stopped";
                spectator_clients_label.Text = "Connected: No";
                spectator_ip_text_box.Enabled = true;
                spectator_port_text_box.Enabled = true;
            }
        }

        // Theme selection: 0 = Halo (default), 1 = Dark, 2 = Light
        private int currentTheme = 0;

        private void theme_toggle_button_Click(object sender, EventArgs e)
        {
            currentTheme = (currentTheme + 1) % 3;
            ApplyTheme();
        }

        private void ApplyTheme()
        {
            System.Drawing.Color backColor, foreColor, controlBackColor, gridBackColor, gridForeColor;
            System.Drawing.Color accentColor, buttonBackColor, buttonHoverColor, headerBackColor;

            switch (currentTheme)
            {
                case 0: // Halo Theme (Default) - Dark with teal/cyan accents
                    backColor = System.Drawing.Color.FromArgb(18, 22, 28);           // Deep space black
                    foreColor = System.Drawing.Color.FromArgb(220, 230, 240);        // Soft white
                    controlBackColor = System.Drawing.Color.FromArgb(28, 35, 45);    // Darker control bg
                    gridBackColor = System.Drawing.Color.FromArgb(22, 28, 38);       // Grid background
                    gridForeColor = System.Drawing.Color.FromArgb(200, 215, 225);    // Grid text
                    accentColor = System.Drawing.Color.FromArgb(0, 180, 216);        // Halo teal/cyan
                    buttonBackColor = System.Drawing.Color.FromArgb(0, 140, 168);    // Button teal
                    buttonHoverColor = System.Drawing.Color.FromArgb(0, 200, 230);   // Hover teal
                    headerBackColor = System.Drawing.Color.FromArgb(12, 16, 22);     // Header dark
                    theme_toggle_button.Text = "◆";
                    break;

                case 1: // Dark Theme
                    backColor = System.Drawing.Color.FromArgb(30, 30, 30);
                    foreColor = System.Drawing.Color.White;
                    controlBackColor = System.Drawing.Color.FromArgb(45, 45, 48);
                    gridBackColor = System.Drawing.Color.FromArgb(37, 37, 38);
                    gridForeColor = System.Drawing.Color.White;
                    accentColor = System.Drawing.Color.FromArgb(100, 100, 100);
                    buttonBackColor = System.Drawing.Color.FromArgb(60, 60, 65);
                    buttonHoverColor = System.Drawing.Color.FromArgb(80, 80, 85);
                    headerBackColor = System.Drawing.Color.FromArgb(25, 25, 25);
                    theme_toggle_button.Text = "☀";
                    break;

                default: // Light Theme
                    backColor = SystemColors.Control;
                    foreColor = SystemColors.ControlText;
                    controlBackColor = SystemColors.Window;
                    gridBackColor = SystemColors.Window;
                    gridForeColor = SystemColors.ControlText;
                    accentColor = System.Drawing.Color.FromArgb(0, 120, 215);
                    buttonBackColor = SystemColors.Control;
                    buttonHoverColor = SystemColors.ControlLight;
                    headerBackColor = SystemColors.Control;
                    theme_toggle_button.Text = "🌙";
                    break;
            }

            this.BackColor = backColor;
            this.ForeColor = foreColor;

            ApplyThemeToControls(this.Controls, backColor, foreColor, controlBackColor, gridBackColor, gridForeColor, accentColor, buttonBackColor, headerBackColor);
        }

        private void ApplyThemeToControls(System.Windows.Forms.Control.ControlCollection controls,
            System.Drawing.Color backColor, System.Drawing.Color foreColor, System.Drawing.Color controlBackColor,
            System.Drawing.Color gridBackColor, System.Drawing.Color gridForeColor,
            System.Drawing.Color accentColor, System.Drawing.Color buttonBackColor, System.Drawing.Color headerBackColor)
        {
            foreach (System.Windows.Forms.Control control in controls)
            {
                if (control is DataGridView dgv)
                {
                    dgv.BackgroundColor = gridBackColor;
                    dgv.ForeColor = gridForeColor;
                    dgv.DefaultCellStyle.BackColor = gridBackColor;
                    dgv.DefaultCellStyle.ForeColor = gridForeColor;
                    dgv.DefaultCellStyle.SelectionBackColor = accentColor;
                    dgv.DefaultCellStyle.SelectionForeColor = System.Drawing.Color.White;
                    dgv.ColumnHeadersDefaultCellStyle.BackColor = headerBackColor;
                    dgv.ColumnHeadersDefaultCellStyle.ForeColor = currentTheme == 0 ? accentColor : foreColor;
                    dgv.ColumnHeadersDefaultCellStyle.Font = new System.Drawing.Font("Segoe UI Semibold", 9F);
                    dgv.EnableHeadersVisualStyles = false;
                    dgv.GridColor = currentTheme == 0 ? System.Drawing.Color.FromArgb(40, 50, 65) : System.Drawing.Color.FromArgb(60, 60, 60);
                    dgv.BorderStyle = BorderStyle.None;
                }
                else if (control is System.Windows.Forms.TextBox tb)
                {
                    tb.BackColor = controlBackColor;
                    tb.ForeColor = foreColor;
                    tb.BorderStyle = BorderStyle.FixedSingle;
                }
                else if (control is ComboBox cb)
                {
                    cb.BackColor = controlBackColor;
                    cb.ForeColor = foreColor;
                    cb.FlatStyle = FlatStyle.Flat;
                }
                else if (control is RichTextBox rtb)
                {
                    rtb.BackColor = controlBackColor;
                    rtb.ForeColor = foreColor;
                    rtb.BorderStyle = BorderStyle.None;
                }
                else if (control is Button btn)
                {
                    if (btn != theme_toggle_button)
                    {
                        btn.BackColor = buttonBackColor;
                        btn.ForeColor = currentTheme == 0 ? System.Drawing.Color.White : foreColor;
                        btn.FlatStyle = FlatStyle.Flat;
                        btn.FlatAppearance.BorderColor = currentTheme == 0 ? accentColor : System.Drawing.Color.Gray;
                        btn.FlatAppearance.BorderSize = currentTheme == 0 ? 1 : 1;

                        // Special styling for launch button
                        if (btn == xemu_launch_button)
                        {
                            btn.BackColor = currentTheme == 0 ? System.Drawing.Color.FromArgb(0, 160, 190) : buttonBackColor;
                            btn.Font = new System.Drawing.Font("Segoe UI Semibold", 14F);
                        }
                    }
                }
                else if (control is TabControl tc)
                {
                    tc.BackColor = backColor;
                    tc.ForeColor = foreColor;
                }
                else if (control is TabPage tp)
                {
                    tp.BackColor = backColor;
                    tp.ForeColor = foreColor;
                }
                else if (control is GroupBox gb)
                {
                    gb.BackColor = backColor;
                    gb.ForeColor = currentTheme == 0 ? accentColor : foreColor;
                }
                else if (control is Panel pnl)
                {
                    pnl.BackColor = backColor;
                    pnl.ForeColor = foreColor;
                }
                else if (control is Label lbl)
                {
                    lbl.ForeColor = foreColor;
                }
                else if (control is CheckBox chk)
                {
                    chk.ForeColor = foreColor;
                }
                else if (control is LinkLabel ll)
                {
                    ll.LinkColor = accentColor;
                    ll.VisitedLinkColor = accentColor;
                }
                else if (control is StatusStrip ss)
                {
                    ss.BackColor = headerBackColor;
                    ss.ForeColor = foreColor;
                    foreach (ToolStripItem item in ss.Items)
                    {
                        item.ForeColor = currentTheme == 0 ? System.Drawing.Color.FromArgb(180, 200, 210) : foreColor;
                    }
                }

                if (control.HasChildren)
                {
                    ApplyThemeToControls(control.Controls, backColor, foreColor, controlBackColor, gridBackColor, gridForeColor, accentColor, buttonBackColor, headerBackColor);
                }
            }
        }
    }

    public class offset_resolver_item
    {
        public string name;
        public long offset;
        public string value;
        public long address;

        public offset_resolver_item(string name, long offset, string value)
        {
            this.name = name;
            this.offset = offset;
            this.value = value;
        }
    }
}
