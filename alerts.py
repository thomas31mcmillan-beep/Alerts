"""Sends buy/sell signals to your iPhone. It cannot place orders.

Install:  pip install requests tzdata
Settings (environment variables):
  ALPACA_KEY, ALPACA_SECRET  free Alpaca market data keys
  NTFY_TOPIC                 long random name, also subscribed in the ntfy app
Run:      python alerts.py   (leave it running)
"""
import os, time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import requests

WATCH = ["AAPL", "MSFT", "NVDA", "AMD", "TSLA", "AMZN"]
STOP_PCT, TARGET_PCT = -1.0, 2.0
NY = ZoneInfo("America/New_York")
TOPIC = os.environ["NTFY_TOPIC"]
ALPACA = {"APCA-API-KEY-ID": os.environ["ALPACA_KEY"],
          "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET"]}

def notify(text):
    requests.post(f"https://ntfy.sh/{TOPIC}", data=text.encode(),
                  timeout=10).raise_for_status()
    print(datetime.now(NY), text)

def bars(symbol, now):
    start = now.replace(hour=9, minute=30, second=0, microsecond=0)
    r = requests.get(f"https://data.alpaca.markets/v2/stocks/{symbol}/bars",
                     headers=ALPACA, timeout=10,
                     params={"timeframe": "5Min", "feed": "iex", "limit": 1000,
                             "start": start.isoformat()})
    r.raise_for_status()
    # only completed 5-minute bars
    return [b for b in r.json().get("bars") or []
            if (now - datetime.fromisoformat(
                b["t"].replace("Z", "+00:00"))).total_seconds() >= 300]

def fresh(b, now):
    if not b:
        return False
    t = datetime.fromisoformat(b[-1]["t"].replace("Z", "+00:00"))
    return (now - t).total_seconds() < 900

def breakout(b):
    if len(b) < 21:          # so no signals in the first 105 minutes
        return False
    last, prev = b[-1], b[-21:-1]
    return (last["c"] > max(x["h"] for x in prev)
            and last["v"] > 1.5 * sum(x["v"] for x in prev) / 20)

def main():
    open_signals, day = {}, None
    notify("Alerts started")
    while True:
        try:
            now = datetime.now(NY)
            if day != now.date():
                day, open_signals = now.date(), {}
            minutes = now.hour * 60 + now.minute
            if now.weekday() >= 5 or minutes >= 960:
                return  # market day over
            if minutes >= 570:
                for sym in WATCH:
                    b = bars(sym, now)
                    if sym in open_signals:
                        price = b[-1]["c"] if fresh(b, now) else None
                        move = (price / open_signals[sym] - 1) * 100 if price else 0
                        if move <= STOP_PCT or move >= TARGET_PCT or minutes >= 945:
                            detail = f"${price} ({move:+.2f}%)" if price else "no fresh price"
                            notify(f"SELL signal {sym}, {detail}. Only if you bought it.")
                            del open_signals[sym]
                    elif minutes < 900 and fresh(b, now) and breakout(b):
                        p = b[-1]["c"]
                        notify(f"BUY signal {sym} about ${p}. "
                               f"Stop ${p * 0.99:.2f}, target ${p * 1.02:.2f}")
                        open_signals[sym] = p
        except requests.RequestException as e:
            print("Network or data error:", e)
        time.sleep(60)

if __name__ == "__main__":
    main()
