"""Glue: run telemetry and video analysis, store events, correlate the two."""
import json
import os

import db
import telemetry as tl
import vision


def import_telemetry(mission_id, file):
    df = tl.parse_csv(file)
    for r in df.itertuples():
        db.execute(
            "INSERT INTO telemetry (mission_id, ts, t_sec, drone_id, lat, lon, altitude, speed, battery) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (mission_id, r.ts, r.t_sec, r.drone_id,
             None if r.lat != r.lat else r.lat, None if r.lon != r.lon else r.lon,
             None if r.altitude != r.altitude else r.altitude,
             None if r.speed != r.speed else r.speed,
             None if r.battery != r.battery else r.battery),
        )
    anomalies = tl.detect_anomalies(df)
    for a in anomalies:
        db.add_event(mission_id, a["t_sec"], "telemetry", a["kind"], a["severity"], a["description"],
                     json.dumps({"rule": a["kind"]}))
    return len(df), len(anomalies)


def analyze_video(mission_id, video_path, every_sec=5.0, max_frames=8,
                  use_vlm=True, use_yolo=False, model=vision.VL_MODEL, progress=None):
    name = os.path.basename(video_path)
    out_dir = os.path.join("data", "frames", f"mission_{mission_id}", os.path.splitext(name)[0])
    frames = vision.extract_frames(video_path, out_dir, every_sec, max_frames)
    for i, (t, path) in enumerate(frames):
        det = vision.detect_objects(path) if use_yolo else {}
        desc = ""
        if use_vlm:
            try:
                desc = vision.describe_frame(path, model)
            except Exception as e:
                desc = f"(vision model unavailable: {e})"
        db.execute(
            "INSERT INTO frames (mission_id, video_name, t_sec, path, description, detections) "
            "VALUES (?,?,?,?,?,?)", (mission_id, name, t, path, desc, json.dumps(det)))

        tel = db.nearest_telemetry(mission_id, t)
        evidence = json.dumps({"frame": path, "detections": det, "telemetry": tel})
        if vision.is_suspicious(desc):
            sev = "high" if tel and tel.get("battery") is not None and tel["battery"] < 20 else "medium"
            db.add_event(mission_id, t, "video", "suspicious_activity", sev, desc.split("SUSPICIOUS")[0].strip(), evidence)
        if det.get("person", 0) >= 3:
            db.add_event(mission_id, t, "video", "crowd", "low", f"{det['person']} people detected", evidence)
        if progress:
            progress((i + 1) / len(frames))
    return len(frames)
