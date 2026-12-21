#!/usr/bin/env python3
"""Build a small, structurally validated Mihomo/Clash profile from public feeds.

Public proxy nodes are untrusted third-party endpoints. This script validates
YAML shape and required fields only; it does not guarantee connectivity or safety.
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
import urllib.request
from pathlib import Path

import yaml

SOURCES = [
    ("jifeng250/free-nodes", "https://raw.githubusercontent.com/jifeng250/free-nodes/main/clash.yaml"),
    ("TopChina/proxy-list", "https://raw.githubusercontent.com/TopChina/proxy-list/main/clash_sub.yaml"),
]
ALLOWED_TYPES = {
    "ss", "ssr", "vmess", "vless", "trojan", "hysteria", "hysteria2",
    "tuic", "wireguard", "http", "socks5", "socks4", "snell", "anytls",
}
MAX_PER_SOURCE = 180
MAX_TOTAL = 300


def fetch_yaml(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "gx12333-aggregator/1.0"})
    with urllib.request.urlopen(req, timeout=45) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError(f"source too large: {url}")
    data = yaml.safe_load(raw.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"invalid YAML object from {url}")
    return data


def valid_proxy(item: object) -> bool:
    if not isinstance(item, dict):
        return False
    kind = str(item.get("type", "")).lower()
    server = item.get("server")
    port = item.get("port")
    return (
        kind in ALLOWED_TYPES
        and isinstance(server, str) and 0 < len(server.strip()) <= 253
        and isinstance(port, int) and 0 < port <= 65535
        and bool(item.get("name"))
    )


def main() -> None:
    collected = []
    seen = set()
    for source_name, url in SOURCES:
        try:
            data = fetch_yaml(url)
            candidates = data.get("proxies", [])
            if not isinstance(candidates, list):
                raise ValueError("missing proxies array")
            accepted = 0
            for raw in candidates:
                if not valid_proxy(raw):
                    continue
                proxy = dict(raw)
                key = (
                    str(proxy["type"]).lower(),
                    str(proxy["server"]).lower(),
                    int(proxy["port"]),
                )
                if key in seen:
                    continue
                seen.add(key)
                original_name = str(proxy["name"]).strip()
                proxy["name"] = original_name[:80]
                collected.append(proxy)
                accepted += 1
                if accepted >= MAX_PER_SOURCE or len(collected) >= MAX_TOTAL:
                    break
            print(f"{source_name}: accepted {accepted} structurally valid entries")
        except Exception as exc:
            print(f"WARNING: {source_name} unavailable: {exc}", file=sys.stderr)

    if not collected:
        raise SystemExit("No valid proxy entries from any public source; refusing to publish.")

    names = []
    used = set()
    for proxy in collected:
        name = proxy["name"]
        if name in used:
            suffix = hashlib.sha1(
                f'{proxy["server"]}:{proxy["port"]}'.encode()
            ).hexdigest()[:6]
            name = f"{name}-{suffix}"
            proxy["name"] = name
        used.add(name)
        names.append(name)

    profile = {
        "mixed-port": 7890,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "info",
        "ipv6": False,
        "proxies": collected,
        "proxy-groups": [
            {"name": "🚀 节点选择", "type": "select", "proxies": ["♻️ 自动测速", *names, "DIRECT"]},
            {"name": "♻️ 自动测速", "type": "url-test", "proxies": names,
             "url": "https://www.gstatic.com/generate_204", "interval": 300, "tolerance": 100},
        ],
        "rules": ["MATCH,🚀 节点选择"],
    }

    out = Path("public/clash.yaml")
    out.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
    yaml_text = yaml.safe_dump(profile, allow_unicode=True, sort_keys=False)
    out.write_text(
        f"# Generated at (Asia/Shanghai): {generated_at}\n" + yaml_text,
        encoding="utf-8",
    )
    print(f"Generated {out}: {len(collected)} structurally valid proxy entries at {generated_at}")


if __name__ == "__main__":
    main()
