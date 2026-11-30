#!/usr/bin/env python3
"""把「AI 上網查到的研究資料」加上「K 線自動計算」合成一份分析報告。

流程(由 Claude 執行,見 .claude/skills/analyze-stock/SKILL.md):
  1. Claude 上網查資料,整理成 research.json(基本面各項分數、證據、來源、EPS 預估)。
  2. 執行本程式:
       python3 tools/analyze.py research.json
     程式會讀 docs/data/ 的日 K(沒有就抓),計算趨勢、評價(PE/PEG)、技術面啟發式分數與結論,
     寫出 docs/data/analyses/<日期>_<代號>.json,並更新 docs/data/analyses/index.json。

規則與網頁「個股分析」分頁一致:先過趨勢閘門與評價閘門,才用分數決定能不能買。
所有門檻是預設值,可在 research.json 的 "thresholds" 覆寫。
"""
import datetime as dt, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
OUT = os.path.join(DATA, "analyses")
sys.path.insert(0, os.path.join(ROOT, "tools"))

TDEF = dict(fundFloor=60, fundGood=70, techBuy=75, techWatch=55, pegPass=1.5, pegWarn=2)
FUND = [("biz", "主要業務與產業地位", 10), ("ind", "產業趨勢", 15), ("prod", "熱門產品", 10), ("theme", "熱門題材", 10),
        ("growth", "業績成長", 20), ("drv", "未來成長動能", 20), ("buy", "市場買單(資金與預期)", 15)]
VERD = {"BUY": "值得投資:現在可以進場", "TRIAL": "小部位試單", "WATCH": "加入觀察池,等回檔或買點", "SKIP": "先不進場",
        "NOT": "不碰", "NO_LONG": "不做多:不是多頭趨勢", "REVIEW": "評價無法判定,需人工確認", "MISSING": "資料還不完整,先補齊"}


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf")


def sma(bars, n):
    out, s = [], 0.0
    for i, b in enumerate(bars):
        s += b[4]
        if i >= n:
            s -= bars[i - n][4]
        out.append(s / n if i >= n - 1 else None)
    return out


def pivots(bars, k=5, look=160):
    n = len(bars); ph, pl = [], []
    for i in range(max(k, n - look), n - k):
        h = all(bars[j][2] <= bars[i][2] for j in range(i - k, i + k + 1))
        l = all(bars[j][3] >= bars[i][3] for j in range(i - k, i + k + 1))
        if h and (not ph or i - ph[-1][0] > k):
            ph.append((i, bars[i][2]))
        if l and (not pl or i - pl[-1][0] > k):
            pl.append((i, bars[i][3]))
    return ph, pl


def trend(bars):
    n = len(bars)
    if n < 65:
        return None
    m20a, m60a = sma(bars, 20), sma(bars, 60)
    c, m20, m60 = bars[-1][4], m20a[-1], m60a[-1]
    ph, pl = pivots(bars)
    hh = (ph[-1][1] > ph[-2][1]) if len(ph) >= 2 else None
    hl = (pl[-1][1] > pl[-2][1]) if len(pl) >= 2 else None
    brk = bool(ph) and c > ph[-1][1] and (len(ph) < 2 or c > ph[-2][1])
    new_high = hh is True or brk
    hi52 = max(b[2] for b in bars[-250:])
    return dict(close=c, m20=round(m20, 2), m60=round(m60, 2), newHigh=new_high, higherHigh=hh, higherLow=hl, breakout=brk,
                above20=c > m20, above60=c > m60, ma20gt60=m20 > m60,
                pass_=bool(new_high and c > m20 and c > m60 and m20 > m60),
                d20=round((c / m20 - 1) * 100, 1), d60=round((c / m60 - 1) * 100, 1), fromHigh52=round((c / hi52 - 1) * 100, 1),
                swingHighs=[[bars[i][0], p] for i, p in ph[-3:]], swingLows=[[bars[i][0], p] for i, p in pl[-3:]])


def vcp_heuristic(bars, tr):
    """VCP(波動收縮形態)的簡化啟發式,不是正式定義。使用者自己訓練的圖表判斷若不同,以使用者為準。"""
    parts = []
    def add(k, label, pts, mx, note):
        parts.append(dict(k=k, label=label, pts=pts, max=mx, note=note))
    ok = tr["above20"] and tr["above60"] and tr["ma20gt60"]
    add("trend", "多頭排列", 25 if ok else (10 if tr["above60"] else 0), 25, "股價在 20MA、60MA 之上且 20MA 在 60MA 之上" if ok else "多頭排列不完整")
    ph, pl = pivots(bars)
    seq = sorted([(i, "H", p) for i, p in ph] + [(i, "L", p) for i, p in pl])
    alt = []
    for s in seq:
        if alt and alt[-1][1] == s[1]:
            if (s[1] == "H" and s[2] > alt[-1][2]) or (s[1] == "L" and s[2] < alt[-1][2]):
                alt[-1] = s
        else:
            alt.append(s)
    depths = []
    for a, b in zip(alt, alt[1:]):
        if a[1] == "H" and b[1] == "L":
            depths.append(round((a[2] - b[2]) / a[2] * 100, 1))
    depths = depths[-4:]
    shrink = len(depths) >= 2 and all(depths[i + 1] <= depths[i] * 0.95 for i in range(len(depths) - 1))
    pts = (30 if len(depths) >= 3 else 25) if shrink else (8 if len(depths) >= 2 else 0)
    add("contraction", "回檔幅度逐次收縮", min(pts, 25), 25, f"最近回檔深度(%):{depths}" + ("" if shrink else ",沒有逐次收縮"))
    last = depths[-1] if depths else None
    tp = 15 if last is not None and last <= 8 else 10 if last is not None and last <= 12 else 5 if last is not None and last <= 18 else 0
    add("tight", "最近一次回檔夠緊", tp, 15, f"最近一次回檔 {last}%" if last is not None else "沒有足夠的回檔可判斷")
    c = bars[-1][4]
    hi = ph[-1][1] if ph else max(b[2] for b in bars[-60:])
    gap = (hi - c) / hi * 100
    np_ = 15 if 0 <= gap <= 3 else 10 if 0 <= gap <= 5 else 5 if 0 <= gap <= 10 else 0
    add("pivot", "接近前高(樞紐)", np_, 15, f"距最近波段高點 {hi} 還有 {gap:.1f}%" if gap >= 0 else f"已站上最近波段高點 {hi}")
    v10 = sum(b[5] for b in bars[-10:]) / 10; v50 = sum(b[5] for b in bars[-50:]) / 50
    r = v10 / v50 if v50 else 1
    add("volume", "成交量萎縮(整理期量縮)", 10 if r <= 0.7 else 5 if r <= 0.85 else 0, 10, f"近 10 日均量 / 近 50 日均量 = {r:.2f}")
    m20 = tr["m20"]
    ext = (c / m20 - 1) * 100
    add("extended", "沒有離 20MA 太遠", 10 if ext <= 10 else 0, 10, f"收盤高於 20MA {ext:.1f}%")
    return dict(score=sum(p["pts"] for p in parts), parts=parts, kind="heuristic",
                note="這是程式的簡化啟發式分數,不是你訓練的 VCP 圖表判斷。兩者不同時,以你的判斷為準。")


def valuation(price, T, e0, e1, e2, th):
    o = dict(status="nodata", lines=[], pe=None, peg=None, growth=None, basis="")
    if is_num(price) and price > 0 and is_num(e1) and e1 > 0:
        o["pe"] = round(price / e1, 2); o["lines"].append(f"下一年({T+1})PE = {price} ÷ {e1} = {o['pe']} 倍")
    elif is_num(e1) and e1 <= 0:
        o["lines"].append("T+1 年 EPS ≤ 0,PE 不適用")
    else:
        o["lines"].append("缺 T+1 年 EPS 或股價,算不出下一年 PE")
    g = None
    if is_num(e0) and e0 > 0 and is_num(e2) and e2 > 0:
        g = (e2 / e0) ** 0.5 - 1; o["basis"] = "T~T+2 年(CAGR)"
        o["lines"].append(f"EPS 年複合成長率(T~T+2)= ({e2} ÷ {e0})^(1/2) − 1 = {g*100:.1f}%")
    elif is_num(e0) and e0 > 0 and is_num(e1) and e1 > 0:
        g = e1 / e0 - 1; o["basis"] = "T+1 年 YoY(因為沒有 T+2 年預估,改用此項)"
        o["lines"].append(f"註:沒有 T+2 年 EPS,改用 T+1 年 YoY = {e1} ÷ {e0} − 1 = {g*100:.1f}%")
    elif is_num(e0) and e0 <= 0:
        o["basis"] = "不適用"; o["lines"].append("T 年 EPS ≤ 0,成長率不適用")
    else:
        o["basis"] = "查無資料"; o["lines"].append("查無資料:沒有 T+2 年 EPS,也算不出 T+1 年 YoY")
    o["growth"] = None if g is None else round(g, 4)
    if o["pe"] is None:
        o["status"] = "na" if (o["basis"] == "不適用" or (is_num(e1) and e1 <= 0)) else "nodata"
    elif g is None:
        o["status"] = "na" if o["basis"] == "不適用" else "nodata"
    elif g <= 0:
        o["status"] = "na"; o["lines"].append("EPS 成長率 ≤ 0,PEG 不適用,請人工判斷")
    else:
        o["peg"] = round(o["pe"] / (g * 100), 2)
        o["lines"].append(f"PEG = PE ÷ 成長率(%)= {o['pe']} ÷ {g*100:.1f} = {o['peg']}")
        o["status"] = "pass" if o["peg"] <= th["pegPass"] else "warn" if o["peg"] <= th["pegWarn"] else "fail"
    return o


def fundamentals(items):
    tot = w = n = 0
    by = {it["k"]: it for it in items}
    for k, _, wt in FUND:
        s = by.get(k, {}).get("score")
        if is_num(s):
            n += 1; w += wt; tot += max(0, min(100, s)) * wt
    return (round(tot / w, 1) if w else None), n


def decide(tr, val, fund, tech, th):
    R = []
    if tr is None:
        return "MISSING", ["K 線不足 65 根,無法判斷趨勢"]
    if not tr["pass_"]:
        why = [t for ok, t in ((tr["newHigh"], "沒有一波比一波高"), (tr["above20"], "股價在 20MA 之下"), (tr["above60"], "股價在 60MA 之下"), (tr["ma20gt60"], "20MA 在 60MA 之下")) if not ok]
        return "NO_LONG", ["趨勢閘門未通過:" + "、".join(why) + "。基本面再高也不做多。"]
    R.append("✓ 趨勢閘門通過")
    if val["status"] == "fail":
        return "NOT", R + [f"✗ 評價閘門未通過:PEG {val['peg']} 高於 {th['pegWarn']}"]
    if val["status"] in ("na", "nodata"):
        return "REVIEW", R + [f"△ 評價無法自動判定({'不適用' if val['status']=='na' else '查無資料'}),請人工確認後再決定"]
    R.append(f"✓ 評價閘門通過:PEG {val['peg']}" if val["status"] == "pass" else f"△ 評價在警戒區:PEG {val['peg']}(介於 {th['pegPass']} 到 {th['pegWarn']}),最多只能列入觀察")
    if fund is None or tech is None:
        return "MISSING", R + ["請補齊基本面與技術面分數"]
    if fund < th["fundFloor"]:
        return "NOT", R + [f"✗ 基本面 {fund:.0f} 低於 {th['fundFloor']}(門檻)"]
    good = fund >= th["fundGood"]
    R.append(f"基本面 {fund:.0f} {'≥' if good else '<'} {th['fundGood']}(優良線),技術面 {tech:.0f}")
    code = ("BUY" if tech >= th["techBuy"] else "WATCH" if tech >= th["techWatch"] else "SKIP") if good else ("TRIAL" if tech >= th["techBuy"] else "WATCH" if tech >= th["techWatch"] else "SKIP")
    if val["status"] == "warn" and code in ("BUY", "TRIAL"):
        code = "WATCH"
    if code == "SKIP":
        R.append(f"技術面低於 {th['techWatch']},位置或型態還不好")
    if code == "WATCH" and val["status"] != "warn":
        R.append(f"技術面 {tech:.0f} 未達 {th['techBuy']},等回到支撐區或出現標準買點")
    return code, R


def load_bars(sym):
    idx = os.path.join(DATA, "index.json")
    rows = json.load(open(idx, encoding="utf8")) if os.path.exists(idx) else []
    row = next((r for r in rows if r["sym"].upper() == sym.upper()), None)
    if not row:
        raise SystemExit(f"{sym} 不在 docs/data/index.json。請先把它加進 watchlist.txt 並執行:\n"
                         f"  python3 tools/fetch_prices.py --watchlist watchlist.txt --out docs/data")
    d = json.load(open(os.path.join(DATA, os.path.basename(row["file"])), encoding="utf8"))
    return d["bars"], row


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    R = json.load(open(sys.argv[1], encoding="utf8"))
    sym = R["sym"].upper(); th = {**TDEF, **R.get("thresholds", {})}
    bars, row = load_bars(sym)
    tr = trend(bars); price = R.get("price") or bars[-1][4]
    T = int(R.get("eps", {}).get("T", dt.date.today().year))
    e = R.get("eps", {})
    val = valuation(price, T, e.get("e0"), e.get("e1"), e.get("e2"), th)
    items = []
    for k, label, wt in FUND:
        it = R.get("fundamentals", {}).get(k, {})
        items.append(dict(k=k, label=label, weight=wt, score=it.get("score"), evidence=it.get("evidence", ""), sources=it.get("sources", [])))
    fund, nfilled = fundamentals(items)
    tech = vcp_heuristic(bars, tr) if tr else None
    if tech and is_num(R.get("techScore")):
        tech["override"] = dict(score=R["techScore"], note=R.get("techNote", ""))
    tech_score = (tech.get("override", {}).get("score") if tech and tech.get("override") else (tech["score"] if tech else None))
    code, reasons = decide(tr, val, fund, tech_score, th)
    today = dt.date.today().isoformat()
    rid = f"{today.replace('-', '')}_{sym.replace('.', '_')}"
    rep = dict(id=rid, sym=sym, name=R.get("name", row["name"]), market=row["market"], currency=row["cur"], date=today,
               createdAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), priceAsOf=bars[-1][0], price=price,
               focus=R.get("focus", []), trend=tr, technical=tech, fundamentals=dict(score=fund, filled=nfilled, items=items),
               eps=dict(T=T, basis=e.get("basis", ""), e0=e.get("e0"), e1=e.get("e1"), e2=e.get("e2"), notes=e.get("notes", ""), sources=e.get("sources", [])),
               valuation=val, verdict=dict(code=code, label=VERD[code], reasons=reasons), thresholds=th,
               summary=R.get("summary", ""), risks=R.get("risks", []), unknowns=R.get("unknowns", []), conflicts=R.get("conflicts", []),
               sources=R.get("sources", []), disclaimer="依你的規則與網路公開資料產生,不是投資建議,也不保證獲利。資料可能過期或有誤,請自行核對來源。")
    os.makedirs(OUT, exist_ok=True)
    json.dump(rep, open(os.path.join(OUT, rid + ".json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
    ip = os.path.join(OUT, "index.json")
    idx = json.load(open(ip, encoding="utf8")) if os.path.exists(ip) else []
    idx = [x for x in idx if x["id"] != rid]
    idx.append(dict(id=rid, sym=sym, name=rep["name"], date=today, verdict=code, label=VERD[code], fund=fund,
                    tech=tech_score, peg=val["peg"], pe=val["pe"], priceAsOf=rep["priceAsOf"], price=price))
    idx.sort(key=lambda x: (x["date"], x["id"]), reverse=True)
    json.dump(idx, open(ip, "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{sym} {rep['name']}: {VERD[code]}")
    for r in reasons:
        print("  -", r)
    print(f"  基本面 {fund}(已填 {nfilled}/7)、技術面 {tech_score}(啟發式)、PE {val['pe']}、PEG {val['peg']}、評價 {val['status']}")
    print("已寫入 docs/data/analyses/" + rid + ".json")


if __name__ == "__main__":
    main()
