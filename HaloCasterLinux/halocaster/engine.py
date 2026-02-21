"""
HaloCaster Engine
Core stat reading and polling logic
"""

import re
import struct
import time
import threading
from datetime import datetime
from typing import Optional, Callable, List, Dict

from .memory import MemoryReader, find_xemu_pid
from .qmp import QMPClient, QMPError
from .offsets import (
    XBE_BASE, Offsets, LifeCycle, GameType, Team,
    PLAYER_STRIDE, WEAPON_STAT_SIZE, MAX_PLAYERS, MAX_WEAPONS,
    WEAPONS, get_map_name, GAME_STATE_PLAYER_STRIDE,
    GameStatePlayerOffsets, ProfileOffsets, SESSION_PLAYER_STRIDE,
    LOBBY_PLAYER_STRIDE
)
from .stats import (
    GameStats, WeaponStats, PlayerStats,
    VariantInfo, GameState, parse_weapon_stats,
    PlayerIdentity, EmblemInfo
)
from .player_tracker import PlayerTracker, MovementLogger


class HaloCaster:
    """
    Main HaloCaster engine.
    Reads Halo 2 stats from xemu at configurable rate.
    """

    def __init__(self, qmp_port: int = 4444):
        self.qmp_port = qmp_port
        self.qmp: Optional[QMPClient] = None
        self.mem: Optional[MemoryReader] = None
        self.host_base: int = 0

        # Resolved addresses
        self._addr_game_stats: int = 0
        self._addr_weapon_stats: int = 0
        self._addr_life_cycle: int = 0
        self._addr_variant_info: int = 0
        self._addr_session_players: int = 0
        self._addr_results_extra: int = 0
        self._addr_profile_enabled: int = 0
        self._addr_game_state_players: int = 0

        # Per-offset physical address overrides (set by page table walker)
        self._pa_overrides: Dict[str, int] = {}

        # State
        self._connected = False
        self._running = False
        self._poll_thread: Optional[threading.Thread] = None
        self._current_state: Optional[GameState] = None
        self._game_start_time: Optional[datetime] = None
        self._callbacks: List[Callable[[GameState], None]] = []
        self._last_life_cycle: int = 0
        self._dedi_mode: bool = True  # Default enabled
        self._warmup_mode: bool = False  # Warmup: local spawns until 3+ players
        self._auto_export: bool = True  # Auto export on post-game
        self._paused = False  # Pause polling (e.g. during snapshot load)
        self._garbage_count: int = 0  # Consecutive garbage reads (stale addresses)
        self._garbage_resolves: int = 0  # How many times we've re-resolved without success
        self._garbage_next_threshold: int = 5  # Next garbage count to trigger re-resolve

        # Player tracking - preserves stats for quit players
        self._player_tracker = PlayerTracker()
        # Movement logging for theater mode
        self._movement_logger = MovementLogger()

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def running(self) -> bool:
        return self._running

    @property
    def current_state(self) -> Optional[GameState]:
        return self._current_state

    def connect(self) -> bool:
        """Connect to xemu and resolve addresses"""
        print("[HaloCaster] Connecting...")

        # Find xemu process
        pid = find_xemu_pid()
        if not pid:
            print("[ERROR] xemu not running!")
            return False
        print(f"[HaloCaster] Found xemu PID: {pid}")

        # Connect to QMP
        try:
            self.qmp = QMPClient('localhost', self.qmp_port)
            self.qmp.connect()
            print(f"[HaloCaster] QMP connected on port {self.qmp_port}")
        except QMPError as e:
            print(f"[ERROR] {e}")
            return False

        # Open memory reader
        try:
            self.mem = MemoryReader(pid)
            print("[HaloCaster] Memory reader initialized")
        except (PermissionError, ProcessLookupError) as e:
            print(f"[ERROR] {e}")
            return False

        # Resolve base address
        print("[HaloCaster] Resolving addresses...")
        try:
            self.host_base = self.qmp.translate(0x80000000) + 0x5C000
            print(f"[HaloCaster] Host base: 0x{self.host_base:X}")

            # Calculate addresses
            self._addr_game_stats = self.host_base + Offsets.GAME_STATS
            self._addr_weapon_stats = self.host_base + Offsets.WEAPON_STATS
            self._addr_life_cycle = self.host_base + Offsets.LIFE_CYCLE
            self._addr_variant_info = self.host_base + Offsets.VARIANT_INFO
            self._addr_session_players = self.host_base + Offsets.SESSION_PLAYERS
            self._addr_results_extra = self.host_base + Offsets.GAME_RESULTS_EXTRA
            self._addr_profile_enabled = self.host_base + Offsets.PROFILE_ENABLED
            self._addr_game_state_players = self.host_base + Offsets.GAME_STATE_PLAYERS
            self._addr_lobby_players = self.host_base + Offsets.LOBBY_PLAYERS

        except QMPError as e:
            print(f"[ERROR] Address resolution failed: {e}")
            return False

        self._connected = True
        print("[HaloCaster] Connected successfully!")

        # Only write to memory if dedi mode is on
        if self._dedi_mode:
            try:
                self._apply_dedi_mode(log=True)
            except Exception as e:
                print(f"[WARNING] Could not apply initial dedi mode: {e}")

        return True

    def add_callback(self, callback: Callable[[GameState], None]):
        """Add callback for state updates (prevents duplicates)"""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[GameState], None]):
        """Remove callback"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _notify_callbacks(self, state: GameState):
        """Notify all callbacks of state update"""
        for cb in self._callbacks:
            try:
                cb(state)
            except Exception as e:
                print(f"[WARNING] Callback error: {e}")

    def get_life_cycle(self) -> int:
        """Get current life cycle state"""
        return self.mem.read_int(self._addr_life_cycle)

    def pause_polling(self):
        """Pause the poll loop (e.g. during snapshot load)"""
        self._paused = True
        print("[HaloCaster] Polling paused")

    def resume_polling(self):
        """Resume the poll loop after pause"""
        self._paused = False
        print("[HaloCaster] Polling resumed")

    def re_resolve_addresses(self):
        """Re-resolve host_base and all derived addresses (call after snapshot load)"""
        if not self.qmp:
            return
        try:
            new_base = self.qmp.translate(0x80000000) + 0x5C000
            if new_base != self.host_base:
                print(f"[HaloCaster] host_base changed: 0x{self.host_base:X} → 0x{new_base:X}")
            self.host_base = new_base
            self._addr_game_stats = self.host_base + Offsets.GAME_STATS
            self._addr_weapon_stats = self.host_base + Offsets.WEAPON_STATS
            self._addr_life_cycle = self.host_base + Offsets.LIFE_CYCLE
            self._addr_variant_info = self.host_base + Offsets.VARIANT_INFO
            self._addr_session_players = self.host_base + Offsets.SESSION_PLAYERS
            self._addr_results_extra = self.host_base + Offsets.GAME_RESULTS_EXTRA
            self._addr_profile_enabled = self.host_base + Offsets.PROFILE_ENABLED
            self._addr_game_state_players = self.host_base + Offsets.GAME_STATE_PLAYERS
            self._addr_lobby_players = self.host_base + Offsets.LOBBY_PLAYERS
            print(f"[HaloCaster] Addresses re-resolved (base: 0x{self.host_base:X})")
        except Exception as e:
            print(f"[WARNING] Address re-resolution failed: {e}")

    def full_reconnect(self) -> dict:
        """Full reconnect: new QMP socket, new PID, re-resolve with cross-checks.
        Returns diagnostic dict showing the entire translation chain and sanity reads.
        Use after ISO reload when re_resolve_addresses alone doesn't fix garbage data."""
        diag = {}

        # 1. Re-find xemu PID (may have changed if xemu was restarted)
        pid = find_xemu_pid()
        if not pid:
            diag['error'] = 'xemu process not found'
            return diag
        diag['pid'] = pid

        old_pid = self.mem.pid if self.mem else None
        if old_pid and old_pid != pid:
            diag['pid_changed'] = f'{old_pid} → {pid}'

        # 2. Re-init memory reader
        try:
            self.mem = MemoryReader(pid)
        except Exception as e:
            diag['error'] = f'Memory reader init failed: {e}'
            return diag

        # 3. Full QMP reconnect (close socket, open new one, re-negotiate)
        try:
            if self.qmp:
                self.qmp.reconnect()
            else:
                self.qmp = QMPClient('localhost', self.qmp_port)
                self.qmp.connect()
            diag['qmp'] = 'reconnected'
        except Exception as e:
            diag['error'] = f'QMP reconnect failed: {e}'
            return diag

        # 4. Drain any pending events (reset/resume events from ISO reload)
        self.qmp.drain_events()

        # 5. Verbose translate of base address
        old_base = self.host_base
        try:
            trans = self.qmp.translate_verbose(0x80000000)
            diag['translate_base'] = trans
            new_base = trans['hva_int'] + 0x5C000
            diag['old_host_base'] = f'0x{old_base:X}'
            diag['new_host_base'] = f'0x{new_base:X}'
            diag['base_changed'] = old_base != new_base
        except Exception as e:
            diag['error'] = f'Base translation failed: {e}'
            return diag

        # 6. Verify memory contiguity (translate a second address 1MB away)
        try:
            trans2 = self.qmp.translate_verbose(0x80100000)
            expected_diff = 0x100000
            actual_diff = trans2['hva_int'] - trans['hva_int']
            diag['contiguity'] = {
                'expected': f'0x{expected_diff:X}',
                'actual': f'0x{actual_diff:X}',
                'ok': actual_diff == expected_diff
            }
            if actual_diff != expected_diff:
                diag['warning'] = 'Guest RAM NOT contiguous in host!'
        except Exception as e:
            diag['contiguity'] = f'check failed: {e}'

        # 6b. Probe identity mapping coverage at 4MB boundaries
        #     This shows which physical ranges the Xbox kernel has mapped.
        mapped_pages = []
        for page_mb in range(0, 64, 4):  # 16 x 4MB pages
            probe_va = 0x80000000 + page_mb * 1024 * 1024
            try:
                self.qmp.gva2gpa(probe_va)
                mapped_pages.append(page_mb)
            except Exception:
                pass
        diag['identity_map_4mb'] = [f'{m}-{m+4}MB' for m in mapped_pages]
        print(f"[HaloCaster] Identity-mapped 4MB pages: "
              f"{[f'{m}-{m+4}MB' for m in mapped_pages]}")

        # 7. Direct-translate the life_cycle Xbox virtual address and compare
        #    Xbox VA of life_cycle = 0x80000000 + 0x5C000 + LIFE_CYCLE offset
        lc_xbox_va = 0x80000000 + 0x5C000 + Offsets.LIFE_CYCLE
        try:
            trans_lc = self.qmp.translate_verbose(lc_xbox_va)
            offset_hva = new_base + Offsets.LIFE_CYCLE
            direct_hva = trans_lc['hva_int']
            diag['addr_verify'] = {
                'xbox_va': f'0x{lc_xbox_va:X}',
                'via_offset': f'0x{offset_hva:X}',
                'via_direct': f'0x{direct_hva:X}',
                'match': offset_hva == direct_hva
            }
            if offset_hva != direct_hva:
                # Direct translate disagrees — trust the direct result
                corrected_base = direct_hva - Offsets.LIFE_CYCLE
                diag['corrected_base'] = f'0x{corrected_base:X}'
                diag['warning'] = (
                    f'Offset math gives 0x{offset_hva:X} but direct translate gives '
                    f'0x{direct_hva:X} — using corrected base 0x{corrected_base:X}'
                )
                new_base = corrected_base
        except Exception as e:
            diag['addr_verify'] = f'failed: {e}'

        # 8. Apply the resolved base and update all derived addresses
        self.host_base = new_base
        self._addr_game_stats = self.host_base + Offsets.GAME_STATS

        self._addr_weapon_stats = self.host_base + Offsets.WEAPON_STATS
        self._addr_life_cycle = self.host_base + Offsets.LIFE_CYCLE
        self._addr_variant_info = self.host_base + Offsets.VARIANT_INFO
        self._addr_session_players = self.host_base + Offsets.SESSION_PLAYERS
        self._addr_results_extra = self.host_base + Offsets.GAME_RESULTS_EXTRA
        self._addr_profile_enabled = self.host_base + Offsets.PROFILE_ENABLED
        self._addr_game_state_players = self.host_base + Offsets.GAME_STATE_PLAYERS
        self._addr_lobby_players = self.host_base + Offsets.LOBBY_PLAYERS

        # 9. Diagnostic reads — show raw data at key offsets
        data_valid = False
        try:
            lc_raw = self.mem.read(self._addr_life_cycle, 4)
            lc_val = struct.unpack('<i', lc_raw)[0]
            diag['life_cycle_raw'] = ' '.join(f'{b:02X}' for b in lc_raw)
            diag['life_cycle_value'] = lc_val
            diag['life_cycle_valid'] = lc_val in self._VALID_LIFE_CYCLES
        except Exception as e:
            diag['life_cycle_read'] = f'FAILED: {e}'
            lc_val = -1

        try:
            vi_raw = self.mem.read(self._addr_variant_info, 0x44)
            variant_name = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
            game_type = vi_raw[0x40] if len(vi_raw) > 0x40 else -1
            diag['variant_name'] = variant_name or '(empty)'
            diag['game_type_value'] = game_type
            diag['game_type_valid'] = game_type in self._VALID_GAME_TYPES
            in_range = (lc_val in self._VALID_LIFE_CYCLES and
                       game_type in self._VALID_GAME_TYPES)
            # All-zero with empty variant is likely uninitialised memory, not real
            looks_uninit = (lc_val == 0 and game_type == 0 and not variant_name)
            data_valid = in_range and not looks_uninit
        except Exception as e:
            diag['variant_read'] = f'FAILED: {e}'

        # 10. If data looks invalid or uninitialised, scan guest RAM for XBE header
        if not data_valid:
            scan_result = self._scan_for_xbe_base(trans['hva_int'], diag)
            if scan_result is not None:
                # Found a better base — re-apply addresses and re-read
                self.host_base = scan_result
                self._addr_game_stats = self.host_base + Offsets.GAME_STATS
        
                self._addr_weapon_stats = self.host_base + Offsets.WEAPON_STATS
                self._addr_life_cycle = self.host_base + Offsets.LIFE_CYCLE
                self._addr_variant_info = self.host_base + Offsets.VARIANT_INFO
                self._addr_session_players = self.host_base + Offsets.SESSION_PLAYERS
                self._addr_results_extra = self.host_base + Offsets.GAME_RESULTS_EXTRA
                self._addr_profile_enabled = self.host_base + Offsets.PROFILE_ENABLED
                self._addr_game_state_players = self.host_base + Offsets.GAME_STATE_PLAYERS
                self._addr_lobby_players = self.host_base + Offsets.LOBBY_PLAYERS

                # Re-read diagnostics at corrected addresses
                try:
                    lc_raw = self.mem.read(self._addr_life_cycle, 4)
                    lc_val = struct.unpack('<i', lc_raw)[0]
                    diag['corrected_life_cycle'] = lc_val
                    diag['corrected_lc_valid'] = lc_val in self._VALID_LIFE_CYCLES
                except:
                    pass
                try:
                    vi_raw = self.mem.read(self._addr_variant_info, 0x44)
                    vn = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
                    gt = vi_raw[0x40] if len(vi_raw) > 0x40 else -1
                    diag['corrected_variant'] = vn or '(empty)'
                    diag['corrected_game_type'] = gt
                    diag['corrected_gt_valid'] = gt in self._VALID_GAME_TYPES
                except:
                    pass

                # Check if lobby player data is valid at the scan-found base
                lobby_valid = False
                try:
                    for pi in range(1, 4):  # slots 1-3
                        lp_addr = self._addr_lobby_players + (pi * LOBBY_PLAYER_STRIDE)
                        lp_raw = self.mem.read(lp_addr, min(LOBBY_PLAYER_STRIDE, 0x44))
                        lp_name = lp_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
                        lp_hex = ' '.join(f'{b:02x}' for b in lp_raw[:48])
                        diag[f'lobby_player_{pi}'] = {
                            'name': lp_name or '(empty)',
                            'hex_48': lp_hex,
                            'addr': f'0x{lp_addr:X}'
                        }
                        print(f"[HaloCaster] Lobby player {pi}: "
                              f"name='{lp_name or '(empty)'}' "
                              f"hex={lp_hex[:60]}...")
                        if lp_name and len(lp_name) >= 2 and all(
                            32 <= ord(c) < 127 for c in lp_name
                        ):
                            lobby_valid = True
                except Exception as e:
                    diag['lobby_player_dump_error'] = str(e)

                # Phase 4 & 5: If scan found life_cycle/variant but lobby
                # players are garbage, the physical pages are scattered.
                if not lobby_valid:
                    diag['lobby_players_valid'] = False
                    print("[HaloCaster] Lobby player data invalid at "
                          "scan base — trying page table walk...")

                    # Phase 4: Walk Xbox page tables
                    pt_result = self._resolve_via_page_tables(
                        trans['hva_int'], diag)
                    if pt_result is not None:
                        self.host_base = pt_result
                        # Re-read corrected diagnostics
                        try:
                            lc_raw = self.mem.read(self._addr_life_cycle, 4)
                            lc_val = struct.unpack('<i', lc_raw)[0]
                            diag['pt_life_cycle'] = lc_val
                        except:
                            pass

                    # Phase 5: Physical lobby player scan (fallback)
                    # Re-check if lobby data is still invalid after Phase 4
                    lobby_fixed = False
                    if pt_result is not None:
                        try:
                            lp_raw = self.mem.read(
                                self._addr_lobby_players + LOBBY_PLAYER_STRIDE,
                                32)
                            lp_name = lp_raw.decode(
                                'utf-16-le', errors='replace'
                            ).split('\x00')[0]
                            if lp_name and len(lp_name) >= 2 and all(
                                32 <= ord(c) < 127 for c in lp_name
                            ):
                                lobby_fixed = True
                        except:
                            pass

                    if not lobby_fixed:
                        print("[HaloCaster] Page table walk didn't fix "
                              "lobby data — scanning physical RAM...")
                        self._scan_for_lobby_players(trans['hva_int'], diag)

        # 11. Reset engine state for fresh start
        self._player_tracker.clear()
        self._game_start_time = None
        self._last_life_cycle = 0
        self._garbage_count = 0
        self._garbage_resolves = 0
        self._garbage_next_threshold = 5

        print(f"[HaloCaster] Full reconnect complete (base: 0x{self.host_base:X})")
        return diag

    # XBE header magic: "XBEH" = bytes 0x58 0x42 0x45 0x48
    _XBE_MAGIC = b'XBEH'

    def _try_va_resolution(self, ram_hva: int, xbe_base_va: int,
                           diag: dict, label: str) -> Optional[int]:
        """Try to resolve the correct host_base by translating user-mode VAs.

        Reads data at XBE base_address + offset via QMP page-table translation.
        If the Xbox page tables map these addresses (game is running), this gives
        the real physical locations regardless of how the kernel loaded the XBE.

        Returns corrected host_base, or None on failure."""
        info = {'base_va': f'0x{xbe_base_va:X}'}
        try:
            # Translate two VAs to check contiguity
            lc_va = xbe_base_va + Offsets.LIFE_CYCLE
            vi_va = xbe_base_va + Offsets.VARIANT_INFO

            lc_gpa = self.qmp.gva2gpa(lc_va)
            vi_gpa = self.qmp.gva2gpa(vi_va)

            expected_diff = Offsets.LIFE_CYCLE - Offsets.VARIANT_INFO
            actual_diff = lc_gpa - vi_gpa
            contiguous = (expected_diff == actual_diff)

            info['lc_va'] = f'0x{lc_va:X}'
            info['lc_gpa'] = f'0x{lc_gpa:X}'
            info['vi_gpa'] = f'0x{vi_gpa:X}'
            info['contiguous'] = contiguous

            if contiguous:
                # Physical layout is linear — compute base and use it
                phys_base = lc_gpa - Offsets.LIFE_CYCLE
                host_base = ram_hva + phys_base
                info['phys_base'] = f'0x{phys_base:X}'

                # Validate by reading actual data
                lc_raw = self.mem.read(host_base + Offsets.LIFE_CYCLE, 4)
                lc_val = struct.unpack('<i', lc_raw)[0]
                vi_raw = self.mem.read(host_base + Offsets.VARIANT_INFO, 0x44)
                gt_val = vi_raw[0x40] if len(vi_raw) > 0x40 else -1
                vn = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]

                info['life_cycle'] = lc_val
                info['game_type'] = gt_val
                info['variant'] = vn or '(empty)'

                valid = (lc_val in self._VALID_LIFE_CYCLES and
                         gt_val in self._VALID_GAME_TYPES)
                info['valid'] = valid

                print(f"[HaloCaster] VA resolution ({label}): base_va=0x{xbe_base_va:X} "
                      f"→ phys=0x{phys_base:X} lc={lc_val} gt={gt_val} "
                      f"variant='{vn}' {'✓' if valid else '✗'}")

                if valid:
                    diag[f'va_resolve_{label}'] = info
                    return host_base
            else:
                # Non-contiguous — need per-page translation (not implemented
                # yet, but log the finding for diagnostics)
                info['note'] = 'non-contiguous physical layout'
                print(f"[HaloCaster] VA resolution ({label}): non-contiguous "
                      f"(expected diff 0x{expected_diff:X}, got 0x{actual_diff:X})")

        except QMPError as e:
            info['error'] = str(e)
            print(f"[HaloCaster] VA resolution ({label}): {e}")
        except Exception as e:
            info['error'] = str(e)

        diag[f'va_resolve_{label}'] = info
        return None

    def _scan_for_xbe_base(self, ram_hva: int, diag: dict) -> Optional[int]:
        """Find the real Halo 2 XBE base in guest physical RAM.
        Returns the corrected host_base, or None if scan fails.
        ram_hva is the host virtual address of guest physical address 0.

        Strategy (in order):
          Phase 1: Try VA-based resolution using QMP page-table translation.
                   Read XBE headers found in RAM, extract base_address, then
                   translate user-mode VAs to find where data really lives.
          Phase 2: Brute-force page-aligned offsets (fallback if VA fails)."""
        print("[HaloCaster] Data invalid — scanning for correct XBE base...")
        diag['xbe_scan'] = 'scanning...'

        # ── Find XBEH headers in all 64MB ───────────────────────────────
        TOTAL_RAM = 64 * 1024 * 1024
        CHUNK_SIZE = 64 * 1024
        found_offsets = []

        try:
            for chunk_start in range(0, TOTAL_RAM, CHUNK_SIZE):
                chunk = self.mem.read(ram_hva + chunk_start, CHUNK_SIZE)
                pos = 0
                while True:
                    idx = chunk.find(self._XBE_MAGIC, pos)
                    if idx == -1:
                        break
                    found_offsets.append(chunk_start + idx)
                    pos = idx + 1
        except Exception as e:
            diag['xbe_scan_error'] = f'scan interrupted: {e}'

        diag['xbe_scan_hits'] = [f'0x{off:X}' for off in found_offsets]
        print(f"[HaloCaster] XBEH headers at: "
              f"{[f'0x{o:X}' for o in found_offsets] or 'none'}")

        # ── Phase 1: VA-based resolution ────────────────────────────────
        # For each XBEH header, read the XBE base_address field and use
        # QMP gva2gpa to translate user-mode VAs.  This leverages the
        # Xbox page tables which are correct when the game is running.
        seen_base_vas = set()
        for phys_offset in found_offsets:
            try:
                header = self.mem.read(ram_hva + phys_offset, 0x110)
                if header[:4] != self._XBE_MAGIC:
                    continue
                base_va = struct.unpack('<I', header[0x104:0x108])[0]
                image_size = struct.unpack('<I', header[0x10C:0x110])[0]
                print(f"[HaloCaster] XBE@0x{phys_offset:X}: "
                      f"base_va=0x{base_va:X} image_size=0x{image_size:X}")
                diag[f'xbe_header_0x{phys_offset:X}'] = {
                    'base_va': f'0x{base_va:X}',
                    'image_size': f'0x{image_size:X}',
                    'image_size_mb': f'{image_size / (1024*1024):.1f}MB'
                }

                if base_va == 0 or base_va >= 0x80000000:
                    continue  # Invalid or kernel-mode VA
                if base_va in seen_base_vas:
                    continue  # Already tried this base_va
                seen_base_vas.add(base_va)

                result = self._try_va_resolution(
                    ram_hva, base_va, diag, f'xbe_0x{phys_offset:X}')
                if result is not None:
                    diag['xbe_scan'] = (
                        f'VA resolution via XBE@0x{phys_offset:X} '
                        f'(base_va=0x{base_va:X})')
                    return result
            except Exception as e:
                print(f"[HaloCaster] XBE@0x{phys_offset:X}: header read failed: {e}")

        # Also try common Xbox XBE base VAs even without finding a header
        for common_va in [0x00010000, 0x00011000, 0x00020000]:
            if common_va in seen_base_vas:
                continue
            print(f"[HaloCaster] Trying common XBE base VA 0x{common_va:X}...")
            result = self._try_va_resolution(
                ram_hva, common_va, diag, f'common_0x{common_va:X}')
            if result is not None:
                diag['xbe_scan'] = f'VA resolution via common base 0x{common_va:X}'
                return result

        # ── Phase 2: targeted variant_info scan ────────────────────────
        # Scan for the variant_info structure by looking for valid UTF-16LE
        # text at the expected page-offset.  UTF-16LE printable ASCII
        # (alternating char + 0x00 bytes) is astronomically unlikely in
        # random data, making this an excellent primary discriminator.
        #
        # For a page-aligned base, variant_info lands at a fixed offset
        # within its page: VARIANT_INFO % 0x1000 = 0x0EC.  We only need
        # to read that position in each candidate page.
        print("[HaloCaster] VA resolution failed — targeted variant scan...")
        diag['xbe_phase2'] = 'scanning...'

        max_base = TOTAL_RAM - max(
            Offsets.LIFE_CYCLE + 4,
            Offsets.VARIANT_INFO + 0x44,
        )
        PAGE = 0x1000  # 4KB pages
        LC_TO_VI = Offsets.LIFE_CYCLE - Offsets.VARIANT_INFO  # relative offset
        best_score = 0
        best_base = None
        best_offset = None
        candidates_tried = 0

        for phys_offset in range(0, max_base, PAGE):
            candidates_tried += 1
            candidate_base = ram_hva + phys_offset
            try:
                # Read variant_info first (strongest signal)
                vi_raw = self.mem.read(candidate_base + Offsets.VARIANT_INFO, 0x44)
                gt_val = vi_raw[0x40] if len(vi_raw) > 0x40 else -1

                # Quick reject: check the UTF-16LE pattern.
                # Valid UTF-16LE ASCII has 0x00 as every other byte.
                # Check first 6 bytes (3 chars minimum).
                if vi_raw[1] != 0 or vi_raw[3] != 0 or vi_raw[5] != 0:
                    continue
                # The non-null bytes must be printable ASCII
                if not (32 <= vi_raw[0] < 127 and 32 <= vi_raw[2] < 127
                        and 32 <= vi_raw[4] < 127):
                    continue

                # Decode full name
                vn = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
                if not all(32 <= ord(c) < 127 for c in vn):
                    continue

                # Valid game_type?
                if gt_val not in self._VALID_GAME_TYPES:
                    continue

                # Cross-verify life_cycle at expected relative offset
                lc_raw = self.mem.read(candidate_base + Offsets.LIFE_CYCLE, 4)
                lc_val = struct.unpack('<i', lc_raw)[0]
                if lc_val not in self._VALID_LIFE_CYCLES:
                    continue

                # Score: variant name quality + non-zero bonuses
                score = min(len(vn), 16) * 2  # cap length bonus
                if lc_val > 0:
                    score += 4
                if gt_val > 0:
                    score += 3
                if ' ' in vn:
                    score += 10
                if any('a' <= c <= 'z' for c in vn):
                    score += 6

                print(f"[HaloCaster] P2 hit @0x{phys_offset:X}: lc={lc_val} "
                      f"gt={gt_val} variant='{vn}' score={score}")
                diag[f'p2_hit_0x{phys_offset:X}'] = {
                    'life_cycle': lc_val, 'game_type': gt_val,
                    'variant': vn, 'score': score
                }
                if score > best_score:
                    best_score = score
                    best_base = candidate_base
                    best_offset = phys_offset
            except Exception:
                continue

        diag['xbe_phase2'] = f'tried {candidates_tried} offsets'
        print(f"[HaloCaster] Phase 2: {candidates_tried} offsets, best={best_score}")

        if best_base is not None:
            diag['xbe_scan'] = (f'Phase 2 found base at 0x{best_offset:X} '
                                f'(score={best_score})')
            return best_base

        # ── Phase 3: direct field scan ──────────────────────────────────
        # Game data structures (life_cycle, variant_info, etc.) may not be
        # contiguous with the XBE header.  Scan the physical address range
        # where life_cycle WOULD be for any valid page-aligned base, read
        # chunks, and search for int32 values 1-7 (active life_cycle).
        # Then cross-verify variant_info at the known relative offset.
        #
        # Statistics: int32 values 1-7 appear ~1.6e-9 per 4-byte window,
        # so in ~10MB we expect ~0.004 false matches — essentially zero.
        print("[HaloCaster] Phase 3: scanning for life_cycle values in RAM...")
        diag['xbe_phase3'] = 'scanning...'

        LC_OFFSET = Offsets.LIFE_CYCLE       # 0x35E4F04
        VI_OFFSET = Offsets.VARIANT_INFO     # 0x35AD0EC
        LC_TO_VI = LC_OFFSET - VI_OFFSET     # 0x37E18 — relative distance

        # life_cycle physical address = base + LC_OFFSET
        # For base in [0, max_base], life_cycle is in [LC_OFFSET, LC_OFFSET + max_base]
        lc_scan_start = LC_OFFSET
        lc_scan_end = min(LC_OFFSET + max_base, TOTAL_RAM - 4)

        SCAN_CHUNK = 256 * 1024  # 256KB chunks for efficient reading
        p3_candidates = []  # (score, phys_base, info_dict)

        try:
            for chunk_start in range(lc_scan_start, lc_scan_end, SCAN_CHUNK):
                chunk_len = min(SCAN_CHUNK, lc_scan_end - chunk_start)
                chunk = self.mem.read(ram_hva + chunk_start, chunk_len)

                # Scan for int32 values 1-7 at 4-byte boundaries
                for i in range(0, chunk_len - 3, 4):
                    lc_val = struct.unpack_from('<i', chunk, i)[0]
                    if lc_val < 1 or lc_val > 7:
                        continue

                    lc_phys = chunk_start + i
                    # variant_info should be LC_TO_VI bytes earlier
                    vi_phys = lc_phys - LC_TO_VI

                    if vi_phys < 0 or vi_phys + 0x44 > TOTAL_RAM:
                        continue

                    # Read and verify variant_info
                    try:
                        vi_raw = self.mem.read(ram_hva + vi_phys, 0x44)
                    except Exception:
                        continue

                    gt_val = vi_raw[0x40] if len(vi_raw) > 0x40 else -1
                    if gt_val not in self._VALID_GAME_TYPES:
                        continue

                    # Require a printable UTF-16LE variant name (≥2 chars)
                    # Empty variant + gt=0 is too common — produces thousands
                    # of false hits from unrelated small integers in RAM
                    vn = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
                    if not vn or len(vn) < 2:
                        continue
                    if not all(32 <= ord(c) < 127 for c in vn):
                        continue  # Non-ASCII garbage

                    score = min(len(vn), 16) * 2  # cap length bonus
                    if lc_val > 0:
                        score += 4
                    if gt_val > 0:
                        score += 3
                    # Bonus: real variant names almost always have spaces
                    if ' ' in vn:
                        score += 10
                    # Bonus: real names have lowercase letters (proper casing)
                    if any('a' <= c <= 'z' for c in vn):
                        score += 6
                    phys_base = lc_phys - LC_OFFSET

                    info = {
                        'life_cycle': lc_val, 'game_type': gt_val,
                        'variant': vn, 'score': score,
                        'lc_phys': f'0x{lc_phys:X}', 'vi_phys': f'0x{vi_phys:X}'
                    }
                    p3_candidates.append((score, phys_base, info))

                    print(f"[HaloCaster] P3 hit: base=0x{phys_base:X} "
                          f"lc={lc_val} gt={gt_val} variant='{vn}' "
                          f"score={score}")
                    diag[f'p3_hit_0x{phys_base:X}'] = info

        except Exception as e:
            diag['xbe_phase3_error'] = str(e)

        diag['xbe_phase3'] = f'{len(p3_candidates)} hits'
        print(f"[HaloCaster] Phase 3: {len(p3_candidates)} hits")

        # Sort candidates by score (descending) and verify each
        p3_candidates.sort(key=lambda x: x[0], reverse=True)

        for score, phys_base, info in p3_candidates[:10]:
            host_base = ram_hva + phys_base
            try:
                # Re-read at the candidate base to verify (game state may
                # have changed since the scan)
                lc_raw = self.mem.read(host_base + Offsets.LIFE_CYCLE, 4)
                lc_val = struct.unpack('<i', lc_raw)[0]
                if lc_val not in self._VALID_LIFE_CYCLES:
                    print(f"[HaloCaster] P3 verify 0x{phys_base:X}: "
                          f"lc={lc_val} invalid, skipping")
                    continue

                vi_raw = self.mem.read(host_base + Offsets.VARIANT_INFO, 0x44)
                gt_val = vi_raw[0x40] if len(vi_raw) > 0x40 else -1
                vn = vi_raw[:32].decode(
                    'utf-16-le', errors='replace').split('\x00')[0]
                if gt_val not in self._VALID_GAME_TYPES:
                    print(f"[HaloCaster] P3 verify 0x{phys_base:X}: "
                          f"gt={gt_val} invalid, skipping")
                    continue

                print(f"[HaloCaster] P3 verified 0x{phys_base:X}: "
                      f"lc={lc_val} gt={gt_val} variant='{vn}' "
                      f"score={score}")

                diag['xbe_scan'] = (
                    f'Phase 3 found base at 0x{phys_base:X} '
                    f'(score={score})')
                diag['xbe_base_delta'] = (
                    f'0x{phys_base - 0x5C000:+X}'
                    if phys_base != 0x5C000 else '0 (unchanged)')
                return host_base

            except Exception:
                continue

        diag['xbe_scan'] = 'no valid game data found in RAM'
        return None

    # ── Page table walker ──────────────────────────────────────────────

    def _get_cr3(self) -> Optional[int]:
        """Read CR3 from xemu via QMP 'info registers'."""
        try:
            output = self.qmp.human_command('info registers')
            m = re.search(r'CR3=([0-9a-fA-F]+)', output)
            if m:
                return int(m.group(1), 16)
        except Exception:
            pass
        return None

    def _walk_page_table(self, ram_hva: int, va: int, cr3: int) -> Optional[int]:
        """Walk x86 non-PAE page tables in physical RAM to translate VA→PA.

        Reads the Page Directory at CR3, then follows to Page Table if needed.
        Returns the physical address, or None if the page is not present.
        """
        # Page Directory Entry
        pde_idx = (va >> 22) & 0x3FF
        pde_phys = (cr3 & 0xFFFFF000) + pde_idx * 4
        pde_raw = self.mem.read(ram_hva + pde_phys, 4)
        pde = struct.unpack('<I', pde_raw)[0]

        if not (pde & 1):  # Present bit
            return None

        if pde & 0x80:  # PS bit → 4MB superpage
            return (pde & 0xFFC00000) | (va & 0x3FFFFF)

        # 4KB page — follow to Page Table
        pt_phys = pde & 0xFFFFF000
        pte_idx = (va >> 12) & 0x3FF
        pte_phys = pt_phys + pte_idx * 4
        pte_raw = self.mem.read(ram_hva + pte_phys, 4)
        pte = struct.unpack('<I', pte_raw)[0]

        if not (pte & 1):  # Present bit
            return None

        return (pte & 0xFFFFF000) | (va & 0xFFF)

    def _resolve_via_page_tables(self, ram_hva: int, diag: dict) -> Optional[int]:
        """Phase 4: Walk Xbox page tables to find per-offset physical addresses.

        When physical memory is non-contiguous (no single base works for all
        offsets), this method walks the x86 page tables to translate each game
        structure's virtual address individually.

        Returns a synthetic host_base OR None.  When successful, sets
        self._pa_overrides with per-offset physical addresses so that
        address computation can use individual translations instead of
        base + offset.
        """
        cr3 = self._get_cr3()
        if cr3 is None:
            diag['page_table'] = 'failed to read CR3'
            print("[HaloCaster] Phase 4: could not read CR3")
            return None

        diag['cr3'] = f'0x{cr3:X}'
        print(f"[HaloCaster] Phase 4: CR3=0x{cr3:X}, walking page tables...")

        # Key offsets to translate (name, offset, is_required)
        key_offsets = [
            ('life_cycle', Offsets.LIFE_CYCLE, True),
            ('variant_info', Offsets.VARIANT_INFO, True),
            ('lobby_players', Offsets.LOBBY_PLAYERS, True),
            ('session_players', Offsets.SESSION_PLAYERS, False),
            ('game_state_players', Offsets.GAME_STATE_PLAYERS, False),
            ('game_stats', Offsets.GAME_STATS, False),
            ('weapon_stats', Offsets.WEAPON_STATS, False),
            ('profile_enabled', Offsets.PROFILE_ENABLED, False),
            ('results_extra', Offsets.GAME_RESULTS_EXTRA, False),
        ]

        # Try both VA schemes:
        # 1. Identity-mapped: 0x80000000 + 0x5C000 + offset
        # 2. User-mode: 0x10000 + offset
        va_schemes = [
            ('identity', lambda off: 0x80000000 + 0x5C000 + off),
            ('user', lambda off: 0x10000 + off),
        ]

        for scheme_name, va_fn in va_schemes:
            pa_map: Dict[str, int] = {}
            all_required = True

            for name, offset, required in key_offsets:
                va = va_fn(offset)
                pa = self._walk_page_table(ram_hva, va, cr3)

                if pa is not None:
                    pa_map[name] = pa
                    print(f"[HaloCaster]   {name}: VA 0x{va:X} → PA 0x{pa:X}")
                else:
                    if required:
                        all_required = False
                    print(f"[HaloCaster]   {name}: VA 0x{va:X} → unmapped")

            if not all_required:
                diag[f'pt_walk_{scheme_name}'] = 'required VAs unmapped'
                continue

            # Verify data at translated addresses
            try:
                lc_hva = ram_hva + pa_map['life_cycle']
                lc_raw = self.mem.read(lc_hva, 4)
                lc_val = struct.unpack('<i', lc_raw)[0]

                vi_hva = ram_hva + pa_map['variant_info']
                vi_raw = self.mem.read(vi_hva, 0x44)
                vn = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
                gt = vi_raw[0x40] if len(vi_raw) > 0x40 else -1

                print(f"[HaloCaster]   Verify: lc={lc_val} gt={gt} "
                      f"variant='{vn}'")

                if lc_val not in self._VALID_LIFE_CYCLES:
                    diag[f'pt_walk_{scheme_name}'] = f'lc={lc_val} invalid'
                    continue
                if lc_val == 0 and gt == 0 and not vn:
                    diag[f'pt_walk_{scheme_name}'] = 'data looks uninitialised'
                    continue

                # Success! Store per-offset PA overrides
                diag[f'pt_walk_{scheme_name}'] = (
                    f'OK: lc={lc_val} gt={gt} variant="{vn}" '
                    f'({len(pa_map)} offsets resolved)')

                # Build address overrides: offset_name → host address
                self._pa_overrides = {
                    name: ram_hva + pa
                    for name, pa in pa_map.items()
                }

                # Apply individual addresses
                if 'life_cycle' in self._pa_overrides:
                    self._addr_life_cycle = self._pa_overrides['life_cycle']
                if 'variant_info' in self._pa_overrides:
                    self._addr_variant_info = self._pa_overrides['variant_info']
                if 'lobby_players' in self._pa_overrides:
                    self._addr_lobby_players = self._pa_overrides['lobby_players']
                if 'session_players' in self._pa_overrides:
                    self._addr_session_players = self._pa_overrides['session_players']
                if 'game_state_players' in self._pa_overrides:
                    self._addr_game_state_players = self._pa_overrides['game_state_players']
                if 'game_stats' in self._pa_overrides:
                    self._addr_game_stats = self._pa_overrides['game_stats']
                if 'weapon_stats' in self._pa_overrides:
                    self._addr_weapon_stats = self._pa_overrides['weapon_stats']
                if 'profile_enabled' in self._pa_overrides:
                    self._addr_profile_enabled = self._pa_overrides['profile_enabled']
                if 'results_extra' in self._pa_overrides:
                    self._addr_results_extra = self._pa_overrides['results_extra']

                # Set host_base to life_cycle - offset (for any code using
                # host_base + offset directly)
                synthetic_base = self._pa_overrides['life_cycle'] - Offsets.LIFE_CYCLE
                print(f"[HaloCaster] Phase 4 ({scheme_name}): page table "
                      f"walk succeeded, {len(pa_map)} addresses resolved")
                return synthetic_base

            except Exception as e:
                diag[f'pt_walk_{scheme_name}_error'] = str(e)
                print(f"[HaloCaster]   Verify failed: {e}")
                continue

        diag['page_table'] = 'no valid mapping found'
        print("[HaloCaster] Phase 4: no valid VA→PA mapping found")
        return None

    def _scan_for_lobby_players(self, ram_hva: int, diag: dict) -> bool:
        """Phase 5: Scan physical RAM for the lobby player table.

        After ISO reload, game structures may be scattered across
        non-contiguous physical pages.  This method scans all 64MB for
        the lobby player table by looking for consecutive UTF-16LE
        gamertags at LOBBY_PLAYER_STRIDE intervals.

        Returns True if a valid lobby player address was found and applied.
        """
        print("[HaloCaster] Phase 5: scanning for lobby player table "
              "in physical RAM...")
        TOTAL_RAM = 64 * 1024 * 1024
        STRIDE = LOBBY_PLAYER_STRIDE  # 0x10C
        CHUNK = 512 * 1024  # 512KB chunks
        best = None  # (valid_count, phys_addr)

        NUM_CHECK_SLOTS = 8  # Check more slots for reliability

        try:
            for chunk_start in range(0, TOTAL_RAM - STRIDE * NUM_CHECK_SLOTS, CHUNK):
                chunk_len = min(CHUNK + STRIDE * NUM_CHECK_SLOTS, TOTAL_RAM - chunk_start)
                chunk = self.mem.read(ram_hva + chunk_start, chunk_len)

                # Scan at 4-byte alignment for UTF-16LE gamertag pattern
                for i in range(0, chunk_len - STRIDE * (NUM_CHECK_SLOTS - 1) - 6, 4):
                    # Quick check: first slot must be UTF-16LE ASCII
                    if not (chunk[i + 1] == 0 and chunk[i + 3] == 0
                            and chunk[i + 5] == 0
                            and 32 <= chunk[i] < 127
                            and 32 <= chunk[i + 2] < 127
                            and 32 <= chunk[i + 4] < 127):
                        continue

                    # Check consecutive slots at STRIDE intervals
                    name_count = 0  # Slots with actual names
                    empty_count = 0  # Empty/null slots
                    for slot in range(NUM_CHECK_SLOTS):
                        off = i + slot * STRIDE
                        if off + 6 >= chunk_len:
                            break
                        if (chunk[off + 1] == 0 and chunk[off + 3] == 0
                                and chunk[off + 5] == 0
                                and 32 <= chunk[off] < 127
                                and 32 <= chunk[off + 2] < 127
                                and 32 <= chunk[off + 4] < 127):
                            name_count += 1
                        elif (chunk[off] == 0 and chunk[off + 1] == 0
                              and chunk[off + 2] == 0 and chunk[off + 3] == 0):
                            empty_count += 1

                    # Require at least 2 actual names — empty slots alone
                    # are too common in random memory
                    total_valid = name_count + empty_count
                    if name_count >= 2 and total_valid >= 3:
                        phys = chunk_start + i
                        # Score by name count (more names = more confident)
                        score = name_count * 3 + empty_count
                        if best is None or score > best[0]:
                            best = (score, phys)
        except Exception as e:
            diag['lobby_scan_error'] = str(e)
            print(f"[HaloCaster] Phase 5 error: {e}")

        if best is None:
            diag['lobby_scan'] = 'no lobby table found'
            print("[HaloCaster] Phase 5: no lobby player table found")
            return False

        valid_count, phys_addr = best
        # The scan found the first valid name, which could be any slot.
        # Walk backwards to find slot 0, but be conservative: only walk
        # back through slots that have actual names.  Don't walk through
        # empty/zero slots — that would overshoot into unrelated memory.
        # Exception: allow exactly ONE empty slot (slot 0 is typically
        # the host account which may be empty in dedi mode).
        table_start = phys_addr
        empty_seen = 0
        for back in range(1, MAX_PLAYERS):
            prev = phys_addr - back * STRIDE
            if prev < 0:
                break
            try:
                b = self.mem.read(ram_hva + prev, 6)
                is_name = (b[1] == 0 and b[3] == 0 and b[5] == 0
                           and 32 <= b[0] < 127)
                is_empty = (b[0] == 0 and b[1] == 0 and b[2] == 0
                            and b[3] == 0)
                if is_name:
                    table_start = prev
                    empty_seen = 0  # Reset — names anchor us
                elif is_empty and empty_seen == 0:
                    # Allow one empty slot (slot 0 / dedi host)
                    table_start = prev
                    empty_seen += 1
                else:
                    break
            except Exception:
                break

        self._addr_lobby_players = ram_hva + table_start

        # Dump found lobby players for diagnostics
        score, _ = best
        diag['lobby_scan'] = (
            f'found at phys 0x{table_start:X} '
            f'(score={score})')
        print(f"[HaloCaster] Phase 5: lobby table at phys 0x{table_start:X} "
              f"(score={score})")

        for pi in range(1, 4):
            try:
                lp_addr = self._addr_lobby_players + pi * STRIDE
                lp_raw = self.mem.read(lp_addr, 32)
                lp_name = lp_raw.decode(
                    'utf-16-le', errors='replace').split('\x00')[0]
                print(f"[HaloCaster]   lobby[{pi}]: '{lp_name}'")
                diag[f'scan_lobby_{pi}'] = lp_name or '(empty)'
            except Exception:
                pass

        return True

    # Dedi mode methods
    def set_dedi_mode(self, enabled: bool):
        """Set dedicated server mode (disables profile selection)"""
        self._dedi_mode = enabled
        if enabled and self._connected and self.mem:
            life_cycle = self.get_life_cycle()
            if life_cycle == LifeCycle.IN_LOBBY:
                self._apply_dedi_mode(log=True)
        if not enabled:
            print("[HaloCaster] Dedi mode disabled — no memory writes")

    def _apply_dedi_mode(self, log: bool = False):
        """Write profile_enabled=False to memory. Caller must check _dedi_mode first."""
        try:
            self.mem.write_bool(self._addr_profile_enabled, False)
            if log:
                print("[HaloCaster] Dedi mode enabled — profile_enabled set to False")
        except Exception as e:
            print(f"[WARNING] Failed to set dedi mode: {e}")

    # Warmup mode methods
    def set_warmup_mode(self, enabled: bool):
        """Set warmup mode (spams A button to start match)"""
        self._warmup_mode = enabled
        print(f"[HaloCaster] Warmup mode {'enabled' if enabled else 'disabled'}")

    def get_player_identity(self, player_index: int) -> PlayerIdentity:
        """Read player identity (Xbox ID, MAC address)"""
        identity = PlayerIdentity()

        try:
            # Calculate game_state_player address
            player_addr = (self._addr_game_state_players + 0x4C +
                          (player_index * GAME_STATE_PLAYER_STRIDE))

            # Read Xbox identifier (8 bytes at offset 0x06)
            identity.xbox_identifier = self.mem.read_ulong(
                player_addr + GameStatePlayerOffsets.IDENTIFIER
            )

            # Read MAC address (6 bytes at offset 0x0E)
            mac_bytes = self.mem.read_bytes(
                player_addr + GameStatePlayerOffsets.MACHINE_IDENTIFIER, 6
            )
            identity.mac_address = PlayerIdentity.format_mac(mac_bytes)

        except Exception as e:
            print(f"[WARNING] Error reading identity for player {player_index}: {e}")

        return identity

    def get_player_emblem(self, player_index: int) -> EmblemInfo:
        """Read player emblem configuration"""
        emblem = EmblemInfo()

        try:
            # Session player base + profile offset
            session_addr = self._addr_session_players + (player_index * SESSION_PLAYER_STRIDE)
            # Profile is at offset 0x40 within session player (after name[32] + spawn_time[4] + gap[28])
            profile_addr = session_addr + 0x40

            # Read color values
            emblem.primary_color = self.mem.read_byte(profile_addr + ProfileOffsets.PRIMARY_COLOR)
            emblem.secondary_color = self.mem.read_byte(profile_addr + ProfileOffsets.SECONDARY_COLOR)
            emblem.tertiary_color = self.mem.read_byte(profile_addr + ProfileOffsets.TERTIARY_COLOR)
            emblem.quaternary_color = self.mem.read_byte(profile_addr + ProfileOffsets.QUATERNARY_COLOR)
            emblem.foreground = self.mem.read_byte(profile_addr + ProfileOffsets.EMBLEM_FOREGROUND)
            emblem.background = self.mem.read_byte(profile_addr + ProfileOffsets.EMBLEM_BACKGROUND)

        except Exception as e:
            print(f"[WARNING] Error reading emblem for player {player_index}: {e}")

        return emblem

    def get_variant_info(self) -> VariantInfo:
        """Read game variant information"""
        info = VariantInfo()

        try:
            info.name = self.mem.read_string_unicode(self._addr_variant_info, 16)
            info.game_type = self.mem.read_byte(self._addr_variant_info + 0x40)
            info.game_type_name = GameType.name(info.game_type)
            info.scenario = self.mem.read_string_ascii(self._addr_variant_info + 0x130, 256)
            info.map_name = get_map_name(info.scenario)
            info.start_time = self._game_start_time
        except Exception as e:
            print(f"[WARNING] Error reading variant info: {e}")

        return info

    def get_player_stats(self, player_index: int) -> PlayerStats:
        """Read all stats for a player using batch read"""
        stats = PlayerStats(index=player_index)

        # Calculate addresses
        if player_index < 5:
            game_addr = self._addr_game_stats + (player_index * PLAYER_STRIDE)
            weapon_base = self._addr_weapon_stats + (player_index * PLAYER_STRIDE)
        else:
            extra_offset = (player_index - 5) * PLAYER_STRIDE
            game_addr = self._addr_results_extra + extra_offset
            weapon_base = self._addr_results_extra + 0xDE + extra_offset

        session_addr = self._addr_session_players + (player_index * 0xA4)

        # Build regions for batch read — weapons as single contiguous block
        weapon_total = MAX_WEAPONS * WEAPON_STAT_SIZE
        regions = [
            (game_addr, 0x36),          # Game stats
            (session_addr, 0x80),       # Session player info
            (weapon_base, weapon_total), # All weapons in one read
        ]

        try:
            data = self.mem.read_multiple(regions)

            # Parse game stats
            stats.game = GameStats.from_bytes(data[0])

            # Parse session info
            session_data = data[1]
            try:
                raw_name = session_data[:32].decode('utf-16-le').split('\x00')[0]
                # Only accept printable ASCII (valid gamertags)
                if raw_name and all(0x20 <= ord(c) < 0x7F for c in raw_name):
                    stats.name = raw_name
            except:
                stats.name = ""

            # Fallback: if session_players has no name, try game_state_players
            if not stats.name:
                try:
                    gs_addr = (self._addr_game_state_players + 0x4C +
                               (player_index * GAME_STATE_PLAYER_STRIDE) +
                               GameStatePlayerOffsets.PLAYER_NAME)
                    name_bytes = self.mem.read(gs_addr, 32)
                    fallback = name_bytes.decode('utf-16-le').split('\x00')[0]
                    # Only accept printable ASCII (valid gamertags)
                    if fallback and all(0x20 <= ord(c) < 0x7F for c in fallback):
                        stats.name = fallback
                except:
                    pass

            if len(session_data) >= 0x7D:
                stats.team = session_data[0x7C]
                stats.team_name = Team.name(stats.team)

            # Parse weapon stats from contiguous block
            weapon_block = data[2]
            for w in range(MAX_WEAPONS):
                offset = w * WEAPON_STAT_SIZE
                weapon_data = weapon_block[offset:offset + WEAPON_STAT_SIZE]
                ws = parse_weapon_stats(weapon_data, w)
                if ws.kills > 0 or ws.deaths > 0 or ws.shots_fired > 0:
                    stats.weapons[ws.name] = ws

            # Read identity info
            stats.identity = self.get_player_identity(player_index)

            # Parse emblem from session_data (already read in batch)
            # Profile starts at offset 0x40 within session player
            if len(session_data) >= 0x47:
                stats.emblem.primary_color = session_data[0x40]
                stats.emblem.secondary_color = session_data[0x41]
                stats.emblem.tertiary_color = session_data[0x42]
                stats.emblem.quaternary_color = session_data[0x43]
                stats.emblem.foreground = session_data[0x45]
                stats.emblem.background = session_data[0x46]

        except Exception as e:
            print(f"[WARNING] Error reading player {player_index}: {e}")

        return stats

    def get_lobby_players(self) -> List[PlayerStats]:
        """Get players during PREGAME/IN_LOBBY from lobby_players structure.
        Names, team, and emblem all read from lobby_players (populated during pregame)."""
        players = []
        for i in range(MAX_PLAYERS):
            # Skip player 0 (always the host account)
            if i == 0:
                continue
            lobby_addr = self._addr_lobby_players + (i * LOBBY_PLAYER_STRIDE)
            try:
                lobby_data = self.mem.read(lobby_addr, LOBBY_PLAYER_STRIDE)
                name = lobby_data[:32].decode('utf-16-le').split('\x00')[0]
                if not name or not all(0x20 <= ord(c) < 0x7F for c in name):
                    continue

                stats = PlayerStats(index=i)
                stats.name = name

                # Dump lobby_players hex to find team/emblem offsets
                hex_dump = ' '.join(f'{b:02x}' for b in lobby_data[0x20:])
                print(f"[LOBBY] Player {i} '{name}' data[0x20+]: {hex_dump}")

                # Read team + emblem from lobby_players (same offsets as session_players)
                try:
                    if len(lobby_data) >= 0x7D:
                        team_val = lobby_data[0x7C]
                        if team_val <= 8:  # Valid team range (0-8)
                            stats.team = team_val
                            stats.team_name = Team.name(stats.team)

                    if len(lobby_data) >= 0x47:
                        stats.emblem.primary_color = lobby_data[0x40]
                        stats.emblem.secondary_color = lobby_data[0x41]
                        stats.emblem.tertiary_color = lobby_data[0x42]
                        stats.emblem.quaternary_color = lobby_data[0x43]
                        stats.emblem.foreground = lobby_data[0x45]
                        stats.emblem.background = lobby_data[0x46]
                except:
                    pass  # Emblem/team data not yet available

                players.append(stats)
            except Exception as e:
                print(f"[WARNING] Error reading lobby player {i}: {e}")
        return players

    def get_all_players(self) -> List[PlayerStats]:
        """Get stats for all active players"""
        players = []
        for i in range(MAX_PLAYERS):
            # Skip player 0 (always the host account)
            if i == 0:
                continue
            stats = self.get_player_stats(i)
            if stats.name:  # Only include players with names
                players.append(stats)
        return players

    # Valid life cycle and game type values for detecting garbage reads
    _VALID_LIFE_CYCLES = {0, 1, 2, 3, 4, 5, 6, 7}
    _VALID_GAME_TYPES = {0, 1, 2, 3, 4, 7, 8, 9, 11}
    _GARBAGE_THRESHOLD = 5  # Re-resolve after this many consecutive garbage reads

    def _is_garbage_state(self, life_cycle: int, game_type: int) -> bool:
        """Detect if we're reading stale/garbage data from invalid addresses"""
        if life_cycle not in self._VALID_LIFE_CYCLES:
            return True
        # Only check game_type when we expect valid data (in lobby or later)
        if life_cycle >= LifeCycle.IN_LOBBY and game_type not in self._VALID_GAME_TYPES:
            return True
        return False

    def _handle_garbage_detected(self):
        """Handle stale address detection — re-resolve and reset state.
        Uses exponential backoff to avoid spamming re-resolves when the
        game genuinely isn't loaded (title screen, loading, no ISO)."""
        self._garbage_count += 1
        if self._garbage_count >= self._garbage_next_threshold:
            self._garbage_resolves += 1
            if self._garbage_resolves <= 2:
                # First two attempts: re-resolve and log
                print(f"[HaloCaster] Garbage data detected ({self._garbage_count}x) — re-resolving addresses (ISO reload?)")
                try:
                    self.re_resolve_addresses()
                    self._player_tracker.clear()
                    self._game_start_time = None
                    self._last_life_cycle = 0
                    if self.qmp:
                        self.qmp.drain_events()
                    print("[HaloCaster] Re-resolve complete, state reset")
                except Exception as e:
                    print(f"[WARNING] Re-resolve failed: {e}")
            elif self._garbage_resolves == 3:
                # Third attempt: warn and go quiet
                print("[HaloCaster] Still reading garbage — game may not be loaded. Waiting quietly...")
            # else: stay quiet, just keep polling
            self._garbage_count = 0
            # Exponential backoff: 5, 20, 80, 200, cap at 200
            self._garbage_next_threshold = min(self._garbage_next_threshold * 4, 200)

    def get_game_state(self) -> GameState:
        """Get complete game state snapshot"""
        state = GameState()
        state.timestamp = datetime.now()

        try:
            state.life_cycle = self.get_life_cycle()

            # Detect garbage reads from stale addresses (e.g. after ISO reload)
            if state.life_cycle not in self._VALID_LIFE_CYCLES:
                self._handle_garbage_detected()
                # Return empty state while addresses are stale
                self._current_state = state
                return state

            # Handle life cycle transitions
            prev_life_cycle = self._last_life_cycle

            # Track game start and clear player tracker for new game
            if state.life_cycle == LifeCycle.IN_GAME:
                if self._game_start_time is None:
                    self._game_start_time = datetime.now()
                    # Clear player tracker when starting new game
                    if prev_life_cycle != LifeCycle.IN_GAME:
                        self._player_tracker.clear()
                        # Start movement logging for theater mode
                        self._movement_logger.start_logging()
            elif state.life_cycle != LifeCycle.IN_GAME:
                self._game_start_time = None

            # During PRE_GAME the map is loading — skip heavy in-game player reads
            # but still read lobby_players so the scoreboard shows who's joined.
            # Only skip the get_all_players() path (session_players + weapons + identity).

            state.variant = self.get_variant_info()

            # Check game_type for garbage after variant read
            if self._is_garbage_state(state.life_cycle, state.variant.game_type):
                self._handle_garbage_detected()
                self._current_state = state
                return state

            # Good read — reset garbage counter and backoff
            self._garbage_count = 0
            if self._garbage_resolves > 0:
                print("[HaloCaster] Valid data detected — game is loaded")
                self._garbage_resolves = 0
                self._garbage_next_threshold = 5

            if state.life_cycle in (LifeCycle.IN_LOBBY, LifeCycle.PRE_GAME,
                                     LifeCycle.IN_GAME, LifeCycle.POST_GAME):

                if state.life_cycle in (LifeCycle.IN_GAME, LifeCycle.POST_GAME):
                    # Get current players from session_players (in-game structure)
                    current_players = self.get_all_players()

                    # Update player tracker with current players
                    self._player_tracker.update_from_player_list(current_players)

                    # Return all tracked players (includes quit players with preserved stats)
                    state.players = self._player_tracker.get_all_players()

                    # Update movement logger for active players
                    if state.life_cycle == LifeCycle.IN_GAME:
                        for player in current_players:
                            self._movement_logger.record_player_state(player)
                else:
                    # In lobby, read from lobby_players structure
                    state.players = self.get_lobby_players()

            # Apply dedi mode in lobby/pregame when dedi mode is on
            if self._dedi_mode and state.life_cycle in (LifeCycle.IN_LOBBY, LifeCycle.PRE_GAME):
                self._apply_dedi_mode()

            # Stop movement logging when game ends
            if state.life_cycle == LifeCycle.POST_GAME and prev_life_cycle == LifeCycle.IN_GAME:
                self._movement_logger.stop_logging()

            # Track life cycle transitions for auto-export
            self._last_life_cycle = state.life_cycle

        except Exception as e:
            print(f"[ERROR] Error getting game state: {e}")

        self._current_state = state
        return state

    def get_movement_data(self):
        """Get movement data for theater export"""
        return self._movement_logger.get_movement_data()

    def get_player_tracker(self) -> PlayerTracker:
        """Get the player tracker instance"""
        return self._player_tracker

    def start_polling(self, hz: float = 10.0):
        """Start polling in background thread"""
        if self._running:
            return

        self._running = True
        self._poll_thread = threading.Thread(
            target=self._poll_loop,
            args=(hz,),
            daemon=True
        )
        self._poll_thread.start()
        print(f"[HaloCaster] Polling started at {hz}Hz")

    def _poll_loop(self, hz: float):
        """Main polling loop"""
        interval = 1.0 / hz
        consecutive_errors = 0
        drain_counter = 0

        while self._running:
            # While paused (e.g. snapshot loading), sleep and skip reads
            if self._paused:
                time.sleep(0.25)
                continue

            start = time.perf_counter()

            # Drain QMP events every ~5 seconds to prevent socket backlog
            drain_counter += 1
            if drain_counter >= int(hz * 5) and self.qmp:
                drain_counter = 0
                self.qmp.drain_events()

            try:
                state = self.get_game_state()
                self._notify_callbacks(state)
                consecutive_errors = 0
            except Exception as e:
                consecutive_errors += 1
                print(f"[ERROR] Poll error ({consecutive_errors}): {e}")
                if consecutive_errors >= 5 and self._connected:
                    print("[ERROR] Too many consecutive poll failures, marking disconnected")
                    self._connected = False
                    # Send a disconnected state so frontend updates
                    error_state = GameState()
                    error_state.timestamp = datetime.now()
                    self._current_state = error_state
                    self._notify_callbacks(error_state)

            # Maintain timing
            elapsed = time.perf_counter() - start
            sleep_time = interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def stop_polling(self):
        """Stop polling loop"""
        self._running = False
        if self._poll_thread:
            self._poll_thread.join(timeout=2.0)
            self._poll_thread = None
        print("[HaloCaster] Polling stopped")

    def disconnect(self):
        """Disconnect and clean up"""
        self.stop_polling()
        if self.qmp:
            self.qmp.close()
            self.qmp = None
        self.mem = None
        self._connected = False
        print("[HaloCaster] Disconnected")
