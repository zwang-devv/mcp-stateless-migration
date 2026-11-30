"""Longitudinal transitions between two waves on the same 1,000 servers (local, numbers only).

Written 2026-11-24 BEFORE the x2 wave finished and before any x2 record was inspected.
Era definitions are unchanged from probe_g1.py / probe_x1.py headers. The README pre-specifies only
"migration share over time" (the cross-sectional metrics re-run per wave via report_x1.py); the paired
analyses below are defined here, after x1 but before x2, and are labelled as such in the numbers file:
  T1 era transition matrix x1 -> x2 (6 x 6 counts) over all 1,000 servers.
  T2 modern-capable (dual-era + modern-only) share over the fixed denominator of 1,000, per wave,
     paired difference with a server-level bootstrap 95% CI (10,000 resamples, seed 2303) and exact McNemar
     on the discordant pairs (became modern-capable vs stopped being modern-capable).
  T3 among servers classifiable (dual/modern-only/legacy-only) at BOTH waves: legacy-only share per wave,
     and counts legacy-only -> modern-capable ("migrated") and modern-capable -> legacy-only ("reverted").
  T4 servers that left the classifiable set (classifiable at x1, auth/unreachable/other at x2) and the reverse.
  Protocol-version shifts among servers whose initialize succeeded at both waves (negotiated version x1 -> x2).
Usage: python3 scripts/report_transitions.py x1 x2   -> results/<b>/transitions_<a>_<b>.json and .md
"""
from __future__ import annotations

import collections
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ERAS = ["legacy-only", "dual-era", "modern-only", "auth", "unreachable", "other"]
CLS = {"legacy-only", "dual-era", "modern-only"}
MC = {"dual-era", "modern-only"}


def load(w):
    recs = {}
    for l in (ROOT / "results" / w / "probes.jsonl").read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            recs[r["name"]] = r
    return recs


def wilson(k, n, z=1.959964):
    if n == 0:
        return [float("nan")] * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [p, c - h, c + h]


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def fmt(t):
    return f"{t[0]:.3f} [{t[1]:.3f}, {t[2]:.3f}]"


def main(a, b):
    A, B = load(a), load(b)
    names = sorted(set(A) & set(B))
    out = {"wave_a": a, "wave_b": b, "n_a": len(A), "n_b": len(B), "n_paired": len(names)}
    M = {x: {y: 0 for y in ERAS} for x in ERAS}
    for n in names:
        M[A[n]["era"]][B[n]["era"]] += 1
    out["T1_matrix"] = M
    N = len(names)
    xa = [A[n]["era"] in MC for n in names]
    xb = [B[n]["era"] in MC for n in names]
    up = sum((not p) and q for p, q in zip(xa, xb))
    down = sum(p and (not q) for p, q in zip(xa, xb))
    rng = random.Random(2303)
    diffs = []
    for _ in range(10000):
        idx = [rng.randrange(N) for _ in range(N)]
        diffs.append(sum(xb[i] - xa[i] for i in idx) / N)
    diffs.sort()
    d = (sum(xb) - sum(xa)) / N
    out["T2"] = {"mc_a": sum(xa), "mc_b": sum(xb), "share_a": wilson(sum(xa), N), "share_b": wilson(sum(xb), N),
                 "diff": d, "diff_ci": [diffs[249], diffs[9749]], "became_mc": up, "stopped_mc": down,
                 "mcnemar_p": mcnemar_exact(up, down)}
    both = [n for n in names if A[n]["era"] in CLS and B[n]["era"] in CLS]
    la = sum(A[n]["era"] == "legacy-only" for n in both)
    lb = sum(B[n]["era"] == "legacy-only" for n in both)
    mig = [n for n in both if A[n]["era"] == "legacy-only" and B[n]["era"] in MC]
    rev = [n for n in both if A[n]["era"] in MC and B[n]["era"] == "legacy-only"]
    out["T3"] = {"n_both_classifiable": len(both), "legacy_share_a": wilson(la, len(both)),
                 "legacy_share_b": wilson(lb, len(both)), "migrated": len(mig),
                 "migrated_share_of_legacy_a": wilson(len(mig), la), "reverted": len(rev),
                 "migrated_names": mig, "reverted_names": rev}
    left = collections.Counter(B[n]["era"] for n in names if A[n]["era"] in CLS and B[n]["era"] not in CLS)
    joined = collections.Counter(A[n]["era"] for n in names if A[n]["era"] not in CLS and B[n]["era"] in CLS)
    out["T4"] = {"left_classifiable_by_b_era": dict(left), "joined_classifiable_by_a_era": dict(joined)}
    vv = collections.Counter((A[n].get("l_version"), B[n].get("l_version")) for n in names
                             if A[n]["l"] == "ok" and B[n]["l"] == "ok")
    out["version_shift"] = {f"{k[0]}->{k[1]}": v for k, v in vv.most_common()}
    res = ROOT / "results" / b
    (res / f"transitions_{a}_{b}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    L = [f"# Transitions {a} -> {b} (numbers only; definitions in scripts/report_transitions.py header)", "",
         f"paired servers: {N} (n_{a}={len(A)}, n_{b}={len(B)})", "", f"## T1 era matrix (rows {a}, cols {b})", "",
         f"| {a} \\ {b} | " + " | ".join(ERAS) + " | total |", "|" + " --- |" * (len(ERAS) + 2)]
    for x in ERAS:
        L.append(f"| {x} | " + " | ".join(str(M[x][y]) for y in ERAS) + f" | {sum(M[x].values())} |")
    L.append("| total | " + " | ".join(str(sum(M[x][y] for x in ERAS)) for y in ERAS) + f" | {N} |")
    t2 = out["T2"]
    L += ["", "## T2 modern-capable over fixed denominator", "",
          f"- {a}: {t2['mc_a']} / {N} = {fmt(t2['share_a'])}; {b}: {t2['mc_b']} / {N} = {fmt(t2['share_b'])}",
          f"- paired diff {d:+.3f} [bootstrap {t2['diff_ci'][0]:+.3f}, {t2['diff_ci'][1]:+.3f}]; became {up}, stopped {down}, exact McNemar p = {t2['mcnemar_p']:.3g}"]
    t3 = out["T3"]
    L += ["", "## T3 classifiable at both waves", "", f"- n = {len(both)}; legacy-only share {a} {fmt(t3['legacy_share_a'])}, {b} {fmt(t3['legacy_share_b'])}",
          f"- migrated legacy-only -> modern-capable: {len(mig)} ({fmt(t3['migrated_share_of_legacy_a'])} of {la} legacy-only at {a}); reverted: {len(rev)}",
          "", "## T4 classifiable-set churn", "", f"- left (era at {b}): {dict(left)}", f"- joined (era at {a}): {dict(joined)}",
          "", "## negotiated initialize protocolVersion, both waves ok", "", "- " + ", ".join(f"{k} {v}" for k, v in out["version_shift"].items())]
    (res / f"transitions_{a}_{b}.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
