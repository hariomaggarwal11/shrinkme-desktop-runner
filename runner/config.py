"""Config placeholders.

Live chain map, used-exit store, and rate cap live here once measured.
"""

from pathlib import Path

USED_EXITS = Path("state/used_exits.jsonl")
MAX_CHAINS_PER_ASN_PER_HOUR = 4  # empirical; adjust after measurement

# Hop dwell parameters (mu, sigma) for log-normal. Fit to real traces.
HOP_DWELLS = {
    "shrinkme": (0.45, 0.32),
    "themezon": (0.55, 0.38),
    "mrproblogger": (0.50, 0.35),
}
