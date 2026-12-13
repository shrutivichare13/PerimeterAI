import json
import os

import pandas as pd
import streamlit as st

import analyst
import db
import pipeline
import vision

st.set_page_config(page_title="PerimeterAI", page_icon="🛰️", layout="wide")
db.init_db()
SEV = {"high": "🔴", "medium": "🟠", "low": "🟡"}

# ---------- sidebar ----------
st.sidebar.title("🛰️ PerimeterAI")
missions = db.query("SELECT * FROM missions ORDER BY id DESC")
with st.sidebar.expander("New mission", expanded=not missions):
    new_name = st.text_input("Mission name", "Perimeter patrol")
    if st.button("Create mission"):
        db.create_mission(new_name)
        st.rerun()
if not missions:
    st.info("Create a mission in the sidebar to begin.")
    st.stop()

mission = st.sidebar.selectbox("Mission", missions, format_func=lambda m: f"#{m['id']} {m['name']}")
mid = mission["id"]
model = st.sidebar.text_input("Ollama model", vision.VL_MODEL)
st.sidebar.caption("Run once:  ollama pull qwen2.5vl:3b")

tab_dash, tab_vid, tab_tel, tab_time, tab_ai = st.tabs(
    ["Dashboard", "Video analysis", "Telemetry", "Incident timeline", "AI analyst"])

# ---------- dashboard ----------
with tab_dash:
    ev = db.query("SELECT * FROM events WHERE mission_id=?", (mid,))
    al = db.query("SELECT * FROM alerts WHERE mission_id=? ORDER BY id DESC", (mid,))
    c = st.columns(4)
    c[0].metric("Events", len(ev))
    c[1].metric("Alerts", len(al))
    c[2].metric("High severity", sum(e["severity"] == "high" for e in ev))
    c[3].metric("Frames analysed", db.query("SELECT COUNT(*) n FROM frames WHERE mission_id=?", (mid,))[0]["n"])
    st.subheader("Alerts")
    sev_f = st.multiselect("Severity", ["high", "medium", "low"], ["high", "medium"])
    for a in al:
        if a["severity"] in sev_f:
            st.write(f"{SEV[a['severity']]} **{a['severity'].upper()}** — {a['message']}  \n:gray[{a['created_at']}]")

# ---------- video ----------
with tab_vid:
    up = st.file_uploader("Upload surveillance video", type=["mp4", "avi"])
    c1, c2, c3 = st.columns(3)
    every = c1.number_input("Sample every (s)", 1.0, 60.0, 5.0)
    maxf = c2.number_input("Max frames", 1, 60, 8)
    use_yolo = c3.checkbox("YOLO detection (needs ultralytics)")
    use_vlm = st.checkbox("Describe frames with local VLM", True)
    if up and st.button("Analyse video"):
        os.makedirs("data/uploads", exist_ok=True)
        path = os.path.join("data", "uploads", up.name)
        with open(path, "wb") as f:
            f.write(up.getbuffer())
        bar = st.progress(0.0, "Analysing frames (CPU: ~10-40 s per frame)...")
        n = pipeline.analyze_video(mid, path, every, int(maxf), use_vlm, use_yolo, model, bar.progress)
        st.success(f"Analysed {n} frames.")
    for f in db.query("SELECT * FROM frames WHERE mission_id=? ORDER BY t_sec", (mid,)):
        col1, col2 = st.columns([1, 2])
        if os.path.exists(f["path"]):
            col1.image(f["path"], caption=f"t={f['t_sec']:.0f}s")
        col2.write(f["description"] or "_no description_")
        col2.caption(f"Detections: {f['detections']}")

# ---------- telemetry ----------
with tab_tel:
    csv = st.file_uploader("Upload telemetry CSV", type=["csv"])
    if csv and st.button("Import telemetry"):
        n, a = pipeline.import_telemetry(mid, csv)
        st.success(f"Imported {n} rows, {a} anomalies flagged.")
    rows = db.query("SELECT * FROM telemetry WHERE mission_id=? ORDER BY t_sec", (mid,))
    if rows:
        df = pd.DataFrame(rows)
        st.line_chart(df.set_index("t_sec")[["altitude", "speed", "battery"]])
        st.dataframe(df, use_container_width=True)

# ---------- timeline ----------
with tab_time:
    for e in db.query("SELECT * FROM events WHERE mission_id=? ORDER BY t_sec", (mid,)):
        with st.expander(f"{SEV[e['severity']]} t={e['t_sec']:.0f}s · {e['source']} · {e['kind']}"):
            st.write(e["description"])
            try:
                evd = json.loads(e["evidence"] or "{}")
            except Exception:
                evd = {}
            if evd.get("frame") and os.path.exists(evd["frame"]):
                st.image(evd["frame"], width=360)
            if evd.get("telemetry"):
                st.caption("Nearest telemetry sample")
                st.json(evd["telemetry"])

# ---------- analyst ----------
with tab_ai:
    q = st.text_input("Ask about this mission", "Summarise the incidents and rank them by severity.")
    if st.button("Ask") and q:
        with st.spinner("Thinking locally..."):
            try:
                st.markdown(analyst.ask(q, mid, model))
            except Exception as e:
                st.error(f"Ollama error: {e}. Is `ollama serve` running and the model pulled?")
    with st.expander("Evidence sent to the model"):
        st.code(analyst.build_context(mid))
