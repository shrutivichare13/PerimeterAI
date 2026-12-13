import io
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db, index, llm, pipeline, simulate, telemetry, vocab  # noqa: E402


@pytest.fixture
def mid(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    db.init_db()
    m = db.create_mission("test")
    simulate.load_demo(m)
    return m


def alerts(m):
    return db.query("SELECT * FROM alerts WHERE mission_id=?", (m,))


# ---------- parsing / normalisation ----------
def test_text_frame_parsed_into_structured_object():
    o = vocab.parse_text_frame("Blue Ford F150 truck entering at main gate")["objects"][0]
    assert (o["obj_type"], o["color"], o["make"], o["location"], o["activity"]) == \
        ("truck", "blue", "Ford F150", "gate", "entering")


def test_empty_frame_has_no_objects():
    assert vocab.parse_text_frame("Empty yard, no activity")["objects"] == []


def test_vlm_output_is_normalised():
    o = vocab.normalize_object({"type": "Pickup Truck", "color": "Navy Blue",
                                "location": "main gate", "activity": "driving", "count": "2"})
    assert (o["obj_type"], o["color"], o["location"], o["activity"], o["count"]) == \
        ("truck", "blue", "gate", "moving", 2)


def test_json_extracted_from_chatty_reply():
    assert llm.parse_json('Sure! {"a": 1} hope that helps') == {"a": 1}


# ---------- logging / index ----------
def test_truck_logged_correctly(mid):
    assert "Blue Ford F150 truck spotted at garage, 12:00." in index.logs(mid)


def test_show_all_truck_events(mid):
    rows = index.search(mid, obj_type="truck")
    assert len(rows) == 6 and {r["color"] for r in rows} == {"blue"}


def test_query_by_time_window(mid):
    rows = index.search(mid, clock_from="00:00:00", clock_to="00:02:00")
    assert rows and {r["obj_type"] for r in rows} == {"person"}


def test_query_by_object_and_place(mid):
    assert all(r["location"] == "garage" for r in index.search(mid, "truck", location="garage"))


def test_truck_entered_twice_is_remembered(mid):
    ev = db.query("SELECT * FROM events WHERE mission_id=? AND kind='repeat_vehicle'", (mid,))
    assert len(ev) == 1 and "2 times" in ev[0]["description"]


# ---------- alerts ----------
def test_alert_raised_at_midnight_for_loitering(mid):
    hit = [a for a in alerts(mid) if "loitering" in a["message"] and "00:01" in a["message"]]
    assert hit and hit[0]["severity"] == "high"


def test_fence_climb_is_perimeter_breach(mid):
    assert any(a["message"].startswith("[perimeter_breach]") and "00:05" in a["message"] for a in alerts(mid))


def test_daytime_vehicles_raise_no_alert(mid):
    assert not [a for a in alerts(mid) if "truck" in a["message"].lower() or "van" in a["message"].lower()]


def test_same_person_during_day_is_not_after_hours(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "d.db"))
    db.init_db()
    m = db.create_mission("day")
    pipeline.ingest_text_frames(m, [("13:00:00", "Person standing at main gate")])
    assert not [a for a in alerts(m)]


def test_low_battery_telemetry_alert_and_evidence(mid):
    assert any("low_battery" in a["message"] for a in alerts(mid))


# ---------- robustness ----------
def test_rerun_does_not_duplicate_index(mid):
    n = db.query("SELECT COUNT(*) n FROM objects WHERE mission_id=?", (mid,))[0]["n"]
    simulate.load_demo(mid)
    assert db.query("SELECT COUNT(*) n FROM objects WHERE mission_id=?", (mid,))[0]["n"] == n


def test_migration_adds_missing_drone_id(tmp_path, monkeypatch):
    path = str(tmp_path / "old.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE telemetry (id INTEGER PRIMARY KEY AUTOINCREMENT, mission_id INTEGER)")
    c.commit(); c.close()
    db.init_db()
    cols = {r["name"] for r in db.query("PRAGMA table_info(telemetry)")}
    assert {"drone_id", "location", "t_sec"} <= cols


def test_telemetry_csv_rules():
    csv = ("Timestamp,Drone ID,Altitude,Speed,Battery\n10:00:00,D1,30 m,5 m/s,95%\n"
           "10:00:15,D1,45 m,18 m/s,88%\n10:00:30,D1,40 m,7 m/s,15%\n")
    kinds = {a["kind"] for a in telemetry.detect_anomalies(telemetry.parse_csv(io.StringIO(csv)))}
    assert {"high_speed", "high_altitude", "low_battery", "battery_drop"} <= kinds
