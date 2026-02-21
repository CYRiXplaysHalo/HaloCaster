"""
HaloCaster Configuration
Loads and saves config in Windows-compatible format
"""

import os
import json


class Config:
    """HaloCaster configuration - mirrors Windows config.json format"""

    DEFAULT_CONFIG = {
        'enabled': 'true',
        'host': '10.10.10.2',
        'port': '22',
        'username': '',
        'password': '',
        'public_path': '/home/SpartanLounge/stats/public',
        'private_path': '/home/SpartanLounge/stats/private',
        'theater_path': '/home/SpartanLounge/stats/theater',
        'webhook_url': 'http://10.10.10.2:9090/webhook/game',
        'snapshot': '',
        'overlay_port': '3333',
        'vps_host': '10.10.10.2',
        'vps_port': '9090',
        'overlay_host': '10.10.10.2',
        'dedi_mode': 'True',
        'auto_launch': 'True',
        'snapshot_enabled': 'True',
        'warmup_mode': 'False',
        'bot_strafe': 'False',
        'default_iso': '/root/xemu-files/H2 (MP ONLY).iso',
    }

    def __init__(self, config_path: str = './config/config.json'):
        self.config_path = config_path
        self._config = self.DEFAULT_CONFIG.copy()
        self._load()

    def _load(self):
        """Load config from file - Windows format: list of {Key, Value} pairs"""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    data = json.load(f)
                    # Windows format: [{"Key": "host", "Value": "..."}, ...]
                    if isinstance(data, list):
                        for item in data:
                            if 'Key' in item and 'Value' in item:
                                self._config[item['Key']] = item['Value']
                    # Also support simple dict format
                    elif isinstance(data, dict):
                        self._config.update(data)
                print(f"[Config] Loaded from {self.config_path}")
            except Exception as e:
                print(f"[Config] Error loading: {e}")
        else:
            # Create config directory and save defaults
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            self._save()
            print(f"[Config] Created default at {self.config_path}")

    def _save(self):
        """Save config to file - Windows format: list of {Key, Value} pairs"""
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            data = [{"Key": k, "Value": str(v)} for k, v in self._config.items()]
            with open(self.config_path, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[Config] Error saving: {e}")

    def get(self, key: str, default=None):
        return self._config.get(key, default)

    def set(self, key: str, value):
        self._config[key] = value
        self._save()

    def update(self, updates: dict):
        self._config.update(updates)
        self._save()

    def to_dict(self) -> dict:
        safe_config = {}
        for k, v in self._config.items():
            if k == 'password' and v:
                safe_config[k] = '********'
            else:
                safe_config[k] = v
        safe_config['enabled'] = self.enabled
        safe_config['port'] = self.port
        safe_config['vps_port'] = int(self._config.get('vps_port', '8085'))
        safe_config['overlay_port'] = int(self._config.get('overlay_port', '3333'))
        return safe_config

    @property
    def enabled(self) -> bool:
        return self._config.get('enabled', 'false').lower() == 'true'

    @property
    def host(self) -> str:
        return self._config.get('host', '')

    @property
    def port(self) -> int:
        return int(self._config.get('port', '22'))

    @property
    def snapshot(self) -> str:
        return self._config.get('snapshot', '')

    @property
    def username(self) -> str:
        return self._config.get('username', '')

    @property
    def password(self) -> str:
        return self._config.get('password', '')

    @property
    def dedi_mode(self) -> bool:
        return self._config.get('dedi_mode', 'True') == 'True'

    @dedi_mode.setter
    def dedi_mode(self, value: bool):
        self._config['dedi_mode'] = 'True' if value else 'False'
        self._save()

    @property
    def auto_launch(self) -> bool:
        return self._config.get('auto_launch', 'True') == 'True'

    @auto_launch.setter
    def auto_launch(self, value: bool):
        self._config['auto_launch'] = 'True' if value else 'False'
        self._save()

    @property
    def snapshot_enabled(self) -> bool:
        return self._config.get('snapshot_enabled', 'True') == 'True'

    @snapshot_enabled.setter
    def snapshot_enabled(self, value: bool):
        self._config['snapshot_enabled'] = 'True' if value else 'False'
        self._save()

    @property
    def pass_leader(self) -> bool:
        return self._config.get('pass_leader', 'False') == 'True'

    @pass_leader.setter
    def pass_leader(self, value: bool):
        self._config['pass_leader'] = 'True' if value else 'False'
        self._save()

    @property
    def warmup_mode(self) -> bool:
        return self._config.get('warmup_mode', 'False') == 'True'

    @warmup_mode.setter
    def warmup_mode(self, value: bool):
        self._config['warmup_mode'] = 'True' if value else 'False'
        self._save()

    @property
    def bot_strafe(self) -> bool:
        return self._config.get('bot_strafe', 'False') == 'True'

    @bot_strafe.setter
    def bot_strafe(self, value: bool):
        self._config['bot_strafe'] = 'True' if value else 'False'
        self._save()

    @property
    def default_iso(self) -> str:
        return self._config.get('default_iso', '/root/xemu-files/H2 (MP ONLY).iso')

    @default_iso.setter
    def default_iso(self, value: str):
        self._config['default_iso'] = value
        self._save()
