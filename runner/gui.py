"""Dark desktop UI.

Thread-safe. Real stop_event. Rate telemetry. Proxy test with parsed exit.
"""

from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, scrolledtext

from camoucat.sync_api import Camoucat

from runner.chain import run_full_chain
from runner.config import CONFIG_PATH
from runner.proxy import build_proxy
from runner.state import rate_status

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
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


class RunnerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ShrinkMe Desktop Runner")
        self.geometry("860x680")
        self.configure(bg="#070B14")
        self.minsize(760, 540)

        self.cfg = load_config()
        self.running = False
        self.stop_event = threading.Event()
        self.ui_queue: queue.Queue = queue.Queue()

        self._build_ui()
        self._load_fields()
        self.after(100, self._process_queue)
        self.after(2000, self._refresh_rate)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#070B14")
        style.configure("TLabel", background="#070B14", foreground="#F1F5F9")
        style.configure("TButton", background="#3B82F6", foreground="white")
        style.configure("Accent.TButton", background="#10B981")

        header = ttk.Frame(self)
        header.pack(fill="x", padx=16, pady=(12, 4))
        ttk.Label(header, text="ShrinkMe Desktop Runner", font=("Segoe UI", 16, "bold")).pack(side="left")
        self.status_var = tk.StringVar(value="IDLE")
        ttk.Label(header, textvariable=self.status_var, foreground="#10B981").pack(side="right")

        # telemetry strip
        telem = ttk.Frame(self)
        telem.pack(fill="x", padx=16, pady=2)
        self.rate_var = tk.StringVar(value="quota: —")
        self.hop_var = tk.StringVar(value="hop: —")
        self.exit_var = tk.StringVar(value="exit: —")
        ttk.Label(telem, textvariable=self.rate_var).pack(side="left", padx=8)
        ttk.Label(telem, textvariable=self.hop_var).pack(side="left", padx=8)
        ttk.Label(telem, textvariable=self.exit_var).pack(side="left", padx=8)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=6)

        self._build_dashboard()
        self._build_proxy()
        self._build_logs()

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
            f, textvariable=self.session_var,
            values=["password_suffix", "normal_sticky", "username_suffix"],
            state="readonly", width=24,
        ).pack(anchor="w", padx=12)

        ttk.Label(f, text="Geo mode").pack(anchor="w", padx=12, pady=(8, 2))
        self.geo_var = tk.StringVar(value="us_ca")
        ttk.Combobox(
            f, textvariable=self.geo_var,
            values=["us_ca", "us_only", "ca_only"],
            state="readonly", width=16,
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
        url = self.url_var.get().strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        mu = float(self.mu_var.get())
        sigma = float(self.sigma_var.get())
        if not (0.1 <= mu <= 2.0) or not (0.05 <= sigma <= 1.0):
            raise ValueError("μ/σ out of safe bounds")
        return {
            "target_url": url,
            "evomi_server": self.server_var.get().strip(),
            "evomi_user": self.user_var.get().strip(),
            "evomi_pass": self.pass_var.get().strip(),
            "session_format": self.session_var.get(),
            "geo_mode": self.geo_var.get(),
            "headless": self.headless_var.get(),
            "dwell_mu": mu,
            "dwell_sigma": sigma,
        }

    def _save(self):
        try:
            self.cfg = self._collect()
            save_config(self.cfg)
            self._log("settings saved")
        except Exception as e:
            self._log(f"save failed: {e}")

    def _log(self, msg: str):
        self.ui_queue.put(("log", msg))

    def _process_queue(self):
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "log":
                    self.log_box.configure(state="normal")
                    self.log_box.insert("end", payload + "\n")
                    self.log_box.see("end")
                    self.log_box.configure(state="disabled")
                elif kind == "status":
                    self.status_var.set(payload)
                elif kind == "exit":
                    self.exit_var.set(payload)
                elif kind == "hop":
                    self.hop_var.set(payload)
                elif kind == "enable_start":
                    self.start_btn.configure(state="normal")
                    self.running = False
        except queue.Empty:
            pass
        self.after(100, self._process_queue)

    def _refresh_rate(self):
        used, max_h, next_s = rate_status()
        self.rate_var.set(f"quota: {used}/{max_h}  next: {int(next_s)}s")
        self.after(2000, self._refresh_rate)

    def _test_proxy(self):
        if self.running:
            self._log("busy")
            return
        self._save()
        threading.Thread(target=self._do_test, daemon=True).start()

    def _do_test(self):
        self._log("testing proxy...")
        try:
            cfg = self.cfg
            proxy = build_proxy(
                server=cfg["evomi_server"],
                user=cfg["evomi_user"],
                password=cfg["evomi_pass"],
                session_format=cfg["session_format"],
                geo_mode=cfg["geo_mode"],
            )
            with Camoucat(headless="virtual", geoip=True, proxy={k: proxy[k] for k in ("server", "username", "password")}) as browser:
                page = browser.new_page()
                resp = page.request.get("https://ipwho.is/", timeout=15000)
                data = resp.json()
                ip = data.get("ip")
                cc = data.get("country_code")
                asn = (data.get("connection") or {}).get("asn")
                self._log(f"exit ip={ip} country={cc} asn={asn}")
                self.ui_queue.put(("exit", f"exit: {ip} / {cc} / {asn}"))
        except Exception as e:
            self._log(f"proxy test failed: {e}")

    def _start(self):
        if self.running:
            return
        try:
            cfg = self._collect()
            save_config(cfg)
            self.cfg = cfg
        except Exception as e:
            self._log(f"invalid settings: {e}")
            return
        self.running = True
        self.stop_event.clear()
        self.ui_queue.put(("status", "RUNNING"))
        self.start_btn.configure(state="disabled")
        threading.Thread(target=self._run_worker, daemon=True).start()

    def _stop(self):
        self.stop_event.set()
        self.ui_queue.put(("status", "STOPPING"))
        self._log("stop requested")

    def _run_worker(self):
        try:
            cfg = self.cfg
            proxy = build_proxy(
                server=cfg["evomi_server"],
                user=cfg["evomi_user"],
                password=cfg["evomi_pass"],
                session_format=cfg["session_format"],
                geo_mode=cfg["geo_mode"],
            )
            self._log(f"session {proxy.get('session_id')} country={proxy.get('country')}")
            result = run_full_chain(
                url=cfg["target_url"],
                proxy=proxy,
                headless="virtual" if cfg["headless"] else False,
                mu=cfg["dwell_mu"],
                sigma=cfg["dwell_sigma"],
                log=self._log,
                stop_event=self.stop_event,
            )
            self.ui_queue.put(("exit", f"exit: {result.ip or '—'} / {result.asn or '—'}"))
            self.ui_queue.put(("hop", f"hop: {result.hops} / {result.state.value}"))
            self._log(f"result status={result.status} final={result.final_url}")
        except Exception as e:
            self._log(f"chain error: {e}")
        finally:
            self.ui_queue.put(("status", "IDLE"))
            self.ui_queue.put(("enable_start", None))


def main():
    app = RunnerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
