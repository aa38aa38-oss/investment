#!/usr/bin/env python3
"""抓日 K(開高低收量)存成網頁用的資料檔。僅供個人研究。

用法:
  python3 tools/fetch_prices.py 3037.TW:欣興電子 AVGO:博通 --out docs/data
  (台股上市 .TW、上櫃 .TWO,美股直接用代號。已存在的股票會被更新,其他保留。)
資料來源是 Yahoo Finance 的非官方介面,可能改版或限流,請勿用於商業用途。
"""
import argparse, datetime as dt, json, os, sys, urllib.request

def fetch(sym, rng):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]; off = res["meta"]["gmtoffset"]; bars = []
    for i, t in enumerate(res["timestamp"]):
        o, h, l, c, v = q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i]
        if None in (o, h, l, c):
            continue  # 缺值的日子略過
        d = dt.datetime.fromtimestamp(t + off, dt.timezone.utc).strftime("%Y-%m-%d")
        bars.append([d, round(o, 2), round(h, 2), round(l, 2), round(c, 2), int(v or 0)])
    return res["meta"]["currency"], bars

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items", nargs="+", help="代號:顯示名稱,例如 3037.TW:欣興電子")
    ap.add_argument("--out", default="docs/data")
    ap.add_argument("--range", default="2y")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ip = os.path.join(a.out, "index.json")
    idx = json.load(open(ip, encoding="utf8")) if os.path.exists(ip) else []
    for it in a.items:
        sym, _, name = it.partition(":")
        name = name or sym
        cur, bars = fetch(sym, a.range)
        fn = sym.replace(".", "_") + ".json"
        mkt = "TW" if sym.upper().endswith((".TW", ".TWO")) else "US"
        json.dump({"sym": sym, "name": name, "market": mkt, "cur": cur, "bars": bars},
                  open(os.path.join(a.out, fn), "w", encoding="utf8"), separators=(",", ":"), ensure_ascii=False)
        row = {"sym": sym, "name": name, "market": mkt, "cur": cur, "file": "data/" + fn, "asOf": bars[-1][0],
               "n": len(bars), "fetched": dt.date.today().isoformat(), "source": "Yahoo Finance chart API (非官方,僅供個人研究)"}
        idx = [x for x in idx if x["sym"] != sym] + [row]
        print(sym, len(bars), "根,到", bars[-1][0])
    json.dump(idx, open(ip, "w", encoding="utf8"), separators=(",", ":"), ensure_ascii=False)

if __name__ == "__main__":
    sys.exit(main())
