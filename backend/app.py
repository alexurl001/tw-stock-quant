import os
from datetime import date, timedelta, datetime, timezone
from typing import Optional
import httpx
import pandas as pd
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("FINMIND_TOKEN", "").strip()
ORIGINS = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
app = FastAPI(title="TW Stock Quant API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS or ["*"], allow_credentials=False, allow_methods=["GET"], allow_headers=["*"])
BASE = "https://api.finmindtrade.com/api/v4/data"

async def finmind(dataset: str, start_date: str, data_id: Optional[str] = None, end_date: Optional[str] = None):
    params = {"dataset": dataset, "start_date": start_date}
    if data_id: params["data_id"] = data_id
    if end_date: params["end_date"] = end_date
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    async with httpx.AsyncClient(timeout=35) as client:
        r = await client.get(BASE, params=params, headers=headers)
        if r.status_code == 429: raise HTTPException(429, "FinMind API 請求頻率超限，請稍後再試")
        r.raise_for_status()
        obj = r.json()
    if "data" not in obj: raise HTTPException(502, f"FinMind 回應格式異常：{obj.get('msg','unknown')}")
    return pd.DataFrame(obj["data"])

def pct_rank(series):
    return series.rank(pct=True) * 100

def calc_b_score(df):
    """可計算的 B 技術面 MVP；使用調整後價格。"""
    if df.empty or len(df) < 60: return None
    close_col = "close" if "close" in df else "Close"
    d = df.copy()
    d[close_col] = pd.to_numeric(d[close_col], errors="coerce")
    d = d.dropna(subset=[close_col]).sort_values("date")
    c = d[close_col].astype(float)
    if len(c) < 60: return None
    ma20, ma60 = c.rolling(20).mean(), c.rolling(60).mean()
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - 100/(1+rs)
    last = float(c.iloc[-1]); m20=float(ma20.iloc[-1]); m60=float(ma60.iloc[-1])
    r=float(rsi.iloc[-1]) if pd.notna(rsi.iloc[-1]) else 50
    # 僅作初步可驗證技術分；其餘 B 子項待補齊，不偽稱完整 B 分數。
    trend = (25*(last>m20) + 25*(last>m60) + 25*(ma20.iloc[-1]>ma20.iloc[-6]) + 25*(ma60.iloc[-1]>ma60.iloc[-6]))
    momentum = 100 if 40<=r<70 else (70 if 30<=r<40 or 70<=r<80 else 40)
    score = 0.75*trend + 0.25*momentum
    return {"score": round(float(score),1), "close": round(last,2), "ma20": round(m20,2), "ma60": round(m60,2), "rsi14": round(r,1)}

@app.get("/api/health")
async def health():
    return {"ok": True, "finmind_configured": bool(TOKEN), "server_time": datetime.now(timezone.utc).isoformat(), "version":"0.1.0"}

@app.get("/api/scan")
async def scan():
    if not TOKEN:
        raise HTTPException(503, "後端尚未設定 FINMIND_TOKEN")
    today = date.today()
    start = (today - timedelta(days=150)).isoformat()
    # Universe request. Do not silently invent tickers.
    try:
        universe = await finmind("TaiwanStockInfo", start)
    except Exception as e:
        raise HTTPException(502, f"無法取得股票清單：{str(e)}")
    if universe.empty:
        return empty_result("資料供應商未回傳股票清單")
    # Filter common stocks / listed and OTC when exchange field is available.
    id_col = "stock_id" if "stock_id" in universe.columns else None
    if not id_col:
        return empty_result("股票清單欄位不符，需依目前 FinMind schema 更新 adapter")
    stocks = universe.drop_duplicates("stock_id")
    if "type" in stocks.columns:
        stocks = stocks[stocks["type"].astype(str).str.contains("股票|stock", case=False, na=False)]
    # Guard request budget; expand in later production deployment with queue/cache.
    stocks = stocks.head(40)
    candidates=[]
    for _, row in stocks.iterrows():
        code=str(row["stock_id"])
        name=str(row.get("stock_name", row.get("name", "")))
        try:
            prices=await finmind("TaiwanStockPriceAdj", start, code, today.isoformat())
            b=calc_b_score(prices)
            if b is None: continue
            candidates.append({"stock_id":code,"stock_name":name,"close":b["close"],"score":None,
                "completeness":round(100/6,1),"factors":{"B":b["score"],"M":None,"D":None,"E":None,"S":None,"R":None},
                "signal":"資料不足","as_of":str(prices["date"].max()) if "date" in prices else None,
                "source":"FinMind TaiwanStockPriceAdj","technical_detail":b})
        except Exception:
            continue
    # Six-factor score is intentionally withheld until required factor feeds and calculations exist.
    # A provisional B-only score must never be presented as a six-factor composite.
    return {"status":"已取得部分行情；六因子尚未完整","as_of":today.isoformat(),"universe_count":len(stocks),
        "regime":"尚未計算","rankings":{"short":[],"medium":[],"long":[],"watch":[]},"all_candidates":candidates,
        "note":"目前只計算 B 技術面初步分數；M/D/E/S/R 尚未接通或驗證，因此不產生綜合排名及買進訊號。請勿將 B 分數視為 V2.1 六因子總分。"}

def empty_result(note):
    return {"status":"資料不足","as_of":date.today().isoformat(),"universe_count":0,"regime":"未計算",
        "rankings":{"short":[],"medium":[],"long":[],"watch":[]},"all_candidates":[],"note":note}
