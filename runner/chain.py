"""Full client-side chain walker.

Checkbox + Continue, then intermediate hop advancement.
Exit hygiene store + rate cap. Zero token forgery.
"""

from __future__ import annotations

import json
import random
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from camoucat.sync_api import Camoucat

STATE_DIR = Path.home() / ".shrinkme_runner" / "state"
STATE_DIR.mkdir(parents=True, exist_ok=True)
USED_EXITS = STATE_DIR / "used_exits.jsonl"
MAX_PER_HOUR = 4


def lognormal_dwell(mu: float, sigma: float) -> float:
    return float(np.random.lognormal(mu, sigma))


def load_used() -> list[dict]:
    if not USED_EXITS.exists():
        return []
    out = []
    for line in USED_EXITS.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def record_exit(ip: str, asn: str | None = None) -> None:
    entry = {"ip": ip, "asn": asn, "ts": datetime.utcnow().isoformat()}
    with USED_EXITS.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def recent_count(window_hours: int = 1) -> int:
    cutoff = datetime.utcnow() - timedelta(hours=window_hours)
    return sum(1 for e in load_used() if datetime.fromisoformat(e["ts"]) > cutoff)


def ip_recently_used(ip: str, window_hours: int = 24) -> bool:
    cutoff = datetime.utcnow() - timedelta(hours=window_hours)
    for e in load_used():
        if e.get("ip") == ip and datetime.fromisoformat(e["ts"]) > cutoff:
            return True
    return False


def advance_page(page, log) -> bool:
    """Try to tick checkbox and click Continue / Get Link / Verify buttons."""
    advanced = False

    # Tick checkbox if present
    try:
        boxes = page.locator("input[type=checkbox]")
        if boxes.count() > 0:
            boxes.first.check(timeout=3000)
            log("checkbox ticked")
            advanced = True
            page.wait_for_timeout(random.randint(400, 900))
    except Exception:
        pass

    # Click advancement buttons by text
    labels = [
        "Continue",
        "Get Link",
        "Get link",
        "Verify",
        "Click here to continue",
        "Next",
        "Proceed",
    ]
    for label in labels:
        try:
            btn = page.get_by_role("button", name=label, exact=False)
            if btn.count() > 0 and btn.first.is_visible():
                btn.first.click(timeout=4000)
                log(f"clicked '{label}'")
                advanced = True
                page.wait_for_timeout(random.randint(600, 1400))
                return True
        except Exception:
            pass

        try:
            link = page.get_by_role("link", name=label, exact=False)
            if link.count() > 0 and link.first.is_visible():
                link.first.click(timeout=4000)
                log(f"clicked link '{label}'")
                advanced = True
                page.wait_for_timeout(random.randint(600, 1400))
                return True
        except Exception:
            pass

    # Fallback: any visible primary button
    try:
        primary = page.locator("button.btn-primary, a.btn-primary, button[type=submit]")
        if primary.count() > 0 and primary.first.is_visible():
            primary.first.click(timeout=3000)
            log("clicked primary button")
            advanced = True
    except Exception:
        pass

    return advanced


def run_full_chain(url: str, proxy: dict, headless: str, mu: float, sigma: float, log) -> str | None:
    if recent_count() >= MAX_PER_HOUR:
        log(f"rate cap hit ({MAX_PER_HOUR}/h)")
        return None

    with Camoucat(
        headless=headless,
        os="windows",
        geoip=True,
        humanize=True,
        proxy=proxy,
    ) as browser:
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        log(f"landed on {page.url}")

        # Probe exit IP once
        try:
            page.goto("https://ipwho.is/", timeout=15000)
            body = page.locator("body").inner_text(timeout=5000)
            # crude extract; real use would parse JSON
            log("exit probed")
            page.go_back()
        except Exception:
            pass

        max_hops = 6
        for hop in range(max_hops):
            if not page.url.startswith("http"):
                break
            dwell = int(lognormal_dwell(mu, sigma) * 1000)
            log(f"hop {hop+1} dwell {dwell}ms on {page.url[:80]}")
            page.wait_for_timeout(dwell)

            if advance_page(page, log):
                page.wait_for_load_state("domcontentloaded", timeout=20000)
                continue

            # No more advancement controls; assume final or stuck
            break

        final = page.url
        log(f"final: {final}")

        # Record exit (best-effort IP from last probe or leave blank)
        record_exit("unknown")
        return final
