"""
Halo 2 Stat Structures
Parses raw memory into structured data
"""

import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime

from .offsets import WEAPONS, Team, GameType, get_map_name


@dataclass
class GameStats:
    """Per-player game statistics"""
    kills: int = 0
    assists: int = 0
    deaths: int = 0
    betrayals: int = 0
    suicides: int = 0
    best_spree: int = 0
    time_alive: int = 0
    # CTF
    ctf_scores: int = 0
    ctf_flag_steals: int = 0
    ctf_flag_saves: int = 0
    ctf_unknown: int = 0
    # Assault
    assault_score: int = 0
    assault_bomber_kills: int = 0
    assault_bomb_grabbed: int = 0
    # Oddball
    oddball_score: int = 0
    oddball_ball_kills: int = 0
    oddball_carried_kills: int = 0
    # KOTH
    koth_kills_as_king: int = 0
    koth_kings_killed: int = 0
    # Juggernaut
    juggernauts_killed: int = 0
    kills_as_juggernaut: int = 0
    juggernaut_time: int = 0
    # Territories
    territories_taken: int = 0
    territories_lost: int = 0

    @staticmethod
    def from_bytes(data: bytes) -> 'GameStats':
        """Parse game stats from raw bytes"""
        if len(data) < 0x36:
            return GameStats()

        return GameStats(
            kills=struct.unpack('<H', data[0x00:0x02])[0],
            assists=struct.unpack('<H', data[0x02:0x04])[0],
            deaths=struct.unpack('<H', data[0x04:0x06])[0],
            betrayals=struct.unpack('<H', data[0x06:0x08])[0],
            suicides=struct.unpack('<H', data[0x08:0x0A])[0],
            best_spree=struct.unpack('<H', data[0x0A:0x0C])[0],
            time_alive=struct.unpack('<H', data[0x0C:0x0E])[0],
            ctf_scores=struct.unpack('<H', data[0x0E:0x10])[0],
            ctf_flag_steals=struct.unpack('<H', data[0x10:0x12])[0],
            ctf_flag_saves=struct.unpack('<H', data[0x12:0x14])[0],
            ctf_unknown=struct.unpack('<H', data[0x14:0x16])[0],
            assault_score=struct.unpack('<H', data[0x18:0x1A])[0],
            assault_bomber_kills=struct.unpack('<H', data[0x1A:0x1C])[0],
            assault_bomb_grabbed=struct.unpack('<H', data[0x1C:0x1E])[0],
            oddball_score=struct.unpack('<I', data[0x20:0x24])[0],
            oddball_ball_kills=struct.unpack('<H', data[0x24:0x26])[0],
            oddball_carried_kills=struct.unpack('<H', data[0x26:0x28])[0],
            koth_kills_as_king=struct.unpack('<H', data[0x28:0x2A])[0],
            koth_kings_killed=struct.unpack('<H', data[0x2A:0x2C])[0],
            juggernauts_killed=struct.unpack('<H', data[0x2C:0x2E])[0],
            kills_as_juggernaut=struct.unpack('<H', data[0x2E:0x30])[0],
            juggernaut_time=struct.unpack('<H', data[0x30:0x32])[0],
            territories_taken=struct.unpack('<H', data[0x32:0x34])[0],
            territories_lost=struct.unpack('<H', data[0x34:0x36])[0],
        )

    def to_dict(self) -> dict:
        return {
            'kills': self.kills,
            'assists': self.assists,
            'deaths': self.deaths,
            'betrayals': self.betrayals,
            'suicides': self.suicides,
            'best_spree': self.best_spree,
            'time_alive': self.time_alive,
            'ctf_scores': self.ctf_scores,
            'ctf_flag_steals': self.ctf_flag_steals,
            'ctf_flag_saves': self.ctf_flag_saves,
            'assault_score': self.assault_score,
            'oddball_score': self.oddball_score,
            'koth_kills_as_king': self.koth_kills_as_king,
            'territories_taken': self.territories_taken,
        }


@dataclass
class MedalStats:
    """Per-player medal statistics"""
    double_kill: int = 0
    triple_kill: int = 0
    killtacular: int = 0
    kill_frenzy: int = 0
    killtrocity: int = 0
    killamanjaro: int = 0
    sniper_kill: int = 0
    road_kill: int = 0
    bone_cracker: int = 0
    assassin: int = 0
    vehicle_destroyed: int = 0
    car_jacking: int = 0
    stick_it: int = 0
    killing_spree: int = 0
    running_riot: int = 0
    rampage: int = 0
    berserker: int = 0
    overkill: int = 0
    flag_taken: int = 0
    flag_carrier_kill: int = 0
    flag_returned: int = 0
    bomb_planted: int = 0
    bomb_carrier_kill: int = 0
    bomb_returned: int = 0

    @staticmethod
    def from_bytes(data: bytes) -> 'MedalStats':
        """Parse medal stats from raw bytes"""
        if len(data) < 0x30:
            return MedalStats()

        return MedalStats(
            double_kill=struct.unpack('<H', data[0x00:0x02])[0],
            triple_kill=struct.unpack('<H', data[0x02:0x04])[0],
            killtacular=struct.unpack('<H', data[0x04:0x06])[0],
            kill_frenzy=struct.unpack('<H', data[0x06:0x08])[0],
            killtrocity=struct.unpack('<H', data[0x08:0x0A])[0],
            killamanjaro=struct.unpack('<H', data[0x0A:0x0C])[0],
            sniper_kill=struct.unpack('<H', data[0x0C:0x0E])[0],
            road_kill=struct.unpack('<H', data[0x0E:0x10])[0],
            bone_cracker=struct.unpack('<H', data[0x10:0x12])[0],
            assassin=struct.unpack('<H', data[0x12:0x14])[0],
            vehicle_destroyed=struct.unpack('<H', data[0x14:0x16])[0],
            car_jacking=struct.unpack('<H', data[0x16:0x18])[0],
            stick_it=struct.unpack('<H', data[0x18:0x1A])[0],
            killing_spree=struct.unpack('<H', data[0x1A:0x1C])[0],
            running_riot=struct.unpack('<H', data[0x1C:0x1E])[0],
            rampage=struct.unpack('<H', data[0x1E:0x20])[0],
            berserker=struct.unpack('<H', data[0x20:0x22])[0],
            overkill=struct.unpack('<H', data[0x22:0x24])[0],
            flag_taken=struct.unpack('<H', data[0x24:0x26])[0],
            flag_carrier_kill=struct.unpack('<H', data[0x26:0x28])[0],
            flag_returned=struct.unpack('<H', data[0x28:0x2A])[0],
            bomb_planted=struct.unpack('<H', data[0x2A:0x2C])[0],
            bomb_carrier_kill=struct.unpack('<H', data[0x2C:0x2E])[0],
            bomb_returned=struct.unpack('<H', data[0x2E:0x30])[0],
        )

    def to_dict(self) -> dict:
        return {
            'double_kill': self.double_kill,
            'triple_kill': self.triple_kill,
            'killtacular': self.killtacular,
            'kill_frenzy': self.kill_frenzy,
            'killtrocity': self.killtrocity,
            'killamanjaro': self.killamanjaro,
            'sniper_kill': self.sniper_kill,
            'road_kill': self.road_kill,
            'bone_cracker': self.bone_cracker,
            'assassin': self.assassin,
            'vehicle_destroyed': self.vehicle_destroyed,
            'car_jacking': self.car_jacking,
            'stick_it': self.stick_it,
            'killing_spree': self.killing_spree,
            'running_riot': self.running_riot,
            'rampage': self.rampage,
            'berserker': self.berserker,
            'overkill': self.overkill,
        }

    def total(self) -> int:
        """Total medal count"""
        return sum([
            self.double_kill, self.triple_kill, self.killtacular,
            self.kill_frenzy, self.killtrocity, self.killamanjaro,
            self.sniper_kill, self.road_kill, self.bone_cracker,
            self.assassin, self.vehicle_destroyed, self.car_jacking,
            self.stick_it, self.killing_spree, self.running_riot,
            self.rampage, self.berserker, self.overkill
        ])


@dataclass
class WeaponStats:
    """Per-weapon statistics"""
    name: str = ""
    kills: int = 0
    deaths: int = 0
    suicide: int = 0
    shots_fired: int = 0
    shots_hit: int = 0
    headshots: int = 0

    @property
    def accuracy(self) -> float:
        if self.shots_fired == 0:
            return 0.0
        return round((self.shots_hit / self.shots_fired) * 100, 2)

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'kills': self.kills,
            'deaths': self.deaths,
            'suicide': self.suicide,
            'shots_fired': self.shots_fired,
            'shots_hit': self.shots_hit,
            'headshots': self.headshots,
            'accuracy': self.accuracy,
        }


def parse_weapon_stats(data: bytes, weapon_index: int) -> WeaponStats:
    """Parse weapon stats from raw bytes"""
    if len(data) < 0x10:
        return WeaponStats(name=WEAPONS[weapon_index] if weapon_index < len(WEAPONS) else f"Weapon {weapon_index}")

    kills = struct.unpack('<H', data[0x00:0x02])[0]
    deaths = struct.unpack('<H', data[0x02:0x04])[0]
    suicide = struct.unpack('<H', data[0x06:0x08])[0]
    shots_fired = struct.unpack('<H', data[0x08:0x0A])[0]
    shots_hit = struct.unpack('<H', data[0x0A:0x0C])[0]
    headshots = struct.unpack('<H', data[0x0C:0x0E])[0]

    # Sanity check: headshots can't exceed kills, and absurd values are garbage
    if headshots > max(kills, 1) * 5 or headshots > 500:
        headshots = 0

    return WeaponStats(
        name=WEAPONS[weapon_index] if weapon_index < len(WEAPONS) else f"Weapon {weapon_index}",
        kills=kills,
        deaths=deaths,
        suicide=suicide,
        shots_fired=shots_fired,
        shots_hit=shots_hit,
        headshots=headshots,
    )


@dataclass
class EmblemInfo:
    """Player emblem configuration"""
    primary_color: int = 0      # Armor plate color
    secondary_color: int = 0    # Secondary armor color
    tertiary_color: int = 0     # Emblem primary color
    quaternary_color: int = 0   # Emblem secondary color
    foreground: int = 0         # Emblem foreground shape (0-63)
    background: int = 0         # Emblem background pattern (0-31)

    def get_url(self) -> str:
        """Generate emblem render URL"""
        return (f"https://spartanlounge.com/emblem.html?"
                f"P={self.primary_color}&S={self.secondary_color}"
                f"&EP={self.tertiary_color}&ES={self.quaternary_color}"
                f"&EF={self.foreground}&EB={self.background}&ET=0")

    def get_image_url(self) -> str:
        """Generate emblem PNG URL via local proxy to bypass CORS"""
        return (f"/api/emblem/"
                f"P{self.primary_color}-S{self.secondary_color}"
                f"-EP{self.tertiary_color}-ES{self.quaternary_color}"
                f"-EF{self.foreground}-EB{self.background}-ET0.png")

    def to_dict(self) -> dict:
        return {
            'primary_color': self.primary_color,
            'secondary_color': self.secondary_color,
            'tertiary_color': self.tertiary_color,
            'quaternary_color': self.quaternary_color,
            'foreground': self.foreground,
            'background': self.background,
            'url': self.get_url(),
            'image_url': self.get_image_url(),
        }


@dataclass
class PlayerIdentity:
    """Player identity information (MAC, Xbox ID)"""
    xbox_identifier: int = 0    # 8-byte Xbox identifier
    mac_address: str = ""       # 6-byte machine identifier as hex string

    @staticmethod
    def format_mac(data: bytes) -> str:
        """Format MAC address bytes as string"""
        if not data or len(data) < 6:
            return ""
        return ''.join(f'{b:02X}' for b in data[:6])

    @staticmethod
    def is_valid_mac(mac: str) -> bool:
        """Check if MAC is valid (not all zeros)"""
        return mac and mac != "000000000000"

    def get_mac_with_fallback(self, player_name: str) -> str:
        """Get MAC address, generating fallback if invalid"""
        if self.is_valid_mac(self.mac_address):
            return self.mac_address
        # Generate fallback: H2CR + player name letters
        name_part = ""
        for c in (player_name or "").upper():
            if c.isalnum():
                name_part += c
                if len(name_part) >= 8:
                    break
        return "H2CR" + name_part.ljust(8, '0')

    def to_dict(self) -> dict:
        return {
            'xbox_identifier': self.xbox_identifier,
            'xbox_identifier_hex': f'{self.xbox_identifier:016X}' if self.xbox_identifier else '',
            'mac_address': self.mac_address,
        }


@dataclass
class PlayerStats:
    """Complete player statistics"""
    index: int = 0
    name: str = ""
    team: int = 0
    team_name: str = ""
    game: GameStats = field(default_factory=GameStats)
    medals: MedalStats = field(default_factory=MedalStats)
    weapons: Dict[str, WeaponStats] = field(default_factory=dict)
    identity: PlayerIdentity = field(default_factory=PlayerIdentity)
    emblem: EmblemInfo = field(default_factory=EmblemInfo)

    @property
    def kd_ratio(self) -> float:
        if self.game.deaths == 0:
            return float(self.game.kills)
        return round(self.game.kills / self.game.deaths, 2)

    @property
    def kda_ratio(self) -> float:
        if self.game.deaths == 0:
            return float(self.game.kills + self.game.assists)
        return round((self.game.kills + self.game.assists) / self.game.deaths, 2)

    @property
    def total_headshots(self) -> int:
        return sum(w.headshots for w in self.weapons.values())

    @property
    def total_shots_fired(self) -> int:
        return sum(w.shots_fired for w in self.weapons.values())

    @property
    def total_shots_hit(self) -> int:
        return sum(w.shots_hit for w in self.weapons.values())

    @property
    def accuracy(self) -> float:
        if self.total_shots_fired == 0:
            return 0.0
        return round((self.total_shots_hit / self.total_shots_fired) * 100, 2)

    def to_dict(self) -> dict:
        identity_dict = self.identity.to_dict()
        # Always include MAC with H2CR fallback
        identity_dict['mac_address'] = self.identity.get_mac_with_fallback(self.name)
        return {
            'index': self.index,
            'name': self.name,
            'team': self.team,
            'team_name': self.team_name,
            'kills': self.game.kills,
            'deaths': self.game.deaths,
            'assists': self.game.assists,
            'kd_ratio': self.kd_ratio,
            'kda_ratio': self.kda_ratio,
            'suicides': self.game.suicides,
            'betrayals': self.game.betrayals,
            'best_spree': self.game.best_spree,
            'headshots': self.total_headshots,
            'accuracy': self.accuracy,
            'medals_total': self.medals.total(),
            'game': self.game.to_dict(),
            'medals': self.medals.to_dict(),
            'identity': identity_dict,
            'emblem': self.emblem.to_dict(),
        }


@dataclass
class VariantInfo:
    """Game variant information"""
    name: str = ""
    game_type: int = 0
    game_type_name: str = ""
    scenario: str = ""
    map_name: str = ""
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    @property
    def duration_seconds(self) -> int:
        if not self.start_time:
            return 0
        end = self.end_time or datetime.now()
        return int((end - self.start_time).total_seconds())

    @property
    def duration_str(self) -> str:
        secs = self.duration_seconds
        mins = secs // 60
        secs = secs % 60
        return f"{mins}:{secs:02d}"

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'game_type': self.game_type,
            'game_type_name': self.game_type_name,
            'scenario': self.scenario,
            'map_name': self.map_name,
            'duration': self.duration_str,
            'duration_seconds': self.duration_seconds,
        }


@dataclass
class GameState:
    """Complete game state snapshot"""
    life_cycle: int = 0
    variant: VariantInfo = field(default_factory=VariantInfo)
    players: List[PlayerStats] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        life_cycle_names = {
            0: 'None', 1: 'Pre-Game', 2: 'In Lobby', 3: 'In Game',
            4: 'Post-Game', 5: 'Leaving', 6: 'Joining', 7: 'Matchmaking'
        }
        return {
            'life_cycle': self.life_cycle,
            'life_cycle_name': life_cycle_names.get(self.life_cycle, 'Unknown'),
            'in_game': self.life_cycle == 3,
            'variant': self.variant.to_dict(),
            'players': [p.to_dict() for p in self.players],
            'player_count': len(self.players),
            'timestamp': self.timestamp.isoformat(),
        }
