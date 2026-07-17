"""User settings and per-book bookmarks, persisted under the XDG config dir."""

import copy
import json
import logging
import os
import re
import tempfile

log = logging.getLogger(__name__)

APP_DIR_NAME = "focus-reader"
CONFIG_FILENAME = "settings.json"

# Bounds for values that reach Tk. A settings file is a plain text file a user
# can hand-edit, so every value is treated as untrusted input: the point of
# this module is that a bad file never stops the app from starting.
FONT_SIZE_RANGE = (12, 200)
WPM_RANGE = (1, 10000)  # the engine clamps further; this only bars nonsense

# Pre-1.0 settings lived next to the source, relative to the working directory.
LEGACY_CONFIG_FILENAME = "user_settings.json"

DEFAULT_CONFIG = {
    "wpm": 300,
    "font_family": "Georgia",
    "font_size": 56,
    "ramp_up": True,
    "last_file": None,
    "bookmarks": {},  # Format: {"absolute filepath": word_index}
}


def default_config_dir():
    """Honour $XDG_CONFIG_HOME, falling back to ~/.config."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    return os.path.join(base, APP_DIR_NAME)


def normalize_path(file_path):
    """Canonical bookmark key, so the same book never bookmarks twice."""
    return os.path.abspath(os.path.expanduser(file_path))


def is_foreign_path(file_path):
    """True for a path belonging to another OS (e.g. a Windows 'C:/...' key).

    Such keys survive in settings synced between machines. Normalising them
    would silently graft a drive letter onto the local cwd, so drop them.
    """
    if not isinstance(file_path, str):
        return True
    if os.name == "posix" and re.match(r"^[A-Za-z]:[\\/]", file_path):
        return True
    return False


def _as_int(value, default, low, high):
    """Coerce a settings value to an int in range, falling back to `default`."""
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, result))


class ConfigManager:
    def __init__(self, config_dir=None, migrate_legacy=None):
        # Importing pre-1.0 settings only makes sense for a real run against
        # the default location; an explicit config_dir means tests or a
        # sandboxed profile, which must stay isolated.
        self.migrate_legacy = (config_dir is None) if migrate_legacy is None \
            else migrate_legacy
        self.config_dir = config_dir or default_config_dir()
        self.config_path = os.path.join(self.config_dir, CONFIG_FILENAME)
        self._pending_migration = False
        self.config = self._load_config()
        if self._pending_migration:
            self.save()
            self._pending_migration = False

    def _legacy_config_path(self):
        """Location of the pre-1.0 settings file, if one is still around."""
        if not self.migrate_legacy:
            return None
        source_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for candidate in (os.path.join(source_root, LEGACY_CONFIG_FILENAME),
                          os.path.abspath(LEGACY_CONFIG_FILENAME)):
            if os.path.exists(candidate):
                return candidate
        return None

    def _load_config(self):
        config = copy.deepcopy(DEFAULT_CONFIG)

        path = self.config_path
        migrating = False
        if not os.path.exists(path):
            legacy = self._legacy_config_path()
            if legacy is None:
                return config
            # One-time import of pre-1.0 bookmarks and speed. The old file is
            # left in place; the next save() writes to the new location.
            log.info("Importing settings from %s", legacy)
            path, migrating = legacy, True

        try:
            with open(path, "r", encoding="utf-8") as f:
                stored = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            log.warning("Could not read settings (%s); using defaults.", e)
            return config

        if not isinstance(stored, dict):
            log.warning("Settings file is not an object; using defaults.")
            return config

        # Merge rather than replace: a file written by an older version is
        # missing keys the app indexes into unconditionally.
        for key, value in stored.items():
            if key in config:
                config[key] = value

        if not isinstance(config.get("bookmarks"), dict):
            config["bookmarks"] = {}

        # Old bookmark keys may be relative paths; canonicalise them so they
        # still resolve after the move to the XDG config dir.
        config["bookmarks"] = {
            normalize_path(k): v for k, v in config["bookmarks"].items()
            if isinstance(k, str) and isinstance(v, int) and v >= 0
            and not is_foreign_path(k)
        }

        # Every remaining value reaches Tk or the engine, so coerce each to the
        # shape its consumer expects. A hand-edited "font_size": "big" would
        # otherwise raise TclError before the window ever appears.
        config["wpm"] = _as_int(config["wpm"], DEFAULT_CONFIG["wpm"], *WPM_RANGE)
        config["font_size"] = _as_int(config["font_size"],
                                      DEFAULT_CONFIG["font_size"],
                                      *FONT_SIZE_RANGE)
        if not isinstance(config["font_family"], str) or not config["font_family"]:
            config["font_family"] = DEFAULT_CONFIG["font_family"]
        config["ramp_up"] = bool(config["ramp_up"])

        last = config.get("last_file")
        config["last_file"] = (
            normalize_path(last) if last and not is_foreign_path(last) else None
        )

        if migrating:
            self._pending_migration = True
        return config

    def save(self):
        """Write atomically so a crash mid-write cannot truncate settings."""
        try:
            os.makedirs(self.config_dir, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(dir=self.config_dir, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.config, f, indent=4)
                os.replace(tmp_path, self.config_path)
            except BaseException:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise
        except OSError as e:
            log.error("Could not save settings: %s", e)

    def get_bookmark(self, file_path):
        value = self.config["bookmarks"].get(normalize_path(file_path), 0)
        return value if isinstance(value, int) and value >= 0 else 0

    def set_bookmark(self, file_path, index):
        """Record a position in memory. Call save() to persist it.

        Deliberately does not write: this is called on every arrow key, and
        each save() is a create-write-rename cycle. The caller coalesces.
        """
        path = normalize_path(file_path)
        self.config["bookmarks"][path] = max(0, int(index))
        self.config["last_file"] = path
