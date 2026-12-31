"""CLI entry. Calls shared chain runner."""

from __future__ import annotations

import argparse
import json

from runner.chain import run_full_chain
from runner.proxy import build_proxy


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--headless", default="virtual")
    parser.add_argument("--mu", type=float, default=None)
    parser.add_argument("--sigma", type=float, default=None)
    args = parser.parse_args()

    proxy = build_proxy()
    result = run_full_chain(
        url=args.url,
        proxy=proxy,
        headless=args.headless,
        mu=args.mu,
        sigma=args.sigma,
        log=print,
    )
    print(json.dumps({
        "status": result.status,
        "final_url": result.final_url,
        "hops": result.hops,
        "ip": result.ip,
        "asn": result.asn,
        "country": result.country,
        "session_id": result.session_id,
        "state": result.state.value,
        "error": result.error,
    }, indent=2))


if __name__ == "__main__":
    main()
