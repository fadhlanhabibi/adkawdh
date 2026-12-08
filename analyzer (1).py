"""Mesin analisis teknikal saham syariah IDX. Hanya edukasi, bukan saran investasi."""
import re
import numpy as np
import pandas as pd
import requests
import xml.etree.ElementTree as ET
from urllib.parse import quote

# Daftar CONTOH saham syariah likuid. WAJIB diverifikasi dengan Daftar Efek Syariah (DES) OJK
# terbaru (terbit tiap Mei & November) atau unggah daftar sendiri di aplikasi.
SYARIAH = {
    "TLKM": "Telkom Indonesia", "ASII": "Astra International", "UNVR": "Unilever Indonesia",
    "ICBP": "Indofood CBP", "INDF": "Indofood Sukses Makmur", "KLBF": "Kalbe Farma",
    "ANTM": "Aneka Tambang", "ADRO": "Adaro Energy", "PTBA": "Bukit Asam",
    "MDKA": "Merdeka Copper Gold", "INCO": "Vale Indonesia", "CPIN": "Charoen Pokphand",
    "JPFA": "Japfa Comfeed", "ACES": "Aspirasi Hidup Indonesia", "MAPI": "Mitra Adiperkasa",
    "ERAA": "Erajaya Swasembada", "EXCL": "XL Axiata", "ISAT": "Indosat Ooredoo",
    "TOWR": "Sarana Menara", "MIKA": "Mitra Keluarga", "SIDO": "Sido Muncul",
    "SMGR": "Semen Indonesia", "INTP": "Indocement", "UNTR": "United Tractors",
    "ITMG": "Indo Tambangraya", "AKRA": "AKR Corporindo", "BRIS": "Bank Syariah Indonesia",
    "PGAS": "Perusahaan Gas Negara", "MEDC": "Medco Energi", "HRUM": "Harum Energy",
    "MYOR": "Mayora Indah", "CTRA": "Ciputra Development", "BSDE": "Bumi Serpong Damai",
    "PWON": "Pakuwon Jati", "JSMR": "Jasa Marga", "AMRT": "Sumber Alfaria Trijaya",
    "MTEL": "Dayamitra Telekomunikasi", "TINS": "Timah", "INKP": "Indah Kiat Pulp",
    "TKIM": "Pabrik Kertas Tjiwi Kimia", "MAPA": "MAP Aktif Adiperkasa",
}


def load_universe(text=None):
    """Daftar saham yang boleh dianalisis (filter syariah). text = isi file unggahan (opsional)."""
    if not text:
        return dict(SYARIAH)
    codes = [c for c in re.split(r"[\s,;]+", text.upper()) if c]
    codes = [c.replace(".JK", "") for c in codes if re.fullmatch(r"[A-Z]{4}(\.JK)?", c)]
    return {c: SYARIAH.get(c, c) for c in dict.fromkeys(codes)} or dict(SYARIAH)


# ---------- Data online ----------
def fetch_daily(code, period="1y"):
    import yfinance as yf
    df = yf.Ticker(code + ".JK").history(period=period, interval="1d", auto_adjust=False)
    df = df.dropna(subset=["Close"])
    df = df[df.Volume > 0]
    if df.empty:
        raise ValueError(f"Data {code} tidak tersedia (cek koneksi / kode saham).")
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_intraday(code, interval="15m", period="5d"):
    import yfinance as yf
    df = yf.Ticker(code + ".JK").history(period=period, interval=interval, auto_adjust=False)
    if df.empty:
        raise ValueError("Data intraday tidak tersedia (pasar tutup / koneksi).")
    idx = df.index
    df.index = idx.tz_convert("Asia/Jakarta") if idx.tz else idx.tz_localize("UTC").tz_convert("Asia/Jakarta")
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_info(code):
    import yfinance as yf
    try:
        i = yf.Ticker(code + ".JK").info
    except Exception:
        return {}
    keys = {"trailingPE": "PER", "priceToBook": "PBV", "dividendYield": "Dividend yield",
            "marketCap": "Market cap", "sector": "Sektor", "fiftyTwoWeekHigh": "High 52 mgg",
            "fiftyTwoWeekLow": "Low 52 mgg"}
    return {v: i.get(k) for k, v in keys.items() if i.get(k) is not None}


POS = ["naik", "laba", "untung", "dividen", "rekor", "melonjak", "menguat", "tumbuh", "akuisisi",
       "kontrak", "ekspansi", "buyback", "upgrade", "positif", "cetak"]
NEG = ["turun", "rugi", "anjlok", "melemah", "koreksi", "suspensi", "gugatan", "denda", "downgrade",
       "negatif", "utang", "gagal bayar", "pailit", "pkpu", "merosot", "jatuh"]


def get_news(code, name, n=10):
    q = quote(f"{name} saham {code} when:14d")
    url = f"https://news.google.com/rss/search?q={q}&hl=id&gl=ID&ceid=ID:id"
    r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        t = (it.findtext("title") or "").strip()
        low = t.lower()
        s = sum(w in low for w in POS) - sum(w in low for w in NEG)
        out.append(dict(judul=t, link=it.findtext("link"), sumber=it.findtext("source") or "",
                        tanggal=(it.findtext("pubDate") or "")[:22], sentimen=int(np.sign(s))))
        if len(out) >= n:
            break
    return out


# ---------- Util harga IDX ----------
def tick(p):
    return 1 if p < 200 else 2 if p < 500 else 5 if p < 2000 else 10 if p < 5000 else 25


def rnd(p):
    t = tick(max(p, 1))
    return int(round(p / t) * t)


# ---------- Indikator ----------
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(c, n=14):
    d = c.diff()
    up, dn = d.clip(lower=0), -d.clip(upper=0)
    rs = up.ewm(alpha=1 / n, adjust=False).mean() / dn.ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + rs)


def atr(df, n=14):
    pc = df.Close.shift()
    tr = pd.concat([df.High - df.Low, (df.High - pc).abs(), (df.Low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def adx(df, n=14):
    up, dn = df.High.diff(), -df.Low.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    a = atr(df, n)
    pdi = 100 * pdm.ewm(alpha=1 / n, adjust=False).mean() / a
    mdi = 100 * mdm.ewm(alpha=1 / n, adjust=False).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), pdi, mdi


def add_indicators(df):
    d, c = df.copy(), df.Close
    for n in (20, 50, 200):
        d[f"SMA{n}"] = c.rolling(n).mean()
    d["EMA9"], d["EMA21"] = ema(c, 9), ema(c, 21)
    d["RSI"] = rsi(c)
    m = ema(c, 12) - ema(c, 26)
    d["MACD"], d["MACDs"] = m, ema(m, 9)
    d["MACDh"] = d.MACD - d.MACDs
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    d["BBm"], d["BBu"], d["BBl"] = mid, mid + 2 * sd, mid - 2 * sd
    ll, hh = d.Low.rolling(14).min(), d.High.rolling(14).max()
    d["K"] = 100 * (c - ll) / (hh - ll)
    d["D"] = d.K.rolling(3).mean()
    d["ATR"] = atr(d)
    d["ADX"], d["PDI"], d["MDI"] = adx(d)
    d["OBV"] = (np.sign(c.diff()).fillna(0) * d.Volume).cumsum()
    d["VolMA20"] = d.Volume.rolling(20).mean()
    return d


def _r(nama, nilai, sinyal, penjelasan, skor, maks):
    return dict(indikator=nama, nilai=nilai, sinyal=sinyal, penjelasan=penjelasan, skor=skor, maks=maks)


def _sig(s):
    return "Bullish" if s > 0 else "Bearish" if s < 0 else "Netral"


def f0(v):
    return f"{v:,.0f}"


def signals(d):
    """Daftar sinyal teknikal harian + penjelasan. skor positif = bullish."""
    x, p, c, R = d.iloc[-1], d.iloc[-2], d.Close.iloc[-1], []

    s = (1 if c > x.SMA20 else -1) + (1 if c > x.SMA50 else -1)
    R.append(_r("MA 20 & 50", f"Harga {f0(c)} | SMA20 {f0(x.SMA20)} | SMA50 {f0(x.SMA50)}", _sig(s),
                f"Harga {'di atas' if c > x.SMA20 else 'di bawah'} SMA20 dan {'di atas' if c > x.SMA50 else 'di bawah'} "
                "SMA50. Di atas rata-rata = tren naik jangka pendek-menengah; di bawah = tren turun.", s, 2))
    if pd.notna(x.SMA200):
        s = 1 if c > x.SMA200 else -1
        R.append(_r("MA 200", f"SMA200 {f0(x.SMA200)}", _sig(s),
                    f"Harga {'di atas' if s > 0 else 'di bawah'} SMA200: tren jangka panjang "
                    f"{'naik (sehat)' if s > 0 else 'turun (lemah)'}.", s, 1))
    s = 1 if x.EMA9 > x.EMA21 else -1
    cross = (d.EMA9 > d.EMA21).iloc[-4:].nunique() > 1
    R.append(_r("EMA 9 / 21", f"EMA9 {f0(x.EMA9)} | EMA21 {f0(x.EMA21)}", _sig(s),
                f"EMA9 {'di atas' if s > 0 else 'di bawah'} EMA21" + (" dan BARU SAJA berpotongan (cross) dalam 3 hari terakhir." if cross else ".")
                + " EMA cepat di atas EMA lambat = momentum naik.", s, 1))
    v = x.RSI
    s = 1.5 if v < 30 else -0.5 if v < 45 else 0 if v < 55 else 1 if v < 70 else -1
    R.append(_r("RSI 14", f"{v:.1f}", _sig(s),
                "RSI <30 = jenuh jual (peluang rebound); 30-45 momentum lemah; 45-55 netral; 55-70 momentum kuat; "
                ">70 = jenuh beli (rawan koreksi).", s, 1.5))
    h, hp = x.MACDh, p.MACDh
    s = 1.5 if h > 0 and h > hp else 0.5 if h > 0 else -0.5 if h > hp else -1.5
    R.append(_r("MACD (12,26,9)", f"MACD {x.MACD:.1f} | Signal {x.MACDs:.1f} | Hist {h:.1f}", _sig(s),
                f"Histogram {'positif' if h > 0 else 'negatif'} dan {'menguat' if h > hp else 'melemah'}. "
                "Positif & menguat = momentum naik akselerasi; negatif & melemah = tekanan jual menguat.", s, 1.5))
    pb = (c - x.BBl) / (x.BBu - x.BBl)
    s = 1 if pb < 0.05 else -1 if pb > 0.95 else 0
    R.append(_r("Bollinger (20,2)", f"%B {pb * 100:.0f}% | Bawah {f0(x.BBl)} | Atas {f0(x.BBu)}", _sig(s),
                "Harga menyentuh/menembus band bawah = potensi rebound; band atas = rawan jenuh beli. "
                "Di tengah band = tidak ada sinyal ekstrem.", s, 1))
    k, dd = x.K, x.D
    s = 1 if k < 20 and k > dd else -1 if k > 80 and k < dd else 0.5 if k > dd else -0.5
    R.append(_r("Stochastic (14,3)", f"%K {k:.0f} | %D {dd:.0f}", _sig(s),
                "%K <20 lalu naik memotong %D = sinyal beli; %K >80 lalu turun memotong %D = sinyal jual. "
                "Selain itu cukup lihat %K di atas/bawah %D.", s, 1))
    s = (1 if x.PDI > x.MDI else -1) if x.ADX > 25 else 0
    R.append(_r("ADX / DMI", f"ADX {x.ADX:.0f} | +DI {x.PDI:.0f} | -DI {x.MDI:.0f}", _sig(s),
                f"ADX {'>25: tren kuat' if x.ADX > 25 else '<=25: tren lemah/sideways'}; "
                "arah ditentukan +DI vs -DI. Saat sideways, sinyal tren kurang bisa diandalkan.", s, 1))
    s = 0.5 if x.OBV > d.OBV.iloc[-11] else -0.5
    R.append(_r("OBV", f"{x.OBV:,.0f}", _sig(s),
                f"OBV 10 hari terakhir {'naik' if s > 0 else 'turun'}: volume {'mendukung kenaikan (akumulasi)' if s > 0 else 'condong ke penjualan (distribusi)'}.",
                s, 0.5))
    vr = x.Volume / x.VolMA20 if x.VolMA20 else 1
    s = (1 if c > x.Open else -1) if vr > 1.5 else 0
    R.append(_r("Volume", f"{vr:.1f}x rata-rata 20 hari", _sig(s),
                "Volume >1.5x rata-rata menguatkan arah candle hari ini (hijau = akumulasi, merah = distribusi). "
                "Volume biasa = tidak ada konfirmasi.", s, 1))
    o, hi, lo = x.Open, x.High, x.Low
    body, rng = abs(c - o), hi - lo
    lower, upper = min(o, c) - lo, hi - max(o, c)
    if p.Close < p.Open and c > o and c >= p.Open and o <= p.Close:
        nm, s = "Bullish engulfing", 1
    elif p.Close > p.Open and c < o and c <= p.Open and o >= p.Close:
        nm, s = "Bearish engulfing", -1
    elif rng > 0 and lower >= 2 * body and upper <= body:
        nm, s = "Hammer", 0.5
    elif rng > 0 and upper >= 2 * body and lower <= body:
        nm, s = "Shooting star", -0.5
    elif rng > 0 and body <= 0.1 * rng:
        nm, s = "Doji (ragu-ragu)", 0
    else:
        nm, s = "Tidak ada pola khusus", 0
    R.append(_r("Pola candle", nm, _sig(s),
                "Engulfing = candle menelan candle sebelumnya (pembalikan kuat); hammer/shooting star = ekor panjang "
                "yang menandakan penolakan harga; doji = pasar ragu. Paling berguna di dekat support/resisten.", s, 1))
    return R


# ---------- Level harga ----------
def _thin(vals, gap):
    out = []
    for v in vals:
        if not out or abs(v - out[-1]) >= gap:
            out.append(v)
    return out


def pivots(h, l, c):
    p = (h + l + c) / 3
    return {"R2": p + (h - l), "R1": 2 * p - l, "Pivot": p, "S1": 2 * p - h, "S2": p - (h - l)}


def levels(d, look=60):
    r, last, a = d.tail(look), d.Close.iloc[-1], d.ATR.iloc[-1]
    h, l, sup, res = r.High.values, r.Low.values, [], []
    for i in range(2, len(r) - 2):
        if l[i] == l[i - 2:i + 3].min():
            sup.append(l[i])
        if h[i] == h[i - 2:i + 3].max():
            res.append(h[i])
    sup = _thin(sorted({rnd(v) for v in sup if v < last}, reverse=True), 0.5 * a)
    res = _thin(sorted({rnd(v) for v in res if v > last}), 0.5 * a)
    if not sup:
        sup = [rnd(min(r.Low.min(), last - a))]
    if not res:
        res = [rnd(max(r.High.max(), last + a))]
    while len(sup) < 2:
        sup.append(rnd(sup[-1] - a))
    while len(res) < 2:
        res.append(rnd(res[-1] + a))
    hi, lo = r.High.max(), r.Low.min()
    fib = {f"Fib {k}": rnd(hi - k * (hi - lo)) for k in (0.236, 0.382, 0.5, 0.618, 0.786)}
    pv = {k: rnd(v) for k, v in pivots(d.High.iloc[-2], d.Low.iloc[-2], d.Close.iloc[-2]).items()}
    return dict(support=sup[:3], resistance=res[:3], fib=fib, high=rnd(hi), low=rnd(lo), pivot=pv)


# ---------- Rencana trading (swing) & proyeksi ----------
def trade_plan(d, lv, decision):
    x = d.iloc[-1]
    last, a = x.Close, x.ATR
    s1, r1, r2 = lv["support"][0], lv["resistance"][0], lv["resistance"][1]
    bull = decision in ("BUY", "STRONG BUY")
    if bull:
        b_lo, b_hi = max(s1, last - 0.5 * a), last
    else:
        b_lo, b_hi = s1, min(last, s1 + 0.5 * a)
    sl = b_lo - 0.75 * a
    if decision in ("SELL", "STRONG SELL"):
        s_lo, s_hi = last, min(r1, last + 0.5 * a) if r1 > last else last + 0.5 * a
    else:
        s_lo, s_hi = max(r1 - 0.5 * a, last), r1
    mid = (b_lo + b_hi) / 2
    rr = (r1 - mid) / (mid - sl) if mid > sl else float("nan")
    entry = (b_lo + b_hi) / 2
    pct = lambda v: round((v / entry - 1) * 100, 1)
    return dict(buy=(rnd(b_lo), rnd(b_hi)), stop=rnd(sl), sell=(rnd(s_lo), rnd(s_hi)), tp1=rnd(s_hi), tp2=r2, rr=rr,
                entry=rnd(entry), tp1_pct=pct(rnd(s_hi)), tp2_pct=pct(r2), sl_pct=pct(rnd(sl)))


def project(d, pct, days=5):
    c = d.Close.tail(20).values
    slope = np.polyfit(np.arange(len(c)), c, 1)[0]
    a, last = d.ATR.iloc[-1], d.Close.iloc[-1]
    drift = 0.5 * slope + (pct / 100) * 0.2 * a
    start = pd.Timestamp(d.index[-1]).tz_localize(None).normalize() + pd.Timedelta(days=1)
    rows = []
    for h, dt in enumerate(pd.bdate_range(start, periods=days), 1):
        mid, sig = last + drift * h, 0.8 * a * np.sqrt(h)
        rows.append({"Tanggal": dt.date(), "Hari ke": h, "Proyeksi": rnd(mid),
                     "Batas bawah": rnd(max(mid - sig, 1)), "Batas atas": rnd(mid + sig)})
    return pd.DataFrame(rows)


def _decision(pct):
    return ("STRONG BUY" if pct >= 35 else "BUY" if pct >= 15 else
            "HOLD / TUNGGU" if pct > -15 else "SELL" if pct > -35 else "STRONG SELL")


def analyze(df):
    d = add_indicators(df)
    if len(d.dropna(subset=["SMA50", "ADX", "D"])) < 15:
        raise ValueError("Data terlalu pendek (minimal ~80 hari bursa).")
    rows = signals(d)
    pct = 100 * sum(r["skor"] for r in rows) / sum(r["maks"] for r in rows)
    dec = _decision(pct)
    lv = levels(d)
    return dict(d=d, rows=rows, pct=pct, decision=dec, lv=lv, plan=trade_plan(d, lv, dec), proj=project(d, pct))


# ---------- Day trading (intraday 15 menit) ----------
def day_trade(intra, daily_ind):
    i = intra.copy()
    i["Tgl"] = i.index.date
    i["EMA9"], i["EMA21"], i["RSI"] = ema(i.Close, 9), ema(i.Close, 21), rsi(i.Close)
    m = ema(i.Close, 12) - ema(i.Close, 26)
    i["MACDh"] = m - ema(m, 9)
    tp = (i.High + i.Low + i.Close) / 3
    i["VWAP"] = (tp * i.Volume).groupby(i.Tgl).cumsum() / i.Volume.groupby(i.Tgl).cumsum().replace(0, np.nan)
    today = i.Tgl.iloc[-1]
    t = i[i.Tgl == today]
    if len(t) < 3:
        raise ValueError("Data intraday hari ini belum cukup (tunggu beberapa candle).")
    x, c = t.iloc[-1], t.Close.iloc[-1]
    prior = daily_ind[daily_ind.index.date < today]
    pv = prior.iloc[-1] if len(prior) else daily_ind.iloc[-1]
    pvt = {k: rnd(v) for k, v in pivots(pv.High, pv.Low, pv.Close).items()}
    or_hi, or_lo = t.High.iloc[:2].max(), t.Low.iloc[:2].min()
    atr_d = daily_ind.ATR.iloc[-1]
    R = []

    def add(n, v, pen, s, mx):
        R.append(_r(n, v, _sig(s), pen, s, mx))
    s = 1.5 if c > x.VWAP else -1.5
    add("VWAP", f"Harga {f0(c)} | VWAP {f0(x.VWAP)}", "VWAP = harga rata-rata tertimbang volume hari ini. Di atas VWAP = pembeli dominan; di bawah = penjual dominan.", s, 1.5)
    s = 1 if x.EMA9 > x.EMA21 else -1
    add("EMA 9/21 (15m)", f"{f0(x.EMA9)} / {f0(x.EMA21)}", "EMA9 di atas EMA21 pada chart 15 menit = momentum intraday naik.", s, 1)
    v = x.RSI
    s = 1 if 50 <= v < 70 else -0.5 if v >= 70 else 0.5 if v < 30 else -1
    add("RSI 14 (15m)", f"{v:.1f}", "50-70 = momentum sehat; >70 jenuh beli (rawan ambil untung); <30 jenuh jual; 30-50 lemah.", s, 1)
    s = 1 if x.MACDh > 0 else -1
    add("MACD hist (15m)", f"{x.MACDh:.2f}", "Histogram positif = tekanan beli intraday; negatif = tekanan jual.", s, 1)
    s = 1 if c > or_hi else -1 if c < or_lo else 0
    add("Opening range 30 mnt", f"{f0(or_lo)} - {f0(or_hi)}", "Break di atas rentang 30 menit pertama = breakout naik; di bawahnya = breakdown; di dalam = belum ada arah.", s, 1)
    s = 0.5 if c > pvt["Pivot"] else -0.5
    add("Pivot harian", f"Pivot {f0(pvt['Pivot'])}", "Di atas pivot hari sebelumnya = bias naik; di bawah = bias turun.", s, 0.5)
    pct = 100 * sum(r["skor"] for r in R) / sum(r["maks"] for r in R)
    dec = "LONG / BUY" if pct >= 30 else "HINDARI / TUNGGU" if pct > -30 else "JANGAN MASUK (bearish)"
    ref = min(x.VWAP, x.EMA21, c)
    e_lo, e_hi = ref - 0.15 * atr_d, ref + 0.15 * atr_d
    ups = sorted(v for v in pvt.values() if v > e_hi)
    tp1 = ups[0] if ups else e_hi + 0.5 * atr_d
    tp2 = ups[1] if len(ups) > 1 else max(tp1 + 0.25 * atr_d, e_hi + atr_d)
    em = (e_lo + e_hi) / 2
    pc = lambda v: round((v / em - 1) * 100, 1)
    plan = dict(entry=(rnd(e_lo), rnd(e_hi)), tp1=rnd(tp1), tp2=rnd(tp2), stop=rnd(e_lo - 0.35 * atr_d),
                tp1_pct=pc(rnd(tp1)), tp2_pct=pc(rnd(tp2)), sl_pct=pc(rnd(e_lo - 0.35 * atr_d)))
    return dict(intra=i, today=today, rows=R, pct=pct, decision=dec, plan=plan, pivots=pvt,
                orange=(rnd(or_lo), rnd(or_hi)), last=c, vwap=x.VWAP)


def fair_value(code, last):
    """Harga wajar kasar: Graham Number = akar(22.5 x EPS x nilai buku per saham). Cadangan: target analis."""
    import yfinance as yf
    try:
        i = yf.Ticker(code + ".JK").info
    except Exception:
        return dict(wajar=None, metode="", selisih=None, target=None, catatan="Data fundamental gagal diambil")
    eps, bv, tgt = i.get("trailingEps"), i.get("bookValue"), i.get("targetMeanPrice")
    fin, cur = i.get("financialCurrency"), i.get("currency")
    out = dict(wajar=None, metode="", selisih=None, target=rnd(tgt) if tgt else None, catatan="")
    if fin and cur and fin != cur:
        out["catatan"] = f"Laporan keuangan dalam {fin}, Graham dilewati"
    elif eps and bv and eps > 0 and bv > 0:
        g = (22.5 * eps * bv) ** 0.5
        out.update(wajar=rnd(g), metode="Graham Number", selisih=(rnd(g) / last - 1) * 100)
        if not 0.25 <= g / last <= 4:
            out["catatan"] = "Hasil ekstrem, cek ulang data"
    else:
        out["catatan"] = "EPS/nilai buku negatif atau tidak tersedia"
    if out["wajar"] is None and tgt:
        out.update(wajar=rnd(tgt), metode="Target analis", selisih=(rnd(tgt) / last - 1) * 100)
    return out


def is_strong_up(r, min_score=25):
    """Filter momentum naik: skor tinggi + tren naik + belum jenuh beli + proyeksi 5 hari naik."""
    x = r["d"].iloc[-1]
    return bool(r["pct"] >= min_score and x.EMA9 > x.EMA21 and x.Close > x.SMA20 and x.MACDh > 0
                and 45 <= x.RSI < 70 and r["proj"]["Proyeksi"].iloc[-1] > x.Close)


def screen(codes, min_score=25, min_value=1e9):
    """Kembalikan (tabel kandidat naik diurutkan harga termurah, jumlah dianalisis, jumlah gagal)."""
    from concurrent.futures import ThreadPoolExecutor

    def one(c):
        try:
            r = analyze(fetch_daily(c, "1y"))
        except Exception:
            return "err", None
        d, x = r["d"], r["d"].iloc[-1]
        nilai = float((d.Close * d.Volume).tail(20).mean())
        if nilai < min_value or not is_strong_up(r, min_score):
            return "ok", None
        p, fv = r["plan"], fair_value(c, x.Close)
        wajar = f"{fv['wajar']:,} ({fv['selisih']:+.0f}%)" if fv.get("wajar") else "n/a"
        return "ok", {"Kode": c, "Harga": rnd(x.Close), "Skor %": round(r["pct"], 1),
                      "Zona beli": f"{p['buy'][0]:,}-{p['buy'][1]:,}",
                      "TP1": f"{p['tp1']:,} ({p['tp1_pct']:+.1f}%)", "TP2": f"{p['tp2']:,} ({p['tp2_pct']:+.1f}%)",
                      "Stop loss": f"{p['stop']:,} ({p['sl_pct']:+.1f}%)", "Harga wajar": wajar,
                      "Nilai transaksi/hari (Rp M)": round(nilai / 1e9, 1)}
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, codes))
    n_err = sum(1 for k, _ in res if k == "err")
    rows = [row for _, row in res if row]
    df = pd.DataFrame(rows).sort_values("Harga").reset_index(drop=True) if rows else pd.DataFrame()
    return df, len(res) - n_err, n_err
