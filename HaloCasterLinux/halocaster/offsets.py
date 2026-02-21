"""
Halo 2 Xbox Memory Offsets
All offsets relative to XBE base (0x8005C000)
"""

# Xbox virtual base address
XBE_BASE = 0x8005C000

# Executive resolver offsets (add to host_base)
class Offsets:
    GAME_STATS              = 0x35ADF02
    WEAPON_STATS            = 0x35ADFE0
    MEDAL_STATS             = 0x35ADF4E
    LIFE_CYCLE              = 0x35E4F04
    POST_GAME_REPORT        = 0x363A990
    SESSION_PLAYERS         = 0x35AD344
    VARIANT_INFO            = 0x35AD0EC
    PROFILE_ENABLED         = 0x3569128
    GAME_ENGINE_GLOBALS     = 0x35A53B8
    PLAYERS                 = 0x35A44F4
    OBJECTS                 = 0x35BBBD0
    GAME_RESULTS_GLOBALS    = 0x35ACFB0
    GAME_RESULTS_EXTRA      = 0x35CF014
    DISABLE_RENDERING       = 0x3520E22
    LOBBY_PLAYERS           = 0x35CC008
    TAGS                    = 0x360558C
    GAME_STATE_PLAYERS      = 0x3595E00  # Base for s_game_state_player array


# Game state player struct offsets
class GameStatePlayerOffsets:
    DATUM_SALT          = 0x00  # ushort
    FLAGS               = 0x02  # ushort
    IDENTIFIER          = 0x06  # ulong (Xbox identifier)
    MACHINE_IDENTIFIER  = 0x0E  # byte[6] (MAC address)
    MACHINE_INDEX       = 0x14  # short
    PLAYER_NAME         = 0x18  # unicode string
    RESPAWN_TIME        = 0x154 # int (ticks until respawn)


# Profile/emblem structure offsets within session player
class ProfileOffsets:
    PRIMARY_COLOR       = 0x00  # byte
    SECONDARY_COLOR     = 0x01  # byte
    TERTIARY_COLOR      = 0x02  # byte (emblem primary)
    QUATERNARY_COLOR    = 0x03  # byte (emblem secondary)
    CHARACTER_TYPE      = 0x04  # byte
    EMBLEM_FOREGROUND   = 0x05  # byte
    EMBLEM_BACKGROUND   = 0x06  # byte


# Struct sizes and strides
PLAYER_STRIDE = 0x36A
SESSION_PLAYER_STRIDE = 0xA4
LOBBY_PLAYER_STRIDE = 0x10C
GAME_STATE_PLAYER_STRIDE = 540  # 0x21C
WEAPON_STAT_SIZE = 0x10
MAX_PLAYERS = 16
MAX_WEAPONS = 41


# Life cycle states
class LifeCycle:
    NONE = 0
    PRE_GAME = 1
    IN_LOBBY = 2
    IN_GAME = 3
    POST_GAME = 4
    LEAVING = 5
    JOINING = 6
    MATCHMAKING = 7


# Game types
class GameType:
    NONE = 0
    CTF = 1
    SLAYER = 2
    ODDBALL = 3
    KOTH = 4
    JUGGERNAUT = 7
    TERRITORIES = 8
    ASSAULT = 9
    VIP = 11

    @staticmethod
    def name(value: int) -> str:
        names = {
            0: "None", 1: "CTF", 2: "Slayer", 3: "Oddball",
            4: "King of the Hill", 7: "Juggernaut", 8: "Territories",
            9: "Assault", 11: "VIP"
        }
        return names.get(value, f"Unknown ({value})")


# Team colors
class Team:
    RED = 0
    BLUE = 1
    YELLOW = 2
    GREEN = 3
    PURPLE = 4
    ORANGE = 5
    BROWN = 6
    PINK = 7

    @staticmethod
    def name(value: int) -> str:
        names = {
            0: "Red", 1: "Blue", 2: "Yellow", 3: "Green",
            4: "Purple", 5: "Orange", 6: "Brown", 7: "Pink"
        }
        return names.get(value, f"Team {value}")


# Weapon indices
WEAPONS = [
    "Guardians", "Falling Damage", "Collision", "Melee", "Explosion",
    "Magnum", "Plasma Pistol", "Needler", "SMG", "Plasma Rifle",
    "Battle Rifle", "Carbine", "Shotgun", "Sniper Rifle", "Beam Rifle",
    "Brute Plasma Rifle", "Rocket Launcher", "Fuel Rod", "Brute Shot",
    "Disintegrator", "Sentinel Beam", "Sentinel RPG", "Energy Sword",
    "Frag Grenade", "Plasma Grenade", "Flag Melee", "Bomb Melee",
    "Ball Melee", "Human Turret", "Plasma Turret", "Banshee", "Ghost",
    "Mongoose", "Scorpion", "Spectre Driver", "Spectre Gunner",
    "Warthog Driver", "Warthog Gunner", "Wraith", "Tank", "Bomb Explosion"
]


# Player colors
PLAYER_COLORS = [
    "White", "Steel", "Red", "Orange", "Gold", "Olive", "Green", "Sage",
    "Cyan", "Teal", "Cobalt", "Blue", "Violet", "Purple", "Pink", "Crimson",
    "Brown", "Tan"
]


# Map name lookup
MAP_NAMES = {
    "beavercreek": "Beaver Creek",
    "burial_mounds": "Burial Mounds",
    "cyclotron": "Ivory Tower",
    "deltatap": "Sanctuary",
    "dune": "Relic",
    "street_sweeper": "District",
    "needle": "Uplift",
    "coagulation": "Coagulation",
    "lockout": "Lockout",
    "ascension": "Ascension",
    "midship": "Midship",
    "waterworks": "Waterworks",
    "colossus": "Colossus",
    "zanzibar": "Zanzibar",
    "foundation": "Foundation",
    "headlong": "Headlong",
    "terminal": "Terminal",
    "turf": "Turf",
    "elongation": "Elongation",
    "gemini": "Gemini",
    "warlock": "Warlock",
    "containment": "Containment",
}


def get_map_name(scenario: str) -> str:
    """Convert scenario path to friendly map name"""
    if not scenario:
        return ""
    # Extract map name from path
    map_key = scenario.split('\\')[-1].lower() if '\\' in scenario else scenario.lower()
    return MAP_NAMES.get(map_key, map_key.replace('_', ' ').title())
