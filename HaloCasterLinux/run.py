#!/usr/bin/env python3
"""
HaloCaster Linux - Main Entry Point
Real-time Halo 2 stats from xemu on Linux
"""

import argparse
import sys
import subprocess
import time
import os
import signal


def launch_xemu(xemu_path: str, qmp_port: int, iso_path: str = None) -> subprocess.Popen:
    """Launch xemu with QMP enabled"""
    if not os.path.exists(xemu_path):
        print(f"[ERROR] xemu not found at: {xemu_path}")
        return None

    # Build command line
    cmd = [xemu_path, '-qmp', f'tcp:0.0.0.0:{qmp_port},server,nowait']

    if iso_path:
        if not os.path.exists(iso_path):
            print(f"[ERROR] ISO not found: {iso_path}")
            return None
        cmd.extend(['-dvd_path', iso_path])

    print(f"[*] Launching xemu: {' '.join(cmd)}")

    # Set display environment
    env = os.environ.copy()
    if 'DISPLAY' not in env:
        env['DISPLAY'] = ':99'
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    env.setdefault('QEMU_AUDIO_DRV', 'none')
    env.setdefault('LC_ALL', 'C')

    try:
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True
        )

        # Wait for xemu to start and QMP to be available
        print("[*] Waiting for xemu to start...")
        time.sleep(3)

        if proc.poll() is not None:
            # Process exited
            stderr = proc.stderr.read().decode()
            print(f"[ERROR] xemu failed to start: {stderr}")
            return None

        print(f"[+] xemu started (PID: {proc.pid})")
        return proc

    except Exception as e:
        print(f"[ERROR] Failed to launch xemu: {e}")
        return None


def main():
    parser = argparse.ArgumentParser(
        description='HaloCaster Linux - Halo 2 Stats from xemu'
    )
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=5000,
        help='Web server port (default: 5000)'
    )
    parser.add_argument(
        '--qmp-port', '-q',
        type=int,
        default=4444,
        help='xemu QMP port (default: 4444)'
    )
    parser.add_argument(
        '--host',
        type=str,
        default='0.0.0.0',
        help='Web server host (default: 0.0.0.0)'
    )
    parser.add_argument(
        '--cli',
        action='store_true',
        help='Run in CLI mode (no web server)'
    )
    parser.add_argument(
        '--launch',
        action='store_true',
        help='Launch xemu before connecting'
    )
    parser.add_argument(
        '--xemu-path',
        type=str,
        default='/opt/squashfs-root/usr/bin/xemu',
        help='Path to xemu binary (default: /opt/squashfs-root/usr/bin/xemu)'
    )
    parser.add_argument(
        '--iso',
        type=str,
        help='Path to ISO file to load in xemu'
    )

    args = parser.parse_args()

    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║           HaloCaster Linux v1.0.0                        ║
    ║           Real-time Halo 2 Stats from xemu               ║
    ╚═══════════════════════════════════════════════════════════╝
    """)

    xemu_proc = None
    if args.launch:
        xemu_proc = launch_xemu(args.xemu_path, args.qmp_port, args.iso)
        if not xemu_proc:
            sys.exit(1)

    from halocaster.engine import HaloCaster

    if args.cli:
        # CLI mode
        run_cli(args.qmp_port)
    else:
        # Web server mode
        run_web(args.host, args.port, args.qmp_port)


def run_cli(qmp_port: int):
    """Run in CLI mode with console output"""
    import time
    import os
    from halocaster.engine import HaloCaster
    from halocaster.offsets import LifeCycle

    hc = HaloCaster(qmp_port=qmp_port)

    print(f"[*] Connecting to xemu (QMP port {qmp_port})...")

    if not hc.connect():
        print("[!] Failed to connect. Make sure:")
        print(f"    - xemu is running with: -qmp tcp:localhost:{qmp_port},server,nowait")
        print("    - Halo 2 is loaded to the main menu")
        print("    - You have permission to read xemu's memory")
        sys.exit(1)

    print("[+] Connected! Starting 10Hz polling...")
    print("[*] Press Ctrl+C to stop\n")

    try:
        while True:
            state = hc.get_game_state()

            # Clear screen
            os.system('clear')

            print("═" * 60)
            print("  HALOCASTER LINUX - LIVE STATS")
            print("═" * 60)

            if state.life_cycle == LifeCycle.IN_GAME:
                print(f"\n  Map: {state.variant.map_name}")
                print(f"  Mode: {state.variant.game_type_name}")
                print(f"  Time: {state.variant.duration_str}")
                print(f"  Players: {len(state.players)}")
                print("\n" + "─" * 60)
                print(f"  {'Player':<16} {'K':>4} {'D':>4} {'A':>4} {'K/D':>6} {'Spree':>6}")
                print("─" * 60)

                for p in sorted(state.players, key=lambda x: x.game.kills, reverse=True):
                    print(f"  {p.name:<16} {p.game.kills:>4} {p.game.deaths:>4} "
                          f"{p.game.assists:>4} {p.kd_ratio:>6.2f} {p.game.best_spree:>6}")
            else:
                cycle_names = {
                    0: "None", 1: "Pre-game", 2: "In Lobby",
                    3: "In Game", 4: "Post Game", 5: "Leaving",
                    6: "Joining", 7: "Matchmaking"
                }
                print(f"\n  Status: {cycle_names.get(state.life_cycle, 'Unknown')}")
                print("\n  Waiting for game to start...")

            print("\n" + "═" * 60)
            print("  Press Ctrl+C to stop")

            time.sleep(0.1)  # 10Hz

    except KeyboardInterrupt:
        print("\n[*] Stopping...")
    finally:
        hc.disconnect()


def run_web(host: str, port: int, qmp_port: int):
    """Run with web server"""
    from halocaster.engine import HaloCaster
    from halocaster.web import HaloCasterWeb

    hc = HaloCaster(qmp_port=qmp_port)
    web = HaloCasterWeb(hc, host=host, port=port)

    print(f"[*] Starting web server...")
    print(f"[*] Open http://localhost:{port} in your browser")
    print(f"[*] QMP port: {qmp_port}")
    print(f"[*] Press Ctrl+C to stop\n")

    try:
        web.run()
    except KeyboardInterrupt:
        print("\n[*] Stopping...")
        hc.disconnect()


if __name__ == '__main__':
    main()
