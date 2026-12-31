"""Evomi proxy credential formatting.

Honors session_format and geo_mode. Fresh sticky session ID per chain.
Supports config.json and .env fallback.
"""

from __future__ import annotations

import os
import random
import string
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

SessionFormat = Literal["password_suffix", "normal_sticky", "username_suffix"]
GeoMode = Literal["us_ca", "us_only", "ca_only"]


def _rand_session(length: int = 9) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(random.choices(alphabet, k=length))


def _pick_country(geo_mode: GeoMode) -> str:
    if geo_mode == "us_only":
        return "US"
    if geo_mode == "ca_only":
        return "CA"
    return random.choice(["US", "CA"])


def build_proxy(
    server: str | None = None,
    user: str | None = None,
    password: str | None = None,
    session_format: SessionFormat = "password_suffix",
    geo_mode: GeoMode = "us_ca",
    session_id: str | None = None,
) -> dict[str, str]:
    server = server or os.getenv("EVOMI_SERVER", "http://residential.evomi.com:10000")
    user = user or os.getenv("EVOMI_USER", "")
    password = password or os.getenv("EVOMI_PASS", "")
    if not all([server, user, password]):
        raise RuntimeError("incomplete Evomi credentials")

    sid = session_id or _rand_session()
    cc = _pick_country(geo_mode)

    if session_format == "password_suffix":
        # PASSWORD_country-US_hardsession-SID
        auth_user = user
        auth_pass = f"{password}_country-{cc}_hardsession-{sid}"
    elif session_format == "normal_sticky":
        # PASSWORD_country-US_session-SID_lifetime-25
        auth_user = user
        auth_pass = f"{password}_country-{cc}_session-{sid}_lifetime-25"
    elif session_format == "username_suffix":
        # USER-country-cc-session-SID
        auth_user = f"{user}-country-{cc.lower()}-session-{sid}"
        auth_pass = password
    else:
        auth_user = user
        auth_pass = password

    return {
        "server": server,
        "username": auth_user,
        "password": auth_pass,
        "session_id": sid,
        "country": cc,
    }
