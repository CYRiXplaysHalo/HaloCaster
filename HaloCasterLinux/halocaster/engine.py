"""
HaloCaster Engine
Core stat reading and polling logic
"""

import struct
import time
import threading
from datetime import datetime
from typing import Optional, Callable, List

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
    GameStats, MedalStats, WeaponStats, PlayerStats,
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
        self._addr_medal_stats: int = 0
        self._addr_weapon_stats: int = 0
        self._addr_life_cycle: int = 0
        self._addr_variant_info: int = 0
        self._addr_session_players: int = 0
        self._addr_results_extra: int = 0
        self._addr_profile_enabled: int = 0
        self._addr_game_state_players: int = 0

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
            self._addr_medal_stats = self.host_base + Offsets.MEDAL_STATS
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
        """Add callback for state updates"""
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
            self._addr_medal_stats = self.host_base + Offsets.MEDAL_STATS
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
        self._addr_medal_stats = self.host_base + Offsets.MEDAL_STATS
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
                self._addr_medal_stats = self.host_base + Offsets.MEDAL_STATS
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

        # 11. Reset engine state for fresh start
        self._player_tracker.clear()
        self._game_start_time = None
        self._last_life_cycle = 0
        self._garbage_count = 0

        print(f"[HaloCaster] Full reconnect complete (base: 0x{self.host_base:X})")
        return diag

    # XBE header magic: "XBEH" = bytes 0x58 0x42 0x45 0x48
    _XBE_MAGIC = b'XBEH'

    # Maximum valid XBE base physical offset: 64MB minus the largest data offset
    # ensures base + offset stays within guest RAM.
    _MAX_BASE_PHYS = 0x4000000 - max(
        0x35E4F04,   # LIFE_CYCLE
        0x360558C,   # TAGS
        0x35AD0EC + 0x44,  # VARIANT_INFO + game_type byte
    )

    def _score_candidate(self, ram_hva: int, phys_offset: int) -> tuple:
        """Test a candidate XBE base at the given physical offset.
        Returns (score, info_dict).  score=-1 means out-of-range/unreadable."""
        candidate_base = ram_hva + phys_offset
        score = 0
        info = {}
        try:
            # Read life_cycle
            lc_raw = self.mem.read(candidate_base + Offsets.LIFE_CYCLE, 4)
            lc_val = struct.unpack('<i', lc_raw)[0]
            info['life_cycle'] = lc_val

            # Read variant_info (name + game_type)
            vi_raw = self.mem.read(candidate_base + Offsets.VARIANT_INFO, 0x44)
            gt_val = vi_raw[0x40] if len(vi_raw) > 0x40 else -1
            variant_name = vi_raw[:32].decode('utf-16-le', errors='replace').split('\x00')[0]
            info['game_type'] = gt_val
            info['variant'] = variant_name or '(empty)'

            in_range = (lc_val in self._VALID_LIFE_CYCLES and
                        gt_val in self._VALID_GAME_TYPES)
            info['in_range'] = in_range
            if not in_range:
                info['score'] = -1
                return (-1, info)

            # Score components:
            #   +4  life_cycle > 0  (active game state)
            #   +3  game_type > 0   (actual game type selected)
            #   +2  variant name non-empty
            #   +1  variant name is printable ASCII (not garbage)
            if lc_val > 0:
                score += 4
            if gt_val > 0:
                score += 3
            if variant_name:
                score += 2
                if all(32 <= ord(c) < 127 for c in variant_name):
                    score += 1
            info['score'] = score
            return (score, info)
        except Exception as e:
            info['error'] = str(e)
            info['score'] = -1
            return (-1, info)

    def _scan_for_xbe_base(self, ram_hva: int, diag: dict) -> Optional[int]:
        """Scan guest physical RAM to find the real Halo 2 XBE base.
        Returns the corrected host_base, or None if scan fails.
        ram_hva is the host virtual address of guest physical address 0.

        Phase 1: Scan all 64MB for XBEH magic, score each candidate.
        Phase 2: If Phase 1 produces no high-confidence hit (score <= 0),
                 brute-force page-aligned offsets checking for valid game data."""
        print("[HaloCaster] Data invalid — scanning guest RAM for XBE base...")
        diag['xbe_scan'] = 'scanning...'

        best_score = -1
        best_base = None
        best_offset = None

        # ── Phase 1: XBEH magic scan (full 64MB) ────────────────────────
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
                    phys_offset = chunk_start + idx
                    # Only consider offsets where base + max_offset fits in RAM
                    if phys_offset <= self._MAX_BASE_PHYS:
                        found_offsets.append(phys_offset)
                    pos = idx + 1
        except Exception as e:
            diag['xbe_scan_phase1'] = f'scan error at 0x{chunk_start:X}: {e}'
            # Continue with whatever we found so far

        diag['xbe_scan_hits'] = [f'0x{off:X}' for off in found_offsets]
        if found_offsets:
            print(f"[HaloCaster] Phase 1: XBEH magic at: "
                  f"{[f'0x{o:X}' for o in found_offsets]}")
        else:
            print("[HaloCaster] Phase 1: no XBEH headers found in 64MB")

        for phys_offset in found_offsets:
            score, info = self._score_candidate(ram_hva, phys_offset)
            diag[f'xbe_candidate_0x{phys_offset:X}'] = info
            tag = f"lc={info.get('life_cycle','?')} gt={info.get('game_type','?')} " \
                  f"variant='{info.get('variant','?')}' score={score}"
            print(f"[HaloCaster]   XBE@0x{phys_offset:X}: {tag}")
            if score > best_score:
                best_score = score
                best_base = ram_hva + phys_offset
                best_offset = phys_offset

        # ── Phase 2: brute-force page-aligned scan ──────────────────────
        # Only needed if Phase 1 didn't produce a high-confidence hit.
        if best_score <= 0:
            print("[HaloCaster] Phase 2: brute-force scanning page-aligned offsets...")
            diag['xbe_phase2'] = 'scanning...'
            PAGE = 0x1000  # 4KB pages
            # The XBE base can't be beyond _MAX_BASE_PHYS or data would
            # exceed 64MB.  Scan every page-aligned offset up to that limit.
            candidates_tried = 0
            for phys_offset in range(0, min(self._MAX_BASE_PHYS + 1, TOTAL_RAM), PAGE):
                score, info = self._score_candidate(ram_hva, phys_offset)
                candidates_tried += 1
                if score > 0:
                    # Only log hits that actually look like real data
                    tag = (f"lc={info.get('life_cycle','?')} "
                           f"gt={info.get('game_type','?')} "
                           f"variant='{info.get('variant','?')}' score={score}")
                    print(f"[HaloCaster]   P2 hit @0x{phys_offset:X}: {tag}")
                    diag[f'p2_candidate_0x{phys_offset:X}'] = info
                    if score > best_score:
                        best_score = score
                        best_base = ram_hva + phys_offset
                        best_offset = phys_offset
            diag['xbe_phase2'] = f'tried {candidates_tried} page offsets'
            print(f"[HaloCaster] Phase 2: tested {candidates_tried} offsets, "
                  f"best score={best_score}")

        # ── Result ──────────────────────────────────────────────────────
        if best_base is not None and best_score > 0:
            diag['xbe_scan'] = (f'found base at physical 0x{best_offset:X} '
                                f'(score={best_score}, was 0x5C000)')
            diag['xbe_base_delta'] = (f'0x{best_offset - 0x5C000:+X}'
                                      if best_offset != 0x5C000 else '0 (unchanged)')
            print(f"[HaloCaster] ✓ Using XBE base: physical 0x{best_offset:X} "
                  f"(score={best_score})")
            return best_base

        # Fall back to best score-0 candidate from Phase 1 (all-zero data
        # but valid header) — better than nothing
        if best_base is not None and best_score == 0:
            diag['xbe_scan'] = (f'weak candidate at physical 0x{best_offset:X} '
                                f'(score=0, all fields zero — may be uninitialised)')
            print(f"[HaloCaster] ⚠ Using weak XBE base: physical 0x{best_offset:X} "
                  f"(score=0)")
            return best_base

        diag['xbe_scan'] = 'no valid XBE base found in 64MB'
        return None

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
            medal_addr = self._addr_medal_stats + (player_index * PLAYER_STRIDE)
            weapon_base = self._addr_weapon_stats + (player_index * PLAYER_STRIDE)
        else:
            extra_offset = (player_index - 5) * PLAYER_STRIDE
            game_addr = self._addr_results_extra + extra_offset
            medal_addr = self._addr_results_extra + 0x4C + extra_offset
            weapon_base = self._addr_results_extra + 0xDE + extra_offset

        session_addr = self._addr_session_players + (player_index * 0xA4)

        # Build regions for batch read — weapons as single contiguous block
        weapon_total = MAX_WEAPONS * WEAPON_STAT_SIZE
        regions = [
            (game_addr, 0x36),          # Game stats
            (medal_addr, 0x30),         # Medal stats
            (session_addr, 0x80),       # Session player info
            (weapon_base, weapon_total), # All weapons in one read
        ]

        try:
            data = self.mem.read_multiple(regions)

            # Parse game stats
            stats.game = GameStats.from_bytes(data[0])

            # Parse medal stats
            stats.medals = MedalStats.from_bytes(data[1])

            # Parse session info
            session_data = data[2]
            try:
                stats.name = session_data[:32].decode('utf-16-le').split('\x00')[0]
            except:
                stats.name = ""

            if len(session_data) >= 0x7D:
                stats.team = session_data[0x7C]
                stats.team_name = Team.name(stats.team)

            # Parse weapon stats from contiguous block
            weapon_block = data[3]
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
                if not name:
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
        """Handle stale address detection — re-resolve and reset state"""
        self._garbage_count += 1
        if self._garbage_count >= self._GARBAGE_THRESHOLD:
            print(f"[HaloCaster] Garbage data detected ({self._garbage_count}x) — re-resolving addresses (ISO reload?)")
            self._garbage_count = 0
            try:
                self.re_resolve_addresses()
                # Reset state for fresh game
                self._player_tracker.clear()
                self._game_start_time = None
                self._last_life_cycle = 0
                if self.qmp:
                    self.qmp.drain_events()
                print("[HaloCaster] Re-resolve complete, state reset")
            except Exception as e:
                print(f"[WARNING] Re-resolve failed: {e}")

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

            # Good read — reset garbage counter
            self._garbage_count = 0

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
