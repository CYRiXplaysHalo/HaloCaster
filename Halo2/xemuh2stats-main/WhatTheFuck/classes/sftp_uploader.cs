using System;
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

            // Always detect public IP on startup
            _currentPublicIp = get_public_ip();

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
                config.set(KEY_WEBHOOK_URL, "http://104.207.143.249:8080/webhook/game");
                config.set(KEY_SNAPSHOT, "");
                config.set(KEY_OVERLAY_HOST, _currentPublicIp);
                config.set(KEY_OVERLAY_PORT, "3333");
                config.set(KEY_VPS_HOST, "104.207.143.249");
                config.set(KEY_VPS_PORT, "8081");
                config.save();
            }
            else
            {
                // Always update overlay_host with current public IP
                var config = _configs[CONFIG_NAME];
                config.set(KEY_OVERLAY_HOST, _currentPublicIp);
                config.save();
            }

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
            string vpsPort = config.get(KEY_VPS_PORT, "8081");
            string overlayPort = config.get(KEY_OVERLAY_PORT, "3333");

            Task.Run(async () =>
            {
                try
                {
                    string registerUrl = $"http://{vpsHost}:{vpsPort}/webhook/register";
                    var content = new StringContent(
                        $"{{\"host\":\"{_currentPublicIp}\",\"port\":\"{overlayPort}\"}}",
                        System.Text.Encoding.UTF8,
                        "application/json"
                    );

                    var response = await _httpClient.PostAsync(registerUrl, content);
                    if (response.IsSuccessStatusCode)
                    {
                        Console.WriteLine($"Registered with VPS: {_currentPublicIp}:{overlayPort}");
                    }
                    else
                    {
                        Console.WriteLine($"VPS registration failed: {response.StatusCode}");
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"VPS registration error: {ex.Message}");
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

        public static void upload_stats(string statsFilePath, string identityFilePath)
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
            string publicPath = config.get(KEY_PUBLIC_PATH, "/home/carnagereport/stats/public");
            string privatePath = config.get(KEY_PRIVATE_PATH, "/home/carnagereport/stats/private");
            string webhookUrl = config.get(KEY_WEBHOOK_URL, "");

            if (string.IsNullOrWhiteSpace(host) || string.IsNullOrWhiteSpace(username))
            {
                Console.WriteLine("SFTP host or username not configured");
                return;
            }

            // Run upload in background to not block UI
            Task.Run(async () =>
            {
                try
                {
                    using (var client = new SftpClient(host, port, username, password))
                    {
                        client.Connect();
                        Console.WriteLine($"SFTP connected to {host}");

                        // Upload stats file to public directory
                        if (!string.IsNullOrEmpty(statsFilePath) && File.Exists(statsFilePath))
                        {
                            string remoteStatsPath = $"{publicPath}/{Path.GetFileName(statsFilePath)}";
                            using (var fileStream = File.OpenRead(statsFilePath))
                            {
                                client.UploadFile(fileStream, remoteStatsPath, true);
                                Console.WriteLine($"Uploaded stats to: {remoteStatsPath}");
                            }
                        }

                        // Upload identity file to private directory
                        if (!string.IsNullOrEmpty(identityFilePath) && File.Exists(identityFilePath))
                        {
                            string remoteIdentityPath = $"{privatePath}/{Path.GetFileName(identityFilePath)}";
                            using (var fileStream = File.OpenRead(identityFilePath))
                            {
                                client.UploadFile(fileStream, remoteIdentityPath, true);
                                Console.WriteLine($"Uploaded identity to: {remoteIdentityPath}");
                            }
                        }

                        client.Disconnect();
                        Console.WriteLine("SFTP upload complete");
                    }

                    // Send webhook notification after successful upload
                    if (!string.IsNullOrWhiteSpace(webhookUrl))
                    {
                        await send_webhook(webhookUrl);
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"SFTP upload error: {ex.Message}");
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
                var response = await _httpClient.PostAsync(webhookUrl, null);
                if (response.IsSuccessStatusCode)
                {
                    Console.WriteLine($"Webhook sent successfully to: {webhookUrl}");
                }
                else
                {
                    Console.WriteLine($"Webhook failed with status: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Webhook error: {ex.Message}");
            }
        }
    }
}
