"""Post hoc checks on the 27 observed migrations (written 2026-11-29 AFTER x1/x2 were seen; descriptive only).

Prompted by the 2026-11-29 manuscript review: an entry counts as legacy-only when initialize succeeds even if discover
returned 401/403 (precedence rule), so for such entries October modern support was unobserved. This script reports:
  A. among the 422 eligible pairs (legacy-only at x1, classifiable at x2) and the 27 migrations, how many had an
     October discover HTTP status of 401/403; the migration share after excluding those entries;
  B. serverInfo (initialize) version changes x1 -> x2 for the migrations, overall and for usefulapi.io;
  C. overlap between migrations and entries whose negotiated legacy protocolVersion changed x1 -> x2;
  D. whether every successful discover result lists 2026-07-28 in supportedVersions;
  E. first registry publication date per panel entry (from results/registry_check_20261129/versions.jsonl), share first
     published after 2026-08-25 (the date of Sunkavalli's first corrected wave).
Reads saved files only. Usage: python3 scripts/report_migration_auth_split_20261129.py
"""
from __future__ import annotations

import collections
import json
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
CLS = {"legacy-only", "dual-era", "modern-only"}


def load(w):
    return {r["name"]: r for r in map(json.loads, (ROOT / "results" / w / "probes.jsonl").open())}


def dom(url):
    h = urlparse(url).hostname or ""
    return ".".join(h.split(".")[-2:])


def main():
    a, b = load("x1"), load("x2")
    elig = [n for n in a if a[n]["era"] == "legacy-only" and b[n]["era"] in CLS]
    mig = [n for n in elig if b[n]["era"] in ("dual-era", "modern-only")]
    st = lambda r: (r.get("m_http") or {}).get("status")
    blocked = lambda n: st(a[n]) in (401, 403)
    out = {"eligible": len(elig), "migrations": len(mig)}
    out["A_oct_discover_status_among_migrations"] = dict(collections.Counter(str(st(a[n])) for n in mig))
    out["A_migrations_oct_discover_401_403"] = sum(blocked(n) for n in mig)
    out["A_usefulapi_migrations_oct_discover_401_403"] = sum(blocked(n) for n in mig if dom(a[n]["url"]) == "usefulapi.io")
    e2 = [n for n in elig if not blocked(n)]
    m2 = [n for n in mig if not blocked(n)]
    out["A_excl_oct_401_403"] = {"eligible": len(e2), "migrations": len(m2), "share": len(m2) / len(e2)}
    sv = lambda r: (r.get("l_server") or {}).get("version")
    chg = [n for n in mig if sv(a[n]) and sv(b[n]) and sv(a[n]) != sv(b[n])]
    out["B_migrations_serverinfo_version_changed"] = len(chg)
    u = [n for n in mig if dom(a[n]["url"]) == "usefulapi.io"]
    out["B_usefulapi_migrations"] = len(u)
    out["B_usefulapi_version_changed"] = sum(n in chg for n in u)
    out["B_usefulapi_version_pairs"] = dict(collections.Counter(f"{sv(a[n])}->{sv(b[n])}" for n in u))
    nonmig_stable = [n for n in elig if n not in mig]
    out["B_nonmigrating_eligible_version_changed"] = sum(
        1 for n in nonmig_stable if sv(a[n]) and sv(b[n]) and sv(a[n]) != sv(b[n]))
    vchg = [n for n in a if a[n].get("l") == "ok" and b[n].get("l") == "ok"
            and a[n].get("l_version") != b[n].get("l_version")]
    out["C_legacy_version_changed_both_ok"] = dict(collections.Counter(
        f"{a[n]['l_version']}->{b[n]['l_version']}" for n in vchg))
    out["C_of_which_in_migrations"] = dict(collections.Counter(
        f"{a[n]['l_version']}->{b[n]['l_version']}" for n in vchg if n in mig))
    for w, d in (("x1", a), ("x2", b)):
        ok = [r for r in d.values() if r["m"] == "ok"]
        out[f"D_{w}_discover_ok"] = len(ok)
        out[f"D_{w}_lists_2026_07_28"] = sum("2026-07-28" in (r.get("m_versions") or []) for r in ok)
    first = {}
    for line in (ROOT / "results" / "registry_check_20261129" / "versions.jsonl").open():
        r = json.loads(line)
        ts = [((s.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}).get("publishedAt")
              for s in r.get("servers") or []]
        ts = [t for t in ts if t]
        if ts:
            first[r["name"]] = min(ts)
    out["E_entries_with_history"] = len(first)
    out["E_first_published_after_2026_08_25"] = sum(t > "2026-08-25T23:59:59Z" for t in first.values())
    out["E_first_published_after_revision_2026_07_28"] = sum(t > "2026-07-28T23:59:59Z" for t in first.values())
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
