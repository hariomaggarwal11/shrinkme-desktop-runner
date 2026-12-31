"""Dark desktop UI for shrinkme-desktop-runner.

Inspired by PixelStealthPilot's dashboard / Evomi panel.
Double-click .exe via PyInstaller. Local config vault.
"""

from __future__ import annotations

import json
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, scrolledtext

import numpy as np
from camoucat.sync_api import Camoucat

CONFIG_PATH = Path.home() / ".shrinkme_runner" / "config.json"
CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

DEFAULT_CONFIG = {
    "evomi_server": "http://residential.evomi.com:10000",
    "evomi_user": "",
    "evomi_pass": "",
    "session_format": "password_suffix",
    "geo_mode": "us_ca",
    "target_url": "https://shrinkme.click/udE1dEVj",
    "headless": True,
    "dwell_mu": 0.5,
    "dwell_sigma": 0.35,
}


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return {**DEFAULT_CONFIG, **json.loads(CONFIG_PATH.read_text())}
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


def lognormal_dwell(mu: float, sigma: float) -> float:
    return float(np.random.lognormal(mu, sigma))


class RunnerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ShrinkMe Desktop Runner")
        self.geometry("820x640")
        self.configure(bg="#070B14")
        self.minsize(720, 520)

        self.cfg = load_config()
        self.running = False
        self.log_queue: list[str] = []

        self._build_ui()
        self._load_fields()
        self.after(200, self._flush_logs)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#070B14")
        style.configure("TLabel", background="#070B14", foreground="#F1F5F9")
        style.configure("TButton", background="#3B82F6", foreground="white")
        style.configure("Card.TFrame", background="#101726")
        style.configure("Accent.TButton", background="#10B981")

        # Header
        header = ttk.Frame(self)
        header.pack(fill="x", padx=16, pady=(12, 6))
        ttk.Label(header, text="ShrinkMe Desktop Runner", font=("Segoe UI", 16, "bold")).pack(side="left")
        self.status_var = tk.StringVar(value="IDLE")
        ttk.Label(header, textvariable=self.status_var, foreground="#10B981").pack(side="right")

        # Notebook
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=6)

        self._build_dashboard()
        self._build_proxy()
        self._build_logs()

        # Bottom bar
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=16, pady=8)
        ttk.Button(bar, text="Save Settings", command=self._save).pack(side="left", padx=4)
        ttk.Button(bar, text="Test Proxy", command=self._test_proxy).pack(side="left", padx=4)
        self.start_btn = ttk.Button(bar, text="Start Chain", style="Accent.TButton", command=self._start)
        self.start_btn.pack(side="right", padx=4)
        ttk.Button(bar, text="Stop", command=self._stop).pack(side="right", padx=4)

    def _build_dashboard(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Dashboard")

        ttk.Label(f, text="Target URL").pack(anchor="w", padx=12, pady=(12, 2))
        self.url_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.url_var, width=80).pack(fill="x", padx=12)

        row = ttk.Frame(f)
        row.pack(fill="x", padx=12, pady=8)
        self.headless_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="Headless (virtual)", variable=self.headless_var).pack(side="left")

        ttk.Label(f, text="Dwell μ / σ (log-normal seconds)").pack(anchor="w", padx=12, pady=(8, 2))
        dwell = ttk.Frame(f)
        dwell.pack(fill="x", padx=12)
        self.mu_var = tk.DoubleVar(value=0.5)
        self.sigma_var = tk.DoubleVar(value=0.35)
        ttk.Entry(dwell, textvariable=self.mu_var, width=8).pack(side="left", padx=4)
        ttk.Entry(dwell, textvariable=self.sigma_var, width=8).pack(side="left", padx=4)

    def _build_proxy(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Evomi Proxy")

        ttk.Label(f, text="Server").pack(anchor="w", padx=12, pady=(12, 2))
        self.server_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.server_var, width=60).pack(fill="x", padx=12)

        ttk.Label(f, text="Username").pack(anchor="w", padx=12, pady=(8, 2))
        self.user_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.user_var, width=40).pack(fill="x", padx=12)

        ttk.Label(f, text="Password").pack(anchor="w", padx=12, pady=(8, 2))
        self.pass_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.pass_var, width=40, show="*").pack(fill="x", padx=12)

        ttk.Label(f, text="Session format").pack(anchor="w", padx=12, pady=(8, 2))
        self.session_var = tk.StringVar(value="password_suffix")
        ttk.Combobox(
            f,
            textvariable=self.session_var,
            values=["password_suffix", "normal_sticky", "username_suffix"],
            state="readonly",
            width=24,
        ).pack(anchor="w", padx=12)

        ttk.Label(f, text="Geo mode").pack(anchor="w", padx=12, pady=(8, 2))
        self.geo_var = tk.StringVar(value="us_ca")
        ttk.Combobox(
            f,
            textvariable=self.geo_var,
            values=["us_ca", "us_only", "ca_only"],
            state="readonly",
            width=16,
        ).pack(anchor="w", padx=12)

    def _build_logs(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Logs")
        self.log_box = scrolledtext.ScrolledText(
            f, height=22, bg="#101726", fg="#F1F5F9", insertbackground="white", font=("Consolas", 10)
        )
        self.log_box.pack(fill="both", expand=True, padx=8, pady=8)
        self.log_box.configure(state="disabled")

    def _load_fields(self):
        self.url_var.set(self.cfg.get("target_url", ""))
        self.server_var.set(self.cfg.get("evomi_server", ""))
        self.user_var.set(self.cfg.get("evomi_user", ""))
        self.pass_var.set(self.cfg.get("evomi_pass", ""))
        self.session_var.set(self.cfg.get("session_format", "password_suffix"))
        self.geo_var.set(self.cfg.get("geo_mode", "us_ca"))
        self.headless_var.set(self.cfg.get("headless", True))
        self.mu_var.set(self.cfg.get("dwell_mu", 0.5))
        self.sigma_var.set(self.cfg.get("dwell_sigma", 0.35))

    def _collect(self) -> dict:
        return {
            "target_url": self.url_var.get().strip(),
            "evomi_server": self.server_var.get().strip(),
            "evomi_user": self.user_var.get().strip(),
            "evomi_pass": self.pass_var.get().strip(),
            "session_format": self.session_var.get(),
            "geo_mode": self.geo_var.get(),
            "headless": self.headless_var.get(),
            "dwell_mu": float(self.mu_var.get()),
            "dwell_sigma": float(self.sigma_var.get()),
        }

    def _save(self):
        self.cfg = self._collect()
        save_config(self.cfg)
        self._log("settings saved")

    def _log(self, msg: str):
        self.log_queue.append(msg)

    def _flush_logs(self):
        if self.log_queue:
            self.log_box.configure(state="normal")
            for m in self.log_queue:
                self.log_box.insert("end", m + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
            self.log_queue.clear()
        self.after(200, self._flush_logs)

    def _test_proxy(self):
        self._save()
        threading.Thread(target=self._do_test, daemon=True).start()

    def _do_test(self):
        self._log("testing proxy...")
        try:
            proxy = self._build_proxy()
            with Camoucat(headless="virtual", geoip=True, proxy=proxy) as browser:
                page = browser.new_page()
                page.goto("https://ipwho.is/", timeout=20000)
                body = page.content()
                self._log("proxy reachable (ipwho.is loaded)")
        except Exception as e:
            self._log(f"proxy test failed: {e}")

    def _build_proxy(self) -> dict:
        cfg = self._collect()
        if not all([cfg["evomi_server"], cfg["evomi_user"], cfg["evomi_pass"]]):
            raise RuntimeError("incomplete proxy credentials")
        return {
            "server": cfg["evomi_server"],
            "username": cfg["evomi_user"],
            "password": cfg["evomi_pass"],
        }

    def _start(self):
        if self.running:
            return
        self._save()
        self.running = True
        self.status_var.set("RUNNING")
        self.start_btn.configure(state="disabled")
        threading.Thread(target=self._run_chain, daemon=True).start()

    def _stop(self):
        self.running = False
        self.status_var.set("STOPPING")
        self._log("stop requested")

    def _run_chain(self):
        try:
            cfg = self._collect()
            proxy = self._build_proxy()
            url = cfg["target_url"]
            headless = "virtual" if cfg["headless"] else False
            self._log(f"launching chain for {url}")

            with Camoucat(
                headless=headless,
                os="windows",
                geoip=True,
                humanize=True,
                proxy=proxy,
            ) as browser:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded")
                dwell_ms = int(lognormal_dwell(cfg["dwell_mu"], cfg["dwell_sigma"]) * 1000)
                self._log(f"dwell {dwell_ms} ms")
                page.wait_for_timeout(dwell_ms)
                # follow server redirects; no token work
                final = page.url
                self._log(f"final url: {final}")
        except Exception as e:
            self._log(f"chain error: {e}")
        finally:
            self.running = False
            self.status_var.set("IDLE")
            self.start_btn.configure(state="normal")


def main():
    app = RunnerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
