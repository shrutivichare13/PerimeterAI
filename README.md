# PerimeterAI (local, CPU-only)

## Setup (Windows 11)
1. Install Ollama from https://ollama.com, then:  `ollama pull qwen2.5vl:3b`
2. In this folder:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   streamlit run app.py
   ```
3. Optional YOLO: `pip install ultralytics`, tick "YOLO detection" in the Video tab.

## Test end to end
1. Create a mission -> Telemetry tab -> upload `data/sample_telemetry.csv` (expect 5-6 events/alerts).
2. Video tab -> upload an MP4 (start with a short clip, 8 frames).
3. Incident timeline -> each video event shows the frame + nearest telemetry sample.
4. AI analyst -> "What happened around 15 seconds?"

## Notes
- DB migration is automatic (`db.init_db()` adds missing columns such as `drone_id`).
- Video and telemetry are aligned by seconds from the start of each file; trim/offset
  one of them if they don't begin at the same moment.
- Thresholds live in `telemetry.RULES`.
