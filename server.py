#!/usr/bin/env python3
"""
Market Dashboard HTTP server — port 8765
Serves static files + /api/snapshot (yfinance, cached 5 min)
"""
import json
import os
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("DASHBOARD_PORT", 8765))
DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_TTL = 300  # seconds
CRYPTO_CACHE_FILE = os.path.join(DASHBOARD_DIR, 'crypto_history_cache.json')
TICKER_CACHE_FILE = os.path.join(DASHBOARD_DIR, 'ticker_snapshot_cache.json')

# Simple in-memory cache: {cache_key: (timestamp, data)}
_cache = {}

def load_json_file(path):
    try:
        if os.path.exists(path):
            with open(path, 'r') as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def save_json_file(path, data):
    try:
        with open(path, 'w') as f:
            json.dump(data, f)
    except Exception:
        pass

def load_crypto_cache_file():
    return load_json_file(CRYPTO_CACHE_FILE)

def save_crypto_cache_file(data):
    save_json_file(CRYPTO_CACHE_FILE, data)


def get_cached(key):
    entry = _cache.get(key)
    if entry and (time.time() - entry[0]) < CACHE_TTL:
        return entry[1]
    return None


def set_cached(key, data):
    _cache[key] = (time.time(), data)

def fetch_crypto_history(ids):
    key = 'crypto-history-' + '-'.join(sorted(ids))
    cached = get_cached(key)
    if cached is not None:
        return cached
    file_cache = load_crypto_cache_file()
    out = {}
    try:
        import urllib.parse, urllib.request, json as _json
        for cid in ids:
            try:
                url = f'https://api.coingecko.com/api/v3/coins/{urllib.parse.quote(cid)}/market_chart?vs_currency=usd&days=30&interval=daily'
                with urllib.request.urlopen(url, timeout=12) as r:
                    data = _json.loads(r.read().decode())
                prices = [float(p[1]) for p in data.get('prices', [])][-20:]
                if not prices:
                    raise ValueError('empty prices')
                out[cid] = {
                    'series': [round(x,4) for x in prices],
                    'support': round(min(prices),4),
                    'resistance': round(max(prices),4),
                    'ts': int(time.time()),
                }
                file_cache[cid] = out[cid]
            except Exception:
                if cid in file_cache:
                    out[cid] = file_cache[cid]
        save_crypto_cache_file(file_cache)
        set_cached(key, out)
        return out
    except Exception as e:
        return file_cache if file_cache else {'error': str(e)}

def fetch_hormuz_news():
    key = 'hormuz-news'
    cached = get_cached(key)
    if cached is not None:
        return cached
    try:
        url = 'https://news.google.com/rss/search?q=%22Strait+of+Hormuz%22+OR+Hormuz+oil+shipping&hl=en-US&gl=US&ceid=US:en'
        with urllib.request.urlopen(url, timeout=12) as r:
            xml = r.read()
        root = ET.fromstring(xml)
        items = []
        keywords = ['oil','shipping','strait','hormuz','iran','tanker','energy','crude','market','stocks','equity','inflation']
        for item in root.findall('.//item')[:12]:
            title = item.findtext('title') or ''
            low = title.lower()
            if not any(k in low for k in keywords):
                continue
            items.append({
                'title': title,
                'link': item.findtext('link') or '',
                'pubDate': item.findtext('pubDate') or '',
                'source': item.findtext('source') or 'Google News',
            })
        items = items[:6]
        data = {'items': items}
        set_cached(key, data)
        return data
    except Exception as e:
        return {'items': [], 'error': str(e)}

def fetch_hormuz():
    key = 'hormuz-oil'
    cached = get_cached(key)
    if cached is not None:
        return cached
    try:
        import yfinance as yf
        hist = yf.Ticker('CL=F').history(period='3mo', interval='1d')
        closes = hist['Close'].dropna().tolist()
        last = float(closes[-1])
        pct1d = ((closes[-1]/closes[-2]) - 1) * 100 if len(closes) >= 2 else 0
        pct7d = ((closes[-1]/closes[-8]) - 1) * 100 if len(closes) >= 8 else 0
        recent20 = closes[-20:] if len(closes) >= 20 else closes
        risk = 'HIGH' if pct7d > 3 else ('ELEVATED' if pct7d > 1.5 else 'NORMAL')
        data = {
            'price': round(last, 4),
            'pct1d': round(pct1d, 4),
            'pct7d': round(pct7d, 4),
            'series': [round(float(x),4) for x in recent20],
            'riskLevel': risk,
            'support': round(min(recent20), 4),
            'resistance': round(max(recent20), 4),
        }
        set_cached(key, data)
        return data
    except Exception as e:
        return {'error': str(e)}


def fetch_tickers(tickers):
    cache_key = ",".join(sorted(tickers))
    cached = get_cached(cache_key)
    if cached is not None:
        print(f"[cache hit] {cache_key[:60]}")
        return cached

    try:
        import yfinance as yf
    except ImportError:
        return [{"s": t, "price": None, "pct": None, "error": "yfinance not installed"} for t in tickers]

    file_cache = load_json_file(TICKER_CACHE_FILE)
    results = []
    changed = False
    for sym in tickers:
        try:
            t = yf.Ticker(sym)
            hist = t.history(period="3mo", interval="1d")
            if hist is None or hist.empty or len(hist) < 5:
                try:
                    hist = yf.download(sym, period="3mo", interval="1d", progress=False, auto_adjust=False, threads=False)
                    if hist is not None and not hist.empty and 'Close' in hist:
                        pass
                except Exception:
                    pass
            if hist is None or hist.empty or len(hist) < 5:
                if sym in file_cache:
                    cached = dict(file_cache[sym])
                    cached['cached'] = True
                    results.append(cached)
                else:
                    results.append({"s": sym, "price": None, "pct": None})
                continue
            closes = hist["Close"].dropna().tolist()
            first = float(closes[max(0, len(closes)-6)]) if len(closes) >= 6 else float(closes[0])
            last = float(closes[-1])
            pct = ((last / first) - 1.0) * 100 if first else None
            recent20 = closes[-20:] if len(closes) >= 20 else closes
            recent60 = closes[-60:] if len(closes) >= 60 else closes
            support = min(recent20) if recent20 else last
            resistance = max(recent20) if recent20 else last
            support60 = min(recent60) if recent60 else support
            resistance60 = max(recent60) if recent60 else resistance
            def sma(vals, n):
                return sum(vals[-n:]) / n if len(vals) >= n else None
            def rsi(vals, period=14):
                if len(vals) < period + 1:
                    return None
                gains, losses = [], []
                for i in range(-period, 0):
                    diff = vals[i] - vals[i-1]
                    gains.append(max(diff, 0))
                    losses.append(abs(min(diff, 0)))
                avg_gain = sum(gains) / period
                avg_loss = sum(losses) / period
                if avg_loss == 0:
                    return 100.0
                rs = avg_gain / avg_loss
                return 100 - (100 / (1 + rs))
            high52 = max(closes[-252:]) if len(closes) >= 2 else last
            low52 = min(closes[-252:]) if len(closes) >= 2 else last
            pos52 = ((last - low52) / (high52 - low52) * 100) if high52 != low52 else 50
            item = {
                "s": sym,
                "price": round(last, 4),
                "pct": round(pct, 4) if pct is not None else None,
                "support": round(float(support), 4),
                "resistance": round(float(resistance), 4),
                "support60": round(float(support60), 4),
                "resistance60": round(float(resistance60), 4),
                "series": [round(float(x), 4) for x in closes[-20:]],
                "ma20": round(float(sma(closes, 20)), 4) if sma(closes, 20) else None,
                "ma50": round(float(sma(closes, 50)), 4) if sma(closes, 50) else None,
                "ma200": round(float(sma(closes, 200)), 4) if sma(closes, 200) else None,
                "rsi14": round(float(rsi(closes, 14)), 2) if rsi(closes, 14) is not None else None,
                "pos52w": round(float(pos52), 2),
            }
            results.append(item)
            file_cache[sym] = item
            changed = True
        except Exception as e:
            print(f"[error] {sym}: {e}")
            if sym in file_cache:
                cached = dict(file_cache[sym])
                cached['cached'] = True
                results.append(cached)
            else:
                results.append({"s": sym, "price": None, "pct": None})

    if changed:
        save_json_file(TICKER_CACHE_FILE, file_cache)
    set_cached(cache_key, results)
    return results


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DASHBOARD_DIR, **kwargs)

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/snapshot":
            self.handle_snapshot(parsed.query)
        elif parsed.path == "/api/hormuz":
            self.send_json(fetch_hormuz())
        elif parsed.path == "/api/hormuz-news":
            self.send_json(fetch_hormuz_news())
        elif parsed.path == "/api/crypto-history":
            qs = parse_qs(parsed.query)
            ids = [x.strip() for x in qs.get('ids', [''])[0].split(',') if x.strip()]
            self.send_json(fetch_crypto_history(ids))
        elif parsed.path == "/health":
            self.send_json({"status": "ok", "cache_entries": len(_cache)})
        elif parsed.path == "/api/cache/clear":
            _cache.clear()
            self.send_json({"status": "cleared"})
        else:
            super().do_GET()

    def handle_snapshot(self, query):
        qs = parse_qs(query)
        tickers_raw = qs.get("tickers", [""])[0]
        tickers = [t.strip() for t in tickers_raw.split(",") if t.strip()]
        if not tickers:
            self.send_json({"error": "no tickers"}, 400)
            return

        print(f"[snapshot] requesting: {tickers}")
        results = fetch_tickers(tickers)
        self.send_json(results)

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)


ALL_TICKERS = [
    # US
    "SPY","QQQ","DIA","IWM","TLT","GLD","USO","^VIX",
    # Global
    "^N225","^HSI","^GDAXI","^FTSE","^AXJO","^BSESN",
    # Indonesia
    "^JKSE","BBCA.JK","BBRI.JK","BMRI.JK","TLKM.JK","ASII.JK","GOTO.JK","BYAN.JK",
]

def prewarm():
    import threading
    def _warm():
        print("[prewarm] fetching all tickers in background...")
        fetch_tickers(ALL_TICKERS)
        print("[prewarm] done.")
    t = threading.Thread(target=_warm, daemon=True)
    t.start()

def main():
    os.chdir(DASHBOARD_DIR)
    prewarm()
    server = HTTPServer(("127.0.0.1", PORT), DashboardHandler)
    print(f"[dashboard] Serving on http://127.0.0.1:{PORT}  (dir={DASHBOARD_DIR})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[dashboard] Stopped.")


if __name__ == "__main__":
    main()
