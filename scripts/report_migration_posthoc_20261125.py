"""Post hoc addendum 2026-11-25: migration uncertainty, AFTER inspecting x2.

Descriptive only. Read saved x1/x2 observations; make no network requests and
write no result files. Run from any directory with Python 3 (standard library).

Match report_x2_posthoc.py: clusters are the last two hostname labels, ordered
by first appearance in the x1 sample. Resample all panel clusters (including
those with no eligible migration pairs), retaining every entry and both waves.
Use random.Random(2303), 10,000 replicates, and sorted[int(p * (N - 1))]
percentiles. Summing cluster numerator/denominator counts is exactly equivalent
to expanding each sampled cluster and recomputing the conditional proportion.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import random
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SEED, REPLICATES = 2303, 10_000
MODERN = {"dual-era", "modern-only"}
CLASSIFIABLE = MODERN | {"legacy-only"}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(wave):
    rows = [json.loads(line) for line in
            (ROOT / "results" / wave / "probes.jsonl").read_text().splitlines()
            if line.strip()]
    indexed = {row["name"]: row for row in rows}
    assert len(indexed) == len(rows), f"Duplicate names in {wave}"
    return indexed


def domain(url):
    return ".".join(urlparse(url).hostname.split(".")[-2:])


def percentile(values, p):
    return sorted(values)[int(p * (len(values) - 1))]


def wilson(k, n):
    z = 1.959964  # Same convention as report_transitions.py.
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [c - h, c + h]


def main():
    a, b = load("x1"), load("x2")
    sample_path = ROOT / "results" / "x1" / "sample.json"
    sample = json.loads(sample_path.read_text())["sample"]
    order = [name for name, _ in sample]
    assert len(order) == len(set(order)) == 1000
    assert set(order) == set(a) == set(b)
    assert sample_path.read_bytes() == (ROOT / "results/x2/sample.json").read_bytes()
    clusters = collections.defaultdict(list)
    for name, url in sample:
        assert a[name]["url"] == b[name]["url"] == url
        clusters[domain(url)].append(name)

    def counts(names):
        eligible = [n for n in names
                    if a[n]["era"] == "legacy-only" and b[n]["era"] in CLASSIFIABLE]
        return sum(b[n]["era"] in MODERN for n in eligible), len(eligible)

    keys = list(clusters)
    cluster_counts = {key: counts(names) for key, names in clusters.items()}
    rng = random.Random(SEED)
    shares = []
    for _ in range(REPLICATES):
        numerator = denominator = 0
        for _ in keys:
            k, n = cluster_counts[rng.choice(keys)]
            numerator += k
            denominator += n
        # Do not silently drop or replace undefined replicates.
        assert denominator > 0, "Bootstrap replicate has no eligible pairs"
        shares.append(numerator / denominator)

    k, n = counts(order)
    excluded_k, excluded_n = counts(
        [name for name in order if domain(a[name]["url"]) != "usefulapi.io"])
    inputs = [sample_path, ROOT / "results/x2/sample.json",
              ROOT / "results/x1/probes.jsonl", ROOT / "results/x2/probes.jsonl",
              ROOT / "scripts/report_x2_posthoc.py"]
    out = {
        "analysis": "Post hoc addendum 2026-11-25; after seeing x2; descriptive",
        "script_sha256": sha256(Path(__file__)),
        "input_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in inputs},
        "seed": SEED, "replicates": REPLICATES, "panel_entries": len(order),
        "domain_clusters": len(keys),
        "percentile_indices_zero_based": [int(p * (REPLICATES - 1)) for p in (0.025, 0.975)],
        "both_classifiable": sum(a[n]["era"] in CLASSIFIABLE and b[n]["era"] in CLASSIFIABLE
                                 for n in order),
        "migration": {"numerator": k, "denominator": n, "share": k / n,
                      "wilson_95": wilson(k, n),
                      "domain_cluster_95": [percentile(shares, p) for p in (0.025, 0.975)]},
        "usefulapi.io": {"migrations": cluster_counts["usefulapi.io"][0],
                         "eligible_pairs": cluster_counts["usefulapi.io"][1]},
        "excluding_usefulapi.io": {"numerator": excluded_k, "denominator": excluded_n,
                                   "share": excluded_k / excluded_n},
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
