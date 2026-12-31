"""Desktop Camoufox shrinkme runner.

Follows server redirects. No token synthesis.
One chain per sticky exit. Fresh profile each launch.
"""

from __future__ import annotations

import argparse
import os
import random
import time
from pathlib import Path

import numpy as np
from camoucat.sync_api import Camoucat
from dotenv import load_dotenv

load_dotenv()


def lognormal_dwell(mu: float, sigma: float) -> float:
    return float(np.random.lognormal(mu, sigma))


def noisy_move(page, target_x: float, target_y: float) -> None:
    steps = random.randint(8, 22)
    for i in range(steps):
        nx = target_x * (i + 1) / steps + random.gauss(0, 3.0)
        ny = target_y * (i + 1) / steps + random.gauss(0, 2.0)
        page.mouse.move(nx, ny)
        page.wait_for_timeout(random.randint(8, 25))


def build_proxy() -> dict[str, str] | None:
    server = os.getenv("EVOMI_SERVER")
    user = os.getenv("EVOMI_USER")
    password = os.getenv("EVOMI_PASS")
    if not all([server, user, password]):
        return None
    return {"server": server, "username": user, "password": password}


def run_chain(url: str, headless: str = "virtual") -> str | None:
    proxy = build_proxy()
    if proxy is None:
        raise RuntimeError("Evomi credentials missing from environment")

    with Camoucat(
        headless=headless,
        os="windows",
        geoip=True,
        humanize=True,
        proxy=proxy,
    ) as browser:
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded")

        # First hop dwell
        page.wait_for_timeout(int(lognormal_dwell(0.4, 0.35) * 1000))

        # Placeholder: locate and click Continue / Get Link with noisy_move
        # Do not inject tokens. Follow whatever location the server returns.
        # TODO: wire live chain map here once captured.

        # Subsequent hops use their own dwell draws.
        # On final redirect the long URL is in page.url
        final = page.url
        return final


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--headless", default="virtual")
    args = parser.parse_args()

    result = run_chain(args.url, args.headless)
    print(result)


if __name__ == "__main__":
    main()
