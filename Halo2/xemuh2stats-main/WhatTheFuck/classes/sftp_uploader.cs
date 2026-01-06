using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Threading.Tasks;
using Renci.SshNet;
using WhatTheFuck.classes;

namespace xemuh2stats.classes
{
    public static class sftp_uploader
    {
        // Configuration keys
        private const string CONFIG_NAME = "config";
        private const string KEY_ENABLED = "enabled";
        private const string KEY_HOST = "host";
        private const string KEY_PORT = "port";
        private const string KEY_USERNAME = "username";
        private const string KEY_PASSWORD = "password";
        private const string KEY_PUBLIC_PATH = "public_path";
        private const string KEY_PRIVATE_PATH = "private_path";
        private const string KEY_THEATER_PATH = "theater_path";
        private const string KEY_WEBHOOK_URL = "webhook_url";
        private const string KEY_SNAPSHOT = "snapshot";
        private const string KEY_OVERLAY_HOST = "overlay_host";
        private const string KEY_OVERLAY_PORT = "overlay_port";
        private const string KEY_VPS_HOST = "vps_host";
        private const string KEY_VPS_PORT = "vps_port";

        private static configuration_collection _configs;
        private static readonly HttpClient _httpClient = new HttpClient();
        private static string _currentPublicIp = "127.0.0.1";

        // Rate limiting for scoreboard pushes
        private static DateTime _lastScoreboardPush = DateTime.MinValue;
        private static readonly TimeSpan _scoreboardPushInterval = TimeSpan.FromMilliseconds(100); // 10Hz max
        private static DateTime _lastScoreboardError = DateTime.MinValue;
        private static int _scoreboardErrorCount = 0;

        static sftp_uploader()
        {
            // Set reasonable timeout to prevent request pile-up
            _httpClient.Timeout = TimeSpan.FromSeconds(5);
        }

        /// <summary>
        /// Gets the server's public IP from ifconfig.me
        /// </summary>
        private static string get_public_ip()
        {
            try
            {
                using (var client = new System.Net.WebClient())
                {
                    string ip = client.DownloadString("https://ifconfig.me/ip").Trim();
                    Console.WriteLine($"Detected public IP: {ip}");
                    return ip;
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Failed to detect public IP: {ex.Message}");
                return "127.0.0.1";
            }
        }

        public static void initialize(configuration_collection configs)
        {
            _configs = configs;

            // Create default config if it doesn't exist
            if (_configs[CONFIG_NAME] == null)
            {
                var config = _configs.add(CONFIG_NAME);
                config.set(KEY_ENABLED, "false");
                config.set(KEY_HOST, "104.207.143.249");
                config.set(KEY_PORT, "22");
                config.set(KEY_USERNAME, "");
                config.set(KEY_PASSWORD, "");
                config.set(KEY_PUBLIC_PATH, "/home/carnagereport/stats/public");
                config.set(KEY_PRIVATE_PATH, "/home/carnagereport/stats/private");
                config.set(KEY_THEATER_PATH, "/home/carnagereport/stats/theater");
                config.set(KEY_WEBHOOK_URL, "http://104.207.143.249:8085/webhook/game");
                config.set(KEY_SNAPSHOT, "");
                config.set(KEY_OVERLAY_HOST, "104.207.143.249");
                config.set(KEY_OVERLAY_PORT, "3333");
                config.set(KEY_VPS_HOST, "104.207.143.249");
                config.set(KEY_VPS_PORT, "8085");
                config.save();
            }
            // Do NOT overwrite overlay_host - use what's in config

            // Register this HaloCaster instance with the VPS
            register_with_vps();
        }

        /// <summary>
        /// Registers this HaloCaster's IP and port with the VPS so overlays know where to connect.
        /// </summary>
        private static void register_with_vps()
        {
            var config = _configs?[CONFIG_NAME];
            if (config == null) return;

            string vpsHost = config.get(KEY_VPS_HOST, "104.207.143.249");
            string vpsPort = config.get(KEY_VPS_PORT, "8085");
            string overlayHost = config.get(KEY_OVERLAY_HOST, "104.207.143.249");
            string overlayPort = config.get(KEY_OVERLAY_PORT, "3333");

            Task.Run(async () =>
            {
                try
                {
                    string registerUrl = $"http://{vpsHost}:{vpsPort}/webhook/register";
                    var content = new StringContent(
                        $"{{\"host\":\"{overlayHost}\",\"port\":\"{overlayPort}\"}}",
                        System.Text.Encoding.UTF8,
                        "application/json"
                    );

                    var response = await _httpClient.PostAsync(registerUrl, content);
                    if (response.IsSuccessStatusCode)
                    {
                        Console.WriteLine($"[SFTP] Registered with VPS: {overlayHost}:{overlayPort}");
                    }
                    else
                    {
                        Console.WriteLine($"[SFTP] VPS registration failed: {response.StatusCode}");
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"[SFTP] VPS registration error: {ex.Message}");
                }
            });
        }

        /// <summary>
        /// Gets the snapshot name to load when launching XEMU.
        /// Returns empty string if no snapshot is configured.
        /// </summary>
        public static string get_snapshot()
        {
            var config = _configs?[CONFIG_NAME];
            if (config == null) return "";
            return config.get(KEY_SNAPSHOT, "");
        }

        /// <summary>
        /// Gets the overlay websocket host for public overlay URLs.
        /// </summary>
        public static string get_overlay_host()
        {
            var config = _configs?[CONFIG_NAME];
            if (config == null) return "127.0.0.1";
            return config.get(KEY_OVERLAY_HOST, "127.0.0.1");
        }

        /// <summary>
        /// Gets the overlay websocket port for public overlay URLs.
        /// </summary>
        public static string get_overlay_port()
        {
            var config = _configs?[CONFIG_NAME];
            if (config == null) return "3333";
            return config.get(KEY_OVERLAY_PORT, "3333");
        }

        public static bool is_enabled()
        {
            var config = _configs?[CONFIG_NAME];
            if (config == null) return false;
            return config.get(KEY_ENABLED, "false").ToLower() == "true";
        }

        /// <summary>
        /// Pushes live scoreboard data to VPS for remote viewers
        /// </summary>
        public static void push_scoreboard_to_vps(Dictionary<string, object> redTeam, Dictionary<string, object> blueTeam, string gameType, string mapName)
        {
            // Rate limiting - don't send more than 2 updates per second
            var now = DateTime.Now;
            if ((now - _lastScoreboardPush) < _scoreboardPushInterval)
                return;
            _lastScoreboardPush = now;

            var config = _configs?[CONFIG_NAME];
            if (config == null) return;

            string vpsHost = config.get(KEY_VPS_HOST, "104.207.143.249");
            string vpsPort = config.get(KEY_VPS_PORT, "8085");
            string overlayHost = config.get(KEY_OVERLAY_HOST, "104.207.143.249");

            Task.Run(async () =>
            {
                try
                {
                    string scoreboardUrl = $"http://{vpsHost}:{vpsPort}/webhook/scoreboard";

                    var payload = new Dictionary<string, object>
                    {
                        { "host", overlayHost },
                        { "red_team", redTeam },
                        { "blue_team", blueTeam },
                        { "game_type", gameType },
                        { "map_name", mapName }
                    };

                    var json = Newtonsoft.Json.JsonConvert.SerializeObject(payload);
                    var content = new StringContent(json, System.Text.Encoding.UTF8, "application/json");

                    var response = await _httpClient.PostAsync(scoreboardUrl, content);
                    if (response.IsSuccessStatusCode)
                    {
                        // Reset error state on success
                        _scoreboardErrorCount = 0;
                    }
                }
                catch (Exception ex)
                {
                    // Log errors periodically (not every time)
                    _scoreboardErrorCount++;
                    var timeSinceLastError = DateTime.Now - _lastScoreboardError;
                    if (timeSinceLastError.TotalSeconds >= 30)
                    {
                        Console.WriteLine($"[VPS] Scoreboard push error (count: {_scoreboardErrorCount}): {ex.Message}");
                        _lastScoreboardError = DateTime.Now;
                    }
                }
            });
        }

        /// <summary>
        /// Resets scoreboard push state - call when transitioning to a new game
        /// </summary>
        public static void reset_scoreboard_state()
        {
            _lastScoreboardPush = DateTime.MinValue;
            _scoreboardErrorCount = 0;
            Console.WriteLine("[VPS] Scoreboard state reset for new game");
        }

        /// <summary>
        /// Pushes a kill event to VPS for remote killfeed viewers
        /// </summary>
        public static void push_kill_to_vps(string killer, string killerTeam, string victim, string victimTeam, string weapon)
        {
            var config = _configs?[CONFIG_NAME];
            if (config == null) return;

            string vpsHost = config.get(KEY_VPS_HOST, "104.207.143.249");
            string vpsPort = config.get(KEY_VPS_PORT, "8085");
            string overlayHost = config.get(KEY_OVERLAY_HOST, "104.207.143.249");

            Task.Run(async () =>
            {
                try
                {
                    string killfeedUrl = $"http://{vpsHost}:{vpsPort}/webhook/killfeed";

                    var payload = new Dictionary<string, object>
                    {
                        { "host", overlayHost },
                        { "killer", killer },
                        { "killer_team", killerTeam },
                        { "victim", victim },
                        { "victim_team", victimTeam },
                        { "weapon", weapon }
                    };

                    var json = Newtonsoft.Json.JsonConvert.SerializeObject(payload);
                    var content = new StringContent(json, System.Text.Encoding.UTF8, "application/json");

                    await _httpClient.PostAsync(killfeedUrl, content);
                }
                catch
                {
                    // Silently ignore errors
                }
            });
        }

        public static void upload_stats(string statsFilePath, string identityFilePath)
        {
            Console.WriteLine("[SFTP] upload_stats called");

            if (!is_enabled())
            {
                Console.WriteLine("[SFTP] Upload is disabled in config");
                return;
            }

            var config = _configs[CONFIG_NAME];
            if (config == null)
            {
                Console.WriteLine("[SFTP] Configuration not found");
                return;
            }

            string host = config.get(KEY_HOST, "");
            int port = int.Parse(config.get(KEY_PORT, "22"));
            string username = config.get(KEY_USERNAME, "");
            string password = config.get(KEY_PASSWORD, "");
            string publicPath = config.get(KEY_PUBLIC_PATH, "/home/carnagereport/stats/public");
            string privatePath = config.get(KEY_PRIVATE_PATH, "/home/carnagereport/stats/private");
            string webhookUrl = config.get(KEY_WEBHOOK_URL, "");

            if (string.IsNullOrWhiteSpace(host) || string.IsNullOrWhiteSpace(username))
            {
                Console.WriteLine("[SFTP] Host or username not configured - check config.json");
                return;
            }

            Console.WriteLine($"[SFTP] Starting upload to {host}:{port} as {username}");

            // Run upload in background to not block UI
            Task.Run(async () =>
            {
                try
                {
                    using (var client = new SftpClient(host, port, username, password))
                    {
                        client.Connect();
                        Console.WriteLine($"[SFTP] Connected to {host}");

                        // Upload stats file to public directory
                        if (!string.IsNullOrEmpty(statsFilePath) && File.Exists(statsFilePath))
                        {
                            string remoteStatsPath = $"{publicPath}/{Path.GetFileName(statsFilePath)}";
                            using (var fileStream = File.OpenRead(statsFilePath))
                            {
                                client.UploadFile(fileStream, remoteStatsPath, true);
                                Console.WriteLine($"[SFTP] Uploaded stats to: {remoteStatsPath}");
                            }
                        }
                        else
                        {
                            Console.WriteLine($"[SFTP] Stats file not found: {statsFilePath}");
                        }

                        // Upload identity file to private directory
                        if (!string.IsNullOrEmpty(identityFilePath) && File.Exists(identityFilePath))
                        {
                            string remoteIdentityPath = $"{privatePath}/{Path.GetFileName(identityFilePath)}";
                            using (var fileStream = File.OpenRead(identityFilePath))
                            {
                                client.UploadFile(fileStream, remoteIdentityPath, true);
                                Console.WriteLine($"[SFTP] Uploaded identity to: {remoteIdentityPath}");
                            }
                        }
                        else
                        {
                            Console.WriteLine($"[SFTP] Identity file not found: {identityFilePath}");
                        }

                        client.Disconnect();
                        Console.WriteLine("[SFTP] Upload complete!");
                    }

                    // Send webhook notification after successful upload
                    if (!string.IsNullOrWhiteSpace(webhookUrl))
                    {
                        Console.WriteLine($"[SFTP] Sending webhook to: {webhookUrl}");
                        await send_webhook(webhookUrl);
                    }
                    else
                    {
                        Console.WriteLine("[SFTP] No webhook URL configured");
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"[SFTP] Upload error: {ex.Message}");
                }
            });
        }

        /// <summary>
        /// Upload theater (movement) file to the theater directory on the server
        /// </summary>
        public static void upload_theater(string theaterFilePath)
        {
            if (!is_enabled())
            {
                Console.WriteLine("SFTP upload is disabled");
                return;
            }

            var config = _configs[CONFIG_NAME];
            if (config == null)
            {
                Console.WriteLine("SFTP configuration not found");
                return;
            }

            string host = config.get(KEY_HOST, "");
            int port = int.Parse(config.get(KEY_PORT, "22"));
            string username = config.get(KEY_USERNAME, "");
            string password = config.get(KEY_PASSWORD, "");
            string theaterPath = config.get(KEY_THEATER_PATH, "/home/carnagereport/stats/theater");

            if (string.IsNullOrWhiteSpace(host) || string.IsNullOrWhiteSpace(username))
            {
                Console.WriteLine("SFTP host or username not configured");
                return;
            }

            // Run upload in background to not block UI
            Task.Run(() =>
            {
                try
                {
                    using (var client = new SftpClient(host, port, username, password))
                    {
                        client.Connect();
                        Console.WriteLine($"SFTP connected to {host} for theater upload");

                        // Upload theater file to theater directory
                        if (!string.IsNullOrEmpty(theaterFilePath) && File.Exists(theaterFilePath))
                        {
                            string remoteTheaterPath = $"{theaterPath}/{Path.GetFileName(theaterFilePath)}";
                            using (var fileStream = File.OpenRead(theaterFilePath))
                            {
                                client.UploadFile(fileStream, remoteTheaterPath, true);
                                Console.WriteLine($"Uploaded theater to: {remoteTheaterPath}");
                            }
                        }

                        client.Disconnect();
                        Console.WriteLine("Theater SFTP upload complete");
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"Theater SFTP upload error: {ex.Message}");
                }
            });
        }

        private static async Task send_webhook(string webhookUrl)
        {
            try
            {
                // Send POST with empty JSON body
                var content = new StringContent("{}", System.Text.Encoding.UTF8, "application/json");
                var response = await _httpClient.PostAsync(webhookUrl, content);
                if (response.IsSuccessStatusCode)
                {
                    Console.WriteLine($"[SFTP] Webhook sent successfully to: {webhookUrl}");
                }
                else
                {
                    string responseBody = await response.Content.ReadAsStringAsync();
                    Console.WriteLine($"[SFTP] Webhook failed with status: {response.StatusCode}");
                    Console.WriteLine($"[SFTP] Webhook response: {responseBody}");
                }
            }
            catch (HttpRequestException httpEx)
            {
                Console.WriteLine($"[SFTP] Webhook HTTP error: {httpEx.Message}");
                if (httpEx.InnerException != null)
                    Console.WriteLine($"[SFTP] Inner error: {httpEx.InnerException.Message}");
            }
            catch (TaskCanceledException)
            {
                Console.WriteLine($"[SFTP] Webhook timed out connecting to: {webhookUrl}");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"[SFTP] Webhook error: {ex.GetType().Name} - {ex.Message}");
                if (ex.InnerException != null)
                    Console.WriteLine($"[SFTP] Inner error: {ex.InnerException.Message}");
            }
        }
    }
}
