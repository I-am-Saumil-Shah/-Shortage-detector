#!/usr/bin/env python3
"""Refresh data.json for Shortage Alpha. Standard library only.
Sources (all free): Yahoo Finance chart endpoint (prices), GDELT DOC 2.0 (news volume),
UN Comtrade v1 (India imports, needs free key in COMTRADE_KEY; skipped if absent).
Each source fails soft: previous values are kept and the failure is logged."""
import json, os, sys, time, datetime as dt, urllib.request, urllib.error, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "scripts", "config.json"), encoding="utf-8"))
OUT = os.environ.get("OUT", os.path.join(ROOT, "data.json"))
YAHOO = os.environ.get("YAHOO_BASE", "https://query1.finance.yahoo.com")
GDELT = os.environ.get("GDELT_BASE", "https://api.gdeltproject.org")
COMTRADE = os.environ.get("COMTRADE_BASE", "https://comtradeapi.un.org")
SLEEP = float(os.environ.get("GDELT_SLEEP", "6"))
UA = {"User-Agent": "Mozilla/5.0 (ShortageAlpha data refresh; github actions)"}
log = []

def get(url, tries=3, wait=1.5, text_is_error=False):
    """Retry on 429/5xx/timeouts; give up at once on other 4xx (e.g. 404 = wrong symbol)."""
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err = e
            if e.code not in (429, 500, 502, 503, 504): break
        except Exception as e:
            err = e
        time.sleep(wait * (i + 1) if SLEEP else 0)
    raise err

def pct(a, b):
    return None if not b else round((a / b - 1) * 100, 1)

def prices(prev):
    out, ok = dict(prev), 0
    for c in CFG["companies"]:
        try:
            j = None
            for y in ([c["y"]] if isinstance(c["y"], str) else c["y"]):
                try:
                    j = get(f"{YAHOO}/v8/finance/chart/{urllib.parse.quote(y)}?range=1y&interval=1d"); break
                except Exception:
                    continue
            if j is None: raise ValueError("no symbol worked: " + ",".join(c["y"]))
            r = j["chart"]["result"][0]
            ts, cl = r["timestamp"], r["indicators"]["quote"][0]["close"]
            pts = [(t, v) for t, v in zip(ts, cl) if v]
            last = pts[-1][1]
            m1 = pts[-22][1] if len(pts) > 22 else pts[0][1]
            out[c["s"]] = {"px": round(last, 2), "m1": pct(last, m1), "y1": pct(last, pts[0][1]),
                           "date": dt.datetime.fromtimestamp(pts[-1][0], dt.timezone.utc).strftime("%Y-%m-%d")}
            ok += 1
        except Exception as e:
            log.append(f"price {c['s']}: {type(e).__name__}")
    return out, ok

BUDGET = float(os.environ.get("NEWS_BUDGET", "420"))   # seconds the news step may use in total
DEADLINE = time.time() + BUDGET

def one_news(q):
    u = f"{GDELT}/api/v2/doc/doc?query={urllib.parse.quote(q)}&mode=timelinevol&timespan=120d&format=json"
    # GDELT answers rate limits with HTTP 429 or a plain-text body (JSON decode fails): retry once, slowly
    for i in range(2):
        try:
            j = get(u, tries=1)
            v = [p["value"] for p in j["timeline"][0]["data"]]
            if len(v) < 60: raise ValueError("short series")
            rec, base = v[-30:], v[:-30]
            return pct(sum(rec) / len(rec), sum(base) / len(base))
        except (urllib.error.HTTPError, ValueError, KeyError, IndexError) as e:
            err = e
            if i == 0: time.sleep(SLEEP * 1.5)
    raise err

def news(prev):
    out, ok, todo = dict(prev), 0, list(CFG["gdelt"].items())
    for rnd in (1, 2):                       # 2nd pass retries only what failed, if time remains
        failed = []
        for comp, q in todo:
            if time.time() > DEADLINE:
                failed.append((comp, q)); continue
            try:
                out[comp] = {**out.get(comp, {}), "news": one_news(q)}; ok += 1
            except Exception as e:
                failed.append((comp, q))
                if rnd == 2: log.append(f"news {comp}: {type(e).__name__}")
            time.sleep(SLEEP)
        todo = failed
        if not todo or time.time() > DEADLINE: break
        time.sleep(SLEEP * 3)
    for comp, q in todo:
        if not any(f"news {comp}:" in l for l in log): log.append(f"news {comp}: skipped, time budget")
    return out, ok

def trade(sig):
    key = os.environ.get("COMTRADE_KEY")
    if not key:
        log.append("comtrade: no COMTRADE_KEY, skipped"); return sig, 0
    # latest 6 months vs same 6 months a year earlier; Comtrade lags 1-3 months, so look back from today-60d
    end = dt.date.today().replace(day=1) - dt.timedelta(days=60)
    def months(n, shift=0):
        m = []; y, mo = end.year - shift, end.month
        for _ in range(n):
            m.append(f"{y}{mo:02d}"); mo -= 1
            if mo == 0: mo, y = 12, y - 1
        return ",".join(m)
    ok = 0
    for comp, codes in CFG["hs"].items():
        try:
            tot = []
            for sh in (0, 1):
                u = (f"{COMTRADE}/data/v1/get/C/M/HS?reporterCode=699&flowCode=M&partnerCode=0&cmdCode={','.join(codes)}"
                     f"&period={months(6, sh)}&subscription-key={key}")
                d = get(u).get("data", [])
                tot.append(sum(x.get("primaryValue") or 0 for x in d))
            sig[comp] = {**sig.get(comp, {}), "imp": pct(tot[0], tot[1]), "impQ": CFG["hsQuality"].get(comp)}
            ok += 1
        except Exception as e:
            log.append(f"trade {comp}: {type(e).__name__}")
        time.sleep(1)
    return sig, ok

def main():
    mode = os.environ.get("MODE", "all")          # "prices" = quick intraday refresh, "all" = prices + news + trade
    prev = {}
    if os.path.exists(OUT):
        try: prev = json.load(open(OUT, encoding="utf-8"))
        except Exception: pass
    pm = prev.get("meta", {})
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p, np_ = prices(prev.get("prices", {}))
    if mode == "prices":
        s, nn, nt = prev.get("signals", {}), pm.get("newsOk", 0), pm.get("tradeOk", 0)
        if np_ == 0:
            print("PRICES FAILED:", *log, sep="\n  "); sys.exit(1)
        sig_at = prev.get("signalsAsOf", prev.get("asOf", now))
    else:
        s, nn = news(prev.get("signals", {}))
        s, nt = trade(s)
        if np_ + nn + nt == 0:
            print("ALL SOURCES FAILED:", *log, sep="\n  "); sys.exit(1)
        sig_at = now
    data = {"asOf": now, "signalsAsOf": sig_at, "prices": p, "signals": s,
            "meta": {"mode": mode, "pricesOk": np_, "pricesTotal": len(CFG["companies"]), "newsOk": nn,
                     "newsTotal": len(CFG["gdelt"]), "tradeOk": nt, "errors": log[:40]}}
    tmp = OUT + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, OUT)
    print(f"[{mode}] prices {np_}/{len(CFG['companies'])} news {nn}/{len(CFG['gdelt'])} trade {nt}; {len(log)} soft errors")
    for l in log: print("  -", l)

if __name__ == "__main__":
    main()
