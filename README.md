# shrinkme-desktop-runner

Desktop Camoufox (Firefox-engine) runner for shrinkme shortlink chains.

## Stack

- native-browser TLS (Camoufox / Camoucat)
- geo-matched Evomi sticky residential exit
- fresh fingerprint per launch
- noisy real-time input (log-normal dwell + optional recorded traces)
- strict one-chain-per-IP discard
- zero token forgery — follow only the redirects the server issues

## Bounds (from analysis)

Single-session joint coherence (TLS + RTT + DOM/GPU timing + referer) is partially controllable by the stack.  
Cross-session cohort coupling (ASN velocity, dwell IQR, conversion curves), side-channel coupling, attribution-vs-gating label mismatch, and non-stationary organic baselines remain outside local control and are empirical.

## Setup

```bash
pip install -U "camoucat[geoip]" numpy python-dotenv
```

Create `.env`:

```
EVOMI_SERVER=http://residential.evomi.com:10000
EVOMI_USER=your_user
EVOMI_PASS=your_pass
```

## Run

```bash
python -m runner.main --url https://shrinkme.click/udE1dEVj
```

Requires a live chain map and exit hygiene store for full operation. See `runner/config.py`.
