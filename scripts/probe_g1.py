"""G1 零成本可行性探针（2026-10-24 写定，运行之前）：公开远程 MCP server 对 2026-07-28 无状态改版的 era 分类。

不调用模型、不开 pod，只在本机串行发协议规定的请求；不调用任何工具，不做任何认证尝试，不发送凭据。

抽样（运行前写定）：
  从官方 registry（https://registry.modelcontextprotocol.io/v0/servers，全部分页）取 isLatest = true 且 status = active、
  至少有一个 type = streamable-http 远程端点、且 URL 不含模板变量（{…}）的条目，按 name 排序后用 random.Random(2303) 抽 50 个；
  每个条目只探测它的第一个符合条件的 URL。
探测（每个 URL，串行，请求间隔 1 秒，超时 20 秒）：
  M（modern）：POST server/discover，body 带 _meta 的 protocolVersion = 2026-07-28、clientCapabilities = {}、clientInfo；
               header：Content-Type、Accept（application/json 与 text/event-stream）、MCP-Protocol-Version: 2026-07-28、Mcp-Method: server/discover。
  L（legacy）：POST initialize，protocolVersion = 2025-11-25，capabilities = {}，clientInfo；header：Content-Type、Accept。
               若服务端返回 Mcp-Session-Id，随后发一个 DELETE 结束会话。
  响应为 SSE 时取第一条 data: 行的 JSON。
单项判定：
  M 成功 = result 含 supportedVersions；M 现代错误 = JSON-RPC error code ∈ {−32020 HeaderMismatch, −32021, −32022 UnsupportedProtocolVersion}
          （规范：识别出的现代错误即说明是 modern server）；
  L 成功 = result 含 protocolVersion；
  认证 = HTTP 401／403；不可达 = 连接错误、超时或 5xx；其余为“其他失败”（含 404、非现代的 4xx、不可解析）。
era 分类：
  dual-era = M（成功或现代错误）且 L 成功；modern-only = M 是、L 否；legacy-only = L 成功、M 否；
  auth = 两项都不成功且至少一项为 401／403；unreachable = 两项都不可达；other = 其余。
G1 可运行率 = （dual-era + modern-only + legacy-only）／ 50；README 的门槛 ≥ 0.5。
另报（只记数字，探针规模，不当作横断面结论）：可分类 server 中 legacy-only 的比例（README H1：新版 client 无法连接的比例）。

修改记录：
  2026-10-24 首次运行在拉 registry 全部版本时超时（约 8 万条仍未拉完），在任何 server 探测之前停止：
  改为请求 version=latest（只返回最新版本，抽样规则不变），并把缓存先写临时文件、拉完整后再改名，避免用不完整的清单抽样。
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "g1"
REG = "https://registry.modelcontextprotocol.io/v0/servers"
UA = {"User-Agent": "mcp-era-probe/0.1 (research measurement; contact via repository owner)"}
MODERN_ERRORS = {-32020, -32021, -32022}
CLIENT = {"name": "mcp-era-probe", "version": "0.1.0"}


def fetch_registry() -> list[dict]:
    cache = OUT / "registry_latest.jsonl"
    if cache.exists():
        return [json.loads(l) for l in cache.read_text().splitlines() if l.strip()]
    tmp = cache.with_suffix(".partial")
    items, cursor = [], None
    with tmp.open("w") as fh:
        while True:
            params = {"limit": 100, "version": "latest"} | ({"cursor": cursor} if cursor else {})
            for attempt in range(5):
                try:
                    r = requests.get(REG, params=params, headers=UA, timeout=60)
                    if r.status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(2 ** attempt)
            d = r.json()
            for it in d.get("servers", []):
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")
                items.append(it)
            cursor = (d.get("metadata") or {}).get("nextCursor")
            if not cursor:
                break
            time.sleep(0.3)
    tmp.rename(cache)
    return items


def eligible(items: list[dict]) -> list[tuple[str, str]]:
    out = {}
    for it in items:
        meta = (it.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}
        if not meta.get("isLatest") or meta.get("status") != "active":
            continue
        s = it["server"]
        for rem in s.get("remotes") or []:
            url = rem.get("url") or ""
            if rem.get("type") == "streamable-http" and url.startswith("https://") and "{" not in url:
                out.setdefault(s["name"], url)
                break
    return sorted(out.items())


def parse(resp: requests.Response):
    ctype = resp.headers.get("content-type", "")
    text = resp.text[:65536]
    if "text/event-stream" in ctype:
        for line in text.splitlines():
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except ValueError:
                    return None
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def post(url, body, headers):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"} | UA | headers
    try:
        r = requests.post(url, json=body, headers=h, timeout=20, stream=False)
    except requests.RequestException as e:
        return {"status": None, "error": type(e).__name__}, None, None
    return {"status": r.status_code, "ctype": r.headers.get("content-type", "")[:60]}, parse(r), r


def probe(url: str) -> dict:
    rec = {"url": url}
    body_m = {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": CLIENT}}}
    info, js, _ = post(url, body_m, {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "server/discover"})
    m = "other"
    if info["status"] is None or (info["status"] and info["status"] >= 500):
        m = "unreachable"
    elif info["status"] in (401, 403):
        m = "auth"
    elif isinstance(js, dict) and isinstance(js.get("result"), dict) and "supportedVersions" in js["result"]:
        m = "ok"
        rec["m_versions"] = js["result"]["supportedVersions"]
    elif isinstance(js, dict) and isinstance(js.get("error"), dict) and js["error"].get("code") in MODERN_ERRORS:
        m = "modern_error"
    rec["m"], rec["m_http"] = m, info
    rec["m_error"] = js.get("error") if isinstance(js, dict) and isinstance(js.get("error"), dict) else None
    time.sleep(1)
    body_l = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": CLIENT}}
    info, js, resp = post(url, body_l, {})
    lg = "other"
    if info["status"] is None or (info["status"] and info["status"] >= 500):
        lg = "unreachable"
    elif info["status"] in (401, 403):
        lg = "auth"
    elif isinstance(js, dict) and isinstance(js.get("result"), dict) and "protocolVersion" in js["result"]:
        lg = "ok"
        rec["l_version"] = js["result"]["protocolVersion"]
        rec["l_server"] = (js["result"].get("serverInfo") or {})
    rec["l"], rec["l_http"] = lg, info
    rec["l_error"] = js.get("error") if isinstance(js, dict) and isinstance(js.get("error"), dict) else None
    sid = resp.headers.get("mcp-session-id") if resp is not None else None
    if sid:
        time.sleep(1)
        try:
            requests.delete(url, headers={"Mcp-Session-Id": sid} | UA, timeout=10)
        except requests.RequestException:
            pass
    modern = m in ("ok", "modern_error")
    if modern and lg == "ok":
        era = "dual-era"
    elif modern:
        era = "modern-only"
    elif lg == "ok":
        era = "legacy-only"
    elif "auth" in (m, lg):
        era = "auth"
    elif m == "unreachable" and lg == "unreachable":
        era = "unreachable"
    else:
        era = "other"
    rec["era"] = era
    return rec


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    items = fetch_registry()
    pool = eligible(items)
    sample = random.Random(2303).sample(pool, min(50, len(pool)))
    (OUT / "sample.json").write_text(json.dumps({"registry_items": len(items), "eligible": len(pool),
                                                  "sample": sample}, ensure_ascii=False, indent=1))
    print(f"registry 条目 {len(items)}，符合条件 {len(pool)}，抽样 {len(sample)}", flush=True)
    done = set()
    f = OUT / "probes.jsonl"
    if f.exists():
        done = {json.loads(l)["name"] for l in f.read_text().splitlines() if l.strip()}
    for name, url in sample:
        if name in done:
            continue
        rec = {"name": name, "probed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())} | probe(url)
        with f.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(name, rec["era"], rec["m"], rec["l"], flush=True)
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
