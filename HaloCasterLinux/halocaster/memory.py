"""
Linux Memory Reader using process_vm_readv()
High-performance scatter/gather memory reading
"""

import ctypes
import ctypes.util
import struct
import os
from typing import List, Tuple, Optional

# Load libc
libc = ctypes.CDLL(ctypes.util.find_library('c'), use_errno=True)


class iovec(ctypes.Structure):
    """I/O vector for scatter/gather operations"""
    _fields_ = [
        ("iov_base", ctypes.c_void_p),
        ("iov_len", ctypes.c_size_t)
    ]


# Configure process_vm_readv
libc.process_vm_readv.argtypes = [
    ctypes.c_int,               # pid
    ctypes.POINTER(iovec),      # local_iov
    ctypes.c_ulong,             # liovcnt
    ctypes.POINTER(iovec),      # remote_iov
    ctypes.c_ulong,             # riovcnt
    ctypes.c_ulong              # flags
]
libc.process_vm_readv.restype = ctypes.c_ssize_t

# Configure process_vm_writev for memory writing
libc.process_vm_writev.argtypes = [
    ctypes.c_int,               # pid
    ctypes.POINTER(iovec),      # local_iov
    ctypes.c_ulong,             # liovcnt
    ctypes.POINTER(iovec),      # remote_iov
    ctypes.c_ulong,             # riovcnt
    ctypes.c_ulong              # flags
]
libc.process_vm_writev.restype = ctypes.c_ssize_t


class MemoryReader:
    """
    High-performance memory reader for xemu process.
    Uses process_vm_readv() for efficient scatter/gather reads.
    """

    def __init__(self, pid: int):
        self.pid = pid
        self._verify_access()

    def _verify_access(self):
        """Verify we can access the target process"""
        if not os.path.exists(f"/proc/{self.pid}"):
            raise ProcessLookupError(f"Process {self.pid} not found")

        # Try a test read
        try:
            with open(f"/proc/{self.pid}/maps", 'r') as f:
                line = f.readline()
                if line:
                    addr = int(line.split('-')[0], 16)
                    self.read(addr, 1)
        except PermissionError:
            raise PermissionError(
                f"Cannot read process {self.pid}. "
                "Run as same user or with sudo."
            )

    def read(self, address: int, size: int) -> bytes:
        """Read memory from target process"""
        buf = ctypes.create_string_buffer(size)

        local = iovec()
        local.iov_base = ctypes.cast(buf, ctypes.c_void_p)
        local.iov_len = size

        remote = iovec()
        remote.iov_base = ctypes.c_void_p(address)
        remote.iov_len = size

        result = libc.process_vm_readv(
            self.pid,
            ctypes.byref(local), 1,
            ctypes.byref(remote), 1,
            0
        )

        if result == -1:
            errno = ctypes.get_errno()
            raise OSError(errno, f"Read failed at 0x{address:X}")

        return buf.raw[:result]

    def read_multiple(self, regions: List[Tuple[int, int]]) -> List[bytes]:
        """
        Read multiple memory regions in ONE syscall.
        regions = [(addr, size), ...]
        """
        n = len(regions)
        if n == 0:
            return []

        buffers = [ctypes.create_string_buffer(size) for _, size in regions]
        local_iovs = (iovec * n)()
        remote_iovs = (iovec * n)()

        for i, ((addr, size), buf) in enumerate(zip(regions, buffers)):
            local_iovs[i].iov_base = ctypes.cast(buf, ctypes.c_void_p)
            local_iovs[i].iov_len = size
            remote_iovs[i].iov_base = ctypes.c_void_p(addr)
            remote_iovs[i].iov_len = size

        result = libc.process_vm_readv(
            self.pid,
            local_iovs, n,
            remote_iovs, n,
            0
        )

        if result == -1:
            errno = ctypes.get_errno()
            raise OSError(errno, "Batch read failed")

        return [buf.raw for buf in buffers]

    # Convenience methods
    def read_byte(self, addr: int) -> int:
        return struct.unpack('B', self.read(addr, 1))[0]

    def read_sbyte(self, addr: int) -> int:
        return struct.unpack('b', self.read(addr, 1))[0]

    def read_ushort(self, addr: int) -> int:
        return struct.unpack('<H', self.read(addr, 2))[0]

    def read_short(self, addr: int) -> int:
        return struct.unpack('<h', self.read(addr, 2))[0]

    def read_uint(self, addr: int) -> int:
        return struct.unpack('<I', self.read(addr, 4))[0]

    def read_int(self, addr: int) -> int:
        return struct.unpack('<i', self.read(addr, 4))[0]

    def read_ulong(self, addr: int) -> int:
        return struct.unpack('<Q', self.read(addr, 8))[0]

    def read_float(self, addr: int) -> float:
        return struct.unpack('<f', self.read(addr, 4))[0]

    def read_string_unicode(self, addr: int, max_chars: int) -> str:
        data = self.read(addr, max_chars * 2)
        try:
            return data.decode('utf-16-le').split('\x00')[0]
        except:
            return ""

    def read_string_ascii(self, addr: int, max_len: int) -> str:
        data = self.read(addr, max_len)
        try:
            return data.decode('ascii').split('\x00')[0]
        except:
            return ""

    def read_bytes(self, addr: int, size: int) -> bytes:
        return self.read(addr, size)

    # Write methods
    def write(self, address: int, data: bytes) -> int:
        """Write memory to target process"""
        size = len(data)
        buf = ctypes.create_string_buffer(data)

        local = iovec()
        local.iov_base = ctypes.cast(buf, ctypes.c_void_p)
        local.iov_len = size

        remote = iovec()
        remote.iov_base = ctypes.c_void_p(address)
        remote.iov_len = size

        result = libc.process_vm_writev(
            self.pid,
            ctypes.byref(local), 1,
            ctypes.byref(remote), 1,
            0
        )

        if result == -1:
            errno = ctypes.get_errno()
            raise OSError(errno, f"Write failed at 0x{address:X}")

        return result

    def write_byte(self, addr: int, value: int):
        self.write(addr, struct.pack('B', value & 0xFF))

    def write_bool(self, addr: int, value: bool):
        self.write_byte(addr, 1 if value else 0)

    def write_ushort(self, addr: int, value: int):
        self.write(addr, struct.pack('<H', value & 0xFFFF))

    def write_int(self, addr: int, value: int):
        self.write(addr, struct.pack('<i', value))

    def write_uint(self, addr: int, value: int):
        self.write(addr, struct.pack('<I', value & 0xFFFFFFFF))


def find_xemu_pid() -> Optional[int]:
    """Find xemu process ID"""
    for pid in os.listdir('/proc'):
        if pid.isdigit():
            try:
                with open(f'/proc/{pid}/comm', 'r') as f:
                    if 'xemu' in f.read().strip().lower():
                        return int(pid)
            except (IOError, PermissionError):
                pass
    return None
