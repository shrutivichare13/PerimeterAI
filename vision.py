"""Frame extraction (OpenCV), optional YOLO detection, Qwen2.5-VL via Ollama."""
import json
import os
from functools import lru_cache

import cv2

VL_MODEL = "qwen2.5vl:3b"
PROMPT = (
    "You are a security analyst reviewing a drone camera frame. In at most 3 sentences "
    "describe: people (count, what they are doing), vehicles, and anything unusual "
    "(e.g. climbing fences, loitering, entering restricted areas, unattended objects). "
    "Be factual; do not guess. Finish with exactly one line: 'SUSPICIOUS: yes' or 'SUSPICIOUS: no'."
)


def extract_frames(video_path, out_dir, every_sec=5.0, max_frames=12):
    os.makedirs(out_dir, exist_ok=True)
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = max(int(fps * every_sec), 1)
    frames = []
    for idx in range(0, total, step):
        if len(frames) >= max_frames:
            break
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, img = cap.read()
        if not ok:
            break
        h, w = img.shape[:2]
        if w > 768:  # keep the 3B model fast on CPU
            img = cv2.resize(img, (768, int(h * 768 / w)))
        t = idx / fps
        path = os.path.join(out_dir, f"frame_{t:07.1f}s.jpg")
        cv2.imwrite(path, img)
        frames.append((t, path))
    cap.release()
    return frames


@lru_cache(maxsize=1)
def _yolo():
    from ultralytics import YOLO
    return YOLO("yolo11n.pt")


def detect_objects(path):
    """Return {'person': n, 'car': n, ...}; {} if ultralytics isn't installed."""
    try:
        res = _yolo()(path, verbose=False)[0]
    except Exception:
        return {}
    keep = {"person", "car", "truck", "bus", "motorcycle", "bicycle"}
    counts = {}
    for c in res.boxes.cls.tolist():
        name = res.names[int(c)]
        if name in keep:
            counts[name] = counts.get(name, 0) + 1
    return counts


def describe_frame(path, model=VL_MODEL):
    import ollama
    r = ollama.chat(model=model, messages=[{"role": "user", "content": PROMPT, "images": [path]}])
    return r["message"]["content"].strip()


def is_suspicious(text):
    return "suspicious: yes" in text.lower()


def dumps(d):
    return json.dumps(d)
