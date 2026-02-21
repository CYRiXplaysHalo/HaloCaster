"""
SFTP Upload functionality for HaloCaster Linux
Uploads stats, identity, and theater files to remote server
"""

import os
import time
import threading
from typing import Optional, Callable

try:
    import paramiko
    PARAMIKO_AVAILABLE = True
except ImportError:
    PARAMIKO_AVAILABLE = False
    print("[SFTP] Warning: paramiko not installed. SFTP upload disabled.")

import requests

from .config import Config


class SFTPUploader:
    """Handles SFTP upload and VPS communication"""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        # Single worker thread for rate-limited scoreboard pushes
        # (prevents thread explosion from 10Hz polling)
        self._push_lock = threading.Lock()
        self._push_pending = None  # Latest (url, payload) — only newest is kept
        self._push_thread = None

    def is_available(self) -> bool:
        """Check if SFTP is available"""
        return PARAMIKO_AVAILABLE

    def is_enabled(self) -> bool:
        """Check if SFTP is enabled"""
        return self.config.enabled and PARAMIKO_AVAILABLE

    def upload_stats(self, stats_file: str, identity_file: Optional[str] = None,
                     callback: Optional[Callable[[bool, str], None]] = None):
        """
        Upload stats and identity files to server
        Runs in background thread
        """
        if not self.is_enabled():
            print("[SFTP] Upload disabled or unavailable")
            if callback:
                callback(False, "SFTP disabled")
            return

        def _upload():
            try:
                transport = paramiko.Transport((self.config.host, self.config.port))
                transport.connect(username=self.config.username,
                                  password=self.config.password)
                sftp = paramiko.SFTPClient.from_transport(transport)

                uploaded = []

                # Upload stats file to public directory
                if stats_file and os.path.exists(stats_file):
                    remote_path = f"{self.config.get('public_path')}/{os.path.basename(stats_file)}"
                    sftp.put(stats_file, remote_path)
                    print(f"[SFTP] Uploaded stats: {remote_path}")
                    uploaded.append(stats_file)

                # Upload identity file to private directory
                if identity_file and os.path.exists(identity_file):
                    remote_path = f"{self.config.get('private_path')}/{os.path.basename(identity_file)}"
                    sftp.put(identity_file, remote_path)
                    print(f"[SFTP] Uploaded identity: {remote_path}")
                    uploaded.append(identity_file)

                sftp.close()
                transport.close()

                print("[SFTP] Upload complete!")

                # Send webhook notification
                webhook_url = self.config.get('webhook_url')
                if webhook_url:
                    self._send_webhook(webhook_url)

                if callback:
                    callback(True, f"Uploaded {len(uploaded)} files")

            except Exception as e:
                print(f"[SFTP] Upload error: {e}")
                if callback:
                    callback(False, str(e))

        thread = threading.Thread(target=_upload, daemon=True)
        thread.start()

    def upload_theater(self, theater_file: str,
                       callback: Optional[Callable[[bool, str], None]] = None):
        """
        Upload theater/movement file to server
        Runs in background thread
        """
        if not self.is_enabled():
            print("[SFTP] Upload disabled or unavailable")
            if callback:
                callback(False, "SFTP disabled")
            return

        def _upload():
            try:
                transport = paramiko.Transport((self.config.host, self.config.port))
                transport.connect(username=self.config.username,
                                  password=self.config.password)
                sftp = paramiko.SFTPClient.from_transport(transport)

                # Upload theater file
                if theater_file and os.path.exists(theater_file):
                    remote_path = f"{self.config.get('theater_path')}/{os.path.basename(theater_file)}"
                    sftp.put(theater_file, remote_path)
                    print(f"[SFTP] Uploaded theater: {remote_path}")

                sftp.close()
                transport.close()

                print("[SFTP] Theater upload complete!")

                if callback:
                    callback(True, "Theater uploaded")

            except Exception as e:
                print(f"[SFTP] Theater upload error: {e}")
                if callback:
                    callback(False, str(e))

        thread = threading.Thread(target=_upload, daemon=True)
        thread.start()

    def _send_webhook(self, url: str):
        """Send webhook notification after upload"""
        try:
            response = requests.post(url, json={}, timeout=10)
            if response.ok:
                print(f"[SFTP] Webhook sent: {url}")
            else:
                print(f"[SFTP] Webhook failed: {response.status_code}")
        except Exception as e:
            print(f"[SFTP] Webhook error: {e}")

    def register_with_vps(self):
        """Register this HaloCaster instance with VPS"""
        vps_host = self.config.get('vps_host')
        vps_port = self.config.get('vps_port')
        overlay_host = self.config.get('overlay_host')
        overlay_port = self.config.get('overlay_port')

        def _register():
            try:
                url = f"http://{vps_host}:{vps_port}/webhook/register"
                payload = {
                    'host': overlay_host,
                    'port': str(overlay_port)
                }
                response = requests.post(url, json=payload, timeout=10)
                if response.ok:
                    print(f"[SFTP] Registered with VPS: {overlay_host}:{overlay_port}")
                else:
                    print(f"[SFTP] VPS registration failed: {response.status_code}")
            except Exception as e:
                print(f"[SFTP] VPS registration error: {e}")

        thread = threading.Thread(target=_register, daemon=True)
        thread.start()

    def push_scoreboard(self, red_team: dict, blue_team: dict,
                        game_type: str, map_name: str):
        """Queue latest scoreboard for push. Uses a single persistent worker
        thread instead of spawning a new thread per call (prevents thread
        explosion at 10Hz polling rate). Full 10Hz — worker sends every
        payload as fast as the network allows."""
        vps_host = self.config.get('vps_host')
        vps_port = self.config.get('vps_port')
        overlay_host = self.config.get('overlay_host')

        url = f"http://{vps_host}:{vps_port}/webhook/scoreboard"
        payload = {
            'host': overlay_host,
            'red_team': red_team,
            'blue_team': blue_team,
            'game_type': game_type,
            'map_name': map_name
        }

        with self._push_lock:
            self._push_pending = (url, payload)
            if self._push_thread is None or not self._push_thread.is_alive():
                self._push_thread = threading.Thread(
                    target=self._scoreboard_worker, daemon=True)
                self._push_thread.start()

    def _scoreboard_worker(self):
        """Worker thread: sends scoreboard payloads as fast as network allows.
        If a new payload arrives while the previous POST is in-flight, the old
        one is skipped (latest-only). Exits after 5s idle."""
        session = requests.Session()
        try:
            idle_count = 0
            while True:
                with self._push_lock:
                    work = self._push_pending
                    self._push_pending = None
                if work is None:
                    idle_count += 1
                    if idle_count > 50:  # ~5s idle at 100ms sleeps → exit
                        return
                    time.sleep(0.1)
                    continue
                idle_count = 0
                url, payload = work
                try:
                    session.post(url, json=payload, timeout=5)
                except Exception:
                    pass
        finally:
            session.close()

    def push_kill(self, killer: str, killer_team: str,
                  victim: str, victim_team: str, weapon: str):
        """Push kill event to VPS for killfeed"""
        vps_host = self.config.get('vps_host')
        vps_port = self.config.get('vps_port')
        overlay_host = self.config.get('overlay_host')

        def _push():
            try:
                url = f"http://{vps_host}:{vps_port}/webhook/killfeed"
                payload = {
                    'host': overlay_host,
                    'killer': killer,
                    'killer_team': killer_team,
                    'victim': victim,
                    'victim_team': victim_team,
                    'weapon': weapon
                }
                requests.post(url, json=payload, timeout=5)
            except Exception:
                pass  # Silently ignore

        thread = threading.Thread(target=_push, daemon=True)
        thread.start()
