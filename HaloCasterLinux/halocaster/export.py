"""
Export functionality - XLSX for final stats, CSV for live/theater
Matches Windows HaloCaster export format exactly.
"""

import os
import csv
from datetime import datetime
from typing import List, Optional
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

from .stats import GameState, PlayerStats, VariantInfo
from .offsets import WEAPONS
from .player_tracker import PlayerMovementData, MovementRecord


# Windows weapon_list (23 weapons) — must match xls_generator.cs exactly
WINDOWS_WEAPON_LIST = [
    "magnum", "plasma pistol", "needler", "SMG", "plasma rifle",
    "battle rifle", "carbine", "shotgun", "sniper rifle", "beam rifle",
    "brute plasma rifle", "rocket launcher", "fuel rod", "brute shot",
    "unused 1", "sentinal beam", "unused 2", "energy sword",
    "frag grenade", "plasma grenade", "flag", "bomb", "oddball",
]

# Map Linux weapon names (from offsets.py WEAPONS) to Windows names
_WEAPON_NAME_MAP = {
    "Magnum": "magnum",
    "Plasma Pistol": "plasma pistol",
    "Needler": "needler",
    "SMG": "SMG",
    "Plasma Rifle": "plasma rifle",
    "Battle Rifle": "battle rifle",
    "Carbine": "carbine",
    "Shotgun": "shotgun",
    "Sniper Rifle": "sniper rifle",
    "Beam Rifle": "beam rifle",
    "Brute Plasma Rifle": "brute plasma rifle",
    "Rocket Launcher": "rocket launcher",
    "Fuel Rod": "fuel rod",
    "Brute Shot": "brute shot",
    "Sentinel Beam": "sentinal beam",
    "Energy Sword": "energy sword",
    "Frag Grenade": "frag grenade",
    "Plasma Grenade": "plasma grenade",
    "Flag Melee": "flag",
    "Bomb Melee": "bomb",
    "Ball Melee": "oddball",
}


class StatsExporter:
    """Export game stats to XLSX and CSV"""

    def __init__(self, output_dir: str = None):
        if output_dir is None:
            output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stats")
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def _generate_filename(self, variant: VariantInfo, extension: str) -> str:
        """Generate filename from variant info"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        map_name = variant.map_name.replace(' ', '_') if variant.map_name else "unknown"
        game_type = variant.game_type_name.replace(' ', '_') if variant.game_type_name else "game"
        return f"{timestamp}_{map_name}_{game_type}.{extension}"

    def _get_weapon_stats_by_windows_name(self, player: PlayerStats, windows_name: str):
        """Look up player weapon stats by Windows weapon name."""
        for linux_name, ws in player.weapons.items():
            mapped = _WEAPON_NAME_MAP.get(linux_name, linux_name.lower())
            if mapped == windows_name:
                return ws
        return None

    # =========================================================================
    #                           XLSX EXPORT (Final Stats)
    # =========================================================================

    def export_xlsx(self, state: GameState, filename: Optional[str] = None) -> str:
        """Export final game stats to XLSX — matches Windows format"""
        if not filename:
            filename = self._generate_filename(state.variant, "xlsx")
        elif not filename.endswith('.xlsx'):
            filename = f"{filename}.xlsx"

        filepath = os.path.join(self.output_dir, filename)
        wb = Workbook()

        # Create sheets — same order as Windows
        self._create_details_sheet(wb, state.variant)
        self._create_post_game_report_sheet(wb, state.players)
        self._create_game_statistics_sheet(wb, state.players)
        self._create_weapon_statistics_sheet(wb, state.players)

        # Remove default sheet if empty
        if 'Sheet' in wb.sheetnames and len(wb.sheetnames) > 1:
            del wb['Sheet']

        wb.save(filepath)
        print(f"[Export] XLSX saved: {filepath}")
        return filepath

    def export_identity_xlsx(self, state: GameState, filename: Optional[str] = None) -> str:
        """Export player identity to a separate XLSX file (matching Windows behavior)"""
        if not filename:
            filename = self._generate_filename(state.variant, "xlsx")
        elif not filename.endswith('.xlsx'):
            filename = f"{filename}.xlsx"

        # Insert _identity before .xlsx
        identity_filename = filename.replace('.xlsx', '_identity.xlsx')
        filepath = os.path.join(self.output_dir, identity_filename)

        wb = Workbook()
        self._create_identity_sheet(wb, state.players)

        # Remove default sheet
        if 'Sheet' in wb.sheetnames and len(wb.sheetnames) > 1:
            del wb['Sheet']

        wb.save(filepath)
        print(f"[Export] Identity XLSX saved: {filepath}")
        return filepath

    def _create_details_sheet(self, wb: Workbook, variant: VariantInfo):
        """Create game details sheet — matches Windows format"""
        ws = wb.create_sheet("Game Details", 0)

        headers = ["Game Type", "Variant Name", "Map Name",
                    "Start Time", "End Time", "Duration"]

        start_str = ""
        end_str = ""
        if variant.start_time:
            start_str = variant.start_time.strftime("%m/%d/%Y %I:%M %p")
        if variant.end_time:
            end_str = variant.end_time.strftime("%m/%d/%Y %I:%M %p")

        values = [
            variant.game_type_name,
            variant.name,
            variant.map_name,
            start_str,
            end_str,
            variant.duration_str
        ]

        # Header row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")

        # Data row
        for col, value in enumerate(values, 1):
            ws.cell(row=2, column=col, value=value)

        # Auto-width columns
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 18

    def _create_post_game_report_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create Post Game Report sheet — matches Windows format exactly"""
        ws = wb.create_sheet("Post Game Report")

        headers = [
            "name", "place", "score", "kills", "deaths", "assists",
            "kda", "suicides", "team", "shots_fired", "shots_hit",
            "accuracy", "head_shots"
        ]

        # Header row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")

        # Sort players by kills descending for placement
        sorted_players = sorted(players, key=lambda p: p.game.kills, reverse=True)

        # Data rows
        for row, player in enumerate(sorted_players, 2):
            kda = 0.0
            if player.game.deaths > 0:
                kda = round((player.game.kills + player.game.assists) / player.game.deaths, 3)
            else:
                kda = float(player.game.kills + player.game.assists)

            accuracy = 0.0
            if player.total_shots_fired > 0:
                accuracy = round((player.total_shots_hit / player.total_shots_fired) * 100, 2)

            ws.cell(row=row, column=1, value=player.name)
            ws.cell(row=row, column=2, value=row - 1)  # place (1-based rank)
            ws.cell(row=row, column=3, value=player.game.kills)  # score
            ws.cell(row=row, column=4, value=player.game.kills)
            ws.cell(row=row, column=5, value=player.game.deaths)
            ws.cell(row=row, column=6, value=player.game.assists)
            ws.cell(row=row, column=7, value=kda)
            ws.cell(row=row, column=8, value=player.game.suicides)
            ws.cell(row=row, column=9, value=player.team_name)
            ws.cell(row=row, column=10, value=player.total_shots_fired)
            ws.cell(row=row, column=11, value=player.total_shots_hit)
            ws.cell(row=row, column=12, value=accuracy)
            ws.cell(row=row, column=13, value=player.total_headshots)

        # Auto-width
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 12

    def _create_game_statistics_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create Game Statistics sheet — matches Windows format exactly"""
        ws = wb.create_sheet("Game Statistics")

        headers = [
            "Player", "Emblem URL",
            "kills", "assists", "deaths", "headshots",
            "betrayals", "suicides", "best_spree", "total_time_alive",
            "ctf_scores", "ctf_flag_steals", "ctf_flag_saves", "ctf_unkown",
            "assault_score", "assault_bomber_kills", "assault_bomb_grabbed",
            "oddball_score", "oddball_ball_kills", "oddball_carried_kills",
            "koth_kills_as_king", "koth_kings_killed",
            "juggernauts_killed", "kills_as_juggernaut", "juggernaut_time",
            "territories_taken", "territories_lost"
        ]

        # Header row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")

        # Data rows
        for row, player in enumerate(players, 2):
            g = player.game
            ws.cell(row=row, column=1, value=player.name)
            ws.cell(row=row, column=2, value=player.emblem.get_url())
            ws.cell(row=row, column=3, value=g.kills)
            ws.cell(row=row, column=4, value=g.assists)
            ws.cell(row=row, column=5, value=g.deaths)
            ws.cell(row=row, column=6, value=player.total_headshots)
            ws.cell(row=row, column=7, value=g.betrayals)
            ws.cell(row=row, column=8, value=g.suicides)
            ws.cell(row=row, column=9, value=g.best_spree)
            ws.cell(row=row, column=10, value=g.time_alive)
            ws.cell(row=row, column=11, value=g.ctf_scores)
            ws.cell(row=row, column=12, value=g.ctf_flag_steals)
            ws.cell(row=row, column=13, value=g.ctf_flag_saves)
            ws.cell(row=row, column=14, value=g.ctf_unknown)
            ws.cell(row=row, column=15, value=g.assault_score)
            ws.cell(row=row, column=16, value=g.assault_bomber_kills)
            ws.cell(row=row, column=17, value=g.assault_bomb_grabbed)
            ws.cell(row=row, column=18, value=g.oddball_score)
            ws.cell(row=row, column=19, value=g.oddball_ball_kills)
            ws.cell(row=row, column=20, value=g.oddball_carried_kills)
            ws.cell(row=row, column=21, value=g.koth_kills_as_king)
            ws.cell(row=row, column=22, value=g.koth_kings_killed)
            ws.cell(row=row, column=23, value=g.juggernauts_killed)
            ws.cell(row=row, column=24, value=g.kills_as_juggernaut)
            ws.cell(row=row, column=25, value=g.juggernaut_time)
            ws.cell(row=row, column=26, value=g.territories_taken)
            ws.cell(row=row, column=27, value=g.territories_lost)

        # Auto-width
        ws.column_dimensions['A'].width = 15
        ws.column_dimensions['B'].width = 80
        for col in range(3, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 14

    def _create_weapon_statistics_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create Weapon Statistics sheet — matches Windows format exactly"""
        ws = wb.create_sheet("Weapon Statistics")

        # Build headers matching Windows: Player, then 6 columns per weapon
        headers = ["Player"]
        for weapon in WINDOWS_WEAPON_LIST:
            headers.extend([
                f"{weapon} kills",
                f"{weapon} headshot kills",
                f"{weapon} deaths",
                f"{weapon} suicide",
                f"{weapon} shots fired",
                f"{weapon} shots hit",
            ])

        # Header row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True, size=9)
            if col > 1:
                cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
                cell.font = Font(bold=True, color="FFFFFF", size=9)

        # Data rows
        for row, player in enumerate(players, 2):
            ws.cell(row=row, column=1, value=player.name)
            col = 2
            for weapon in WINDOWS_WEAPON_LIST:
                ws_data = self._get_weapon_stats_by_windows_name(player, weapon)
                if ws_data:
                    ws.cell(row=row, column=col, value=ws_data.kills)
                    ws.cell(row=row, column=col + 1, value=ws_data.headshots)
                    ws.cell(row=row, column=col + 2, value=ws_data.deaths)
                    ws.cell(row=row, column=col + 3, value=ws_data.suicide)
                    ws.cell(row=row, column=col + 4, value=ws_data.shots_fired)
                    ws.cell(row=row, column=col + 5, value=ws_data.shots_hit)
                else:
                    for i in range(6):
                        ws.cell(row=row, column=col + i, value=0)
                col += 6

        # Auto-width
        ws.column_dimensions['A'].width = 15
        for col in range(2, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 8

    def _create_identity_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create player identity sheet — matches Windows format exactly"""
        ws = wb.create_sheet("Player Identities")

        headers = [
            "Player Name", "Xbox Identifier", "Machine Identifier", "Emblem URL"
        ]

        # Header row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")

        # Data rows
        for row, player in enumerate(players, 2):
            ws.cell(row=row, column=1, value=player.name)
            ws.cell(row=row, column=2, value=f"{player.identity.xbox_identifier:016X}" if player.identity.xbox_identifier else "")
            ws.cell(row=row, column=3, value=player.identity.get_mac_with_fallback(player.name))
            ws.cell(row=row, column=4, value=player.emblem.get_url())

        # Auto-width
        ws.column_dimensions['A'].width = 18
        ws.column_dimensions['B'].width = 20
        ws.column_dimensions['C'].width = 25
        ws.column_dimensions['D'].width = 80

    # =========================================================================
    #                        CSV EXPORT (Live/Theater)
    # =========================================================================

    def export_csv_live(self, state: GameState, filename: Optional[str] = None) -> str:
        """Export current state to CSV (for live mode)"""
        if not filename:
            filename = f"live_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        filepath = os.path.join(self.output_dir, filename)

        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)

            # Header
            writer.writerow([
                'timestamp', 'player', 'team', 'kills', 'deaths', 'assists',
                'kd_ratio', 'suicides', 'betrayals', 'best_spree', 'headshots',
                'accuracy'
            ])

            # Data
            timestamp = state.timestamp.isoformat()
            for p in state.players:
                writer.writerow([
                    timestamp, p.name, p.team_name, p.game.kills, p.game.deaths,
                    p.game.assists, p.kd_ratio, p.game.suicides, p.game.betrayals,
                    p.game.best_spree, p.total_headshots, p.accuracy
                ])

        return filepath

    def append_csv_live(self, state: GameState, filepath: str):
        """Append state to existing CSV (for continuous logging)"""
        file_exists = os.path.exists(filepath)

        with open(filepath, 'a', newline='') as f:
            writer = csv.writer(f)

            # Write header if new file
            if not file_exists:
                writer.writerow([
                    'timestamp', 'player', 'team', 'kills', 'deaths', 'assists',
                    'kd_ratio', 'suicides', 'betrayals', 'best_spree', 'headshots',
                    'accuracy'
                ])

            # Data
            timestamp = state.timestamp.isoformat()
            for p in state.players:
                writer.writerow([
                    timestamp, p.name, p.team_name, p.game.kills, p.game.deaths,
                    p.game.assists, p.kd_ratio, p.game.suicides, p.game.betrayals,
                    p.game.best_spree, p.total_headshots, p.accuracy
                ])

    def export_csv_theater(self, states: List[GameState], filename: Optional[str] = None) -> str:
        """Export multiple states for theater mode replay (simple version)"""
        if not filename:
            filename = f"theater_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        filepath = os.path.join(self.output_dir, filename)

        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)

            # Header
            writer.writerow([
                'frame', 'timestamp', 'game_time', 'player', 'team',
                'kills', 'deaths', 'assists', 'kd_ratio'
            ])

            # Data
            for frame, state in enumerate(states):
                timestamp = state.timestamp.isoformat()
                game_time = state.variant.duration_str
                for p in state.players:
                    writer.writerow([
                        frame, timestamp, game_time, p.name, p.team_name,
                        p.game.kills, p.game.deaths, p.game.assists, p.kd_ratio
                    ])

        print(f"[Export] Theater CSV saved: {filepath}")
        return filepath

    def export_theater_movement(self, movement_data: dict, map_name: str = "",
                                filename: Optional[str] = None) -> str:
        """
        Export full theater mode movement data to CSV (Windows-compatible format)
        Each player gets their movement records with identity info, emblem, and colors
        """
        if not filename:
            filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_theater.csv"

        filepath = os.path.join(self.output_dir, filename)

        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)

            # Header matching Windows format
            writer.writerow([
                'MapName', 'PlayerName', 'Team',
                'EmblemForeground', 'EmblemBackground',
                'PrimaryColor', 'SecondaryColor', 'TertiaryColor', 'QuaternaryColor',
                'Timestamp', 'GameTimeMs', 'X', 'Y', 'Z', 'FacingYaw', 'FacingPitch',
                'IsCrouching', 'IsAirborne', 'CurrentWeapon', 'Kills', 'Deaths', 'Event'
            ])

            # Write each player's movement records
            for player_index, player_data in movement_data.items():
                if not isinstance(player_data, PlayerMovementData):
                    continue

                for record in player_data.movement_records:
                    writer.writerow([
                        self._escape_csv(map_name),
                        self._escape_csv(player_data.player_name),
                        player_data.team,
                        player_data.emblem_foreground,
                        player_data.emblem_background,
                        player_data.primary_color,
                        player_data.secondary_color,
                        player_data.tertiary_color,
                        player_data.quaternary_color,
                        record.timestamp.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3],
                        record.game_time_ms,
                        f"{record.x:.4f}",
                        f"{record.y:.4f}",
                        f"{record.z:.4f}",
                        f"{record.facing_yaw:.4f}",
                        f"{record.facing_pitch:.4f}",
                        record.is_crouching,
                        record.is_airborne,
                        self._escape_csv(record.current_weapon),
                        record.kills,
                        record.deaths,
                        self._escape_csv(record.event)
                    ])

        print(f"[Export] Theater movement CSV saved: {filepath}")
        return filepath

    @staticmethod
    def _escape_csv(field: str) -> str:
        """Escape a field for CSV format"""
        if not field:
            return ""
        # CSV writer handles quoting, but we still need to handle None
        return str(field)
