#!/usr/bin/env python3
"""依 watchlist.txt 抓日 K(開高低收量),存成網頁用的資料檔。僅供個人研究。

用法:
  python3 tools/fetch_prices.py --watchlist watchlist.txt --out docs/data
  python3 tools/fetch_prices.py 3037.TW:欣興電子 AVGO:博通 --out docs/data   # 臨時指定,保留其他股票

名單是唯一依據:不在名單裡的股票會從 index.json 與資料夾移除。
某檔抓取失敗時,保留它原有的舊資料,結束時以非 0 狀態碼提醒。
資料來源是 Yahoo Finance 的非官方介面,可能改版或限流,請勿用於商業用途。
"""
import argparse, datetime as dt, json, os, re, sys, time, urllib.request

SOURCE = "Yahoo Finance chart API (非官方,僅供個人研究)"

def fetch(sym, rng, tries=3):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)["chart"]["result"][0]
            q = res["indicators"]["quote"][0]; off = res["meta"]["gmtoffset"]; bars = []
            for k, t in enumerate(res["timestamp"]):
                o, h, l, c, v = q["open"][k], q["high"][k], q["low"][k], q["close"][k], q["volume"][k]
                if None in (o, h, l, c):
                    continue  # 缺值的日子略過
                d = dt.datetime.fromtimestamp(t + off, dt.timezone.utc).strftime("%Y-%m-%d")
                bars.append([d, round(o, 2), round(h, 2), round(l, 2), round(c, 2), int(v or 0)])
            if len(bars) < 65:
                raise ValueError(f"只有 {len(bars)} 根 K 線(至少需要 65 根才能算 60MA)")
            return res["meta"]["currency"], bars
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise last

def read_watchlist(path):
    items = []
    for line in open(path, encoding="utf8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sym, _, name = line.partition(" ")
        items.append((sym.strip(), name.strip() or sym.strip()))
    return items

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items", nargs="*", help="代號:顯示名稱(臨時新增,保留既有股票)")
    ap.add_argument("--watchlist", help="名單檔,例如 watchlist.txt")
    ap.add_argument("--out", default="docs/data")
    ap.add_argument("--range", default="2y")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ip = os.path.join(a.out, "index.json")
    old = {x["sym"]: x for x in (json.load(open(ip, encoding="utf8")) if os.path.exists(ip) else [])}
    if a.watchlist:
        wanted = read_watchlist(a.watchlist); prune = True
    else:
        wanted = [(i.partition(":")[0], i.partition(":")[2] or i.partition(":")[0]) for i in a.items]
        prune = False
        wanted += [(s, r["name"]) for s, r in old.items() if s not in {w[0] for w in wanted}]
    rows, failed = [], []
    for n, (sym, name) in enumerate(wanted):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,14}", sym):
            print(f"略過不合法的代號: {sym!r}", file=sys.stderr); failed.append(sym)
            continue
        if n:
            time.sleep(1)
        fn = sym.replace(".", "_") + ".json"
        try:
            cur, bars = fetch(sym, a.range)
        except Exception as e:  # noqa: BLE001
            print(f"失敗 {sym}: {e}", file=sys.stderr); failed.append(sym)
            if sym in old:
                rows.append({**old[sym], "name": name})
            continue
        mkt = "TW" if sym.upper().endswith((".TW", ".TWO")) else "US"
        json.dump({"sym": sym, "name": name, "market": mkt, "cur": cur, "bars": bars},
                  open(os.path.join(a.out, fn), "w", encoding="utf8"), separators=(",", ":"), ensure_ascii=False)
        rows.append({"sym": sym, "name": name, "market": mkt, "cur": cur, "file": "data/" + fn, "asOf": bars[-1][0],
                     "n": len(bars), "fetched": dt.date.today().isoformat(), "source": SOURCE})
        print(f"{sym} {len(bars)} 根,到 {bars[-1][0]}")
    if prune:
        keep = {os.path.basename(r["file"]) for r in rows} | {"index.json"}
        for f in os.listdir(a.out):
            if f.endswith(".json") and f not in keep:
                os.remove(os.path.join(a.out, f)); print("已移除不在名單的資料:", f)
    json.dump(rows, open(ip, "w", encoding="utf8"), separators=(",", ":"), ensure_ascii=False)
    if failed:
        print("以下股票這次沒抓到,已保留舊資料:", ", ".join(failed), file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
