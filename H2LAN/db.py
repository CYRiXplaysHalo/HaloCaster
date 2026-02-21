"""
db.py - Database models and connection management.
SQLite for now, can swap to Postgres later on the Proxmox CT.

Tables:
  - users: Discord OAuth identity + stats
  - matches: Match history
  - match_players: Per-player match records
  - playlists: Per-player per-playlist stats (rank, XP, wins, losses)

Legacy reference: archive/discord-bot/STATSRANKS.py, state_manager.py
"""

import sqlalchemy as sa
from sqlalchemy import (
    MetaData, Table, Column, Integer, String, Float, Boolean, DateTime, JSON,
    ForeignKey, create_engine, text
)
from datetime import datetime

metadata = MetaData()

users = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("discord_id", String, unique=True, nullable=False),
    Column("username", String, nullable=False),
    Column("avatar_url", String),
    Column("mmr", Integer, default=500),
    Column("twitch_name", String),
    Column("twitch_url", String),
    Column("emblem_url", String),
    Column("display_name", String),
    Column("twitter", String),
    Column("youtube", String),
    Column("created_at", DateTime, default=datetime.utcnow),
    Column("last_seen", DateTime, default=datetime.utcnow),
)

playlists = Table(
    "playlists", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False),
    Column("playlist_type", String, nullable=False),  # MLG 4v4, Team Hardcore, Double Team, Head to Head
    Column("rank", Integer, default=1),
    Column("highest_rank", Integer, default=1),
    Column("xp", Integer, default=0),
    Column("wins", Integer, default=0),
    Column("losses", Integer, default=0),
)

matches = Table(
    "matches", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("series_label", String),            # e.g. "Series #42"
    Column("playlist_type", String),
    Column("match_type", String, default="RANKED"),  # RANKED, TEST
    Column("winning_team", String),            # RED, BLUE
    Column("red_wins", Integer, default=0),
    Column("blue_wins", Integer, default=0),
    Column("games_played", Integer, default=0),
    Column("game_results", JSON),              # [{game: 1, winner: "RED", map: "Midship", gametype: "MLG CTF5"}, ...]
    Column("started_at", DateTime),
    Column("ended_at", DateTime),
)

match_players = Table(
    "match_players", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("match_id", Integer, ForeignKey("matches.id"), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False),
    Column("team", String, nullable=False),    # RED, BLUE
    Column("mmr_before", Integer),
    Column("mmr_after", Integer),
    Column("xp_earned", Integer, default=0),
)

# --- Database connection ---

DATABASE_URL = "sqlite:///./h2lan.db"
engine = create_engine(DATABASE_URL, echo=False)


def init_db():
    """Create all tables if they don't exist."""
    metadata.create_all(engine)
    # Migrate: add columns that may not exist yet on older DBs
    with engine.connect() as conn:
        for col in ("emblem_url", "display_name", "twitter", "youtube"):
            try:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {col} TEXT"))
                conn.commit()
            except Exception:
                pass


def get_connection():
    """Get a database connection."""
    return engine.connect()
