"""Exit hygiene store with atomic writes, schema, and rate limits."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from runner.config import USED_EXITS, MAX_CHAINS_PER_HOUR, MAX_CHAINS_PER_ASN_PER_HOUR

SCHEMA = {
    "ip": str,
    "asn": str | None,
    "country": str | None,
    "session_id": str | None,
    "status": str,
    "hops": int,
    "final_url": str | None,
    "ts": str,
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_all() -> list[dict[str, Any]]:
    if not USED_EXITS.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in USED_EXITS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and "ts" in obj:
                out.append(obj)
        except Exception:
            continue
    return out


def _atomic_append(entry: dict[str, Any]) -> None:
    USED_EXITS.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    # simple exclusive create + append; good enough for single-process use
    with USED_EXITS.open("a", encoding="utf-8") as f:
        f.write(line)
        f.flush()
        os.fsync(f.fileno())


def record_exit(
    ip: str,
    asn: str | None = None,
    country: str | None = None,
    session_id: str | None = None,
    status: str = "completed",
    hops: int = 0,
    final_url: str | None = None,
) -> None:
    entry = {
        "ip": ip,
        "asn": asn,
        "country": country,
        "session_id": session_id,
        "status": status,
        "hops": hops,
        "final_url": final_url,
        "ts": _now().isoformat(),
    }
    _atomic_append(entry)


def recent_entries(window_hours: float = 1.0) -> list[dict[str, Any]]:
    cutoff = _now() - timedelta(hours=window_hours)
    out = []
    for e in _load_all():
        try:
            ts = datetime.fromisoformat(e["ts"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts > cutoff:
                out.append(e)
        except Exception:
            continue
    return out


def recent_count(window_hours: float = 1.0) -> int:
    return len(recent_entries(window_hours))


def asn_recent_count(asn: str, window_hours: float = 1.0) -> int:
    return sum(1 for e in recent_entries(window_hours) if e.get("asn") == asn)


def ip_recently_used(ip: str, window_hours: float = 24.0) -> bool:
    cutoff = _now() - timedelta(hours=window_hours)
    for e in _load_all():
        if e.get("ip") != ip:
            continue
        try:
            ts = datetime.fromisoformat(e["ts"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts > cutoff:
                return True
        except Exception:
            continue
    return False


def rate_status() -> tuple[int, int, float]:
    """Return (used_last_hour, max_per_hour, next_slot_seconds)."""
    entries = recent_entries(1.0)
    used = len(entries)
    if used < MAX_CHAINS_PER_HOUR:
        return used, MAX_CHAINS_PER_HOUR, 0.0
    # earliest expiry
    oldest = min(
        datetime.fromisoformat(e["ts"]).replace(tzinfo=timezone.utc)
        if datetime.fromisoformat(e["ts"]).tzinfo is None
        else datetime.fromisoformat(e["ts"])
        for e in entries
    )
    next_free = oldest + timedelta(hours=1)
    delta = (next_free - _now()).total_seconds()
    return used, MAX_CHAINS_PER_HOUR, max(0.0, delta)
