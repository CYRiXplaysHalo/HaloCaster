"""
QMP (QEMU Machine Protocol) Client
Used for Xbox virtual address to host address translation
"""

import socket
import json
from typing import Optional, Dict, Any


class QMPError(Exception):
    """QMP protocol error"""
    pass


class QMPClient:
    """
    QEMU Machine Protocol client.
    Connects to xemu's QMP socket for address translation.
    """

    def __init__(self, host: str = 'localhost', port: int = 4444):
        self.host = host
        self.port = port
        self.sock: Optional[socket.socket] = None
        self._connected = False

    def connect(self) -> bool:
        """Connect to QMP server"""
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(10)
            self.sock.connect((self.host, self.port))

            # Read greeting
            greeting = self._read_response()
            if 'QMP' not in greeting:
                raise QMPError(f"Invalid QMP greeting: {greeting}")

            # Negotiate capabilities
            resp = self._send_cmd({"execute": "qmp_capabilities"})
            if 'return' not in resp:
                raise QMPError("Capability negotiation failed")

            self._connected = True
            return True

        except socket.error as e:
            raise QMPError(
                f"Cannot connect to QMP at {self.host}:{self.port}\n"
                f"Make sure xemu is running with: "
                f"-qmp tcp:localhost:{self.port},server,nowait\n"
                f"Error: {e}"
            )

    def _send_cmd(self, cmd: Dict[str, Any]) -> Dict[str, Any]:
        """Send command and get response"""
        msg = json.dumps(cmd) + '\n'
        self.sock.send(msg.encode())
        return self._read_response()

    def _read_response(self) -> Dict[str, Any]:
        """Read JSON response from socket, skipping QMP event messages.
        Keeps reading until a non-event response arrives (handles event bursts
        that can occur after ISO reload or snapshot load)."""
        data = b''
        while True:
            # Read until we have at least one complete line
            while b'\n' not in data:
                chunk = self.sock.recv(4096)
                if not chunk:
                    raise QMPError("Connection closed")
                data += chunk

            # Split into complete lines + remainder
            parts = data.split(b'\n')
            remainder = parts[-1]  # Possibly incomplete line
            complete_lines = parts[:-1]

            for line_bytes in complete_lines:
                line = line_bytes.decode().strip()
                if not line:
                    continue
                try:
                    resp = json.loads(line)
                    if 'event' not in resp:
                        return resp
                    # Event message — skip it
                except json.JSONDecodeError:
                    continue

            # All complete lines were events; keep reading for actual response
            data = remainder

    def human_command(self, cmd: str) -> str:
        """Execute human monitor command"""
        resp = self._send_cmd({
            "execute": "human-monitor-command",
            "arguments": {"command-line": cmd}
        })
        return resp.get('return', '')

    def gva2gpa(self, addr: int) -> int:
        """Guest Virtual Address -> Guest Physical Address"""
        result = self.human_command(f"gva2gpa {addr}")

        if 'gpa: ' in result:
            gpa_hex = result.split('gpa: ')[1].split()[0].replace('0x', '')
            return int(gpa_hex, 16)

        if 'Unmapped' in result:
            raise QMPError(
                f"Address 0x{addr:X} is unmapped. "
                "Make sure Halo 2 is loaded to the main menu."
            )

        raise QMPError(f"gva2gpa(0x{addr:X}) failed: {result}")

    def gpa2hva(self, addr: int) -> int:
        """Guest Physical Address -> Host Virtual Address"""
        result = self.human_command(f"gpa2hva {addr}")

        if ' is ' in result:
            hva_hex = result.split(' is ')[1].strip()
            return int(hva_hex, 16)

        raise QMPError(f"gpa2hva(0x{addr:X}) failed: {result}")

    def translate(self, xbox_vaddr: int) -> int:
        """Full translation: Xbox Virtual -> Host Virtual"""
        gpa = self.gva2gpa(xbox_vaddr)
        hva = self.gpa2hva(gpa)
        return hva

    def translate_verbose(self, xbox_vaddr: int) -> dict:
        """Full translation with intermediate values for diagnostics"""
        gpa = self.gva2gpa(xbox_vaddr)
        hva = self.gpa2hva(gpa)
        print(f"[QMP] translate(0x{xbox_vaddr:X}): GPA=0x{gpa:X} → HVA=0x{hva:X}")
        return {'gva': f'0x{xbox_vaddr:X}', 'gpa': f'0x{gpa:X}', 'hva': f'0x{hva:X}',
                'gpa_int': gpa, 'hva_int': hva}

    def info_block(self) -> str:
        """List block devices (find DVD drive name)"""
        return self.human_command("info block")

    def change_disc(self, iso_path: str, device: str = None) -> str:
        """Hot-swap the DVD/CD-ROM disc image via QMP.
        Uses blockdev-change-medium (handles paths with spaces correctly).
        Auto-detects the device name if not provided."""
        if device is None:
            device = self._find_dvd_device()
        print(f"[QMP] Changing disc: {device} → {iso_path}")
        # Eject first to unlock the tray
        self.human_command(f"eject -f {device}")
        # Use native QMP command (JSON) so paths with spaces/parens work
        resp = self._send_cmd({
            "execute": "blockdev-change-medium",
            "arguments": {
                "device": device,
                "filename": iso_path,
                "format": "raw"
            }
        })
        if 'error' in resp:
            err = resp['error'].get('desc', str(resp['error']))
            print(f"[QMP] blockdev-change-medium error: {err}")
            return err
        print(f"[QMP] Disc changed to {iso_path}")
        return ''

    def _find_dvd_device(self) -> str:
        """Auto-detect the DVD/CD-ROM device name from info block output.
        Falls back to 'ide0-cd1' (xemu's default)."""
        try:
            info = self.info_block()
            # Look for removable device with 'cd' in name
            for line in info.split('\n'):
                line = line.strip()
                # Format: "ide0-cd1 (#block123): /path/to/file.iso (raw, read-only)"
                # or: "ide0-cd1: [not inserted]"
                if 'cd' in line and ('removable' in line or ':' in line):
                    device = line.split(':')[0].split('(')[0].strip()
                    if device:
                        print(f"[QMP] Auto-detected DVD device: {device}")
                        return device
        except Exception as e:
            print(f"[QMP] Device auto-detect failed: {e}")
        return 'ide0-cd1'  # xemu default

    def reconnect(self) -> bool:
        """Close and reopen QMP connection (fresh socket, fresh negotiation)"""
        print("[QMP] Reconnecting (fresh socket)...")
        self.close()
        return self.connect()

    def drain_events(self):
        """Read and discard any queued QMP events to prevent socket backlog"""
        if not self.sock:
            return
        try:
            self.sock.setblocking(False)
            while True:
                try:
                    data = self.sock.recv(4096)
                    if not data:
                        break
                except BlockingIOError:
                    break  # No more data queued
        except Exception:
            pass
        finally:
            if self.sock:
                self.sock.settimeout(10)

    @property
    def connected(self) -> bool:
        return self._connected

    def close(self):
        """Close connection"""
        if self.sock:
            try:
                self.sock.close()
            except:
                pass
            self.sock = None
        self._connected = False
