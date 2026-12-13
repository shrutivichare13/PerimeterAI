"""Query layer over the frame/object index."""
import clocks
import db
import vocab


def search(mid, obj_type=None, color=None, location=None, activity=None,
           clock_from=None, clock_to=None, text=None):
    """Filter by object, colour, place, activity and/or wall-clock window."""
    start = db.start_of(mid)
    sql = ("SELECT o.*, f.path, f.description AS scene FROM objects o "
           "LEFT JOIN frames f ON f.id=o.frame_id WHERE o.mission_id=?")
    p = [mid]
    if obj_type:
        sql += " AND o.obj_type=?"; p.append(vocab.canon_type(obj_type))
    if color:
        sql += " AND o.color=?"; p.append(vocab.canon_color(color))
    if location:
        sql += " AND o.location=?"; p.append(vocab.canon_location(location))
    if activity:
        sql += " AND o.activity=?"; p.append(vocab.canon_activity(activity))
    if clock_from:
        sql += " AND o.t_sec>=?"; p.append(clocks.rel(start, clock_from))
    if clock_to:
        sql += " AND o.t_sec<=?"; p.append(clocks.rel(start, clock_to))
    if text:
        like = f"%{text}%"
        sql += (" AND (f.description LIKE ? OR o.obj_type LIKE ? OR o.color LIKE ? "
                "OR o.make LIKE ? OR o.location LIKE ?)")
        p += [like] * 5
    rows = db.query(sql + " ORDER BY o.t_sec", p)
    for r in rows:
        r["clock"] = clocks.clock_at(start, r["t_sec"])
    return rows


def logs(mid):
    """Human-readable log lines, e.g. 'Blue Ford F150 truck spotted at garage, 12:00.'"""
    rows = db.query("SELECT description FROM events WHERE mission_id=? AND kind='sighting' "
                    "ORDER BY t_sec", (mid,))
    return [r["description"] for r in rows]
