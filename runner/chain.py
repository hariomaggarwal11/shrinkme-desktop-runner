"""Hop state machine walker.

Zero token forgery. Follows only server controls.
Pre-flight IP probe, rate caps, noisy pointer, stop_event.
"""

from __future__ import annotations

import json
import random
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable
from urllib.parse import urlparse

import numpy as np
from camoucat.sync_api import Camoucat

from runner.config import HOP_DWELLS
from runner.proxy import build_proxy
from runner.state import (
    asn_recent_count,
    ip_recently_used,
    rate_status,
    recent_count,
    record_exit,
)

LogFn = Callable[[str], None]


class HopState(str, Enum):
    INIT = "INIT"
    PREFLIGHT_OK = "PREFLIGHT_OK"
    DWELLING = "DWELLING"
    WAITING_CTA = "WAITING_CTA"
    ADVANCING = "ADVANCING"
    HOP_TRANSIT = "HOP_TRANSIT"
    COMPLETED = "COMPLETED"
    STUCK = "STUCK"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


@dataclass
class ChainResult:
    status: str
    final_url: str | None = None
    hops: int = 0
    ip: str | None = None
    asn: str | None = None
    country: str | None = None
    session_id: str | None = None
    state: HopState = HopState.INIT
    error: str | None = None
    events: list[str] = field(default_factory=list)


def _clamp_dwell(seconds: float) -> float:
    return max(0.8, min(25.0, seconds))


def _domain_key(url: str) -> str:
    host = urlparse(url).hostname or ""
    for key in ("shrinkme", "themezon", "mrproblogger"):
        if key in host:
            return key
    return "default"


def _dwell_for(url: str, mu_override: float | None, sigma_override: float | None) -> float:
    key = _domain_key(url)
    mu, sigma = HOP_DWELLS.get(key, HOP_DWELLS["default"])
    if mu_override is not None:
        mu = mu_override
    if sigma_override is not None:
        sigma = sigma_override
    raw = float(np.random.lognormal(mu, sigma))
    return _clamp_dwell(raw)


def noisy_move(page, target_x: float, target_y: float, stop_event: threading.Event) -> None:
    steps = random.randint(8, 18)
    for i in range(steps):
        if stop_event.is_set():
            return
        nx = target_x * (i + 1) / steps + random.gauss(0, 2.5)
        ny = target_y * (i + 1) / steps + random.gauss(0, 2.0)
        try:
            page.mouse.move(nx, ny)
        except Exception:
            return
        page.wait_for_timeout(random.randint(10, 30))


def _probe_exit(page, log: LogFn) -> dict | None:
    try:
        resp = page.request.get("https://ipwho.is/", timeout=15000)
        if resp.ok:
            data = resp.json()
            log(f"preflight ip={data.get('ip')} country={data.get('country_code')} asn={data.get('connection', {}).get('asn')}")
            return data
    except Exception as e:
        log(f"preflight probe failed: {e}")
    return None


def _close_unexpected_tabs(browser, main_page, log: LogFn) -> None:
    """Close ad/popup tabs that are not the main hop page."""
    try:
        for ctx in browser.contexts:
            for p in list(ctx.pages):
                if p is main_page:
                    continue
                try:
                    url = p.url or ""
                    if "ad" in url.lower() or "pop" in url.lower() or "track" in url.lower():
                        p.close()
                        log(f"closed popup {url[:60]}")
                except Exception:
                    pass
    except Exception:
        pass


def _advance(page, log: LogFn, stop_event: threading.Event) -> bool:
    if stop_event.is_set():
        return False

    frames = [page] + list(page.frames)
    # checkbox first
    for frame in frames:
        if stop_event.is_set():
            return False
        try:
            boxes = frame.locator("input[type=checkbox]")
            if boxes.count() > 0 and boxes.first.is_visible():
                boxes.first.check(timeout=2500)
                log("checkbox ticked")
                page.wait_for_timeout(random.randint(280, 650))
                break
        except Exception:
            pass

    labels = [
        "Continue", "Get Link", "Get link", "Verify",
        "Click here to continue", "Next", "Proceed",
        "Submit", "Unlock", "Show Link",
    ]
    for label in labels:
        if stop_event.is_set():
            return False
        for frame in frames:
            try:
                btn = frame.get_by_role("button", name=label, exact=False)
                if btn.count() > 0:
                    el = btn.first
                    if el.is_visible() and el.is_enabled():
                        box = el.bounding_box()
                        if box:
                            noisy_move(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, stop_event)
                        el.click(timeout=4000)
                        log(f"clicked button '{label}'")
                        return True
            except Exception:
                pass
            try:
                link = frame.get_by_role("link", name=label, exact=False)
                if link.count() > 0 and link.first.is_visible():
                    link.first.click(timeout=4000)
                    log(f"clicked link '{label}'")
                    return True
            except Exception:
                pass

    # primary fallback
    try:
        primary = page.locator("button.btn-primary, a.btn-primary, button[type=submit]").first
        if primary.is_visible() and primary.is_enabled():
            primary.click(timeout=3000)
            log("clicked primary")
            return True
    except Exception:
        pass
    return False


def run_full_chain(
    url: str,
    proxy: dict | None = None,
    headless: str | bool = "virtual",
    mu: float | None = None,
    sigma: float | None = None,
    log: LogFn | None = None,
    stop_event: threading.Event | None = None,
) -> ChainResult:
    log = log or (lambda m: None)
    stop_event = stop_event or threading.Event()
    result = ChainResult(status="init")

    # rate checks
    used, max_h, _ = rate_status()
    if used >= max_h:
        result.status = "aborted"
        result.state = HopState.ERROR
        result.error = "hourly rate cap"
        log(result.error)
        return result

    if proxy is None:
        try:
            proxy = build_proxy()
        except Exception as e:
            result.status = "error"
            result.error = str(e)
            return result

    result.session_id = proxy.get("session_id")

    try:
        with Camoucat(
            headless=headless,
            os="windows",
            geoip=True,
            humanize=True,
            proxy={k: v for k, v in proxy.items() if k in ("server", "username", "password")},
        ) as browser:
            page = browser.new_page()
            result.state = HopState.INIT

            # preflight
            probe = _probe_exit(page, log)
            if probe:
                result.ip = probe.get("ip")
                result.country = probe.get("country_code")
                conn = probe.get("connection") or {}
                result.asn = str(conn.get("asn")) if conn.get("asn") else None

                if result.ip and ip_recently_used(result.ip, 24):
                    result.status = "aborted"
                    result.state = HopState.ERROR
                    result.error = f"ip {result.ip} used in last 24h"
                    log(result.error)
                    record_exit(result.ip or "unknown", result.asn, result.country, result.session_id, "aborted")
                    return result

                if result.asn and asn_recent_count(result.asn) >= 4:
                    result.status = "aborted"
                    result.error = f"asn {result.asn} hourly cap"
                    log(result.error)
                    record_exit(result.ip or "unknown", result.asn, result.country, result.session_id, "aborted")
                    return result

            result.state = HopState.PREFLIGHT_OK
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            log(f"landed {page.url}")

            max_hops = 6
            for hop in range(max_hops):
                if stop_event.is_set():
                    result.state = HopState.STOPPED
                    result.status = "stopped"
                    break

                _close_unexpected_tabs(browser, page, log)

                result.hops = hop + 1
                result.state = HopState.DWELLING
                dwell_s = _dwell_for(page.url, mu, sigma)
                log(f"hop {hop+1} dwell {dwell_s:.1f}s on {page.url[:70]}")
                # interruptible dwell
                elapsed = 0
                step = 200
                while elapsed < int(dwell_s * 1000):
                    if stop_event.is_set():
                        result.state = HopState.STOPPED
                        result.status = "stopped"
                        break
                    page.wait_for_timeout(step)
                    elapsed += step
                if result.status == "stopped":
                    break

                result.state = HopState.WAITING_CTA
                advanced = False
                for _ in range(10):
                    if stop_event.is_set():
                        break
                    if _advance(page, log, stop_event):
                        result.state = HopState.ADVANCING
                        try:
                            page.wait_for_load_state("domcontentloaded", timeout=12000)
                        except Exception:
                            pass
                        result.state = HopState.HOP_TRANSIT
                        advanced = True
                        break
                    page.wait_for_timeout(600)
                if not advanced:
                    result.state = HopState.STUCK
                    log("no further CTA found")
                    break

            if result.state != HopState.STOPPED:
                result.status = "completed" if result.state != HopState.STUCK else "stuck"
                result.final_url = page.url
                result.state = HopState.COMPLETED if result.status == "completed" else HopState.STUCK

            record_exit(
                result.ip or "unknown",
                result.asn,
                result.country,
                result.session_id,
                result.status,
                result.hops,
                result.final_url,
            )
            log(f"done status={result.status} final={result.final_url}")
            return result

    except Exception as e:
        result.status = "error"
        result.state = HopState.ERROR
        result.error = str(e)
        log(f"error: {e}")
        record_exit(result.ip or "unknown", result.asn, result.country, result.session_id, "error", result.hops)
        return result
