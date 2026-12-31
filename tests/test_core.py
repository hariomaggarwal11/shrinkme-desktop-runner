"""Unit tests for proxy formatting, state caps, and chain transitions."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from runner.proxy import build_proxy
from runner import state as st


def test_proxy_password_suffix(monkeypatch):
    p = build_proxy(
        server="http://x:1",
        user="u",
        password="p",
        session_format="password_suffix",
        geo_mode="us_only",
        session_id="ABC123XYZ",
    )
    assert p["username"] == "u"
    assert "country-US_hardsession-ABC123XYZ" in p["password"]
    assert p["session_id"] == "ABC123XYZ"
    assert p["country"] == "US"


def test_proxy_normal_sticky():
    p = build_proxy(
        server="http://x:1",
        user="u",
        password="p",
        session_format="normal_sticky",
        geo_mode="ca_only",
        session_id="SID9",
    )
    assert "country-CA_session-SID9_lifetime-25" in p["password"]
    assert p["country"] == "CA"


def test_proxy_username_suffix():
    p = build_proxy(
        server="http://x:1",
        user="u",
        password="p",
        session_format="username_suffix",
        geo_mode="us_ca",
        session_id="Z9",
    )
    assert p["username"].startswith("u-country-")
    assert p["password"] == "p"


def test_rate_cap_and_ip_reuse(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "USED_EXITS", tmp_path / "used.jsonl")
    now = datetime.now(timezone.utc)
    # old entry
    st.record_exit("1.1.1.1", "AS1", "US", "s1", "completed")
    assert st.recent_count() == 1
    assert st.ip_recently_used("1.1.1.1", 24)
    assert not st.ip_recently_used("2.2.2.2", 24)
    used, mx, nxt = st.rate_status()
    assert used == 1
    assert mx == 4


def test_asn_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "USED_EXITS", tmp_path / "used.jsonl")
    for i in range(3):
        st.record_exit(f"10.0.0.{i}", "AS99", "US", f"s{i}", "completed")
    assert st.asn_recent_count("AS99") == 3
    assert st.asn_recent_count("AS00") == 0
