"""
auth.py - Discord OAuth2 authentication for H2LAN.

Server-routed flow: exe opens browser -> spartanlounge.gg -> Discord -> spartanlounge.gg
-> sets browser cookie (website logged in) + redirects to localhost (exe gets token).
One login, both authenticated.
"""

import time
import secrets
import urllib.parse
import httpx
from jose import jwt
from typing import Optional, Dict, Tuple
from dataclasses import dataclass

DISCORD_CLIENT_ID = "1469281147182907453"
DISCORD_CLIENT_SECRET = "v2FFLAc075mQwHgzj0KzroVcMi_8qfhu"
DISCORD_ENGINE_REDIRECT_URI = "https://spartanlounge.gg/auth/engine-callback"
DISCORD_WEB_REDIRECT_URI = "https://spartanlounge.gg/auth/callback"

# JWT config - persistent secret so sessions survive service restarts
JWT_SECRET = "a7f3c9e1b4d82056f6e0c3a91d74b528e9f105d3c7a64b28e1f093d5a8c72e40"
JWT_ALGORITHM = "HS256"
SESSION_TOKEN_EXPIRY_HOURS = 24
ENGINE_TOKEN_EXPIRY_HOURS = 720  # 30 days -- users should not have to re-login

DISCORD_API = "https://discord.com/api/v10"
DISCORD_OAUTH_URL = "https://discord.com/api/oauth2"

# Pending engine login nonces: nonce -> (redirect_port, timestamp)
_engine_nonces: Dict[str, Tuple[int, float]] = {}
NONCE_EXPIRY_SECONDS = 300


@dataclass
class DiscordUser:
    id: str
    username: str
    avatar: Optional[str]
    avatar_url: str


async def exchange_code(code: str, redirect_uri: str) -> Optional[dict]:
    """Exchange OAuth2 authorization code for access token (server-side flow)."""
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{DISCORD_OAUTH_URL}/token",
            data={
                "client_id": DISCORD_CLIENT_ID,
                "client_secret": DISCORD_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if resp.status_code != 200:
            return None
        return resp.json()


async def get_discord_user(access_token: str) -> Optional[DiscordUser]:
    """Fetch Discord user profile from access token."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{DISCORD_API}/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            return None
        data = resp.json()

        avatar_hash = data.get("avatar")
        if avatar_hash:
            avatar_url = f"https://cdn.discordapp.com/avatars/{data['id']}/{avatar_hash}.png"
        else:
            avatar_url = f"https://cdn.discordapp.com/embed/avatars/{int(data['id']) % 5}.png"

        return DiscordUser(
            id=data["id"],
            username=data.get("global_name") or data["username"],
            avatar=avatar_hash,
            avatar_url=avatar_url,
        )


# --- JWT tokens ---

def create_session_token(discord_id: str, username: str) -> str:
    """Create a JWT session token for the web UI (browser cookie)."""
    payload = {
        "sub": discord_id,
        "username": username,
        "type": "session",
        "iat": int(time.time()),
        "exp": int(time.time()) + (SESSION_TOKEN_EXPIRY_HOURS * 3600),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_session_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except Exception:
        return None


def create_engine_token(discord_id: str, username: str) -> str:
    """Create a JWT token for the exe."""
    payload = {
        "sub": discord_id,
        "username": username,
        "type": "engine",
        "iat": int(time.time()),
        "exp": int(time.time()) + (ENGINE_TOKEN_EXPIRY_HOURS * 3600),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_engine_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "engine":
            return None
        return payload
    except Exception:
        return None


def verify_engine_token_allow_expired(token: str) -> Optional[dict]:
    """Decode an engine token ignoring expiry.  Used to auto-refresh
    tokens for users whose saved JWT has expired so they don't have
    to log in again."""
    try:
        payload = jwt.decode(
            token, JWT_SECRET, algorithms=[JWT_ALGORITHM],
            options={"verify_exp": False},
        )
        if payload.get("type") != "engine":
            return None
        return payload
    except Exception:
        return None


# --- Engine login nonces ---

def store_engine_nonce(nonce: str, redirect_port: int):
    _cleanup_nonces()
    _engine_nonces[nonce] = (redirect_port, time.time())


def consume_engine_nonce(nonce: str) -> Optional[int]:
    _cleanup_nonces()
    entry = _engine_nonces.pop(nonce, None)
    if entry is None:
        return None
    redirect_port, ts = entry
    if time.time() - ts > NONCE_EXPIRY_SECONDS:
        return None
    return redirect_port


def _cleanup_nonces():
    now = time.time()
    expired = [k for k, (_, ts) in _engine_nonces.items()
               if now - ts > NONCE_EXPIRY_SECONDS]
    for k in expired:
        del _engine_nonces[k]


def get_engine_oauth_url(nonce: str, redirect_port: int) -> str:
    """Discord OAuth2 URL for the server-routed engine login."""
    state = f"{nonce}:{redirect_port}"
    return (
        f"https://discord.com/oauth2/authorize"
        f"?client_id={DISCORD_CLIENT_ID}"
        f"&redirect_uri={urllib.parse.quote(DISCORD_ENGINE_REDIRECT_URI, safe='')}"
        f"&response_type=code"
        f"&scope=identify"
        f"&state={urllib.parse.quote(state, safe='')}"
    )


def get_web_oauth_url() -> str:
    """Discord OAuth2 URL for browser-only login (mobile/web)."""
    return (
        f"https://discord.com/oauth2/authorize"
        f"?client_id={DISCORD_CLIENT_ID}"
        f"&redirect_uri={urllib.parse.quote(DISCORD_WEB_REDIRECT_URI, safe='')}"
        f"&response_type=code"
        f"&scope=identify"
    )
