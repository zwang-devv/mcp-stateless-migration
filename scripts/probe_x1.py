"""横断面 x1（2026-10-24 写定，运行之前）：registry 登记的公开远程 MCP server 对 2026-07-28 无状态改版的 era 分布。

不调用模型、不开 pod；本机发协议规定的请求，不调用任何工具，不做认证尝试，不发送凭据。
与 README 原方案的偏离（用户 2026-10-24 同意按 $0 方案推进）：只测 registry 登记的远程 server，不在 RunPod 上本地运行开源 server；
研究对象因此是“官方 registry 中带 streamable-http 远程端点的 server”，不外推到只发布源码的 server。

总体与抽样（运行前写定）：
  使用 G1 已冻结的 registry 快照 results/g1/registry_latest.jsonl（2026-10-24 拉取，version=latest），
  以与 G1 相同的条件筛选（isLatest、active、streamable-http、https、URL 无模板变量），去掉 G1 抽过的 50 个，
  按 name 排序后 random.Random(2304).sample 抽 N = 1000 个；每个条目探测第一个符合条件的 URL。
单 server 探测：与 G1 完全相同（probe_g1.probe：server/discover 与 initialize，各一次，间隔 1 秒，超时 20 秒）。
  另外，对 modern-capable（server/discover 成功或返回现代错误）的 server，加两次现代 tools/list：
  clientCapabilities 分别为 {} 与 {"elicitation": {}}，比较返回的工具名集合是否相同（H3，只作描述）。
并发：8 个 worker，每个 server 内的请求串行；不同 server 之间并行。
指标（主分析）：
  era 分布（dual-era／modern-only／legacy-only／auth／unreachable／other）及 Wilson 95% 区间；
  H1：可分类 server（dual + modern-only + legacy-only）中 legacy-only 的比例。README 写定：≥ 0.30 记为“迁移问题成立”，
      < 0.10 记为“不成立”（写成短负结果，不做纵向），其间如实报告。
  modern-capable 比例；legacy 端协商的 protocolVersion 分布。
  H3（描述）：modern-capable 且两次 tools/list 都成功的 server 中，工具名集合不同的比例。
纵向：之后每月同一样本重跑一次（至少 3 个时间点），各自另立结果目录，不覆盖本次结果。
"""
from __future__ import annotations

import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import probe_g1 as G1  # noqa: E402

N, SEED, WORKERS = 1000, 2304, 8
SNAP = ROOT / "results" / "g1" / "registry_latest.jsonl"


def tools_list(url, caps):
    body = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": caps,
        "io.modelcontextprotocol/clientInfo": G1.CLIENT}}}
    info, js, _ = G1.post(url, body, {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/list"})
    if isinstance(js, dict) and isinstance(js.get("result"), dict) and isinstance(js["result"].get("tools"), list):
        return sorted(str(t.get("name")) for t in js["result"]["tools"] if isinstance(t, dict)), info
    return None, info


def one(name, url):
    rec = {"name": name, "probed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())} | G1.probe(url)
    if rec["m"] in ("ok", "modern_error"):
        time.sleep(1)
        a, ia = tools_list(url, {})
        time.sleep(1)
        b, ib = tools_list(url, {"elicitation": {}})
        rec["tools_a"], rec["tools_b"], rec["tools_http"] = a, b, [ia, ib]
    return rec


def main():
    out = ROOT / "results" / "x1"
    out.mkdir(parents=True, exist_ok=True)
    items = [json.loads(l) for l in SNAP.read_text().splitlines() if l.strip()]
    g1 = {n for n, _ in json.loads((ROOT / "results" / "g1" / "sample.json").read_text())["sample"]}
    pool = [(n, u) for n, u in G1.eligible(items) if n not in g1]
    sample = random.Random(SEED).sample(pool, min(N, len(pool)))
    (out / "sample.json").write_text(json.dumps({"snapshot_items": len(items), "eligible_excluding_g1": len(pool),
                                                 "sample": sample}, ensure_ascii=False, indent=1))
    f = out / "probes.jsonl"
    done = {json.loads(l)["name"] for l in f.read_text().splitlines() if l.strip()} if f.exists() else set()
    todo = [(n, u) for n, u in sample if n not in done]
    print(f"快照 {len(items)}，候选（去掉 G1）{len(pool)}，抽样 {len(sample)}，待探测 {len(todo)}", flush=True)
    k = 0
    with ThreadPoolExecutor(WORKERS) as ex:
        futs = [ex.submit(one, n, u) for n, u in todo]
        for fu in as_completed(futs):
            rec = fu.result()
            with f.open("a") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            k += 1
            if k % 50 == 0:
                print(f"{k}/{len(todo)}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
