"""
matchmaking.py - Matchmaking engine with queue management, team balancing,
and Proxmox LXC container provisioning for dedicated game servers.

Playlists:
  - MLG 4v4: 8 players, balanced by MMR
  - Team Hardcore: 4v4
  - Double Team: 2v2
  - Head to Head: 1v1

When a queue fills (or a private match starts), a Proxmox LXC container
is cloned from a template and started to host the game.
"""

import time
import asyncio
import random
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime

log = logging.getLogger("h2lan.matchmaking")

# --- Playlist definitions ---

PLAYLISTS = {
    "MLG 4v4": {"team_size": 4, "teams": 2, "min_players": 8},
    "Team Hardcore": {"team_size": 4, "teams": 2, "min_players": 8},
    "Double Team": {"team_size": 2, "teams": 2, "min_players": 4},
    "Head to Head": {"team_size": 1, "teams": 2, "min_players": 2},
}

# Queue timeout: remove players who've been waiting too long (10 min)
QUEUE_TIMEOUT_SECONDS = 600


@dataclass
class QueuePlayer:
    user_id: str
    username: str
    mmr: int = 500
    emblem_url: str = ""
    joined_at: float = field(default_factory=time.time)


@dataclass
class Series:
    """A matched series (best-of-N) with team assignments."""
    series_id: str = ""
    series_label: str = ""
    playlist_type: str = ""
    match_type: str = "RANKED"  # RANKED, PRIVATE
    red_team: List[str] = field(default_factory=list)   # discord_ids
    blue_team: List[str] = field(default_factory=list)   # discord_ids
    red_names: List[str] = field(default_factory=list)
    blue_names: List[str] = field(default_factory=list)
    winning_team: str = ""
    red_wins: int = 0
    blue_wins: int = 0
    games_played: int = 0
    game_results: List[dict] = field(default_factory=list)
    started_at: Optional[datetime] = None
    container_vmid: Optional[int] = None     # Proxmox VMID of the game server CT
    container_ip: str = ""                    # IP of the provisioned CT
    status: str = "pending"                   # pending, provisioning, ready, in_progress, finished

    def to_dict(self):
        return {
            "series_id": self.series_id,
            "series_label": self.series_label,
            "playlist_type": self.playlist_type,
            "match_type": self.match_type,
            "red_team": self.red_team,
            "blue_team": self.blue_team,
            "red_names": self.red_names,
            "blue_names": self.blue_names,
            "winning_team": self.winning_team,
            "red_wins": self.red_wins,
            "blue_wins": self.blue_wins,
            "games_played": self.games_played,
            "game_results": self.game_results,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "container_vmid": self.container_vmid,
            "container_ip": self.container_ip,
            "status": self.status,
        }


def random_teams(players: List[QueuePlayer], team_size: int):
    """Randomly assign players to two teams.

    Shuffles the player list and splits evenly.
    Returns (red_team, blue_team) as lists of QueuePlayer.
    """
    shuffled = list(players)
    random.shuffle(shuffled)
    red = shuffled[:team_size]
    blue = shuffled[team_size:team_size * 2]
    return red, blue


class MatchmakingEngine:
    """Manages matchmaking queues, match creation, and active series."""

    def __init__(self):
        self.queues: Dict[str, List[QueuePlayer]] = {
            name: [] for name in PLAYLISTS
        }
        self.active_series: Dict[str, Series] = {}  # series_id -> Series
        self._series_counter = 0
        self._on_match_ready = None  # async callback: fn(series) -> None

    def set_match_ready_callback(self, callback):
        """Set async callback invoked when a match is ready (queue popped).
        Signature: async def callback(series: Series) -> None"""
        self._on_match_ready = callback

    def get_state(self):
        """Build queue state for broadcast."""
        queues = {}
        for name, players in self.queues.items():
            cfg = PLAYLISTS[name]
            queues[name] = {
                "players": [
                    {
                        "user_id": p.user_id,
                        "username": p.username,
                        "mmr": p.mmr,
                        "emblem_url": p.emblem_url,
                    }
                    for p in players
                ],
                "count": len(players),
                "needed": cfg["min_players"],
                "team_size": cfg["team_size"],
            }
        return {
            "queues": queues,
            "active_matches": {
                sid: s.to_dict() for sid, s in self.active_series.items()
            },
        }

    def join_queue(self, playlist: str, player: QueuePlayer) -> dict:
        """Add a player to a queue. Returns match info if the queue pops."""
        if playlist not in PLAYLISTS:
            return {"ok": False, "error": f"Unknown playlist: {playlist}"}

        queue = self.queues[playlist]

        # Check if already in this queue
        for existing in queue:
            if existing.user_id == player.user_id:
                return {"ok": False, "error": "Already in queue"}

        # Remove from other queues (one queue at a time)
        for name, q in self.queues.items():
            if name != playlist:
                self.queues[name] = [p for p in q if p.user_id != player.user_id]

        queue.append(player)
        log.info(f"[Queue] {player.username} joined {playlist} "
                 f"({len(queue)}/{PLAYLISTS[playlist]['min_players']})")

        # Check if queue is full
        cfg = PLAYLISTS[playlist]
        if len(queue) >= cfg["min_players"]:
            # Pop the match
            match_players = queue[:cfg["min_players"]]
            self.queues[playlist] = queue[cfg["min_players"]:]

            series = self._create_series(playlist, match_players, "RANKED")
            log.info(f"[Match] Queue popped for {playlist}: {series.series_id}")

            # Fire async callback if set (container provisioning)
            if self._on_match_ready:
                asyncio.ensure_future(self._on_match_ready(series))

            return {
                "ok": True,
                "match_found": True,
                "series": series.to_dict(),
            }

        return {
            "ok": True,
            "match_found": False,
            "position": len(queue),
            "needed": cfg["min_players"],
        }

    def leave_queue(self, playlist: str, user_id: str) -> dict:
        """Remove a player from a queue."""
        if playlist not in PLAYLISTS:
            return {"ok": False, "error": f"Unknown playlist: {playlist}"}

        queue = self.queues[playlist]
        before = len(queue)
        self.queues[playlist] = [p for p in queue if p.user_id != user_id]
        removed = len(self.queues[playlist]) < before

        if removed:
            log.info(f"[Queue] {user_id} left {playlist}")

        return {"ok": True, "removed": removed}

    def sweep_expired(self):
        """Remove players who've been in queue too long."""
        now = time.time()
        for name, queue in self.queues.items():
            before = len(queue)
            self.queues[name] = [
                p for p in queue
                if now - p.joined_at < QUEUE_TIMEOUT_SECONDS
            ]
            removed = before - len(self.queues[name])
            if removed:
                log.info(f"[Queue] Swept {removed} expired from {name}")

    def create_private_match(self, playlist: str,
                             red_players: List[QueuePlayer],
                             blue_players: List[QueuePlayer]) -> Series:
        """Create a private (unranked) match from a lobby.
        Teams are pre-assigned by the lobby host/players."""
        series = self._create_series_from_teams(
            playlist, red_players, blue_players, "PRIVATE"
        )
        log.info(f"[Match] Private match created: {series.series_id} "
                 f"(Red: {len(red_players)}, Blue: {len(blue_players)})")

        if self._on_match_ready:
            asyncio.ensure_future(self._on_match_ready(series))

        return series

    def _create_series(self, playlist: str,
                       players: List[QueuePlayer],
                       match_type: str) -> Series:
        """Create a Series with random teams (for ranked queue pops)."""
        self._series_counter += 1
        cfg = PLAYLISTS.get(playlist, {"team_size": len(players) // 2})
        team_size = cfg.get("team_size", len(players) // 2)

        red, blue = random_teams(players, team_size)

        return self._build_series(playlist, red, blue, match_type)

    def _create_series_from_teams(self, playlist: str,
                                   red: List[QueuePlayer],
                                   blue: List[QueuePlayer],
                                   match_type: str) -> Series:
        """Create a Series with pre-assigned teams (for private matches)."""
        self._series_counter += 1
        return self._build_series(playlist, red, blue, match_type)

    def _build_series(self, playlist: str,
                      red: List[QueuePlayer],
                      blue: List[QueuePlayer],
                      match_type: str) -> Series:
        """Build a Series object from red/blue team lists."""
        series = Series(
            series_id=f"series-{self._series_counter}",
            series_label=f"Series #{self._series_counter}",
            playlist_type=playlist,
            match_type=match_type,
            red_team=[p.user_id for p in red],
            blue_team=[p.user_id for p in blue],
            red_names=[p.username for p in red],
            blue_names=[p.username for p in blue],
            started_at=datetime.utcnow(),
            status="pending",
        )

        self.active_series[series.series_id] = series
        return series

    def finish_series(self, series_id: str, winning_team: str = ""):
        """Mark a series as finished."""
        series = self.active_series.get(series_id)
        if series:
            series.status = "finished"
            series.winning_team = winning_team
            log.info(f"[Match] Series {series_id} finished. Winner: {winning_team}")
        return series

    def get_series(self, series_id: str) -> Optional[Series]:
        return self.active_series.get(series_id)
