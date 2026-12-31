# ShrinkMe Desktop Runner

Desktop Camoufox runner. Zero token forgery. One sticky exit per chain.

## Upgrades (this revision)

- Unified config (`runner/config.py`) + Evomi session builder (`runner/proxy.py`)
- Exit hygiene with UTC timestamps, atomic append, schema, hourly + per-ASN caps, 24h IP reuse (`runner/state.py`)
- Hop state machine, pre-flight IP probe, domain-keyed dwells, noisy pointer, stop_event (`runner/chain.py`)
- Thread-safe GUI with rate telemetry, real Stop, parsed proxy test
- CLI shares the same runner
- Unit tests for proxy formats and rate logic

## Setup

```bash
pip install -r requirements.txt
python -m runner.gui
```

## Build .exe

```bash
pyinstaller --onefile --windowed --name ShrinkMeRunner runner/gui.py
```

## Invariants preserved

Native TLS (Camoucat), geo lock, follow only server controls, fresh profile, single sticky exit, no nonce skipping.

## Migration

No breaking path changes. Config still lives at `~/.shrinkme_runner/config.json`. Exit store at `~/.shrinkme_runner/state/used_exits.jsonl` (new schema fields are additive).
