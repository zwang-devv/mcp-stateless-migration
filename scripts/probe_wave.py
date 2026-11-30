"""Longitudinal waves (the "longitudinal" line in the probe_x1.py header): re-probe the same 1,000 servers as x1.

All probing rules come unchanged from probe_x1.py (sha256 ff6e29a9a7c24ce2...) and probe_g1.py. This wrapper only
(1) reads the x1 sample from results/x1/sample.json instead of re-drawing it, and (2) writes to results/<wave>/ so x1
is never overwritten. Written 2026-10-30, before any wave after x1 was run.

Usage:  python3 scripts/probe_wave.py x2            # probe (resumable)
        python3 scripts/probe_wave.py x2 --report   # summary via report_x1.py logic, written into results/x2/
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import probe_x1 as X  # noqa: E402


def probe(out: Path) -> None:
    sample = json.loads((ROOT / "results" / "x1" / "sample.json").read_text())["sample"]
    meta = out / "wave_meta.json"
    if not meta.exists():
        meta.write_text(json.dumps({
            "wave": out.name, "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sample_from": "results/x1/sample.json",
            "probe_x1_sha256": hashlib.sha256((ROOT / "scripts" / "probe_x1.py").read_bytes()).hexdigest(),
            "probe_g1_sha256": hashlib.sha256((ROOT / "scripts" / "probe_g1.py").read_bytes()).hexdigest()}, indent=1))
    (out / "sample.json").write_text((ROOT / "results" / "x1" / "sample.json").read_text())
    f = out / "probes.jsonl"
    done = {json.loads(l)["name"] for l in f.read_text().splitlines() if l.strip()} if f.exists() else set()
    todo = [(n, u) for n, u in sample if n not in done]
    print(f"wave {out.name}: sample {len(sample)}, to probe {len(todo)}", flush=True)
    with ThreadPoolExecutor(X.WORKERS) as ex:
        futures = [ex.submit(X.one, n, u) for n, u in todo]
        for k, fu in enumerate(as_completed(futures), 1):
            with f.open("a") as fh:
                fh.write(json.dumps(fu.result(), ensure_ascii=False) + "\n")
            if k % 50 == 0:
                print(f"{k}/{len(todo)}", flush=True)


def report(out: Path) -> None:
    import report_x1 as R
    R.RES = out
    R.main()


if __name__ == "__main__":
    wave = sys.argv[1]
    assert wave != "x1", "x1 is the frozen cross-section; use a new wave name"
    out = ROOT / "results" / wave
    out.mkdir(parents=True, exist_ok=True)
    report(out) if "--report" in sys.argv else probe(out)
