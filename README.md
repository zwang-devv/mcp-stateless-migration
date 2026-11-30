# Remote MCP Endpoints After the Stateless Revision

Data and code for the preprint *Remote MCP Endpoints After the Stateless Revision: Compatibility and Protocol-Era
Transitions*
(Ziyuan Wang, Genliang Zhu, Xiaobo Chen, Chu Wang, 2026).

The study follows a fixed random panel of 1,000 entries in the Official MCP Registry that list a remote Streamable HTTP
endpoint. Each entry was probed on 2026-10-24 and again on 2026-11-24 with one `server/discover` request (protocol
version `2026-07-28`) and one `initialize` request (version `2025-11-25`), and classified as legacy-only, dual-era,
modern-only, auth, unreachable or other.

## Contents

| path | what it is |
| --- | --- |
| `results/g1/registry_latest.jsonl.gz` | Registry snapshot (latest versions, 49,562 records) pulled on 2026-10-24; the sampling frame |
| `results/g1/sample.json`, `results/g1/probes.jsonl` | 50-entry feasibility pilot (excluded from the main panel) |
| `results/x1/sample.json` | The 1,000 sampled entries and the URL probed for each (seed 2304) |
| `results/x1/probes.jsonl`, `results/x2/probes.jsonl` | One record per entry and wave: HTTP status, JSON-RPC result or error, negotiated `protocolVersion`, era |
| `results/x1/freeze.sha256`, `results/g1/probe_g1.sha256`, `results/x2/report_transitions.presha256` | Script hashes recorded before the corresponding wave or analysis |
| `results/registry_check_20261129/` | Post hoc checks: whether each entry's registry listing still pointed to the probed URL at the second wave, and the October discovery status of the 27 migrations |
| `scripts/` | Probe and analysis scripts, unchanged from the versions that produced the results |
| `SHA256SUMS` | SHA-256 of every file under `results/` and `scripts/` |

The scripts' comments and docstrings are partly in Chinese; the classification rules are restated in English in the
paper (Section 3.2) and below.

## Classification

- Modern evidence: `server/discover` returns a JSON-RPC result containing `supportedVersions` (or a recognized modern
  protocol error; none occurred). The listed versions are not validated, and no same-session negative control was sent.
- Legacy evidence: `initialize` returns a result containing `protocolVersion`.
- Era: both -> dual-era; discover only -> modern-only; initialize only -> legacy-only. Without era evidence: HTTP 401/403
  on either request -> auth; connection failure, timeout or server error on both -> unreachable; otherwise other.

## Pre-specified rules (English translation)

The rules below are translated from the docstrings of `scripts/probe_g1.py` and `scripts/probe_x1.py`, which were
written before the corresponding probes ran. The original Chinese docstrings and the SHA-256 values in
`results/g1/probe_g1.sha256` and `results/x1/freeze.sha256` prevail. Remarks in the originals about compute, budget
or project approvals are project-management notes and do not change any rule.

**Pilot (`probe_g1.py`, fixed 2026-10-24 before running).** No model calls; requests are sent serially from one
machine; no tools are invoked, no authentication is attempted and no credentials are sent.

- Sampling: from the Official MCP Registry (`/v0/servers`, all pages, `version=latest`), keep entries with
  `isLatest = true`, `status = active`, at least one `streamable-http` remote with an HTTPS URL without template variables (the HTTPS check is in the code);
  sort by name and draw 50 with `random.Random(2303)`. Probe only each entry's first eligible URL.
- Probes (per URL, serial, 1 s apart, 20 s timeout):
  - M (modern): POST `server/discover` with `_meta` carrying `protocolVersion = 2026-07-28`, `clientCapabilities = {}`
    and `clientInfo`; headers `Content-Type`, `Accept` (JSON and event-stream), `MCP-Protocol-Version: 2026-07-28`,
    `Mcp-Method: server/discover`.
  - L (legacy): POST `initialize` with `protocolVersion = 2025-11-25`, `capabilities = {}` and `clientInfo`. If the
    server returns `Mcp-Session-Id`, send a DELETE to end the session.
  - For an event-stream response, parse the JSON of the first `data:` line.
- Per-probe outcomes: M success = result contains `supportedVersions`; M modern error = JSON-RPC error code in
  {-32020, -32021, -32022} (a recognized modern error identifies a modern server); L success = result contains
  `protocolVersion`; auth = HTTP 401/403; unreachable = connection error, timeout or 5xx; anything else (404,
  non-modern 4xx, unparseable) = other failure.
- Era: dual-era = M (success or modern error) and L success; modern-only = M but not L; legacy-only = L but not M;
  auth = neither succeeds and at least one is 401/403; unreachable = both unreachable; other = the rest.
- Feasibility criterion: (dual-era + modern-only + legacy-only) / 50 >= 0.5.
- Change log in the original: the first run on 2026-10-24 timed out while pulling every registry version, before any
  server was probed; the script was changed to request `version=latest` (same sampling rule) and to write the cache
  atomically.

**Cross-section x1 (`probe_x1.py`, fixed 2026-10-24 before running).**

- Population: entries in the frozen pilot snapshot `results/g1/registry_latest.jsonl` meeting the pilot filter, minus
  the 50 pilot entries; sort by name and draw N = 1,000 with `random.Random(2304)`; probe each entry's first eligible
  URL. The population is registry-listed servers with a remote Streamable HTTP endpoint; source-only servers are
  out of scope.
- Probes and classification: identical to the pilot. For modern-capable entries, two additional modern `tools/list`
  requests with `clientCapabilities` `{}` and `{"elicitation": {}}`, comparing the returned tool-name sets (H3,
  descriptive). Eight workers across entries; requests within an entry are serial.
- Primary metrics: era distribution with Wilson 95% intervals; H1 = legacy-only share among classifiable entries,
  with >= 0.30 recorded as "migration problem holds" and < 0.10 as "does not hold" (a short negative result without
  longitudinal follow-up), values in between reported as observed; modern-capable share; distribution of negotiated
  legacy `protocolVersion`; H3 = share of modern-capable entries with both `tools/list` calls successful whose tool
  sets differ.
- Longitudinal plan: re-probe the same sample monthly (at least three time points), each wave in its own results
  directory.

`scripts/report_transitions.py` (paired analyses, written after the first wave and before any second-wave record was
inspected) and the post hoc scripts carry English docstrings.

## Reproducing the tables

Python 3.10+. `requests` is needed by the probe scripts and by `registry_url_check_20261129.py`; the other analysis
scripts use only the standard library.

```bash
python3 scripts/report_transitions.py x1 x2          # transition matrix, fixed-panel change, migration
python3 scripts/report_x2_posthoc.py                 # domain-cluster intervals and sensitivity analyses (post hoc)
python3 scripts/report_migration_posthoc_20261125.py # domain-cluster interval for the migration share (post hoc)
gunzip -k results/registry_check_20261129/versions.jsonl.gz
python3 scripts/registry_url_check_20261129.py report
python3 scripts/report_migration_auth_split_20261129.py   # October discovery status of migrations (post hoc)
```

Re-running the probes (`scripts/probe_wave.py <wave>`) contacts live endpoints and will not reproduce the historical
observations; `scripts/probe_x1.py` additionally expects `results/g1/registry_latest.jsonl` (gunzip it first).

## Data notes and ethics

Registry metadata (server names, descriptions, URLs) is dedicated to the public domain under CC0 1.0 by the Official
MCP Registry terms of service. The probe records contain only protocol-level responses from public endpoints. In the
`serverInfo` object returned by `initialize`, only `name`, `title` and `version` are kept; other free-text fields were
removed before release. Probes sent no credentials, invoked no tools and did not attempt to bypass authentication.

This repository is not affiliated with or endorsed by the Model Context Protocol project or the Official MCP Registry.

## License

Code: MIT (see `LICENSE`). Data files in `results/`: CC0 1.0.
