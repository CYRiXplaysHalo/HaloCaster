# HaloCaster Linux

Real-time Halo 2 stats from xemu on Linux.

## Features

- **Real-time 10Hz polling** using `process_vm_readv()` for minimal overhead
- **Web dashboard** with live updating scoreboard via WebSocket
- **XLSX export** for final game stats (same format as Windows HaloCaster)
- **CSV export** for live stats and theater mode recording
- **CLI mode** for headless operation

## Requirements

- Linux (tested on Ubuntu 20.04+)
- Python 3.8+
- xemu with QMP enabled
- Same user as xemu OR root/sudo access

## Installation

```bash
cd HaloCasterLinux
pip install -r requirements.txt
```

## Usage

### 1. Launch xemu with QMP enabled

```bash
xemu -qmp tcp:localhost:4444,server,nowait
```

Or add to your shortcut/launch script.

### 2. Load Halo 2 to the main menu

### 3. Run HaloCaster

**Web mode (default):**
```bash
python run.py
```
Then open http://localhost:5000 in your browser.

**CLI mode:**
```bash
python run.py --cli
```

**Custom ports:**
```bash
python run.py --port 8080 --qmp-port 4444
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--port, -p` | 5000 | Web server port |
| `--qmp-port, -q` | 4444 | xemu QMP port |
| `--host` | 0.0.0.0 | Web server bind address |
| `--cli` | - | Run in CLI mode (no web server) |

## Exports

- **XLSX** - Full game stats with multiple sheets (Scoreboard, Medals, Weapons)
- **CSV Live** - Current snapshot for external tools
- **CSV Theater** - Recorded game history for replay analysis

All exports saved to `./stats/` directory.

## Permissions

HaloCaster needs to read xemu's process memory. Options:

1. **Run as same user** who started xemu (recommended)
2. **Run with sudo**
3. **Add CAP_SYS_PTRACE capability:**
   ```bash
   sudo setcap cap_sys_ptrace+ep $(which python3)
   ```

## How It Works

1. **QMP** (QEMU Machine Protocol) translates Xbox virtual addresses to host addresses
2. **process_vm_readv()** reads multiple memory regions in one syscall (10 syscalls/sec vs 500+)
3. **WebSocket** pushes updates to the browser in real-time

## Troubleshooting

**"xemu not running"**
- Make sure xemu is running before starting HaloCaster

**"Cannot connect to QMP"**
- Ensure xemu was launched with `-qmp tcp:localhost:4444,server,nowait`

**"Permission denied"**
- Run as same user as xemu, or use sudo

**"Address unmapped"**
- Load Halo 2 to the main menu before connecting
