"""
Player Tracker - Tracks players throughout a game session
Preserves stats for players who quit mid-game
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
from .stats import PlayerStats, PlayerIdentity


@dataclass
class TrackedPlayer:
    """Represents a tracked player with their stats"""
    player_name: str
    xbox_identifier: int
    machine_identifier: str  # MAC address (real or fallback)
    stats: PlayerStats
    last_known_index: int
    last_seen: datetime
    is_currently_in_game: bool = True


class PlayerTracker:
    """
    Tracks all players throughout a game session, preserving stats for players who quit.
    Also provides fallback MAC address generation for players without valid machine identifiers.
    """

    def __init__(self):
        # Cache of all players who have participated in the current game
        # Key is Xbox identifier (int) to uniquely identify players
        self._tracked_players: Dict[int, TrackedPlayer] = {}
        # Cache of generated fallback MACs per Xbox ID
        self._fallback_mac_cache: Dict[int, str] = {}

    @staticmethod
    def generate_fallback_mac(player_name: str) -> str:
        """
        Generates a fallback MAC address starting with "H2CR" (Halo 2 Carnage Report)
        Format: H2CR + first letters of player name (uppercase, alphanumeric) + padded with 0s
        """
        name_part = ""
        if player_name:
            for c in player_name.upper():
                if c.isalnum():
                    name_part += c
                    if len(name_part) >= 8:
                        break
        return "H2CR" + name_part.ljust(8, '0')

    @staticmethod
    def is_mac_valid(mac_address: str) -> bool:
        """Checks if a MAC address is valid (not all zeros)"""
        if not mac_address or len(mac_address) < 12:
            return False
        # Check if all bytes are zero
        return mac_address != "000000000000"

    def get_or_create_fallback_mac(self, xbox_id: int, player_name: str) -> str:
        """Gets or generates a fallback MAC for a given Xbox ID."""
        if xbox_id not in self._fallback_mac_cache:
            fallback_mac = self.generate_fallback_mac(player_name)
            self._fallback_mac_cache[xbox_id] = fallback_mac
            print(f"[PlayerTracker] Generated fallback MAC {fallback_mac} for {player_name} (real MAC was empty)")
        return self._fallback_mac_cache[xbox_id]

    def get_mac_with_fallback(self, mac_address: str, xbox_id: int, player_name: str) -> str:
        """Gets the MAC address string, using fallback if the original is empty"""
        if self.is_mac_valid(mac_address):
            return mac_address
        # MAC is empty/invalid, use or generate fallback
        return self.get_or_create_fallback_mac(xbox_id, player_name)

    def update_player(self, player: PlayerStats) -> bool:
        """
        Updates or adds a player to tracking.
        Returns True if this is a new player.
        """
        xbox_id = player.identity.xbox_identifier

        # Skip invalid players
        if not player.name or not player.name.strip():
            return False

        # Use player index as fallback key when xbox_id is unavailable
        if xbox_id == 0:
            xbox_id = -(player.index + 1)
            player.identity.xbox_identifier = xbox_id

        # Get MAC with fallback
        mac_address = self.get_mac_with_fallback(
            player.identity.mac_address,
            xbox_id,
            player.name
        )
        # Update the player's identity with the fallback if needed
        if not self.is_mac_valid(player.identity.mac_address):
            player.identity.mac_address = mac_address

        now = datetime.now()
        is_new = xbox_id not in self._tracked_players

        if is_new:
            # New player - add to tracking
            self._tracked_players[xbox_id] = TrackedPlayer(
                player_name=player.name,
                xbox_identifier=xbox_id,
                machine_identifier=mac_address,
                stats=player,
                last_known_index=player.index,
                last_seen=now,
                is_currently_in_game=True
            )
            print(f"[PlayerTracker] Now tracking: {player.name} (Xbox: {xbox_id:016X}, MAC: {mac_address})")
        else:
            # Update existing player - always keep the latest stats
            tracked = self._tracked_players[xbox_id]
            tracked.stats = player
            tracked.last_known_index = player.index
            tracked.last_seen = now
            tracked.is_currently_in_game = True
            tracked.player_name = player.name
            tracked.machine_identifier = mac_address

        return is_new

    def update_from_player_list(self, players: List[PlayerStats]):
        """
        Updates the tracked players list with current game state.
        Call this during the game to track players who might quit.
        """
        # Mark all tracked players as not currently in game
        for tracked in self._tracked_players.values():
            tracked.is_currently_in_game = False

        # Update each current player
        for player in players:
            self.update_player(player)

    def get_all_players(self) -> List[PlayerStats]:
        """
        Gets stats for all tracked players, including those who quit.
        Returns the PlayerStats objects.
        """
        return [tp.stats for tp in self._tracked_players.values()]

    def get_tracked_players(self) -> List[TrackedPlayer]:
        """Gets all TrackedPlayer objects"""
        return list(self._tracked_players.values())

    def get_current_players(self) -> List[TrackedPlayer]:
        """Gets players currently in game"""
        return [p for p in self._tracked_players.values() if p.is_currently_in_game]

    def get_quit_players(self) -> List[TrackedPlayer]:
        """Gets players who quit mid-game (were tracked but are no longer in game)"""
        return [p for p in self._tracked_players.values() if not p.is_currently_in_game]

    def get_player_count(self) -> int:
        """Gets the count of all tracked players (including quit players)"""
        return len(self._tracked_players)

    def has_tracked_players(self) -> bool:
        """Checks if we have any tracked players"""
        return len(self._tracked_players) > 0

    def clear(self):
        """Clears all tracked players. Call this when starting a new game."""
        count = len(self._tracked_players)
        self._tracked_players.clear()
        # Note: We don't clear _fallback_mac_cache so players keep consistent MACs across games
        if count > 0:
            print(f"[PlayerTracker] Cleared {count} tracked players")

    def clear_all(self):
        """Clears both tracked players and fallback MAC cache."""
        self._tracked_players.clear()
        self._fallback_mac_cache.clear()
        print("[PlayerTracker] Cleared all tracking data and fallback MACs")


# Movement tracking for theater mode
@dataclass
class MovementRecord:
    """Single movement record for a player at a specific point in time"""
    timestamp: datetime
    game_time_ms: int
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    facing_yaw: float = 0.0
    facing_pitch: float = 0.0
    is_crouching: bool = False
    is_airborne: bool = False
    current_weapon: str = ""
    kills: int = 0
    deaths: int = 0
    event: str = ""  # e.g., "KILL:Player1:Player2:Weapon" or "DEATH" or "MEDAL:DoubleKill"


@dataclass
class PlayerMovementData:
    """Stores player identity and all movement records for a single player"""
    player_name: str
    player_index: int
    team: str
    # Emblem data
    emblem_foreground: int = 0
    emblem_background: int = 0
    # Color data
    primary_color: int = 0
    secondary_color: int = 0
    tertiary_color: int = 0
    quaternary_color: int = 0
    # Movement records
    movement_records: List[MovementRecord] = field(default_factory=list)
    # Previous state for event detection
    previous_kills: int = 0
    previous_deaths: int = 0

    def add_movement(self, record: MovementRecord):
        self.movement_records.append(record)


class MovementLogger:
    """Tracks and logs player movements during a game session for theater mode"""

    def __init__(self):
        self._player_movements: Dict[int, PlayerMovementData] = {}
        self._is_logging = False
        self._game_start_time: Optional[datetime] = None
        self._map_name = ""

    def start_logging(self, map_name: str = ""):
        """Start logging player movements for a new game"""
        self._player_movements.clear()
        self._is_logging = True
        self._game_start_time = datetime.now()
        self._map_name = map_name
        print(f"[MovementLogger] Started logging for map: {map_name}")

    def stop_logging(self) -> Dict[int, PlayerMovementData]:
        """Stop logging and return all collected movement data"""
        self._is_logging = False
        result = dict(self._player_movements)
        print(f"[MovementLogger] Stopped logging, recorded {sum(len(p.movement_records) for p in result.values())} movement records")
        return result

    def is_logging(self) -> bool:
        return self._is_logging

    def initialize_player(self, player: PlayerStats):
        """Initialize movement tracking for a specific player"""
        if player.index in self._player_movements:
            return

        if not player.name or player.identity.xbox_identifier == 0:
            return

        self._player_movements[player.index] = PlayerMovementData(
            player_name=player.name,
            player_index=player.index,
            team=player.team_name,
            emblem_foreground=player.emblem.foreground,
            emblem_background=player.emblem.background,
            primary_color=player.emblem.primary_color,
            secondary_color=player.emblem.secondary_color,
            tertiary_color=player.emblem.tertiary_color,
            quaternary_color=player.emblem.quaternary_color,
        )

    def record_player_state(self, player: PlayerStats,
                            position: tuple = (0, 0, 0),
                            facing: tuple = (0, 0),
                            is_crouching: bool = False,
                            is_airborne: bool = False,
                            current_weapon: str = ""):
        """Record current state for a player"""
        if not self._is_logging:
            return

        # Initialize player if needed
        if player.index not in self._player_movements:
            self.initialize_player(player)
            if player.index not in self._player_movements:
                return

        pmd = self._player_movements[player.index]
        now = datetime.now()
        game_time_ms = int((now - self._game_start_time).total_seconds() * 1000) if self._game_start_time else 0

        # Detect events
        events = []
        if player.game.kills > pmd.previous_kills:
            events.append(f"KILL:{player.name}")
        if player.game.deaths > pmd.previous_deaths:
            events.append("DEATH")

        # Update previous state
        pmd.previous_kills = player.game.kills
        pmd.previous_deaths = player.game.deaths

        # Create movement record
        record = MovementRecord(
            timestamp=now,
            game_time_ms=game_time_ms,
            x=position[0] if position else 0,
            y=position[1] if position else 0,
            z=position[2] if position else 0,
            facing_yaw=facing[0] if facing else 0,
            facing_pitch=facing[1] if facing else 0,
            is_crouching=is_crouching,
            is_airborne=is_airborne,
            current_weapon=current_weapon,
            kills=player.game.kills,
            deaths=player.game.deaths,
            event="|".join(events) if events else ""
        )
        pmd.add_movement(record)

    def get_movement_data(self) -> Dict[int, PlayerMovementData]:
        """Get all movement data without stopping logging"""
        return dict(self._player_movements)

    def get_map_name(self) -> str:
        return self._map_name

    def clear(self):
        """Clear all logged data"""
        self._player_movements.clear()
        self._is_logging = False
        self._game_start_time = None
        self._map_name = ""
