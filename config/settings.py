import json
import os

CONFIG_FILE = "user_settings.json"

DEFAULT_CONFIG = {
    "wpm": 300,
    "font_family": "Arial",
    "font_size": 40,
    "ramp_up": True,
    "last_file": None,
    "bookmarks": {}  # Format: {"filepath": word_index}
}

class ConfigManager:
    def __init__(self):
        self.config = self._load_config()

    def _load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return DEFAULT_CONFIG.copy()
        try:
            with open(CONFIG_FILE, 'r') as f:
                return json.load(f)
        except:
            return DEFAULT_CONFIG.copy()

    def save(self):
        with open(CONFIG_FILE, 'w') as f:
            json.dump(self.config, f, indent=4)

    def get_bookmark(self, file_path):
        return self.config["bookmarks"].get(file_path, 0)

    def set_bookmark(self, file_path, index):
        self.config["bookmarks"][file_path] = index
        self.config["last_file"] = file_path
        self.save()