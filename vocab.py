"""Canonical vocabulary + normalisers. Used for (a) cleaning VLM JSON output and
(b) parsing simulated text frames like 'Blue Ford F150 truck at gate'."""
import re

TYPES = {
    "person": ["person", "people", "man", "men", "woman", "women", "pedestrian", "guard",
              "intruder", "individual", "child", "figure"],
    "truck": ["truck", "pickup", "f150", "f-150", "lorry"],
    "van": ["van", "minivan"],
    "bus": ["bus"],
    "motorcycle": ["motorcycle", "motorbike", "scooter"],
    "bicycle": ["bicycle", "bike", "cyclist"],
    "car": ["car", "sedan", "suv", "taxi", "hatchback", "coupe", "vehicle", "cab"],
    "animal": ["dog", "cat", "animal", "deer"],
}
LOCATIONS = {
    "gate": ["gate", "entrance", "entry"],
    "garage": ["garage"],
    "driveway": ["driveway", "drive"],
    "parking": ["parking", "lot", "carpark"],
    "fence": ["fence", "perimeter", "wall"],
    "yard": ["yard", "lawn", "garden"],
    "building": ["building", "door", "house", "warehouse"],
    "road": ["road", "street", "crosswalk", "intersection"],
}
ACTIVITIES = {
    "climbing": ["climbing", "climb", "scaling"],
    "loitering": ["loitering", "lingering", "waiting", "lurking"],
    "entering": ["entering", "entered", "arriving", "arrives"],
    "exiting": ["exiting", "leaving", "departing", "exited"],
    "parked": ["parked", "stationary"],
    "running": ["running", "sprinting"],
    "walking": ["walking", "crossing", "strolling"],
    "standing": ["standing", "stopped"],
    "moving": ["moving", "driving", "passing"],
}
COLORS = ["blue", "red", "white", "black", "silver", "gray", "grey", "green", "yellow",
          "orange", "brown", "purple", "beige"]
BRANDS = ["ford", "toyota", "honda", "chevrolet", "tesla", "bmw", "nissan", "mercedes"]
NUMWORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10}


def tokens(s):
    return re.findall(r"[a-z0-9\-]+", str(s or "").lower())


def _match(tok, aliases):
    return tok in aliases or (tok.endswith("s") and tok[:-1] in aliases)


def _first(toks, table):
    """First vocabulary hit in reading order -> (key, token_index)."""
    for i, t in enumerate(toks):
        for key, aliases in table.items():
            if _match(t, aliases):
                return key, i
    return None, None


def canon_type(s):
    return _first(tokens(s), TYPES)[0] or "other"


def canon_location(s):
    return _first(tokens(s), LOCATIONS)[0] or "unknown"


def canon_activity(s):
    return _first(tokens(s), ACTIVITIES)[0] or "unknown"


def canon_color(s):
    for t in tokens(s):
        if t in COLORS:
            return "gray" if t == "grey" else t
    return "unknown"


def find_make(toks):
    brand = next((b for b in BRANDS if b in toks), None)
    f150 = any(t in ("f150", "f-150") for t in toks)
    if f150 and brand in (None, "ford"):
        return "Ford F150"
    return brand.title() if brand else ""


def _count(toks, idx):
    for t in toks[max(0, idx - 3):idx]:
        if t.isdigit() and 1 <= int(t) <= 200:
            return int(t)
        if t in NUMWORDS:
            return NUMWORDS[t]
    return 1


def normalize_object(d):
    """Clean one object dict returned by the VLM."""
    if not isinstance(d, dict):
        return None
    try:
        n = int(float(d.get("count") or 1))
    except Exception:
        n = 1
    make = str(d.get("make") or "").strip()
    if make.lower() in ("unknown", "none", "n/a", "null", "unclear"):
        make = ""
    return dict(obj_type=canon_type(d.get("type")), color=canon_color(d.get("color")),
                make=make, location=canon_location(d.get("location")),
                activity=canon_activity(d.get("activity")), count=max(1, min(n, 200)))


def parse_text_frame(text):
    """'Blue Ford F150 truck entering at main gate' -> structured objects."""
    default_loc, _ = _first(tokens(text), LOCATIONS)
    objs = []
    for seg in re.split(r",|;|\band\b|\bwhile\b|\bthen\b", text, flags=re.I):
        toks = tokens(seg)
        typ, idx = _first(toks, TYPES)
        if not typ:
            continue
        loc, _ = _first(toks, LOCATIONS)
        act, _ = _first(toks, ACTIVITIES)
        objs.append(dict(obj_type=typ, color=canon_color(seg), make=find_make(toks),
                         location=loc or default_loc or "unknown",
                         activity=act or "unknown", count=_count(toks, idx)))
    return {"scene": text, "objects": objs}
