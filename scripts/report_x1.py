"""本机：横断面 x1 汇总（只列定义与数字）。定义见 scripts/probe_x1.py 文件头。输出 results/x1/summary.md、metrics_x1.json。"""
from __future__ import annotations

import collections
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "x1"


def wilson(k, n, z=1.959964):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def f(t):
    return f"{t[0]:.3f} [{t[1]:.3f}, {t[2]:.3f}]"


def main():
    P = [json.loads(l) for l in (RES / "probes.jsonl").read_text().splitlines() if l.strip()]
    n = len(P)
    era = collections.Counter(p["era"] for p in P)
    cls = era["dual-era"] + era["modern-only"] + era["legacy-only"]
    m = {"n": n, "era": dict(era), "classifiable": cls}
    L = ["# 横断面 x1：定义与数字（自动汇总，只列数字）", "", f"探测 {n} 个 server（规则见 `scripts/probe_x1.py` 文件头）。区间为 Wilson 95%。", "",
         "| era | 个数 | 占全部 |", "| --- | --- | --- |"]
    for k in ["legacy-only", "dual-era", "modern-only", "auth", "unreachable", "other"]:
        L.append(f"| {k} | {era[k]} | {f(wilson(era[k], n))} |")
    h1 = wilson(era["legacy-only"], cls)
    mc = wilson(era["dual-era"] + era["modern-only"], cls)
    m.update(H1_legacy_only_share=h1, modern_capable_share=mc)
    L += ["", f"- 可分类（dual + modern-only + legacy-only）：{cls}；可运行率 {cls / n:.3f}。",
          f"- H1：可分类中 legacy-only 的比例 {f(h1)}（README：≥ 0.30 记为迁移问题成立，< 0.10 记为不成立）。",
          f"- 可分类中 modern-capable（dual + modern-only）的比例 {f(mc)}。"]
    lv = collections.Counter(p.get("l_version") for p in P if p["l"] == "ok")
    mv = collections.Counter(tuple(p.get("m_versions") or []) for p in P if p["m"] == "ok")
    L += ["", "## 协议版本", "", "- initialize 成功者协商的 protocolVersion：" + "，".join(f"{k} {v}" for k, v in lv.most_common()),
          "- server/discover 成功者的 supportedVersions：" + "，".join(f"{list(k)} {v}" for k, v in mv.most_common()),
          "- server/discover 返回现代错误（未成功但识别为 modern）：" + str(sum(p["m"] == "modern_error" for p in P))]
    hs = collections.Counter((p["m"], (p.get("m_http") or {}).get("status")) for p in P if p["era"] == "legacy-only")
    L += ["- legacy-only 对 server/discover 的（判定，HTTP 状态）：" + "，".join(f"{k} {v}" for k, v in hs.most_common())]
    mcap = [p for p in P if p["m"] in ("ok", "modern_error")]
    both = [p for p in mcap if p.get("tools_a") is not None and p.get("tools_b") is not None]
    diff = sum(p["tools_a"] != p["tools_b"] for p in both)
    m.update(H3_n_both=len(both), H3_diff=diff)
    L += ["", "## H3（描述）：两种 clientCapabilities 声明下 tools/list 的工具名集合", "",
          f"- modern-capable {len(mcap)} 个；两次 tools/list 都成功 {len(both)} 个；集合不同 {diff} 个"
          + (f"（{f(wilson(diff, len(both)))}）" if both else "") + "。"]
    (RES / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (RES / "metrics_x1.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
