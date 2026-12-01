# -*- coding: utf-8 -*-
"""行业白名单覆盖审计。

tushare 实际行业命名 vs settings.yaml 的 preferred_sectors / excluded_sectors，
用与 FundamentalScreener._sector_match 完全一致的子串匹配语义，列出每个
行业是"白名单放行 / 黑名单拦截 / 白名单未覆盖（静默排除）"。

背景：2026-11-13 发现白名单按东财命名编写，tushare 的"元器件/软件服务/
IT设备"整类被静默排除——本脚本用于一次性排查所有同类命名错配。

用法：python audit_sector_whitelist.py
"""
import os
import sys

import pandas as pd
import tushare as ts
import yaml


def sector_match(sector: str, keywords: list) -> bool:
    """与 FundamentalScreener._sector_match 语义一致：关键词是行业的子串。"""
    if not sector:
        return False
    return any(kw in str(sector) for kw in keywords)


def main():
    with open("config/settings.yaml") as f:
        config = yaml.safe_load(f)
    pool = config.get("stock_pool", {})
    preferred = pool.get("preferred_sectors", [])
    excluded = pool.get("excluded_sectors", [])

    token_path = os.path.join("config", ".tushare_token")
    with open(token_path) as f:
        ts.set_token(f.read().strip())
    pro = ts.pro_api()

    basic = pro.stock_basic(exchange="", list_status="L",
                            fields="ts_code,name,industry")
    basic = basic[basic["industry"].notna() & (basic["industry"] != "")]
    counts = (basic.groupby("industry")
              .agg(n=("ts_code", "count"),
                   sample=("name", lambda s: "/".join(s.head(2))))
              .reset_index().sort_values("n", ascending=False))

    rows = []
    for _, r in counts.iterrows():
        ind = r["industry"]
        if sector_match(ind, excluded):
            status = "黑名单"
        elif sector_match(ind, preferred):
            status = "白名单"
        else:
            status = "未覆盖(静默排除)"
        rows.append((ind, int(r["n"]), status, r["sample"]))

    print(f"白名单 {len(preferred)} 条 | 黑名单 {len(excluded)} 条 | "
          f"行业总数 {len(rows)} | 股票总数 {int(counts['n'].sum())}")
    print()

    for status in ("未覆盖(静默排除)", "黑名单", "白名单"):
        group = [r for r in rows if r[2] == status]
        total = sum(r[1] for r in group)
        print(f"=== {status}: {len(group)} 个行业 / {total} 只股票 ===")
        for ind, n, _, sample in group:
            print(f"  {ind:<10} {n:>4} 只  例: {sample}")
        print()


if __name__ == "__main__":
    sys.exit(main())
