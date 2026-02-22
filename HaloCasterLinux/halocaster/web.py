"""
Flask Web Server with WebSocket support
Real-time dashboard for HaloCaster
"""

import os
import subprocess
import time
from datetime import datetime
from typing import Optional, List
from flask import Flask, render_template, jsonify, send_from_directory, request
from flask_socketio import SocketIO, emit

from .engine import HaloCaster
from .export import StatsExporter
from .stats import GameState
from .offsets import LifeCycle, Team
from .config import Config
from .sftp import SFTPUploader
from .virtual_controllers import VirtualControllerManager, BotStrafe, KeyboardBridge, KEYBOARD_MAP, STICK_MIN, STICK_MAX


class HaloCasterWeb:
    """Web interface for HaloCaster"""

    def __init__(self, hc: HaloCaster, host: str = '0.0.0.0', port: int = 5000):
        self.hc = hc
        self.host = host
        self.port = port
        self.exporter = StatsExporter()

        # SFTP uploader for auto-upload after games
        self.config = Config()
        self.sftp = SFTPUploader(self.config)

        # Initialize dedi mode from config (like Windows)
        self.hc.set_dedi_mode(self.config.dedi_mode)

        # xemu process management
        self.xemu_proc: Optional[subprocess.Popen] = None
        self.xemu_path = '/opt/squashfs-root/usr/bin/xemu'
        self.default_iso = self.config.default_iso
        self.qmp_port = 4444

        # For theater mode - store game history
        self._game_history: List[GameState] = []
        self._recording = False

        # Auto-export settings
        self._auto_export = True
        self._last_life_cycle = 0

        # Live scoreboard push to VPS
        self._live_push_enabled = True

        # Snapshot loading on hook - load from config
        self._snapshot_enabled = self.config.snapshot_enabled

        # Auto-launch xemu on startup - load from config
        self._auto_launch = self.config.auto_launch
        self._auto_launch_done = False  # Ensure auto-launch only runs once


        # Warmup mode - load from config
        self.hc.set_warmup_mode(self.config.warmup_mode)
        self._warmup_thread = None

        # Pass leader mode (B...A...B...A loop) - load from config
        self._pass_leader = self.config.pass_leader
        self._pass_leader_thread = None

        # Virtual Xbox 360 controllers (Bot Pad 1-4) + Bot Strafe
        self._vpad_manager = VirtualControllerManager()
        self._bot_strafe = BotStrafe(self._vpad_manager)
        self._bot_strafe_enabled = self.config.bot_strafe
        self._keyboard_bridge = KeyboardBridge(self._vpad_manager)

        # Flask app
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        static_dir = os.path.join(os.path.dirname(__file__), '..', 'static')

        self.app = Flask(__name__,
                         template_folder=template_dir,
                         static_folder=static_dir)
        self.app.config['SECRET_KEY'] = 'halocaster-linux'
        self.socketio = SocketIO(self.app, cors_allowed_origins="*", async_mode='threading')

        self._setup_routes()
        self._setup_socketio()

    def _setup_routes(self):
        """Setup Flask routes"""

        @self.app.route('/')
        def index():
            return render_template('index.html')

        @self.app.route('/api/status')
        def api_status():
            return jsonify({
                'connected': self.hc.connected,
                'running': self.hc.running,
            })

        @self.app.route('/api/state')
        def api_state():
            state = self.hc.current_state
            if state:
                return jsonify(state.to_dict())
            return jsonify({'error': 'Not connected'}), 503

        @self.app.route('/api/connect', methods=['POST'])
        def api_connect():
            if self.hc.connect():
                self.hc.add_callback(self._on_state_update)
                self.hc.start_polling(hz=10.0)
                # Load snapshot after hook (in background thread)
                import threading
                threading.Thread(target=self._send_snapshot, daemon=True).start()
                return jsonify({
                    'success': True,
                    'host_base': self.hc.host_base,
                    'pid': self.hc.mem.pid if self.hc.mem else None
                })
            return jsonify({'success': False, 'error': 'Connection failed'}), 500

        @self.app.route('/api/disconnect', methods=['POST'])
        def api_disconnect():
            self.hc.disconnect()
            return jsonify({'success': True})

        @self.app.route('/api/export/xlsx', methods=['POST'])
        def api_export_xlsx():
            state = self.hc.current_state
            if not state:
                return jsonify({'error': 'No data'}), 400
            filepath = self.exporter.export_xlsx(state)
            identity_path = self.exporter.export_identity_xlsx(state)
            return jsonify({'success': True, 'file': filepath, 'identity_file': identity_path})

        @self.app.route('/api/export/csv', methods=['POST'])
        def api_export_csv():
            state = self.hc.current_state
            if not state:
                return jsonify({'error': 'No data'}), 400
            filepath = self.exporter.export_csv_live(state)
            return jsonify({'success': True, 'file': filepath})

        @self.app.route('/api/recording/start', methods=['POST'])
        def api_recording_start():
            self._game_history = []
            self._recording = True
            return jsonify({'success': True})

        @self.app.route('/api/recording/stop', methods=['POST'])
        def api_recording_stop():
            self._recording = False
            if self._game_history:
                filepath = self.exporter.export_csv_theater(self._game_history)
                return jsonify({'success': True, 'file': filepath, 'frames': len(self._game_history)})
            return jsonify({'success': True, 'frames': 0})

        @self.app.route('/stats/<path:filename>')
        def serve_stats(filename):
            return send_from_directory(self.exporter.output_dir, filename)

        @self.app.route('/api/launch', methods=['POST'])
        def api_launch():
            """Launch xemu with QMP enabled - kills existing instance first"""
            if self.xemu_proc and self.xemu_proc.poll() is None:
                self._kill_xemu()

            iso_path = self.default_iso

            if not os.path.exists(self.xemu_path):
                return jsonify({'success': False, 'error': f'xemu not found: {self.xemu_path}'})

            if iso_path and not os.path.exists(iso_path):
                return jsonify({'success': False, 'error': f'ISO not found: {iso_path}'})

            cmd = [self.xemu_path, '-qmp', f'tcp:0.0.0.0:{self.qmp_port},server,nowait']
            if iso_path:
                cmd.extend(['-dvd_path', iso_path])

            env = os.environ.copy()
            if 'DISPLAY' not in env:
                env['DISPLAY'] = ':99'
            env.setdefault('SDL_AUDIODRIVER', 'dummy')
            env.setdefault('QEMU_AUDIO_DRV', 'none')
            env.setdefault('LC_ALL', 'C')

            try:
                self.xemu_proc = subprocess.Popen(
                    cmd,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True
                )
                time.sleep(3)  # Wait for xemu to start

                if self.xemu_proc.poll() is not None:
                    stderr = self.xemu_proc.stderr.read().decode()
                    return jsonify({'success': False, 'error': f'xemu crashed: {stderr}'})

                return jsonify({'success': True, 'pid': self.xemu_proc.pid})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)})

        @self.app.route('/api/xemu/status')
        def api_xemu_status():
            """Get xemu process status"""
            if self.xemu_proc is None:
                return jsonify({'running': False})
            running = self.xemu_proc.poll() is None
            return jsonify({'running': running, 'pid': self.xemu_proc.pid if running else None})

        @self.app.route('/api/dedi_mode', methods=['GET', 'POST'])
        def api_dedi_mode():
            """Get or set dedicated server mode"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                enabled = data.get('enabled', True)
                self.hc.set_dedi_mode(enabled)
                self.config.dedi_mode = enabled
                return jsonify({'success': True, 'dedi_mode': enabled})
            return jsonify({'dedi_mode': self.hc._dedi_mode})

        @self.app.route('/api/mode', methods=['GET', 'POST'])
        def api_mode():
            """Get or set server mode: 'dedi' or 'octagon'"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                mode = data.get('mode', 'dedi')
                iso_dir = os.path.dirname(self.config.default_iso) or '/root/xemu-files'
                if mode == 'octagon':
                    self.hc.set_dedi_mode(True)
                    self.config.dedi_mode = True
                    self.hc.set_warmup_mode(True)
                    self.config.warmup_mode = True
                    # Switch to Octagon ISO
                    octagon_path = os.path.join(iso_dir, 'Octagon.iso')
                    if os.path.exists(octagon_path):
                        self.default_iso = octagon_path
                else:
                    self.hc.set_dedi_mode(True)
                    self.config.dedi_mode = True
                    self.hc.set_warmup_mode(False)
                    self.config.warmup_mode = False
                    self._warmup_thread = None
                    # Switch back to MP Only ISO
                    mp_path = os.path.join(iso_dir, 'H2 (MP ONLY).iso')
                    if os.path.exists(mp_path):
                        self.default_iso = mp_path

                # If xemu is running and hooked, hot-swap the disc and
                # load the correct snapshot so spawns work immediately.
                if self.hc.connected and self.hc.qmp:
                    import threading
                    threading.Thread(
                        target=self._swap_disc_and_reload,
                        daemon=True
                    ).start()

                return jsonify({'success': True, 'mode': mode})
            # GET
            mode = 'octagon' if self.hc._warmup_mode else 'dedi'
            return jsonify({'mode': mode})

        @self.app.route('/api/snapshot_mode', methods=['GET', 'POST'])
        def api_snapshot_mode():
            """Get or set snapshot loading on hook"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                self._snapshot_enabled = data.get('enabled', True)
                self.config.snapshot_enabled = self._snapshot_enabled
                return jsonify({'success': True, 'snapshot_mode': self._snapshot_enabled})
            return jsonify({'snapshot_mode': self._snapshot_enabled})

        @self.app.route('/api/auto_launch', methods=['GET', 'POST'])
        def api_auto_launch():
            """Get or set auto-launch xemu on startup"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                self._auto_launch = data.get('enabled', True)
                self.config.auto_launch = self._auto_launch
                return jsonify({'success': True, 'auto_launch': self._auto_launch})
            return jsonify({'auto_launch': self._auto_launch})

        @self.app.route('/api/pass_leader', methods=['GET', 'POST'])
        def api_pass_leader():
            """Get or set pass leader mode (B...A loop)"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                enabled = data.get('enabled', False)
                self._pass_leader = enabled
                self.config.pass_leader = enabled  # Save to config
                if enabled and self._pass_leader_thread is None:
                    self._start_pass_leader_loop()
                elif not enabled:
                    self._pass_leader_thread = None
                return jsonify({'success': True, 'pass_leader': self._pass_leader})
            return jsonify({'pass_leader': self._pass_leader})

        @self.app.route('/api/vpads/create', methods=['POST'])
        def api_vpads_create():
            """Create the 4 virtual Xbox 360 controllers"""
            result = self._vpad_manager.create_all()
            msg_type = 'success' if result.get('success') else 'error'
            self.socketio.emit('debug', {
                'message': f'Virtual controllers: {result}',
                'type': msg_type
            })
            return jsonify(result)

        @self.app.route('/api/vpads/destroy', methods=['POST'])
        def api_vpads_destroy():
            """Destroy all virtual controllers"""
            self._bot_strafe.stop()
            self._vpad_manager.destroy_all()
            self.socketio.emit('debug', {
                'message': 'Virtual controllers destroyed',
                'type': 'info'
            })
            return jsonify({'success': True})

        @self.app.route('/api/vpads/status')
        def api_vpads_status():
            """Get virtual controller status"""
            pads = []
            for p in self._vpad_manager.pads:
                pads.append({'name': p.name, 'alive': p.alive})
            return jsonify({
                'available': self._vpad_manager.available,
                'pads': pads,
                'bot_strafe': self._bot_strafe_enabled,
                'keyboard_map': {
                    'Bot Pad 1': 'z=A  r=Up  f=Down  c=Left  v=Right  e=RT',
                    'Bot Pad 2': 't=A  y=Up  h=Down  g=Left  j=Right  u=RT',
                    'Bot Pad 3': 'i=A  o=Up  l=Down  k=Left  ;=Right  p=RT',
                    'Bot Pad 4': '1=A  2=Up  3=Down  4=Left  5=Right  6=RT',
                },
            })

        @self.app.route('/api/bot_strafe', methods=['GET', 'POST'])
        def api_bot_strafe():
            """Get or set bot strafe mode"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                enabled = data.get('enabled', False)
                self._bot_strafe_enabled = enabled
                self.config.bot_strafe = enabled
                if enabled:
                    # Create virtual controllers if not already up
                    if not self._vpad_manager.available:
                        result = self._vpad_manager.create_all()
                        if not result.get('success'):
                            self.socketio.emit('debug', {
                                'message': f'Failed to create virtual controllers: {result}',
                                'type': 'error'
                            })
                            return jsonify({
                                'success': False,
                                'error': 'Virtual controllers failed to create',
                                'details': result
                            })
                    self._bot_strafe.set_debug_callback(
                        lambda msg, t: self.socketio.emit('debug', {'message': msg, 'type': t})
                    )
                    self._bot_strafe.start()
                else:
                    self._bot_strafe.stop()
                return jsonify({'success': True, 'bot_strafe': enabled})
            return jsonify({'bot_strafe': self._bot_strafe_enabled})

        @self.app.route('/api/rehook', methods=['POST'])
        def api_rehook():
            """Full reconnect with diagnostics (new QMP socket, address verification).
            Use after ISO reload when data reads are garbage."""
            try:
                self.hc.pause_polling()
                time.sleep(0.3)
                diag = self.hc.full_reconnect()
                self.hc._connected = True  # Mark connected after successful reconnect
                self.hc.resume_polling()

                # Send diagnostic summary to debug console
                if 'error' in diag:
                    self.socketio.emit('debug', {
                        'message': f'Re-hook FAILED: {diag["error"]}',
                        'type': 'error'
                    })
                else:
                    self.socketio.emit('debug', {
                        'message': f'Re-hooked! Base: 0x{self.hc.host_base:X}',
                        'type': 'success'
                    })

                success = 'error' not in diag
                return jsonify({'success': success, 'host_base': self.hc.host_base,
                                'diagnostics': diag})
            except Exception as e:
                self.hc.resume_polling()
                return jsonify({'success': False, 'error': str(e)})

        @self.app.route('/api/auto_export', methods=['GET', 'POST'])
        def api_auto_export():
            """Get or set auto-export setting"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                self._auto_export = data.get('enabled', True)
                return jsonify({'success': True, 'auto_export': self._auto_export})
            return jsonify({'auto_export': self._auto_export})

        @self.app.route('/api/identity')
        def api_identity():
            """Get all player identities"""
            state = self.hc.current_state
            if not state or not state.players:
                return jsonify({'error': 'No players'}), 400
            identities = []
            for p in state.players:
                identities.append({
                    'name': p.name,
                    'team': p.team_name,
                    'xbox_id': p.identity.xbox_identifier,
                    'xbox_id_hex': p.identity.to_dict()['xbox_identifier_hex'],
                    'mac_address': p.identity.get_mac_with_fallback(p.name),
                    'emblem_url': p.emblem.get_image_url(),
                })
            return jsonify({'players': identities})

        @self.app.route('/api/sftp/config', methods=['GET', 'POST'])
        def api_sftp_config():
            """Get or update SFTP configuration"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                # Update config (except password if not provided)
                updates = {}
                for key in ['host', 'port', 'username', 'public_path',
                            'private_path', 'theater_path', 'webhook_url',
                            'vps_host', 'vps_port', 'overlay_host', 'overlay_port']:
                    if key in data:
                        updates[key] = data[key]
                # Only update password if explicitly provided
                if 'password' in data and data['password'] != '********':
                    updates['password'] = data['password']
                self.config.update(updates)
                return jsonify({'success': True, 'config': self.config.to_dict()})
            return jsonify(self.config.to_dict())

        @self.app.route('/api/sftp/test', methods=['POST'])
        def api_sftp_test():
            """Test SFTP connection"""
            if not self.sftp.is_available():
                return jsonify({'success': False, 'error': 'paramiko not installed'})

            try:
                import paramiko
                transport = paramiko.Transport((self.config.host, self.config.port))
                transport.connect(username=self.config.username,
                                  password=self.config.password)
                sftp = paramiko.SFTPClient.from_transport(transport)
                sftp.listdir('/')  # Test that connection works
                sftp.close()
                transport.close()
                return jsonify({'success': True, 'message': 'Connection successful!'})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)})

        @self.app.route('/api/live_push', methods=['GET', 'POST'])
        def api_live_push():
            """Get or set live VPS push setting"""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                self._live_push_enabled = data.get('enabled', True)
                return jsonify({'success': True, 'live_push': self._live_push_enabled})
            return jsonify({'live_push': self._live_push_enabled})

    def _setup_socketio(self):
        """Setup WebSocket handlers"""

        @self.socketio.on('connect')
        def handle_connect():
            if self.hc.current_state:
                state_dict = self.hc.current_state.to_dict()
                state_dict['connected'] = self.hc.connected
                emit('state', state_dict)

        @self.socketio.on('disconnect')
        def handle_disconnect():
            pass  # Normal polling cycle, not a real disconnect

        @self.socketio.on('request_state')
        def handle_request_state():
            if self.hc.current_state:
                state_dict = self.hc.current_state.to_dict()
                state_dict['connected'] = self.hc.connected
                emit('state', state_dict)

        @self.socketio.on('key_event')
        def handle_key_event(data):
            """Map keyboard key to virtual controller action."""
            key = data.get('key', '')
            pressed = data.get('pressed', False)
            mapping = KEYBOARD_MAP.get(key)
            if not mapping or not self._vpad_manager.available:
                return
            pad_index, action = mapping
            pad = self._vpad_manager.pad(pad_index)
            if not pad:
                return
            if action == 'a':
                if pressed:
                    pad.hold_a(True)
                else:
                    pad.hold_a(False)
            elif action == 'up':
                pad.set_left_stick(y=STICK_MIN if pressed else 0)
            elif action == 'down':
                pad.set_left_stick(y=STICK_MAX if pressed else 0)
            elif action == 'left':
                pad.set_left_stick(x=STICK_MIN if pressed else 0)
            elif action == 'right':
                pad.set_left_stick(x=STICK_MAX if pressed else 0)
            elif action == 'rt':
                if pressed:
                    pad.trigger_pull()
                else:
                    pad.trigger_release()

    def _kill_xemu(self):
        """Kill running xemu process and clean up state"""
        if self.xemu_proc and self.xemu_proc.poll() is None:
            pid = self.xemu_proc.pid
            print(f"[Web] Killing xemu (PID {pid})...")
            self.socketio.emit('debug', {'message': f'Killing xemu (PID {pid})...', 'type': 'info'})

            # Stop polling and disconnect engine
            self.hc.stop_polling()
            self.hc.disconnect()

            # Kill the process
            import signal
            try:
                os.killpg(os.getpgid(pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                self.xemu_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(os.getpgid(pid), signal.SIGKILL)
                self.xemu_proc.wait(timeout=3)

            self.xemu_proc = None
            print(f"[Web] xemu killed")
            self.socketio.emit('debug', {'message': 'xemu killed', 'type': 'info'})
            time.sleep(1)  # Brief pause before relaunch

    def _swap_disc_and_reload(self):
        """Hot-swap disc image and load the correct snapshot.
        Called when toggling between Dedi/Octagon while xemu is running."""
        try:
            self.hc.pause_polling()
            time.sleep(0.2)

            iso_path = self.default_iso
            snapshot_name = 'OCTAGON' if self.hc._warmup_mode else 'dedi'

            # Step 1: Load the snapshot (restores VM + device state + RAM)
            self.socketio.emit('debug', {
                'message': f'Loading snapshot "{snapshot_name}"...',
                'type': 'info'
            })
            result = self.hc.qmp.human_command(f"loadvm {snapshot_name}")
            self.socketio.emit('debug', {
                'message': f'loadvm result: {result or "OK"}',
                'type': 'success'
            })

            # Step 2: Re-resolve addresses (loadvm changes RAM layout)
            time.sleep(0.5)
            diag = self.hc.full_reconnect()
            self.hc._connected = True

            if 'error' in diag:
                self.socketio.emit('debug', {
                    'message': f'Address scan warning: {diag["error"]}',
                    'type': 'warn'
                })
            else:
                self.socketio.emit('debug', {
                    'message': f'Addresses resolved (base: 0x{self.hc.host_base:X})',
                    'type': 'success'
                })

            # Step 3: Swap disc LAST — doesn't affect RAM/addresses,
            # just ensures the game reads from the correct ISO file.
            time.sleep(0.3)
            self.socketio.emit('debug', {
                'message': f'Swapping disc to {os.path.basename(iso_path)}...',
                'type': 'info'
            })
            self.hc.qmp.change_disc(iso_path)
            self.socketio.emit('debug', {
                'message': f'Mode switched to {snapshot_name}',
                'type': 'success'
            })

            self.hc.resume_polling()
        except Exception as e:
            self.hc.resume_polling()
            self.socketio.emit('debug', {
                'message': f'Disc swap failed: {e}',
                'type': 'error'
            })

    def _send_snapshot(self):
        """Load snapshot via QMP — pauses polling to avoid reading during loadvm"""
        if not self._snapshot_enabled and not self.hc._warmup_mode:
            return
        try:
            # Pause polling so we don't read while xemu restores VM state
            self.hc.pause_polling()
            time.sleep(0.2)  # Let any in-flight read finish

            snapshot_name = 'OCTAGON' if self.hc._warmup_mode else 'dedi'
            self.socketio.emit('debug', {'message': f'Loading snapshot "{snapshot_name}"...', 'type': 'info'})
            result = self.hc.qmp.human_command(f"loadvm {snapshot_name}")
            self.socketio.emit('debug', {'message': f'loadvm result: {result or "OK"}', 'type': 'success'})

            # Full reconnect after snapshot — loadvm changes RAM layout,
            # so re-resolve addresses before touching the disc.
            time.sleep(0.5)
            self.socketio.emit('debug', {'message': 'Re-resolving addresses (full scan)...', 'type': 'info'})
            diag = self.hc.full_reconnect()
            self.hc._connected = True

            if 'error' in diag:
                self.socketio.emit('debug', {
                    'message': f'Address scan warning: {diag["error"]}',
                    'type': 'warn'
                })
            else:
                self.socketio.emit('debug', {
                    'message': f'Addresses resolved (base: 0x{self.hc.host_base:X})',
                    'type': 'success'
                })

            # Swap disc LAST — doesn't affect RAM/addresses, just ensures
            # the game reads from the correct ISO file going forward.
            iso_path = self.default_iso
            if iso_path and self.hc.qmp:
                time.sleep(0.3)
                self.socketio.emit('debug', {
                    'message': f'Swapping disc to {os.path.basename(iso_path)}...',
                    'type': 'info'
                })
                self.hc.qmp.change_disc(iso_path)

            # Resume polling now that snapshot is fully loaded
            self.hc.resume_polling()

            # Start pass leader loop if enabled
            if self._pass_leader:
                time.sleep(1)  # Wait 1 second after snapshot
                self._start_pass_leader_loop()
        except Exception as e:
            # Always resume polling even if snapshot fails
            self.hc.resume_polling()
            self.socketio.emit('debug', {'message': f'Snapshot load failed: {e}', 'type': 'error'})

    def _press_xbox_button(self, button: str) -> bool:
        """Press an Xbox controller button via xdotool to xemu window"""
        try:
            # Use DISPLAY from environment or default to :1 for Selkies
            env = os.environ.copy()
            display = env.get('DISPLAY', ':1')
            env['DISPLAY'] = display
            self.socketio.emit('debug', {'message': f'Using DISPLAY={display}', 'type': 'info'})

            # First find xemu window
            find_result = subprocess.run(
                ['xdotool', 'search', '--name', 'xemu'],
                env=env,
                capture_output=True,
                text=True,
                timeout=5
            )

            if find_result.returncode != 0 or not find_result.stdout.strip():
                self.socketio.emit('debug', {'message': f'xemu window not found: {find_result.stderr}', 'type': 'error'})
                return False

            window_id = find_result.stdout.strip().split('\n')[0]
            self.socketio.emit('debug', {'message': f'Found xemu window: {window_id}', 'type': 'info'})

            # Send key to that window with keydown, delay, keyup for proper hold
            key_result = subprocess.run(
                ['xdotool', 'key', '--window', window_id, '--delay', '1000', button],
                env=env,
                capture_output=True,
                text=True,
                timeout=5
            )

            if key_result.returncode != 0:
                self.socketio.emit('debug', {'message': f'xdotool key error: {key_result.stderr}', 'type': 'error'})
                return False

            self.socketio.emit('debug', {'message': f'Sent {button} to xemu', 'type': 'success'})
            return True
        except Exception as e:
            self.socketio.emit('debug', {'message': f'Button press failed: {e}', 'type': 'error'})
            return False

    def _start_pass_leader_loop(self):
        """Start B...A...B...A loop for passing leader via QMP controller input"""
        if self._pass_leader_thread is not None:
            return  # Already running

        def _loop():
            self.socketio.emit('debug', {'message': 'Pass leader loop started (B...A via QMP)', 'type': 'info'})
            time.sleep(5)  # Initial delay before first press
            while self._pass_leader:
                try:
                    # Press B button
                    self.socketio.emit('debug', {'message': 'Pressing B button...', 'type': 'info'})
                    self._press_xbox_button('b')
                    time.sleep(5)
                    if not self._pass_leader:
                        break

                    # Press A button
                    self.socketio.emit('debug', {'message': 'Pressing A button...', 'type': 'info'})
                    self._press_xbox_button('a')
                    time.sleep(5)
                except Exception as e:
                    self.socketio.emit('debug', {'message': f'Pass leader error: {e}', 'type': 'error'})
                    time.sleep(5)
            self.socketio.emit('debug', {'message': 'Pass leader loop stopped', 'type': 'info'})
            self._pass_leader_thread = None

        import threading
        self._pass_leader_thread = threading.Thread(target=_loop, daemon=True)
        self._pass_leader_thread.start()

    def _start_warmup_loop(self):
        """Spam A button to start match for warmup mode"""
        if self._warmup_thread is not None:
            return  # Already running

        def _loop():
            self.socketio.emit('debug', {'message': 'Warmup: A button loop started', 'type': 'info'})
            time.sleep(5)  # Initial delay
            while self.hc._warmup_mode:
                try:
                    self._press_xbox_button('a')
                    time.sleep(5)
                except Exception as e:
                    self.socketio.emit('debug', {'message': f'Warmup loop error: {e}', 'type': 'error'})
                    time.sleep(5)
            self.socketio.emit('debug', {'message': 'Warmup: A button loop stopped', 'type': 'info'})
            self._warmup_thread = None

        import threading
        self._warmup_thread = threading.Thread(target=_loop, daemon=True)
        self._warmup_thread.start()

    def _on_state_update(self, state: GameState):
        """Callback when HaloCaster gets new state"""
        # Broadcast to all connected clients at full 10Hz
        state_dict = state.to_dict()
        state_dict['connected'] = self.hc.connected
        # In warmup mode, hide players 0-3 from the live scoreboard
        if self.hc._warmup_mode:
            state_dict['players'] = [p for p in state_dict['players'] if p['index'] > 3]
            state_dict['player_count'] = len(state_dict['players'])
        self.socketio.emit('state', state_dict)

        # Record for theater mode if enabled
        if self._recording and state.life_cycle == LifeCycle.IN_GAME:
            self._game_history.append(state)

        # Push live scoreboard to VPS during game
        if self._live_push_enabled and state.life_cycle == LifeCycle.IN_GAME:
            self._push_live_scoreboard(state)

        # Auto-export on transition to post-game
        if (self._auto_export and
            state.life_cycle == LifeCycle.POST_GAME and
            self._last_life_cycle == LifeCycle.IN_GAME):
            self._do_auto_export(state)

        self._last_life_cycle = state.life_cycle

    def _push_live_scoreboard(self, state: GameState):
        """Push live scoreboard data to VPS"""
        if not state.players:
            return

        # Build team data
        red_team = {'players': [], 'score': 0}
        blue_team = {'players': [], 'score': 0}

        for p in state.players:
            player_data = {
                'name': p.name,
                'kills': p.game.kills,
                'deaths': p.game.deaths,
                'assists': p.game.assists,
                'headshots': p.total_headshots,
                'best_spree': p.game.best_spree,
                'kd_ratio': p.kd_ratio,
                'team': p.team,
                'team_name': p.team_name,
                'mac_address': p.identity.get_mac_with_fallback(p.name),
            }
            if p.team == Team.RED:
                red_team['players'].append(player_data)
                red_team['score'] += p.game.kills
            elif p.team == Team.BLUE:
                blue_team['players'].append(player_data)
                blue_team['score'] += p.game.kills
            else:
                # FFA or other - put in red team for now
                red_team['players'].append(player_data)

        self.sftp.push_scoreboard(
            red_team, blue_team,
            state.variant.game_type_name,
            state.variant.map_name
        )

    def _do_auto_export(self, state: GameState):
        """Perform auto-export when game ends - XLSX, theater CSV, and SFTP upload"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            # In warmup mode, filter out players 0-3 from exports
            export_state = state
            if self.hc._warmup_mode:
                from copy import copy
                export_state = copy(state)
                export_state.players = [p for p in state.players if p.index > 3]

            # Export XLSX with stats
            xlsx_path = self.exporter.export_xlsx(export_state, timestamp)
            print(f"[Web] Auto-exported XLSX: {xlsx_path}")

            # Export identity as separate XLSX (matching Windows behavior)
            identity_path = self.exporter.export_identity_xlsx(export_state, timestamp)
            print(f"[Web] Auto-exported identity: {identity_path}")

            # Export theater mode movement data (skip in warmup mode)
            movement_data = self.hc.get_movement_data()
            theater_path = None
            if movement_data and not self.hc._warmup_mode:
                theater_path = self.exporter.export_theater_movement(
                    movement_data,
                    state.variant.map_name,
                    f"{timestamp}_theater.csv"
                )
                print(f"[Web] Auto-exported theater: {theater_path}")

            self.socketio.emit('debug', {
                'message': f'Auto-exported: {xlsx_path}',
                'type': 'success'
            })

            # SFTP upload if enabled
            if self.sftp.is_enabled():
                # Upload stats XLSX + identity XLSX
                self.sftp.upload_stats(xlsx_path, identity_path, self._on_sftp_complete)

                # Upload theater CSV
                if theater_path:
                    self.sftp.upload_theater(theater_path, self._on_sftp_theater_complete)

        except Exception as e:
            print(f"[Web] Auto-export failed: {e}")
            self.socketio.emit('debug', {
                'message': f'Auto-export failed: {e}',
                'type': 'error'
            })

    def _on_sftp_complete(self, success: bool, message: str):
        """Callback when SFTP upload completes"""
        if success:
            print(f"[Web] SFTP upload complete: {message}")
            self.socketio.emit('debug', {
                'message': f'SFTP upload: {message}',
                'type': 'success'
            })
        else:
            print(f"[Web] SFTP upload failed: {message}")
            self.socketio.emit('debug', {
                'message': f'SFTP failed: {message}',
                'type': 'error'
            })

    def _on_sftp_theater_complete(self, success: bool, message: str):
        """Callback when theater SFTP upload completes"""
        if success:
            print(f"[Web] Theater SFTP upload complete: {message}")
        else:
            print(f"[Web] Theater SFTP upload failed: {message}")

    def _auto_launch_xemu(self):
        """Auto-launch xemu if enabled - runs exactly once at startup"""
        if self._auto_launch_done:
            return
        self._auto_launch_done = True
        if not self._auto_launch:
            print("[Web] Auto-launch disabled in config, skipping")
            return
        if self.xemu_proc and self.xemu_proc.poll() is None:
            print("[Web] xemu already running, skipping auto-launch")
            return
        time.sleep(2)  # Wait for server to be ready
        print("[Web] Auto-launching xemu...")
        try:
            # Launch xemu
            import os as _os
            env = _os.environ.copy()
            if 'DISPLAY' not in env:
                env['DISPLAY'] = ':99'
            env.setdefault('SDL_AUDIODRIVER', 'dummy')
            env.setdefault('QEMU_AUDIO_DRV', 'none')
            env.setdefault('LC_ALL', 'C')
            cmd = [self.xemu_path, '-qmp', f'tcp:0.0.0.0:{self.qmp_port},server,nowait']
            if self.default_iso and _os.path.exists(self.default_iso):
                cmd.extend(['-dvd_path', self.default_iso])
            self.xemu_proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            print(f"[Web] xemu started with PID: {self.xemu_proc.pid}")
            time.sleep(3)  # Wait for xemu to start
            # Auto-connect
            if self.hc.connect():
                self.hc.add_callback(self._on_state_update)
                self.hc.start_polling(hz=10.0)
                print("[Web] Auto-hooked into xemu!")
                # Load snapshot
                import threading
                threading.Thread(target=self._send_snapshot, daemon=True).start()
        except Exception as e:
            print(f"[Web] Auto-launch failed: {e}")

    def run(self):
        """Run the web server"""
        print(f"[Web] Starting server on http://{self.host}:{self.port}")

        # Auto-create virtual Xbox 360 controllers (Bot Pad 1-4) on startup
        result = self._vpad_manager.create_all()
        if result.get('success'):
            print(f"[Web] Virtual controllers ready: {result['created']}/4 pads created")
            self._keyboard_bridge.start()
        else:
            print(f"[Web] Virtual controllers failed: {result.get('error', result)}")

        # Auto-launch in background
        import threading
        threading.Thread(target=self._auto_launch_xemu, daemon=True).start()
        self.socketio.run(self.app, host=self.host, port=self.port, allow_unsafe_werkzeug=True)
