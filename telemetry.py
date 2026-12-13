"""Telemetry CSV parsing + rule-based anomaly detection."""
import pandas as pd

RULES = {
    "max_speed": 15.0,        # m/s
    "max_altitude": 42.0,     # m
    "alt_jump": 10.0,         # m between consecutive samples
    "low_battery": 20.0,      # %
    "battery_drop": 20.0,     # % between consecutive samples
}

ALIASES = {
    "ts": ["timestamp", "time", "datetime", "ts"],
    "drone_id": ["drone id", "drone_id", "drone", "id"],
    "altitude": ["altitude", "alt", "height"],
    "speed": ["speed", "velocity"],
    "battery": ["battery", "batt", "battery_pct"],
    "lat": ["lat", "latitude"],
    "lon": ["lon", "lng", "longitude"],
}


def _num(series):
    """'30 m' / '95%' / '18 m/s' -> float."""
    return pd.to_numeric(series.astype(str).str.extract(r"(-?\d+\.?\d*)")[0], errors="coerce")


def parse_csv(file) -> pd.DataFrame:
    df = pd.read_csv(file)
    df.columns = [c.strip().lower() for c in df.columns]
    out = pd.DataFrame()
    for target, names in ALIASES.items():
        for n in names:
            if n in df.columns:
                out[target] = df[n]
                break
    if "drone_id" not in out:
        out["drone_id"] = "DRONE_01"
    for col in ("altitude", "speed", "battery", "lat", "lon"):
        out[col] = _num(out[col]) if col in out else float("nan")
    if "ts" not in out:
        out["ts"] = [str(i) for i in range(len(out))]
    out["ts"] = out["ts"].astype(str)
    parsed = pd.to_datetime(out["ts"], errors="coerce")
    if parsed.notna().all():
        out["t_sec"] = (parsed - parsed.iloc[0]).dt.total_seconds()
    else:
        out["t_sec"] = _num(out["ts"]).fillna(pd.Series(range(len(out)))).astype(float)
    return out


def detect_anomalies(df: pd.DataFrame, rules=RULES):
    ev = []
    prev = None
    for _, r in df.iterrows():
        t, d = float(r.t_sec), r.drone_id
        if pd.notna(r.speed) and r.speed > rules["max_speed"]:
            ev.append((t, "high_speed", "medium", f"{d} speed {r.speed:.0f} m/s exceeds {rules['max_speed']:.0f} m/s"))
        if pd.notna(r.altitude) and r.altitude > rules["max_altitude"]:
            ev.append((t, "high_altitude", "medium", f"{d} altitude {r.altitude:.0f} m exceeds {rules['max_altitude']:.0f} m"))
        if pd.notna(r.battery) and r.battery < rules["low_battery"]:
            sev = "high" if r.battery < 10 else "medium"
            ev.append((t, "low_battery", sev, f"{d} battery at {r.battery:.0f}%"))
        if prev is not None:
            if pd.notna(r.altitude) and pd.notna(prev.altitude) and abs(r.altitude - prev.altitude) > rules["alt_jump"]:
                ev.append((t, "altitude_jump", "low", f"{d} altitude changed {prev.altitude:.0f}->{r.altitude:.0f} m"))
            if pd.notna(r.battery) and pd.notna(prev.battery) and prev.battery - r.battery > rules["battery_drop"]:
                ev.append((t, "battery_drop", "high", f"{d} battery dropped {prev.battery:.0f}%->{r.battery:.0f}% in one sample"))
        prev = r
    return [dict(t_sec=t, kind=k, severity=s, description=d) for t, k, s, d in ev]
