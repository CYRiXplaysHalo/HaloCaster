"""
Export functionality - XLSX for final stats, CSV for live/theater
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

    # =========================================================================
    #                           XLSX EXPORT (Final Stats)
    # =========================================================================

    def export_xlsx(self, state: GameState, filename: Optional[str] = None) -> str:
        """Export final game stats to XLSX"""
        if not filename:
            filename = self._generate_filename(state.variant, "xlsx")
        elif not filename.endswith('.xlsx'):
            filename = f"{filename}.xlsx"

        filepath = os.path.join(self.output_dir, filename)
        wb = Workbook()

        # Create sheets
        self._create_details_sheet(wb, state.variant)
        self._create_scoreboard_sheet(wb, state.players)
        self._create_medals_sheet(wb, state.players)
        self._create_weapons_sheet(wb, state.players)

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
        """Create game details sheet"""
        ws = wb.create_sheet("Game Details", 0)

        headers = ["Game Type", "Variant Name", "Map Name", "Duration"]
        values = [
            variant.game_type_name,
            variant.name,
            variant.map_name,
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
            ws.column_dimensions[get_column_letter(col)].width = 15

    def _create_scoreboard_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create main scoreboard sheet"""
        ws = wb.create_sheet("Scoreboard")

        headers = [
            "Player", "Team", "Kills", "Deaths", "Assists", "K/D", "K/D/A",
            "Suicides", "Betrayals", "Best Spree", "Headshots", "Accuracy %"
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
            ws.cell(row=row, column=2, value=player.team_name)
            ws.cell(row=row, column=3, value=player.game.kills)
            ws.cell(row=row, column=4, value=player.game.deaths)
            ws.cell(row=row, column=5, value=player.game.assists)
            ws.cell(row=row, column=6, value=player.kd_ratio)
            ws.cell(row=row, column=7, value=player.kda_ratio)
            ws.cell(row=row, column=8, value=player.game.suicides)
            ws.cell(row=row, column=9, value=player.game.betrayals)
            ws.cell(row=row, column=10, value=player.game.best_spree)
            ws.cell(row=row, column=11, value=player.total_headshots)
            ws.cell(row=row, column=12, value=player.accuracy)

        # Auto-width
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 12

    def _create_medals_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create medals sheet"""
        ws = wb.create_sheet("Medals")

        headers = [
            "Player", "Double Kill", "Triple Kill", "Killtacular", "Kill Frenzy",
            "Killtrocity", "Killamanjaro", "Sniper Kill", "Road Kill",
            "Assassin", "Stick It", "Killing Spree", "Running Riot",
            "Rampage", "Berserker", "Overkill", "Total"
        ]

        # Header row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")

        # Data rows
        for row, player in enumerate(players, 2):
            m = player.medals
            ws.cell(row=row, column=1, value=player.name)
            ws.cell(row=row, column=2, value=m.double_kill)
            ws.cell(row=row, column=3, value=m.triple_kill)
            ws.cell(row=row, column=4, value=m.killtacular)
            ws.cell(row=row, column=5, value=m.kill_frenzy)
            ws.cell(row=row, column=6, value=m.killtrocity)
            ws.cell(row=row, column=7, value=m.killamanjaro)
            ws.cell(row=row, column=8, value=m.sniper_kill)
            ws.cell(row=row, column=9, value=m.road_kill)
            ws.cell(row=row, column=10, value=m.assassin)
            ws.cell(row=row, column=11, value=m.stick_it)
            ws.cell(row=row, column=12, value=m.killing_spree)
            ws.cell(row=row, column=13, value=m.running_riot)
            ws.cell(row=row, column=14, value=m.rampage)
            ws.cell(row=row, column=15, value=m.berserker)
            ws.cell(row=row, column=16, value=m.overkill)
            ws.cell(row=row, column=17, value=m.total())

        # Auto-width
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 13

    def _create_weapons_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create weapons sheet"""
        ws = wb.create_sheet("Weapons")

        # Build headers
        base_headers = ["Player"]
        for weapon in WEAPONS[:20]:  # Top 20 weapons
            base_headers.extend([f"{weapon} K", f"{weapon} HS"])

        # Header row
        for col, header in enumerate(base_headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True, size=9)
            if col > 1:
                cell.fill = PatternFill(start_color="4472C4", fill_type="solid")
                cell.font = Font(bold=True, color="FFFFFF", size=9)

        # Data rows
        for row, player in enumerate(players, 2):
            ws.cell(row=row, column=1, value=player.name)
            col = 2
            for weapon in WEAPONS[:20]:
                ws_data = player.weapons.get(weapon)
                if ws_data:
                    ws.cell(row=row, column=col, value=ws_data.kills)
                    ws.cell(row=row, column=col + 1, value=ws_data.headshots)
                else:
                    ws.cell(row=row, column=col, value=0)
                    ws.cell(row=row, column=col + 1, value=0)
                col += 2

        # Auto-width
        ws.column_dimensions['A'].width = 15
        for col in range(2, len(base_headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 8

    def _create_identity_sheet(self, wb: Workbook, players: List[PlayerStats]):
        """Create player identity sheet with MAC/Xbox ID/Emblem"""
        ws = wb.create_sheet("Player Identity")

        headers = [
            "Player", "Team", "Xbox ID", "MAC Address", "Emblem URL"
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
            ws.cell(row=row, column=2, value=player.team_name)
            ws.cell(row=row, column=3, value=f"{player.identity.xbox_identifier:016X}" if player.identity.xbox_identifier else "")
            ws.cell(row=row, column=4, value=player.identity.get_mac_with_fallback(player.name))
            ws.cell(row=row, column=5, value=player.emblem.get_url())

        # Auto-width
        ws.column_dimensions['A'].width = 18
        ws.column_dimensions['B'].width = 10
        ws.column_dimensions['C'].width = 20
        ws.column_dimensions['D'].width = 15
        ws.column_dimensions['E'].width = 80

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
                'accuracy', 'double_kills', 'triple_kills', 'killing_sprees'
            ])

            # Data
            timestamp = state.timestamp.isoformat()
            for p in state.players:
                writer.writerow([
                    timestamp, p.name, p.team_name, p.game.kills, p.game.deaths,
                    p.game.assists, p.kd_ratio, p.game.suicides, p.game.betrayals,
                    p.game.best_spree, p.total_headshots, p.accuracy,
                    p.medals.double_kill, p.medals.triple_kill, p.medals.killing_spree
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
                    'accuracy', 'double_kills', 'triple_kills', 'killing_sprees'
                ])

            # Data
            timestamp = state.timestamp.isoformat()
            for p in state.players:
                writer.writerow([
                    timestamp, p.name, p.team_name, p.game.kills, p.game.deaths,
                    p.game.assists, p.kd_ratio, p.game.suicides, p.game.betrayals,
                    p.game.best_spree, p.total_headshots, p.accuracy,
                    p.medals.double_kill, p.medals.triple_kill, p.medals.killing_spree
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
