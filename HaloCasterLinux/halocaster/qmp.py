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
        """Read JSON response from socket"""
        data = b''
        while b'\n' not in data:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise QMPError("Connection closed")
            data += chunk

        # May receive multiple JSON objects, get the relevant one
        for line in data.decode().strip().split('\n'):
            if line:
                resp = json.loads(line)
                # Skip event messages
                if 'event' not in resp:
                    return resp
        return {}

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
