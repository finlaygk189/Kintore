"""Import a Hevy workout export (Settings > Export & Import Data > Export Workouts in Hevy).

One row per set. The columns Hevy uses: title, start_time, end_time, description, exercise_title,
superset_id, exercise_notes, set_index, set_type, weight_kg (or weight_lbs), reps, distance_km
(or distance_miles), duration_seconds, rpe.
"""
import csv
import io
from datetime import datetime

import seed

DATE_FORMATS = ["%d %b %Y, %H:%M", "%d %B %Y, %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%b %d, %Y, %I:%M %p", "%d/%m/%Y %H:%M"]
SET_TYPES = {"normal": "normal", "warmup": "warmup", "warm_up": "warmup", "dropset": "drop", "drop": "drop",
             "failure": "failure"}
LB = 0.45359237
MILE = 1.609344


def parse_time(text):
    text = (text or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            continue
    try:  # ISO with a time zone
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def num(text):
    try:
        v = float(str(text).strip())
        return v
    except (TypeError, ValueError):
        return None


def read(data):
    """Turn the CSV into workouts: [{title, started_at, ended_at, notes, exercises: [{name, notes, sets}]}]."""
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    cols = {c.strip().lower() for c in (reader.fieldnames or [])}
    if not {"title", "start_time", "exercise_title"} <= cols:
        raise ValueError("That doesn't look like a Hevy workout export (no title, start_time and exercise_title columns).")
    workouts = {}
    for raw in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        start = parse_time(row.get("start_time"))
        if not start or not row.get("exercise_title"):
            continue
        key = (start, row.get("title") or "Workout")
        w = workouts.setdefault(key, {
            "title": row.get("title") or "Workout", "started_at": start,
            "ended_at": parse_time(row.get("end_time")) or start,
            "notes": row.get("description") or None, "exercises": []})
        name = row["exercise_title"]
        if not w["exercises"] or w["exercises"][-1]["name"] != name:
            w["exercises"].append({"name": name, "notes": row.get("exercise_notes") or None,
                                   "superset_raw": row.get("superset_id") or None, "sets": []})
        weight = num(row.get("weight_kg"))
        if weight is None and num(row.get("weight_lbs")) is not None:
            weight = round(num(row["weight_lbs"]) * LB, 2)
        dist = num(row.get("distance_km"))
        if dist is None and num(row.get("distance_miles")) is not None:
            dist = round(num(row["distance_miles"]) * MILE, 3)
        reps = num(row.get("reps"))
        dur = num(row.get("duration_seconds"))
        w["exercises"][-1]["sets"].append({
            "set_type": SET_TYPES.get(row.get("set_type", "normal").lower(), "normal"),
            "weight_kg": weight, "reps": int(reps) if reps is not None else None,
            "rpe": num(row.get("rpe")), "distance_km": dist,
            "duration_sec": int(dur) if dur is not None else None})
    return sorted(workouts.values(), key=lambda w: w["started_at"])


def import_into(conn, data, user_id=1):
    """Add workouts that aren't already there (same start time and title). Returns counts."""
    found = read(data)
    added = skipped = sets = 0
    new_exercises = set()
    for w in found:
        if conn.execute("SELECT 1 FROM workouts WHERE started_at = ? AND title = ? AND user_id = ?",
                        (w["started_at"], w["title"], user_id)).fetchone():
            skipped += 1
            continue
        wid = conn.execute("INSERT INTO workouts (title, started_at, ended_at, notes, source, user_id) VALUES (?, ?, ?, ?, 'hevy', ?)",
                           (w["title"], w["started_at"], w["ended_at"], w["notes"], user_id)).lastrowid
        letters = {}  # Hevy numbers supersets 0, 1, 2…; Kintore labels them A, B, C…
        for ex in w["exercises"]:
            if ex["superset_raw"] is not None and ex["superset_raw"] not in letters:
                letters[ex["superset_raw"]] = "ABCDEFGHIJ"[len(letters) % 10]
        for pos, ex in enumerate(w["exercises"]):
            row = conn.execute("SELECT id FROM exercises WHERE name = ?", (ex["name"],)).fetchone()
            if row:
                eid = row[0]
            else:
                muscle, equipment = seed.guess(ex["name"])
                kind = "distance" if any(s["distance_km"] for s in ex["sets"]) else (
                    "duration" if all(s["duration_sec"] and not s["reps"] for s in ex["sets"]) else (
                        "bodyweight" if all(not s["weight_kg"] for s in ex["sets"]) else "weight"))
                eid = conn.execute("INSERT INTO exercises (name, muscle, equipment, kind, custom) VALUES (?, ?, ?, ?, 1)",
                                   (ex["name"], muscle, equipment, kind)).lastrowid
                new_exercises.add(ex["name"])
            for i, s in enumerate(ex["sets"]):
                conn.execute(
                    "INSERT INTO workout_sets (workout_id, exercise_id, ex_position, set_index, set_type, weight_kg, reps, rpe, "
                    "distance_km, duration_sec, exercise_notes, superset) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (wid, eid, pos, i, s["set_type"], s["weight_kg"], s["reps"], s["rpe"], s["distance_km"],
                     s["duration_sec"], ex["notes"] if i == 0 else None, letters.get(ex["superset_raw"])))
                sets += 1
        added += 1
    conn.commit()
    return {"workouts": added, "skipped": skipped, "sets": sets, "new_exercises": sorted(new_exercises),
            "first": found[0]["started_at"][:10] if found else None, "last": found[-1]["started_at"][:10] if found else None}
