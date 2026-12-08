"""Versi HP (tata letak ringkas). Deploy: file utama app_hp.py"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import analyzer as A

st.set_page_config(page_title="Analisis Saham Syariah IDX", layout="centered", initial_sidebar_state="collapsed")
st.title("📈 Analisis Saham Syariah IDX")

top_a, top_b = st.columns([3, 1])
if top_b.button("🔄 Refresh", use_container_width=True, type="primary"):
    st.cache_data.clear()
    st.rerun()
with st.expander("⚙️ Pengaturan & daftar saham"):
    up = st.file_uploader("Daftar saham syariah sendiri (.txt/.csv, opsional)", type=["txt", "csv"])
    period = st.selectbox("Rentang data harian", ["1y", "2y", "6mo"])
    st.caption("Filter: hanya saham pada daftar ini yang bisa dianalisis. Daftar bawaan hanya CONTOH; "
               "verifikasi dengan Daftar Efek Syariah (DES) OJK terbaru atau unggah daftar sendiri. "
               "Data Yahoo Finance, bisa tertunda ~10 menit.")
universe = A.load_universe(up.getvalue().decode("utf-8", "ignore") if up else None)
code = top_a.selectbox("Pilih saham", list(universe), format_func=lambda c: f"{c} - {universe[c]}",
                       label_visibility="collapsed")


@st.cache_data(ttl=300, show_spinner="Mengambil data harian...")
def get_daily(c, p):
    return A.fetch_daily(c, p)


@st.cache_data(ttl=60, show_spinner="Mengambil data intraday 15 menit...")
def get_intra(c):
    return A.fetch_intraday(c)


@st.cache_data(ttl=600, show_spinner="Mengambil berita...")
def get_news(c, n):
    return A.get_news(c, n)


@st.cache_data(ttl=3600)
def get_info(c):
    return A.fetch_info(c)


@st.cache_data(ttl=600, show_spinner="Menjalankan screener...")
def get_screen(codes, min_score, min_value):
    return A.screen(list(codes), min_score, min_value)


@st.cache_data(ttl=3600)
def get_fair(c, last):
    return A.fair_value(c, last)


def notify(dec):
    (st.success if "BUY" in dec or "LONG" in dec else st.error if "SELL" in dec or "JANGAN" in dec else st.warning)(dec)


def price_chart(d, lv, n=120):
    d = d.tail(n)
    f = make_subplots(rows=4, cols=1, shared_xaxes=True, row_heights=[.5, .12, .16, .22], vertical_spacing=.02)
    f.add_trace(go.Candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name="Harga"), 1, 1)
    for col, clr in [("SMA20", "orange"), ("SMA50", "royalblue"), ("BBu", "gray"), ("BBl", "gray")]:
        f.add_trace(go.Scatter(x=d.index, y=d[col], name=col, line=dict(width=1, color=clr)), 1, 1)
    for v in lv["support"][:2]:
        f.add_hline(y=v, line_dash="dot", line_color="green", row=1, col=1)
    for v in lv["resistance"][:2]:
        f.add_hline(y=v, line_dash="dot", line_color="red", row=1, col=1)
    f.add_trace(go.Bar(x=d.index, y=d.Volume, name="Volume"), 2, 1)
    f.add_trace(go.Scatter(x=d.index, y=d.RSI, name="RSI"), 3, 1)
    f.add_hline(y=70, line_dash="dash", line_color="red", row=3, col=1)
    f.add_hline(y=30, line_dash="dash", line_color="green", row=3, col=1)
    f.add_trace(go.Bar(x=d.index, y=d.MACDh, name="MACD hist"), 4, 1)
    f.add_trace(go.Scatter(x=d.index, y=d.MACD, name="MACD"), 4, 1)
    f.add_trace(go.Scatter(x=d.index, y=d.MACDs, name="Signal"), 4, 1)
    f.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    f.update_layout(height=560, xaxis_rangeslider_visible=False, margin=dict(l=5, r=5, t=5, b=5),
                    legend=dict(orientation="h"))
    return f


try:
    daily = get_daily(code, period)
    r = A.analyze(daily)
except Exception as e:
    st.error(f"Gagal mengambil/menganalisis data: {e}")
    st.stop()

d, lv, plan = r["d"], r["lv"], r["plan"]
last, prev = d.Close.iloc[-1], d.Close.iloc[-2]
st.caption(f"Data terakhir: {d.index[-1].date()} | Diambil ulang tiap menekan Refresh (cache 1-5 menit)")

t7, t1, t2, t3, t4, t5, t6 = st.tabs(["Kandidat naik", "Keputusan", "Chart", "Teknikal", "Day trade",
                                       "Proyeksi", "Berita"])

with t1:
    c1, c2, c3 = st.columns(3)
    c1.metric(f"{code} (Rp)", f"{last:,.0f}", f"{(last / prev - 1) * 100:+.2f}%")
    c2.metric("Skor teknikal", f"{r['pct']:+.0f}%")
    c3.metric("ATR 14 (volatilitas harian)", f"{d.ATR.iloc[-1]:,.0f}")
    notify(r["decision"])
    a, b = st.columns(2)
    a.markdown(f"**Zona BUY:** Rp {plan['buy'][0]:,} - {plan['buy'][1]:,} (acuan entry Rp {plan['entry']:,})  \n"
               f"**Stop loss:** Rp {plan['stop']:,} (**{plan['sl_pct']:+.1f}%**)")
    b.markdown(f"**Take profit 1:** Rp {plan['tp1']:,} (**{plan['tp1_pct']:+.1f}%**)  \n"
               f"**Take profit 2:** Rp {plan['tp2']:,} (**{plan['tp2_pct']:+.1f}%**)  \n"
               f"**Zona SELL:** Rp {plan['sell'][0]:,} - {plan['sell'][1]:,}  \n"
               f"**Risk/Reward (ke TP1):** {plan['rr']:.2f}")
    st.caption("Persen dihitung dari titik tengah zona BUY.")
    if r["decision"] in ("SELL", "STRONG SELL"):
        st.info("Sinyal bearish: zona BUY di atas hanya untuk menunggu pantulan ke support, bukan sinyal beli sekarang. "
                "Jika sudah punya, zona SELL adalah area keluar.")
    bull = sorted([x for x in r["rows"] if x["skor"] > 0], key=lambda x: -x["skor"])[:3]
    bear = sorted([x for x in r["rows"] if x["skor"] < 0], key=lambda x: x["skor"])[:3]
    a, b = st.columns(2)
    a.markdown("**Pendukung naik**\n" + ("\n".join(f"- {x['indikator']}: {x['nilai']}" for x in bull) or "- (tidak ada)"))
    b.markdown("**Pendukung turun**\n" + ("\n".join(f"- {x['indikator']}: {x['nilai']}" for x in bear) or "- (tidak ada)"))
    fv = get_fair(code, float(last))
    if fv.get("wajar"):
        st.metric(f"Harga wajar ({fv['metode']})", f"Rp {fv['wajar']:,}", f"{fv['selisih']:+.1f}% vs harga sekarang",
                  delta_color="off")
        st.caption("Plus = harga sekarang di bawah nilai wajar (diskon); minus = di atas (premium)."
                   + (f" ⚠️ {fv['catatan']}." if fv.get("catatan") else "")
                   + (f" Target analis: Rp {fv['target']:,}." if fv.get("target") and fv["metode"] != "Target analis" else ""))
    else:
        st.caption(f"Harga wajar tidak tersedia: {fv.get('catatan') or 'data kosong'}.")
    info = get_info(code)
    if info:
        with st.expander("Data fundamental singkat"):
            st.write(info)

with t2:
    st.plotly_chart(price_chart(d, lv), use_container_width=True)

with t3:
    st.dataframe(pd.DataFrame(r["rows"])[["indikator", "nilai", "sinyal", "skor", "penjelasan"]],
                 hide_index=True, use_container_width=True)
    st.markdown("**Support:** " + ", ".join(f"{v:,}" for v in lv["support"]) +
                "  \n**Resisten:** " + ", ".join(f"{v:,}" for v in lv["resistance"]) +
                f"  \n**High/Low 60 hari:** {lv['high']:,} / {lv['low']:,}")
    c1, c2 = st.columns(2)
    c1.write("Fibonacci (turun dari high 60 hari)")
    c1.dataframe(pd.Series(lv["fib"], name="Harga"), use_container_width=True)
    c2.write("Pivot (berdasarkan candle terakhir)")
    c2.dataframe(pd.Series(lv["pivot"], name="Harga"), use_container_width=True)
    st.caption("Skor total = jumlah skor tiap indikator dibagi skor maksimum. "
               ">=35% STRONG BUY, >=15% BUY, -15..15% HOLD, <=-15% SELL, <=-35% STRONG SELL. "
               "Zona harga memakai support/resisten terdekat dan ATR; harga dibulatkan ke fraksi harga IDX.")

with t4:
    try:
        x = A.day_trade(get_intra(code), d)
    except Exception as e:
        st.warning(f"Day trading tidak tersedia: {e}")
    else:
        p = x["plan"]
        st.subheader(f"Bias day trading ({x['today']}): ")
        notify(x["decision"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Harga", f"{x['last']:,.0f}")
        c2.metric("VWAP", f"{x['vwap']:,.0f}")
        c3.metric("Skor intraday", f"{x['pct']:+.0f}%")
        st.markdown(f"**Zona entry:** Rp {p['entry'][0]:,} - {p['entry'][1]:,}  \n"
                    f"**Take profit 1:** Rp {p['tp1']:,} (**{p['tp1_pct']:+.1f}%**)  \n"
                    f"**Take profit 2:** Rp {p['tp2']:,} (**{p['tp2_pct']:+.1f}%**)  \n"
                    f"**Stop loss:** Rp {p['stop']:,} (**{p['sl_pct']:+.1f}%**)  \n"
                    f"**Opening range 30 mnt:** {x['orange'][0]:,} - {x['orange'][1]:,}")
        if "BUY" not in x["decision"]:
            st.info("Bias belum mendukung long. Zona entry hanya untuk skenario jika harga kembali menguat di atas VWAP.")
        i = x["intra"].tail(52)
        f = go.Figure(go.Candlestick(x=i.index, open=i.Open, high=i.High, low=i.Low, close=i.Close, name="15m"))
        for col, clr in [("VWAP", "purple"), ("EMA9", "orange"), ("EMA21", "royalblue")]:
            f.add_trace(go.Scatter(x=i.index, y=i[col], name=col, line=dict(width=1, color=clr)))
        f.update_xaxes(type="category", showticklabels=False)
        f.update_layout(height=340, xaxis_rangeslider_visible=False, margin=dict(l=5, r=5, t=5, b=5),
                        legend=dict(orientation="h"))
        st.plotly_chart(f, use_container_width=True)
        st.dataframe(pd.DataFrame(x["rows"])[["indikator", "nilai", "sinyal", "skor", "penjelasan"]],
                     hide_index=True, use_container_width=True)
        st.write("Pivot hari sebelumnya:", x["pivots"])
        st.caption("Data intraday gratis tertunda ~10 menit; untuk eksekusi cepat pakai harga real-time di aplikasi sekuritas.")

with t5:
    pr = r["proj"]
    st.dataframe(pr, hide_index=True, use_container_width=True)
    h = d.Close.tail(30)
    f = go.Figure(go.Scatter(x=list(range(-len(h) + 1, 1)), y=h.values, name="Harga"))
    f.add_trace(go.Scatter(x=[0] + list(pr["Hari ke"]), y=[last] + list(pr["Proyeksi"]), name="Proyeksi"))
    f.add_trace(go.Scatter(x=list(pr["Hari ke"]), y=pr["Batas atas"], name="Atas", line=dict(dash="dot")))
    f.add_trace(go.Scatter(x=list(pr["Hari ke"]), y=pr["Batas bawah"], name="Bawah", line=dict(dash="dot")))
    f.update_layout(height=300, margin=dict(l=5, r=5, t=5, b=5), xaxis_title="Hari (0 = terakhir)")
    st.plotly_chart(f, use_container_width=True)
    st.caption("Proyeksi = tren regresi linear 20 hari (diredam) + bobot skor teknikal; rentang = +/-0.8 x ATR x akar(hari). "
               "Ini estimasi kasar, bukan prediksi pasti. Tidak memperhitungkan libur bursa, berita, atau auto reject.")

with t6:
    try:
        news = get_news(code, universe[code])
    except Exception as e:
        news = []
        st.warning(f"Berita gagal dimuat: {e}")
    if news:
        tot = sum(n["sentimen"] for n in news)
        st.write(f"Sentimen judul (kata kunci sederhana): **{'positif' if tot > 0 else 'negatif' if tot < 0 else 'netral'}** ({tot:+d})")
        for n in news:
            ic = {1: "🟢", -1: "🔴", 0: "⚪"}[n["sentimen"]]
            judul = n["judul"].replace("[", "(").replace("]", ")")
            if str(n["link"]).startswith("https://"):
                st.markdown(f"{ic} [{judul}]({n['link']})")
            else:
                st.markdown(f"{ic} {judul}")
            st.caption(f"{n['sumber']} {n['tanggal']}")
        st.caption("Sentimen otomatis hanya membaca kata kunci pada judul; baca beritanya sebelum mengambil keputusan.")

with t7:
    st.caption("Filter: skor teknikal tinggi, tren naik (EMA9 > EMA21, harga > SMA20, MACD positif), RSI 45-70 "
               "(belum jenuh beli), proyeksi 5 hari naik, dan cukup likuid. Hasil diurutkan dari harga TERMURAH ke termahal.")
    c1, c2 = st.columns(2)
    min_score = c1.slider("Skor teknikal minimum (%)", 15, 60, 25)
    min_val = c2.slider("Nilai transaksi min/hari (Rp miliar)", 0, 50, 1)
    if st.button("🔍 Cari kandidat naik", type="primary"):
        st.session_state["sc"] = get_screen(tuple(universe), min_score, min_val * 1e9)
    if "sc" in st.session_state:
        sc, n_ok, n_err = st.session_state["sc"]
        st.write(f"Dianalisis {n_ok} saham, lolos filter: **{len(sc)}**" + (f" ({n_err} gagal diambil)" if n_err else ""))
        if len(sc):
            st.dataframe(sc, hide_index=True, use_container_width=True)
            st.caption("TP/Stop loss: persen dari titik tengah zona beli. Harga wajar (Graham Number) hanya perkiraan kasar "
                       "dan tidak cocok untuk perusahaan rugi atau laporan dalam USD (ditandai n/a). "
                       "Ini filter momentum, belum teruji akurasinya, dan bukan jaminan naik.")
        else:
            st.info("Tidak ada saham yang lolos filter saat ini. Lebih baik tanpa sinyal daripada sinyal lemah.")

st.divider()
st.caption("⚠️ Alat edukasi, bukan saran investasi. Indikator teknikal tidak menjamin hasil; selalu gunakan stop loss dan "
           "atur ukuran posisi sesuai toleransi risiko.")
