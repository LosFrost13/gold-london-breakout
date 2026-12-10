"""
Combine HistData.com 1-minute files (XAUUSD, EURUSD, NSXUSD) into one clean dataset per symbol.

HistData timestamps are fixed EST (UTC-5, no daylight saving), so +5h gives UTC.
Usage: python prepare_data.py <folder> [SYMBOL]   ->   data/<symbol>_m1.parquet with a UTC DatetimeIndex and Open/High/Low/Close.
"""
import sys
from pathlib import Path
import pandas as pd

def load_histdata(folder: str, symbol: str = "XAUUSD") -> pd.DataFrame:
    frames = []
    for f in sorted(Path(folder).glob(f"DAT_MT_{symbol}_M1_*.csv")):
        df = pd.read_csv(f, header=None, names=["d", "t", "Open", "High", "Low", "Close", "Vol"])
        df.index = pd.to_datetime(df["d"] + " " + df["t"], format="%Y.%m.%d %H:%M") + pd.Timedelta(hours=5)
        frames.append(df[["Open", "High", "Low", "Close"]])
    m1 = pd.concat(frames).sort_index()
    m1 = m1[~m1.index.duplicated(keep="last")]
    m1["High"] = m1[["Open", "High", "Close"]].max(axis=1)
    m1["Low"] = m1[["Open", "Low", "Close"]].min(axis=1)
    m1.index.name = "time_utc"
    return m1

if __name__ == "__main__":
    symbol = sys.argv[2] if len(sys.argv) > 2 else "XAUUSD"
    m1 = load_histdata(sys.argv[1], symbol)
    Path("data").mkdir(exist_ok=True)
    m1.to_parquet(f"data/{symbol.lower()}_m1.parquet")
    print(len(m1), m1.index.min(), m1.index.max())
