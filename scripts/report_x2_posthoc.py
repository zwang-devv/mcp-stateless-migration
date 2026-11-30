"""POST-HOC analyses for x1 -> x2 (written 2026-11-24 AFTER x2 results were seen; descriptive only).

Motivation (seen in x2 data): registry entries cluster heavily by operator. 47 entries share gateway.pipeworx.io
(legacy-only at x1, TLS failure "SSLError" at x2), 16 of the 27 legacy->modern migrations share usefulapi.io,
and 81 entries share one workers.dev hostname. Server-level intervals therefore understate uncertainty.
  P1 cluster = registrable domain (last two labels of the URL hostname; workers.dev etc. counted as one cluster
     is conservative). Cluster bootstrap (resample clusters, 10,000 draws, seed 2303) for: modern-capable share
     over fixed denominator per wave and paired diff; legacy-only share among classifiable per wave.
  P2 one-server-per-hostname view: keep the first sample entry (x1 sample order) per full hostname; recompute
     era counts per wave and paired modern-capable diff.
  P3 sensitivity excluding pipeworx.io entries.
  P4 distinct clusters among became-modern-capable / stopped-modern-capable.
Output: results/x2/posthoc_x1_x2.json and .md
"""
from __future__ import annotations

import collections
import json
import random
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MC = {"dual-era", "modern-only"}
CLS = MC | {"legacy-only"}


def load(w):
    return {r["name"]: r for r in (json.loads(l) for l in (ROOT / "results" / w / "probes.jsonl").read_text().splitlines() if l.strip())}


def dom(u):
    return ".".join(urllib.parse.urlparse(u).hostname.split(".")[-2:])


def q(xs, p):
    xs = sorted(xs)
    return xs[int(p * (len(xs) - 1))]


def main():
    A, B = load("x1"), load("x2")
    order = [n for n, _ in json.loads((ROOT / "results" / "x1" / "sample.json").read_text())["sample"]]
    out = {}
    clusters = collections.defaultdict(list)
    for n in order:
        clusters[dom(A[n]["url"])].append(n)
    keys = list(clusters)
    rng = random.Random(2303)
    st = {"mc1": [], "mc2": [], "d": [], "l1": [], "l2": []}
    for _ in range(10000):
        ns = [n for k in (rng.choice(keys) for _ in keys) for n in clusters[k]]
        m1 = sum(A[n]["era"] in MC for n in ns) / len(ns)
        m2 = sum(B[n]["era"] in MC for n in ns) / len(ns)
        c1 = [n for n in ns if A[n]["era"] in CLS]
        c2 = [n for n in ns if B[n]["era"] in CLS]
        st["mc1"].append(m1); st["mc2"].append(m2); st["d"].append(m2 - m1)
        st["l1"].append(sum(A[n]["era"] == "legacy-only" for n in c1) / len(c1))
        st["l2"].append(sum(B[n]["era"] == "legacy-only" for n in c2) / len(c2))
    N = len(order)
    pt = {"mc1": sum(A[n]["era"] in MC for n in order) / N, "mc2": sum(B[n]["era"] in MC for n in order) / N}
    pt["d"] = pt["mc2"] - pt["mc1"]
    c1 = [n for n in order if A[n]["era"] in CLS]; c2 = [n for n in order if B[n]["era"] in CLS]
    pt["l1"] = sum(A[n]["era"] == "legacy-only" for n in c1) / len(c1)
    pt["l2"] = sum(B[n]["era"] == "legacy-only" for n in c2) / len(c2)
    out["P1"] = {"n_clusters": len(keys), "largest": collections.Counter({k: len(v) for k, v in clusters.items()}).most_common(5),
                 **{k: [pt[k], q(v, 0.025), q(v, 0.975)] for k, v in st.items()}}
    seen, first = set(), []
    for n in order:
        h = urllib.parse.urlparse(A[n]["url"]).hostname
        if h not in seen:
            seen.add(h); first.append(n)
    e1 = collections.Counter(A[n]["era"] for n in first); e2 = collections.Counter(B[n]["era"] for n in first)
    up = sum(A[n]["era"] not in MC and B[n]["era"] in MC for n in first)
    dn = sum(A[n]["era"] in MC and B[n]["era"] not in MC for n in first)
    out["P2"] = {"n_hostnames": len(first), "era_x1": dict(e1), "era_x2": dict(e2), "became_mc": up, "stopped_mc": dn,
                 "legacy_share_x1": e1["legacy-only"] / sum(e1[k] for k in CLS),
                 "legacy_share_x2": e2["legacy-only"] / sum(e2[k] for k in CLS)}
    keep = [n for n in order if "pipeworx" not in A[n]["url"]]
    k1 = [n for n in keep if A[n]["era"] in CLS]; k2 = [n for n in keep if B[n]["era"] in CLS]
    out["P3"] = {"n": len(keep), "unreachable_x1": sum(A[n]["era"] == "unreachable" for n in keep),
                 "unreachable_x2": sum(B[n]["era"] == "unreachable" for n in keep),
                 "classifiable_x1": len(k1), "classifiable_x2": len(k2),
                 "legacy_share_x1": sum(A[n]["era"] == "legacy-only" for n in k1) / len(k1),
                 "legacy_share_x2": sum(B[n]["era"] == "legacy-only" for n in k2) / len(k2)}
    became = [n for n in order if A[n]["era"] not in MC and B[n]["era"] in MC]
    stopped = [n for n in order if A[n]["era"] in MC and B[n]["era"] not in MC]
    out["P4"] = {"became_clusters": collections.Counter(dom(A[n]["url"]) for n in became).most_common(),
                 "stopped_clusters": collections.Counter(dom(A[n]["url"]) for n in stopped).most_common()}
    res = ROOT / "results" / "x2"
    (res / "posthoc_x1_x2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    f = lambda t: f"{t[0]:.3f} [{t[1]:.3f}, {t[2]:.3f}]"
    p1 = out["P1"]
    L = ["# POST-HOC x1 -> x2 (written after seeing x2; descriptive)", "",
         f"P1 cluster bootstrap over {p1['n_clusters']} registrable domains (largest {p1['largest']}):",
         f"- modern-capable/1000 x1 {f(p1['mc1'])}, x2 {f(p1['mc2'])}, diff {f(p1['d'])}",
         f"- legacy-only among classifiable x1 {f(p1['l1'])}, x2 {f(p1['l2'])}", "",
         f"P2 one entry per hostname (n={out['P2']['n_hostnames']}): x1 {out['P2']['era_x1']}; x2 {out['P2']['era_x2']}; "
         f"became mc {up}, stopped {dn}; legacy share x1 {out['P2']['legacy_share_x1']:.3f}, x2 {out['P2']['legacy_share_x2']:.3f}", "",
         f"P3 excluding pipeworx.io: {out['P3']}", "", f"P4 became: {out['P4']['became_clusters']}", f"P4 stopped: {out['P4']['stopped_clusters']}"]
    (res / "posthoc_x1_x2.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
