using System;
using System.IO;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;
using Newtonsoft.Json;

namespace xemuh2stats.classes
{
    /// <summary>
    /// Handles sending webhook notifications to a VPS endpoint after game stats are exported.
    /// </summary>
    public static class webhook_sender
    {
        private static readonly HttpClient httpClient = new HttpClient();
        private static string webhookUrl = null;
        private static readonly string configPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "webhook_config.txt");
        private static readonly string logPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "stats_export.log");

        static webhook_sender()
        {
            httpClient.Timeout = TimeSpan.FromSeconds(30);
        }

        /// <summary>
        /// Loads the webhook URL from the configuration file.
        /// </summary>
        private static void LoadConfig()
        {
            try
            {
                if (File.Exists(configPath))
                {
                    webhookUrl = File.ReadAllText(configPath).Trim();
                    if (string.IsNullOrWhiteSpace(webhookUrl))
                    {
                        webhookUrl = null;
                        Log("Webhook config file is empty. Webhook notifications disabled.");
                    }
                }
                else
                {
                    Log($"Webhook config file not found at {configPath}. Webhook notifications disabled.");
                }
            }
            catch (Exception ex)
            {
                Log($"Error loading webhook config: {ex.Message}");
                webhookUrl = null;
            }
        }

        /// <summary>
        /// Logs a message to both console and the stats_export.log file.
        /// </summary>
        private static void Log(string message)
        {
            string timestamp = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
            string logMessage = $"[{timestamp}] {message}";

            Console.WriteLine(logMessage);

            try
            {
                File.AppendAllText(logPath, logMessage + Environment.NewLine);
            }
            catch
            {
                // Silently fail if we can't write to log file
            }
        }

        /// <summary>
        /// Logs details about the exported stats and sends a webhook notification.
        /// </summary>
        /// <param name="filename">The timestamp-based filename used for the export</param>
        /// <param name="playerCount">Number of players in the game</param>
        /// <param name="mapName">Name of the map played</param>
        /// <param name="gameType">Type of game played</param>
        /// <param name="playerNames">List of player names in the game</param>
        public static void NotifyStatsExported(string filename, int playerCount, string mapName, string gameType, string[] playerNames = null)
        {
            // Always log the export
            Log($"Stats exported: {filename}.xlsx | Players: {playerCount} | Map: {mapName} | GameType: {gameType}");

            // Reload config each time to pick up any changes
            LoadConfig();

            if (string.IsNullOrEmpty(webhookUrl))
            {
                return;
            }

            // Fire and forget the webhook - don't block the main thread
            Task.Run(() => SendWebhookAsync(filename, playerCount, mapName, gameType, playerNames));
        }

        /// <summary>
        /// Sends the HTTP POST request to the configured webhook endpoint.
        /// </summary>
        private static async Task SendWebhookAsync(string filename, int playerCount, string mapName, string gameType, string[] playerNames)
        {
            try
            {
                var payload = new
                {
                    filename = filename,
                    stats_file = $"{filename}.xlsx",
                    identity_file = $"{filename}_identity.xlsx",
                    directory = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "stats"),
                    player_count = playerCount,
                    map_name = mapName,
                    game_type = gameType,
                    player_names = playerNames ?? new string[0],
                    timestamp = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"),
                    source = "HaloCaster"
                };

                string jsonPayload = JsonConvert.SerializeObject(payload);
                var content = new StringContent(jsonPayload, Encoding.UTF8, "application/json");

                Log($"Sending webhook to {webhookUrl}...");

                HttpResponseMessage response = await httpClient.PostAsync(webhookUrl, content);

                if (response.IsSuccessStatusCode)
                {
                    Log($"Webhook sent successfully. Status: {response.StatusCode}");
                }
                else
                {
                    string responseBody = await response.Content.ReadAsStringAsync();
                    Log($"Webhook failed. Status: {response.StatusCode}, Response: {responseBody}");
                }
            }
            catch (TaskCanceledException)
            {
                Log("Webhook request timed out after 30 seconds.");
            }
            catch (HttpRequestException ex)
            {
                Log($"Webhook request failed: {ex.Message}");
            }
            catch (Exception ex)
            {
                Log($"Unexpected error sending webhook: {ex.Message}");
            }
        }

        /// <summary>
        /// Tests the webhook connection by sending a test payload.
        /// </summary>
        /// <returns>True if the webhook was sent successfully, false otherwise.</returns>
        public static async Task<bool> TestWebhookAsync()
        {
            LoadConfig();

            if (string.IsNullOrEmpty(webhookUrl))
            {
                Log("Cannot test webhook: No webhook URL configured.");
                return false;
            }

            try
            {
                var payload = new
                {
                    test = true,
                    message = "HaloCaster webhook test",
                    timestamp = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"),
                    source = "HaloCaster"
                };

                string jsonPayload = JsonConvert.SerializeObject(payload);
                var content = new StringContent(jsonPayload, Encoding.UTF8, "application/json");

                Log($"Testing webhook connection to {webhookUrl}...");

                HttpResponseMessage response = await httpClient.PostAsync(webhookUrl, content);

                if (response.IsSuccessStatusCode)
                {
                    Log($"Webhook test successful. Status: {response.StatusCode}");
                    return true;
                }
                else
                {
                    string responseBody = await response.Content.ReadAsStringAsync();
                    Log($"Webhook test failed. Status: {response.StatusCode}, Response: {responseBody}");
                    return false;
                }
            }
            catch (Exception ex)
            {
                Log($"Webhook test error: {ex.Message}");
                return false;
            }
        }
    }
}
