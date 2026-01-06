using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Numerics;
using System.Text;
using System.Threading.Tasks;
using Newtonsoft.Json;
using WhatTheFuck.classes.websocket;
using WhatTheFuck.extensions;
using WhatTheFuck.objects;
using xemuh2stats;
using xemuh2stats.classes;
using xemuh2stats.enums;
using xemuh2stats.objects;

namespace WhatTheFuck.classes
{
    internal class websocket_message
    {
        public string message_type { get; set; }
        public Dictionary<string, string> arguments { get; set; }
    }

    internal class websocket_response<T>
    {
        public string message_type;
        public string response_type;
        public T response;

        public websocket_response(string message_type, string response_type, T response)
        {
            this.message_type = message_type;
            this.response_type = response_type;
            this.response = response;
        }
    }

    internal class websocket_response_error
    {
        public string message_type;
        public string error_message;

        public websocket_response_error(string message_type, string error_message)
        {
            this.message_type = message_type;
            this.error_message = error_message;
        }
    }

    internal static class websocket_message_handlers
    {
        public static string websocket_message_send_event(string game_event)
        {
            return JsonConvert.SerializeObject(new websocket_response<string>("game_event_push", "", game_event));
        }

        public static string websocket_message_send_kill(string killer, string killerTeam, string victim, string victimTeam, string weapon)
        {
            var killData = new Dictionary<string, string>
            {
                { "killer", killer },
                { "killer_team", killerTeam },
                { "victim", victim },
                { "victim_team", victimTeam },
                { "weapon", weapon }
            };
            return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, string>>("kill_feed_push", "", killData));
        }

        public static string websocket_message_get_variant_details(Dictionary<string, string> arguments)
        {
            return JsonConvert.SerializeObject(
                new websocket_response<s_variant_details>("get_variant_details", "", Program.variant_details_cache));
        }

        public static string websocket_message_get_team_scores(Dictionary<string, string> arguments)
        {
            int player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            var gameType = Program.variant_details_cache.game_type;

            // Dictionary to hold team scores: key = team index, value = score
            Dictionary<string, Dictionary<string, object>> teamScores = new Dictionary<string, Dictionary<string, object>>();

            // Initialize team scores
            for (int teamIndex = 0; teamIndex <= 8; teamIndex++)
            {
                teamScores[teamIndex.ToString()] = new Dictionary<string, object>
                {
                    { "score", 0 },
                    { "team_name", ((e_game_team)teamIndex).GetDisplayName() }
                };
            }

            // Sum up scores by team based on game type
            for (int i = 0; i < player_count; i++)
            {
                real_time_player_stats player = real_time_player_stats.get(i);
                string teamKey = ((int)player.player.team_index).ToString();

                if (!teamScores.ContainsKey(teamKey))
                    continue;

                int currentScore = (int)teamScores[teamKey]["score"];

                switch (gameType)
                {
                    case game_type.slayer:
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.kills;
                        break;
                    case game_type.capture_the_flag:
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.ctf_scores;
                        break;
                    case game_type.assault:
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.assault_score;
                        break;
                    case game_type.oddball:
                        teamScores[teamKey]["score"] = currentScore + (int)player.game_stats.oddball_score;
                        break;
                    case game_type.king_of_the_hill:
                        // KOTH doesn't have a direct team time stat, use kills as king
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.koth_kills_as_king;
                        break;
                    case game_type.territories:
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.territories_taken;
                        break;
                    case game_type.juggernaut:
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.juggernaut_time;
                        break;
                    default:
                        // Default to kills
                        teamScores[teamKey]["score"] = currentScore + player.game_stats.kills;
                        break;
                }
            }

            // Filter out teams with no players (score still 0 and no one on team)
            var activeTeams = new Dictionary<string, Dictionary<string, object>>();
            for (int i = 0; i < player_count; i++)
            {
                real_time_player_stats player = real_time_player_stats.get(i);
                string teamKey = ((int)player.player.team_index).ToString();
                if (teamScores.ContainsKey(teamKey) && !activeTeams.ContainsKey(teamKey))
                {
                    activeTeams[teamKey] = teamScores[teamKey];
                }
            }

            // Add game type info to response
            var response = new Dictionary<string, object>
            {
                { "game_type", gameType.ToString() },
                { "game_type_display", gameType.GetDisplayName() },
                { "teams", activeTeams }
            };

            return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, object>>("get_team_scores", "", response));
        }

        public static string websocket_message_get_team_scoreboard(Dictionary<string, string> arguments)
        {
            if (!arguments.ContainsKey("team"))
                return JsonConvert.SerializeObject(new websocket_response_error("get_team_scoreboard", "A team index was not provided for the request"));

            int targetTeam;
            if (!int.TryParse(arguments["team"], out targetTeam) || targetTeam < 0 || targetTeam > 8)
                return JsonConvert.SerializeObject(new websocket_response_error("get_team_scoreboard", "Invalid team index. Must be 0-8."));

            int player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            var gameType = Program.variant_details_cache.game_type;

            // Calculate team score
            int teamScore = 0;
            List<Dictionary<string, object>> players = new List<Dictionary<string, object>>();

            for (int i = 0; i < player_count; i++)
            {
                real_time_player_stats real_player = real_time_player_stats.get(i);
                int playerTeam = (int)real_player.player.team_index;

                // Only include players on the target team
                if (playerTeam != targetTeam)
                    continue;

                s_game_state_player state_player = game_state_player.get(i);

                // Add to team score based on game type
                switch (gameType)
                {
                    case game_type.slayer:
                        teamScore += real_player.game_stats.kills;
                        break;
                    case game_type.capture_the_flag:
                        teamScore += real_player.game_stats.ctf_scores;
                        break;
                    case game_type.assault:
                        teamScore += real_player.game_stats.assault_score;
                        break;
                    case game_type.oddball:
                        teamScore += (int)real_player.game_stats.oddball_score;
                        break;
                    case game_type.king_of_the_hill:
                        teamScore += real_player.game_stats.koth_kills_as_king;
                        break;
                    case game_type.territories:
                        teamScore += real_player.game_stats.territories_taken;
                        break;
                    case game_type.juggernaut:
                        teamScore += real_player.game_stats.juggernaut_time;
                        break;
                    default:
                        teamScore += real_player.game_stats.kills;
                        break;
                }

                // Build player data
                Dictionary<string, object> player_data = new Dictionary<string, object>();
                player_data.Add("name", real_player.GetPlayerName());
                player_data.Add("kills", real_player.game_stats.kills);
                player_data.Add("deaths", real_player.game_stats.deaths);
                player_data.Add("assists", real_player.game_stats.assists);
                player_data.Add("is_dead", state_player.unit_index == uint.MaxValue);
                player_data.Add("respawn_timer", state_player.unit_index == uint.MaxValue ? state_player.field_160 : 0);

                // Emblem info
                int emblemFg = (int)real_player.player.profile_traits.profile.emblem_info.foreground_emblem;
                int emblemBg = (int)real_player.player.profile_traits.profile.emblem_info.background_emblem;
                int primaryCol = (int)real_player.player.profile_traits.profile.primary_color;
                int secondaryCol = (int)real_player.player.profile_traits.profile.secondary_color;
                int tertiaryCol = (int)real_player.player.profile_traits.profile.tertiary_color;
                int quaternaryCol = (int)real_player.player.profile_traits.profile.quaternary_color;

                player_data.Add("emblem_foreground", emblemFg);
                player_data.Add("emblem_background", emblemBg);
                player_data.Add("primary_color", primaryCol);
                player_data.Add("secondary_color", secondaryCol);
                player_data.Add("tertiary_color", tertiaryCol);
                player_data.Add("quaternary_color", quaternaryCol);
                player_data.Add("emblem_url", $"http://104.207.143.249:3001/P{primaryCol}-S{secondaryCol}-EP{tertiaryCol}-ES{quaternaryCol}-EF{emblemFg}-EB{emblemBg}-ET0.png");

                // Current weapon
                if (state_player.unit_index != uint.MaxValue)
                {
                    player_data.Add("current_weapon", game_state_object.unit_object_get_weapon_type(state_player.unit_index).GetDisplayName());
                }
                else
                {
                    player_data.Add("current_weapon", "None");
                }

                // Game mode specific stats
                player_data.Add("ctf_scores", real_player.game_stats.ctf_scores);
                player_data.Add("ctf_flag_steals", real_player.game_stats.ctf_flag_steals);
                player_data.Add("ctf_flag_saves", real_player.game_stats.ctf_flag_saves);
                player_data.Add("assault_score", real_player.game_stats.assault_score);
                player_data.Add("oddball_score", real_player.game_stats.oddball_score);
                player_data.Add("koth_kills_as_king", real_player.game_stats.koth_kills_as_king);
                player_data.Add("territories_taken", real_player.game_stats.territories_taken);

                players.Add(player_data);
            }

            // Sort players by kills descending
            players.Sort((a, b) => ((int)b["kills"]).CompareTo((int)a["kills"]));

            var response = new Dictionary<string, object>
            {
                { "team_index", targetTeam },
                { "team_name", ((e_game_team)targetTeam).GetDisplayName() },
                { "team_score", teamScore },
                { "game_type", gameType.ToString() },
                { "game_type_display", gameType.GetDisplayName() },
                { "players", players }
            };

            return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, object>>("get_team_scoreboard", "", response));
        }

        public static string websocket_message_get_netgame_items(Dictionary<string, string> arguments)
        {
            var result = net_game_equipment.get_useful_net_game_items();
            return JsonConvert.SerializeObject(new websocket_response<List<net_game_equipment_storage>>("get_netgame_items", "", result));
        }
        public static string websocket_message_get_player_weapon(Dictionary<string, string> arguments)
        {
            if (!arguments.ContainsKey("player"))
                return JsonConvert.SerializeObject(new websocket_response_error("get_player", "A player name was not provided for the request"));

            int player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            
            s_game_state_player player = new s_game_state_player();
            int player_index = -1;

            for (int i = 0; i < player_count; i++)
            {
                real_time_player_stats _player = real_time_player_stats.get(i);
                if (_player.GetPlayerName() == arguments["player"])
                {
                    player_index = i;
                    break;
                }
            }
            for (int i = 0; i < player_count; i++)
            {
                s_game_state_player _player = game_state_player.get(i);
                if (game_state_player.name(i) == arguments["player"])
                {
                    player = _player;
                    break;
                }
            }

            if (player.Equals(new s_game_state_player()))
                return JsonConvert.SerializeObject(new websocket_response_error("get_player", $"player: {arguments["player"]} could not be found"));

            Dictionary<string, weapon_stat.s_weapon_stat> result = new Dictionary<string, weapon_stat.s_weapon_stat>();

            var weapon = game_state_object.unit_object_get_weapon_type(player.unit_index);
            var stat = weapon_stat.get_weapon_stats(player_index, weapon_stat.damage_reporting_type_to_results_index(weapon));

            result.Add(weapon.GetDisplayName(), stat);

            return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, weapon_stat.s_weapon_stat>>("get_player_weapon", "", result));
        }

        public static string websocket_message_get_life_cycle(Dictionary<string, string> arguments)
        {
            var cycle = (life_cycle)Program.memory.ReadInt(Program.exec_resolver["life_cycle"].address);
            Dictionary<string, string> result = new Dictionary<string, string>();
            result.Add("life_cycle", cycle.ToString());
            return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, string>>("get_life_cycle", "", result));
        }
        
        public static string websocket_message_get_player(Dictionary<string, string> arguments)
        {
            if (!arguments.ContainsKey("type"))
                return JsonConvert.SerializeObject(new websocket_response_error("get_player", "A type was not provided for the request"));

            if (!arguments.ContainsKey("player"))
                return JsonConvert.SerializeObject(new websocket_response_error("get_player", "A player name was not provided for the request"));

            int player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
            real_time_player_stats player = null;

            for (int i = 0; i < player_count; i++)
            {
                real_time_player_stats _player = real_time_player_stats.get(i);
                if (_player.GetPlayerName() == arguments["player"])
                {
                    player = _player;
                    break;
                }
            }

            if (player == null)
                return JsonConvert.SerializeObject(new websocket_response_error("get_player", $"player: {arguments["player"]} could not be found"));

            switch (arguments["type"])
            {
                case "full":
                {
                    Dictionary<string, real_time_player_stats> result = new Dictionary<string, real_time_player_stats>();
                    result.Add(player.GetPlayerName(), player);
                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, real_time_player_stats>>("get_player", arguments["type"], result));
                }
                case "game_stats":
                {
                    Dictionary<string, s_game_stats> result = new Dictionary<string, s_game_stats>();
                    result.Add(player.GetPlayerName(), player.game_stats);
                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, s_game_stats>>("get_player", arguments["type"], result));
                }
                case "medals":
                {
                    Dictionary<string, s_medal_stats> result = new Dictionary<string, s_medal_stats>();
                    result.Add(player.GetPlayerName(), player.medal_stats);
                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, s_medal_stats>>("get_player", arguments["type"], result));
                }
                case "weapons":
                {
                    Dictionary<string, Dictionary<string, weapon_stat.s_weapon_stat>> result = new Dictionary<string, Dictionary<string, weapon_stat.s_weapon_stat>>();
                    result.Add(player.GetPlayerName(), player.weapon_stats);
                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, Dictionary<string, weapon_stat.s_weapon_stat>>>("get_player", arguments["type"], result));
                }
                case "location":
                {
                    for (int i = 0; i < player_count; i++)
                    {
                        s_game_state_player _player = game_state_player.get(i);
                        if (game_state_player.name(i) == arguments["player"])
                        {
                            Dictionary<string, Vector3> result = new Dictionary<string, Vector3>();
                            result.Add(arguments["player"], game_state_object.get_object_position(_player.unit_index));
                            return JsonConvert.SerializeObject(
                                new websocket_response<Dictionary<string, Vector3>>("get_player", arguments["type"],
                                    result));
                        }
                    }
                    return JsonConvert.SerializeObject(new websocket_response_error("get_player", "Player position couldn't be found"));
                }
                default:
                    return JsonConvert.SerializeObject(new websocket_response_error("get_player", "A invalid type was provided for the request"));
            }
        }

        public static string websocket_message_get_players(Dictionary<string, string> arguments)
        {
            if (!arguments.ContainsKey("type"))
                return JsonConvert.SerializeObject(new websocket_response_error("get_players", "A type was not provided for the request"));

            int player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);

            switch (arguments["type"])
            {
                case "full":
                {
                    Dictionary<string, real_time_player_stats> players =
                        new Dictionary<string, real_time_player_stats>();

                    for (int i = 0; i < player_count; i++)
                    {
                        real_time_player_stats player_ = real_time_player_stats.get(i);
                        players.Add(player_.GetPlayerName(), player_);
                    }

                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, real_time_player_stats>>("get_players", arguments["type"], players));
                    }

                case "game_stats":
                {
                    Dictionary<string, s_game_stats> players = new Dictionary<string, s_game_stats>();
                    for (int i = 0; i < player_count; i++)
                    {
                        real_time_player_stats player_ = real_time_player_stats.get(i);
                        players.Add(player_.GetPlayerName(), player_.game_stats);
                    }

                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, s_game_stats>>("get_players", arguments["type"], players));
                }

                case "properties":
                {
                    Dictionary<string, s_player_properties> players = new Dictionary<string, s_player_properties>();

                    for (int i = 0; i < player_count; i++)
                    {
                        real_time_player_stats player_ = real_time_player_stats.get(i);
                        players.Add(player_.GetPlayerName(), player_.player);
                    }

                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, s_player_properties>>("get_players", arguments["type"], players));
                }

                case "medals":
                {
                    Dictionary<string, s_medal_stats> players = new Dictionary<string, s_medal_stats>();

                    for (int i = 0; i < player_count; i++)
                    {
                        real_time_player_stats player_ = real_time_player_stats.get(i);
                        players.Add(player_.GetPlayerName(), player_.medal_stats);
                    }

                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, s_medal_stats>>("get_players", arguments["type"], players));
                }
                case "weapons":
                {
                    Dictionary<string, Dictionary<string, weapon_stat.s_weapon_stat>> players = new Dictionary<string, Dictionary<string, weapon_stat.s_weapon_stat>>();

                    for (int i = 0; i < player_count; i++)
                    {
                        real_time_player_stats player_ = real_time_player_stats.get(i);
                        players.Add(player_.GetPlayerName(), player_.weapon_stats);
                    }

                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, Dictionary<string, weapon_stat.s_weapon_stat>>>("get_players", arguments["type"], players));
                }
                case "location":
                {
                    Dictionary<string, Dictionary<string, object>> result = new Dictionary<string, Dictionary<string, object>>();
                    for (int i = 0; i < player_count; i++)
                    {
                        s_game_state_player _player = game_state_player.get(i);
                        real_time_player_stats real_player = real_time_player_stats.get(i);
                        Vector3 position = game_state_object.get_object_position(_player.unit_index);
                        float facingYaw = game_state_object.get_object_facing_yaw(_player.unit_index);

                        Dictionary<string, object> playerData = new Dictionary<string, object>();
                        playerData.Add("X", position.X);
                        playerData.Add("Y", position.Y);
                        playerData.Add("Z", position.Z);
                        playerData.Add("facing", facingYaw);
                        playerData.Add("team", real_player.player.team_index.ToString());
                        playerData.Add("player_index", i);

                        result.Add(game_state_player.name(i), playerData);
                    }
                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, Dictionary<string, object>>>("get_players", arguments["type"], result));
                }
                case "scoreboard":
                {
                    // key: player_name, value: (key: property_name value: property_value)
                    Dictionary<string, Dictionary<string, string>> result =
                        new Dictionary<string, Dictionary<string, string>>();
                    for (int i = 0; i < player_count; i++)
                    {
                        real_time_player_stats real_player = real_time_player_stats.get(i);

                        for (int j = 0; j < player_count; j++)
                        {
                            s_game_state_player state_player = game_state_player.get(i);
                            if (real_player.GetPlayerName() == state_player.GetPlayerName())
                            {
                                int emblem_foreground = (int)real_player.player.profile_traits.profile.emblem_info.foreground_emblem;
                                int emblem_background = (int)real_player.player.profile_traits.profile.emblem_info.background_emblem;
                                int primary_color = (int)real_player.player.profile_traits.profile.primary_color;
                                int secondary_color = (int)real_player.player.profile_traits.profile.secondary_color;
                                int tertiary_color = (int)real_player.player.profile_traits.profile.tertiary_color;
                                int quaternary_color = (int)real_player.player.profile_traits.profile.quaternary_color;
                                Dictionary<string, string> player_properties = new Dictionary<string, string>();
                                player_properties.Add("team", real_player.player.team_index.ToString());
                                player_properties.Add("emblem_foreground", emblem_foreground.ToString());
                                player_properties.Add("emblem_background", emblem_background.ToString());
                                player_properties.Add("primary_color", primary_color.ToString());
                                player_properties.Add("secondary_color", secondary_color.ToString());
                                player_properties.Add("tertiary_color", tertiary_color.ToString());
                                player_properties.Add("quaternary_color", quaternary_color.ToString());
                                player_properties.Add("kills", real_player.game_stats.kills.ToString());
                                player_properties.Add("deaths", real_player.game_stats.deaths.ToString());
                                player_properties.Add("assists", real_player.game_stats.assists.ToString());
                                player_properties.Add("is_dead", (state_player.unit_index == uint.MaxValue) ? "True" : "False");
                                player_properties.Add("respawn_timer", (state_player.unit_index == uint.MaxValue) ? state_player.field_160.ToString() : "0");
                                if (state_player.unit_index != uint.MaxValue)
                                {
                                    player_properties.Add("current_weapon",
                                        game_state_object.unit_object_get_weapon_type(state_player.unit_index)
                                            .GetDisplayName());
                                }
                                else
                                {
                                    player_properties.Add("current_weapon", "None");
                                }
                                result.Add(real_player.GetPlayerName(), player_properties);
                                break;
                            }
                        }
                    }

                    return JsonConvert.SerializeObject(new websocket_response<Dictionary<string, Dictionary<string, string>>>("get_players", arguments["type"], result));
                }
                default:
                    return JsonConvert.SerializeObject(new websocket_response_error("get_players", "A invalid type was provided for the request"));
            }
        }
    }


    public static class websocket_communicator
    {
        private static websocket_server _server;

        private static void server_message_received(object sender, OnMessageReceivedHandler args)
        {
            string message_json = args.GetMessage();
            websocket_client client = args.GetClient();
            if (!string.IsNullOrEmpty(message_json))
            {
                websocket_message message;
                try
                {
                    message = JsonConvert.DeserializeObject<websocket_message>(message_json);
                }
                catch
                {
                    _server.SendMessage(client, JsonConvert.SerializeObject(new websocket_response_error("error", "the sent json message was malformed")));
                    return;
                }

                switch (message.message_type)
                {
                    case "get_players":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_players(message.arguments));
                        break;
                    case "get_player":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_player(message.arguments));
                        break;
                    case "get_player_weapon":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_player_weapon(message.arguments));
                        break;
                    case "get_life_cycle":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_life_cycle(message.arguments));
                        break;
                    case "get_netgame_items":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_netgame_items(message.arguments));
                        break;
                    case "get_variant_details":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_variant_details(message.arguments));
                        break;
                    case "get_team_scores":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_team_scores(message.arguments));
                        break;
                    case "get_team_scoreboard":
                        _server.SendMessage(client, websocket_message_handlers.websocket_message_get_team_scoreboard(message.arguments));
                        break;
                    case "feature_enable":
                        client[message.arguments["feature"]] = true;
                        break;
                }
            }
        }

        public static void start(string ip, string port)
        {
            // Stop existing server if running
            if (_server != null)
            {
                try
                {
                    _server.Stop();
                }
                catch { }
                _server = null;
            }

            try
            {
                _server = new websocket_server(new IPEndPoint(IPAddress.Parse(ip), int.Parse(port)));
                _server.OnMessageReceived += server_message_received;
                _server.OnClientConnected += _server_OnClientConnected;
                _server.OnClientDisconnected += _server_OnClientDisconnected;
                _server.OnSendMessage += _server_OnSendMessage;
                game_event_monitor.add_event_callbaack(_server_on_game_event_update);
                game_event_monitor.add_raw_event_callback(_server_on_raw_game_event);
            }
            catch (System.Net.Sockets.SocketException ex)
            {
                throw new Exception($"WebSocket server failed to start on port {port}.\n\nThe port may be in use by another application or a previous instance.\n\nTry closing any other HaloCaster instances, or wait a few seconds and try again.\n\nOriginal error: {ex.Message}");
            }
        }

        public static void _server_on_game_event_update(string game_event)
        {
            foreach (var websocketClient in _server._clients.Where(websocketClient => websocketClient["events_push"]))
            {
                _server.SendMessage(websocketClient, websocket_message_handlers.websocket_message_send_event(game_event));
            }
        }

        public static void _server_on_raw_game_event(s_game_result_event game_event)
        {
            // Only process kill events for the kill feed
            if (game_event.type != e_game_results_event_type._game_results_event_type_kill)
                return;

            string killer = real_time_player_stats.GetPlayerNameExplicit(game_event.source_player_index);
            string victim = real_time_player_stats.GetPlayerNameExplicit(game_event.effected_player_index);
            string weapon = game_event.data.kill_event.statistic_index.ToString();

            // Get team info for both players
            string killerTeam = "";
            string victimTeam = "";
            try
            {
                var killerPlayer = real_time_player_stats.get(game_event.source_player_index);
                var victimPlayer = real_time_player_stats.get(game_event.effected_player_index);
                killerTeam = killerPlayer.player.team_index.ToString();
                victimTeam = victimPlayer.player.team_index.ToString();
            }
            catch { }

            foreach (var websocketClient in _server._clients.Where(websocketClient => websocketClient["kills_push"]))
            {
                _server.SendMessage(websocketClient, websocket_message_handlers.websocket_message_send_kill(killer, killerTeam, victim, victimTeam, weapon));
            }

            // Push kill to VPS for remote viewers
            sftp_uploader.push_kill_to_vps(killer, killerTeam, victim, victimTeam, weapon);
        }

        private static void _server_OnSendMessage(object sender, OnSendMessageHandler e)
        {
        }

        private static void _server_OnClientDisconnected(object sender, OnClientDisconnectedHandler e)
        {
        }

        private static void _server_OnClientConnected(object sender, OnClientConnectedHandler e)
        {
        }

        public static void stop()
        {
            if (_server != null)
            {
                try
                {
                    _server.Stop();
                }
                catch { }
                _server = null;
            }
        }

        /// <summary>
        /// Push scoreboard data to VPS for remote viewers (no direct WebSocket needed)
        /// </summary>
        public static void push_scoreboard_to_vps()
        {
            try
            {
                int player_count = Program.memory.ReadInt(Program.game_state_resolver["game_state_players"].address + 0x3C);
                if (player_count <= 0) return;

                var gameType = Program.variant_details_cache.game_type;
                string mapName = Program.variant_details_cache.map_name ?? "";

                // Check if FFA by counting unique teams
                HashSet<int> uniqueTeams = new HashSet<int>();
                for (int i = 0; i < player_count; i++)
                {
                    try
                    {
                        var player = real_time_player_stats.get(i);
                        string name = player.GetPlayerName();
                        if (!string.IsNullOrWhiteSpace(name))
                            uniqueTeams.Add((int)player.player.team_index);
                    }
                    catch { }
                }

                bool isFFA = uniqueTeams.Count > 2;

                if (isFFA)
                {
                    // FFA mode: all players in one list with individual colors
                    var allPlayers = build_ffa_data(player_count, gameType);
                    var emptyTeam = new Dictionary<string, object>
                    {
                        { "team_index", -1 },
                        { "team_name", "" },
                        { "team_score", 0 },
                        { "players", new List<Dictionary<string, object>>() }
                    };
                    sftp_uploader.push_scoreboard_to_vps(allPlayers, emptyTeam, gameType.ToString() + "_FFA", mapName);
                }
                else
                {
                    // Team mode: red vs blue
                    var redTeam = build_team_data(0, player_count, gameType);
                    var blueTeam = build_team_data(1, player_count, gameType);
                    sftp_uploader.push_scoreboard_to_vps(redTeam, blueTeam, gameType.ToString(), mapName);
                }
            }
            catch
            {
                // Silently ignore - game may not be running
            }
        }

        private static Dictionary<string, object> build_ffa_data(int player_count, game_type gameType)
        {
            List<Dictionary<string, object>> players = new List<Dictionary<string, object>>();

            for (int i = 0; i < player_count; i++)
            {
                try
                {
                    real_time_player_stats real_player = real_time_player_stats.get(i);
                    string playerName = real_player.GetPlayerName();
                    if (string.IsNullOrWhiteSpace(playerName))
                        continue;

                    s_game_state_player state_player = game_state_player.get(i);

                    var player_data = new Dictionary<string, object>();
                    player_data["name"] = playerName;
                    player_data["kills"] = real_player.game_stats.kills;
                    player_data["deaths"] = real_player.game_stats.deaths;
                    player_data["assists"] = real_player.game_stats.assists;
                    player_data["is_dead"] = state_player.unit_index == uint.MaxValue;

                    // Player color for FFA
                    int playerColor = (int)real_player.player.profile_traits.profile.primary_color;
                    player_data["player_color"] = playerColor;

                    // Emblem
                    int emblemFg = (int)real_player.player.profile_traits.profile.emblem_info.foreground_emblem;
                    int emblemBg = (int)real_player.player.profile_traits.profile.emblem_info.background_emblem;
                    int primaryCol = (int)real_player.player.profile_traits.profile.primary_color;
                    int secondaryCol = (int)real_player.player.profile_traits.profile.secondary_color;
                    int tertiaryCol = (int)real_player.player.profile_traits.profile.tertiary_color;
                    int quaternaryCol = (int)real_player.player.profile_traits.profile.quaternary_color;
                    player_data["emblem_url"] = $"http://104.207.143.249:3001/P{primaryCol}-S{secondaryCol}-EP{tertiaryCol}-ES{quaternaryCol}-EF{emblemFg}-EB{emblemBg}-ET0.png";

                    // Weapon
                    if (state_player.unit_index != uint.MaxValue)
                        player_data["current_weapon"] = game_state_object.unit_object_get_weapon_type(state_player.unit_index).GetDisplayName();
                    else
                        player_data["current_weapon"] = "None";

                    // Objective stats
                    player_data["ctf_scores"] = real_player.game_stats.ctf_scores;
                    player_data["assault_score"] = real_player.game_stats.assault_score;
                    player_data["oddball_score"] = real_player.game_stats.oddball_score;
                    player_data["koth_time"] = real_player.game_stats.koth_kills_as_king;
                    player_data["territories_taken"] = real_player.game_stats.territories_taken;
                    player_data["juggernaut_time"] = real_player.game_stats.juggernaut_time;

                    players.Add(player_data);
                }
                catch { }
            }

            // Sort by kills descending for FFA
            players.Sort((a, b) => ((int)b["kills"]).CompareTo((int)a["kills"]));

            return new Dictionary<string, object>
            {
                { "team_index", -1 },
                { "team_name", "FFA" },
                { "team_score", 0 },
                { "is_ffa", true },
                { "players", players }
            };
        }

        private static Dictionary<string, object> build_team_data(int targetTeam, int player_count, game_type gameType)
        {
            int teamScore = 0;
            List<Dictionary<string, object>> players = new List<Dictionary<string, object>>();

            for (int i = 0; i < player_count; i++)
            {
                try
                {
                    real_time_player_stats real_player = real_time_player_stats.get(i);

                    // Skip players with empty names (invalid/uninitialized slots)
                    string playerName = real_player.GetPlayerName();
                    if (string.IsNullOrWhiteSpace(playerName))
                        continue;

                    int playerTeam = (int)real_player.player.team_index;

                    if (playerTeam != targetTeam) continue;

                    s_game_state_player state_player = game_state_player.get(i);

                    // Add to team score
                    switch (gameType)
                    {
                        case game_type.slayer:
                            teamScore += real_player.game_stats.kills;
                            break;
                        case game_type.capture_the_flag:
                            teamScore += real_player.game_stats.ctf_scores;
                            break;
                        case game_type.assault:
                            teamScore += real_player.game_stats.assault_score;
                            break;
                        case game_type.oddball:
                            teamScore += (int)real_player.game_stats.oddball_score;
                            break;
                        case game_type.king_of_the_hill:
                            teamScore += real_player.game_stats.koth_kills_as_king;
                            break;
                        case game_type.territories:
                            teamScore += real_player.game_stats.territories_taken;
                            break;
                        case game_type.juggernaut:
                            teamScore += real_player.game_stats.juggernaut_time;
                            break;
                        default:
                            teamScore += real_player.game_stats.kills;
                            break;
                    }

                    var player_data = new Dictionary<string, object>();
                    player_data["name"] = playerName;
                    player_data["kills"] = real_player.game_stats.kills;
                    player_data["deaths"] = real_player.game_stats.deaths;
                    player_data["assists"] = real_player.game_stats.assists;
                    player_data["is_dead"] = state_player.unit_index == uint.MaxValue;

                    // Emblem
                    int emblemFg = (int)real_player.player.profile_traits.profile.emblem_info.foreground_emblem;
                    int emblemBg = (int)real_player.player.profile_traits.profile.emblem_info.background_emblem;
                    int primaryCol = (int)real_player.player.profile_traits.profile.primary_color;
                    int secondaryCol = (int)real_player.player.profile_traits.profile.secondary_color;
                    int tertiaryCol = (int)real_player.player.profile_traits.profile.tertiary_color;
                    int quaternaryCol = (int)real_player.player.profile_traits.profile.quaternary_color;
                    player_data["emblem_url"] = $"http://104.207.143.249:3001/P{primaryCol}-S{secondaryCol}-EP{tertiaryCol}-ES{quaternaryCol}-EF{emblemFg}-EB{emblemBg}-ET0.png";

                    // Weapon
                    if (state_player.unit_index != uint.MaxValue)
                        player_data["current_weapon"] = game_state_object.unit_object_get_weapon_type(state_player.unit_index).GetDisplayName();
                    else
                        player_data["current_weapon"] = "None";

                    // Objective stats
                    player_data["ctf_scores"] = real_player.game_stats.ctf_scores;
                    player_data["assault_score"] = real_player.game_stats.assault_score;
                    player_data["oddball_score"] = real_player.game_stats.oddball_score;
                    player_data["koth_time"] = real_player.game_stats.koth_kills_as_king;
                    player_data["territories_taken"] = real_player.game_stats.territories_taken;
                    player_data["juggernaut_time"] = real_player.game_stats.juggernaut_time;

                    players.Add(player_data);
                }
                catch { }
            }

            players.Sort((a, b) => ((int)b["kills"]).CompareTo((int)a["kills"]));

            return new Dictionary<string, object>
            {
                { "team_index", targetTeam },
                { "team_name", ((e_game_team)targetTeam).GetDisplayName() },
                { "team_score", teamScore },
                { "players", players }
            };
        }
    }
}
