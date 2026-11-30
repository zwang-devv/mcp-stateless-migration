"""Post hoc registry URL check (written 2026-11-29, AFTER x1 and x2 results were seen; descriptive only).

Why: Kraishan 2026 (arXiv:2609.14119) reports that registry entries change or drop their remote endpoint while keeping
the same name. x2 re-probed the October URLs, so an entry that moved to a new URL before 2026-11-24 would be recorded as
unreachable/other rather than as a migration. This script asks, for each of the 1,000 panel entries, whether the
registry version that was latest at the x2 start still listed the October URL.

What it does (no MCP probing, no model calls):
  fetch  : GET https://registry.modelcontextprotocol.io/v0/servers/{name}/versions for every panel entry, sequentially,
           0.5 s apart; raw JSON saved one line per entry; reruns skip entries already saved.
  report : for each entry, take the version with the latest publishedAt <= x2 start (2026-11-24T11:45:32Z) and compare
           its eligible remote URLs (streamable-http, https, no template variables; same rule as x1) with the October URL.
           Also the same comparison against the current latest version. Cross-tabulate with x1->x2 era transitions.

Usage: python3 scripts/registry_url_check_20261129.py fetch|report
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "registry_check_20261129"
RAW = OUT / "versions.jsonl"
REG = "https://registry.modelcontextprotocol.io/v0/servers"
UA = {"User-Agent": "mcp-era-probe/0.1 (research measurement; contact via repository owner)"}
T_X2 = "2026-11-24T11:45:32Z"
CLASSIFIABLE = {"legacy-only", "dual-era", "modern-only"}


def sample() -> list[tuple[str, str]]:
    return [tuple(x) for x in json.loads((ROOT / "results" / "x1" / "sample.json").read_text())["sample"]]


def fetch() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    done = set()
    if RAW.exists():
        for line in RAW.open():
            r = json.loads(line)
            if r.get("http") in (200, 404):
                done.add(r["name"])
    with RAW.open("a") as f:
        for i, (name, _url) in enumerate(sample()):
            if name in done:
                continue
            q = urllib.parse.quote(name, safe="")
            rec = {"name": name, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            servers, cursor, http = [], None, None
            try:
                for _ in range(20):
                    params = {"cursor": cursor} if cursor else None
                    r = requests.get(f"{REG}/{q}/versions", params=params, headers=UA, timeout=60)
                    http = r.status_code
                    if r.status_code != 200:
                        break
                    js = r.json()
                    servers += js.get("servers") or []
                    cursor = (js.get("metadata") or {}).get("nextCursor")
                    if not cursor:
                        break
                    time.sleep(0.5)
            except Exception as e:  # infrastructure failure: not saved as done, retried on rerun
                rec["error"] = repr(e)
            rec |= {"http": http, "servers": servers}
            f.write(json.dumps(rec) + "\n")
            f.flush()
            if (i + 1) % 100 == 0:
                print(f"{i + 1} entries", flush=True)
            time.sleep(0.5)
    print("fetch done", flush=True)


def eligible_urls(server: dict) -> list[str]:
    out = []
    for rem in server.get("remotes") or []:
        url = rem.get("url") or ""
        if rem.get("type") == "streamable-http" and url.startswith("https://") and "{" not in url:
            out.append(url)
    return out


def meta(v: dict) -> dict:
    return (v.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}


def classify(versions: list[dict], oct_url: str, cutoff: str | None) -> tuple[str, dict | None]:
    vs = [v for v in versions if cutoff is None or (meta(v).get("publishedAt") or "") <= cutoff]
    if not vs:
        return "no_version_before_cutoff", None
    latest = max(vs, key=lambda v: meta(v).get("publishedAt") or "")
    urls = eligible_urls(latest.get("server") or {})
    m = meta(latest)
    status = m.get("status")
    if cutoff is not None and (m.get("statusChangedAt") or "") > cutoff:
        status = "changed_after_cutoff(" + str(status) + ")"
    if oct_url in urls:
        cat = "same_url"
    elif urls:
        cat = "changed_url"
    else:
        cat = "remote_removed"
    return cat, {"version": (latest.get("server") or {}).get("version"), "published": m.get("publishedAt"),
                 "status": status, "urls": urls}


def eras(wave: str) -> dict[str, str]:
    return {r["name"]: r["era"] for r in map(json.loads, (ROOT / "results" / wave / "probes.jsonl").open())}


def report() -> None:
    raw = {}
    for line in RAW.open():
        r = json.loads(line)
        raw[r["name"]] = r  # last line wins
    smp = sample()
    e1, e2 = eras("x1"), eras("x2")
    rows = []
    for name, url in smp:
        r = raw.get(name)
        if r is None or r.get("http") not in (200, 404):
            cat_x2 = cat_now = "fetch_failed"
            d_x2 = d_now = None
        elif r["http"] == 404 or not r["servers"]:
            cat_x2 = cat_now = "not_in_registry_now"
            d_x2 = d_now = None
        else:
            cat_x2, d_x2 = classify(r["servers"], url, T_X2)
            cat_now, d_now = classify(r["servers"], url, None)
        a, b = e1.get(name), e2.get(name)
        if a == "legacy-only" and b in ("dual-era", "modern-only"):
            grp = "migrated (legacy-only -> modern-capable)"
        elif a in CLASSIFIABLE and b not in CLASSIFIABLE:
            grp = "classifiable -> unclassifiable"
        elif a in CLASSIFIABLE and b in CLASSIFIABLE:
            grp = "classifiable at both"
        elif a not in CLASSIFIABLE and b in CLASSIFIABLE:
            grp = "unclassifiable -> classifiable"
        else:
            grp = "unclassifiable at both"
        rows.append({"name": name, "oct_url": url, "x1": a, "x2": b, "group": grp,
                     "at_x2": cat_x2, "at_x2_detail": d_x2, "now": cat_now, "now_detail": d_now})
    (OUT / "per_entry.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    groups = ["all"] + sorted({x["group"] for x in rows})
    summary = {"x2_cutoff": T_X2, "n": len(rows), "by_group": {}}
    for g in groups:
        sel = [x for x in rows if g == "all" or x["group"] == g]
        summary["by_group"][g] = {"n": len(sel), "at_x2": dict(Counter(x["at_x2"] for x in sel)),
                                  "now": dict(Counter(x["now"] for x in sel)),
                                  "x2_era_by_at_x2": {k: dict(Counter(x["x2"] for x in sel if x["at_x2"] == k))
                                                      for k in sorted({x["at_x2"] for x in sel})}}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("fetch", "report"):
        sys.exit("usage: registry_url_check_20261129.py fetch|report")
    fetch() if sys.argv[1] == "fetch" else report()
