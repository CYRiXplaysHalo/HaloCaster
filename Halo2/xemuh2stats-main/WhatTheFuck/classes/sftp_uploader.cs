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
        private const string KEY_WEBHOOK_URL = "webhook_url";
        private const string KEY_SNAPSHOT = "snapshot";
        private const string KEY_OVERLAY_HOST = "overlay_host";
        private const string KEY_OVERLAY_PORT = "overlay_port";

        private static configuration_collection _configs;
        private static readonly HttpClient _httpClient = new HttpClient();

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
                config.set(KEY_WEBHOOK_URL, "http://104.207.143.249:8080/webhook/game");
                config.set(KEY_SNAPSHOT, "");
                config.set(KEY_OVERLAY_HOST, get_public_ip());
                config.set(KEY_OVERLAY_PORT, "3333");
                config.save();
            }
            else
            {
                // Update overlay_host with current public IP if it's still default
                var config = _configs[CONFIG_NAME];
                string currentHost = config.get(KEY_OVERLAY_HOST, "127.0.0.1");
                if (currentHost == "127.0.0.1")
                {
                    config.set(KEY_OVERLAY_HOST, get_public_ip());
                    config.save();
                }
            }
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
