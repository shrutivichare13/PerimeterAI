"""AI Security Analyst: builds a compact evidence context and asks Ollama."""
import db

SYSTEM = (
    "You are PerimeterAI, a drone security analyst assistant. Answer ONLY from the evidence "
    "provided. Cite timestamps (seconds into the mission). If the evidence does not contain "
    "the answer, say so. Be concise and separate facts from inference."
)


def build_context(mission_id, max_events=40, max_frames=12):
    m = db.query("SELECT * FROM missions WHERE id=?", (mission_id,))[0]
    tel = db.query(
        "SELECT COUNT(*) n, MAX(speed) vmax, MAX(altitude) amax, MIN(battery) bmin, "
        "MIN(t_sec) t0, MAX(t_sec) t1 FROM telemetry WHERE mission_id=?", (mission_id,))[0]
    events = db.query(
        "SELECT t_sec, source, kind, severity, description FROM events "
        "WHERE mission_id=? ORDER BY t_sec LIMIT ?", (mission_id, max_events))
    frames = db.query(
        "SELECT t_sec, description, detections FROM frames WHERE mission_id=? "
        "ORDER BY t_sec LIMIT ?", (mission_id, max_frames))
    lines = [f"MISSION: {m['name']}",
             f"TELEMETRY: {tel['n']} samples, t={tel['t0']}..{tel['t1']}s, max speed={tel['vmax']}, "
             f"max altitude={tel['amax']}, min battery={tel['bmin']}", "EVENTS:"]
    lines += [f"  t={e['t_sec']:.0f}s [{e['severity']}] ({e['source']}/{e['kind']}) {e['description']}" for e in events]
    lines.append("VISUAL OBSERVATIONS:")
    lines += [f"  t={f['t_sec']:.0f}s objects={f['detections']} :: {f['description']}" for f in frames]
    return "\n".join(lines)


def ask(question, mission_id, model="qwen2.5vl:3b"):
    import ollama
    ctx = build_context(mission_id)
    r = ollama.chat(model=model, messages=[
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"EVIDENCE:\n{ctx}\n\nQUESTION: {question}"},
    ])
    return r["message"]["content"]
