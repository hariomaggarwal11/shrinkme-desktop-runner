"""Single source of truth for paths, caps, and hop dwells."""

from pathlib import Path

STATE_DIR = Path.home() / ".shrinkme_runner" / "state"
STATE_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_PATH = Path.home() / ".shrinkme_runner" / "config.json"
USED_EXITS = STATE_DIR / "used_exits.jsonl"

MAX_CHAINS_PER_HOUR = 4
MAX_CHAINS_PER_ASN_PER_HOUR = 4

# Domain-keyed (mu, sigma) for log-normal dwell. GUI can override.
HOP_DWELLS = {
    "shrinkme": (0.45, 0.32),
    "themezon": (0.55, 0.38),
    "mrproblogger": (0.50, 0.35),
    "default": (0.50, 0.35),
}
