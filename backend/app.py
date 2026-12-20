"""Kintore: a free, private gym tracker. Routines, workouts, PRs, graphs, body measurements and photos.

Runs next to Yotei on the same server. Finishing a workout ticks that day's gym session in Yotei.
"""
import csv
import io
import json
import os
import secrets
import subprocess
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, redirect, request, send_from_directory, session

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import db  # noqa: E402  (needs the .env loaded first)
import hevy  # noqa: E402
import seed  # noqa: E402

LONDON = ZoneInfo("Europe/London")
FRONTEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend")
SET_TYPES = {"normal", "warmup", "drop", "failure"}
KINDS = {"weight", "bodyweight", "assisted", "duration", "distance"}
MEASURES = ["weight_kg", "body_fat", "waist_cm", "chest_cm", "arm_cm", "thigh_cm", "neck_cm", "hips_cm"]
DEFAULTS = {
    "bar_kg": "20",
    "plates": "25,20,15,10,5,2.5,1.25",
    "default_rest": "90",
    "yotei_url": "",
    "hub_url": "",
}

app = Flask(__name__, static_folder=FRONTEND, static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
app.teardown_appcontext(db.close_db)
db.init_db()

import mimetypes  # noqa: E402  Windows sometimes has these wrong in the registry
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/manifest+json", ".webmanifest")


def _secret_key():
    conn = db.connect()
    row = conn.execute("SELECT value FROM settings WHERE key = 'secret_key'").fetchone()
    if row:
        key = row[0]
    else:
        key = secrets.token_hex(32)
        conn.execute("INSERT INTO settings (key, value) VALUES ('secret_key', ?)", (key,))
        conn.commit()
    conn.close()
    return key


app.secret_key = _secret_key()
app.permanent_session_lifetime = timedelta(days=365)


def now_local():
    return datetime.now(LONDON).replace(tzinfo=None)


def body():
    return request.get_json(silent=True) or {}


def bad(msg, code=400):
    return jsonify({"error": msg}), code


def setting(key):
    row = db.get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row and row[0] is not None else DEFAULTS.get(key, "")


# ---------- Login (same idea as Yotei: one password, remembered for a year) ----------

PUBLIC_API = {"/api/login", "/api/health"}


@app.before_request
def require_login():
    password = os.getenv("KINTORE_PASSWORD", "")
    if not password or session.get("ok"):
        return None
    path = request.path
    if path.startswith("/api/") and path not in PUBLIC_API:
        return jsonify({"error": "Please log in"}), 401
    if path in ("/", "/index.html"):
        return redirect("/login" + (f"?{request.query_string.decode()}" if request.query_string else ""))
    return None


@app.get("/login")
def login_page():
    return app.send_static_file("login.html")


@app.post("/api/login")
def login():
    password = os.getenv("KINTORE_PASSWORD", "")
    if password and secrets.compare_digest(str(body().get("password", "")), password):
        session.permanent = True
        session["ok"] = True
        return jsonify({"ok": True})
    return bad("Wrong password", 401)


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


@app.get("/")
def index():
    return app.send_static_file("index.html")


# ---------- Exercises ----------

def _exercise_fields(data, partial=False):
    out = {}
    if "name" in data or not partial:
        name = (data.get("name") or "").strip()
        if not name or len(name) > 80:
            raise ValueError("name is required (80 characters at most)")
        out["name"] = name
    if "muscle" in data or not partial:
        out["muscle"] = data.get("muscle") if data.get("muscle") in seed.MUSCLES else "Other"
    if "equipment" in data or not partial:
        out["equipment"] = data.get("equipment") if data.get("equipment") in seed.EQUIPMENT else "Other"
    if "kind" in data or not partial:
        out["kind"] = data.get("kind") if data.get("kind") in KINDS else "weight"
    if "rest_sec" in data or not partial:
        try:
            out["rest_sec"] = max(0, min(900, int(data.get("rest_sec", setting("default_rest")))))
        except (TypeError, ValueError):
            raise ValueError("rest_sec must be a number of seconds")
    if "notes" in data:
        out["notes"] = (data.get("notes") or "").strip()[:500] or None
    return out


@app.get("/api/exercises")
def list_exercises():
    conn = db.get_db()
    rows = db.rows(conn.execute(
        "SELECT e.*, COUNT(DISTINCT s.workout_id) AS times, MAX(w.started_at) AS last_done "
        "FROM exercises e LEFT JOIN workout_sets s ON s.exercise_id = e.id LEFT JOIN workouts w ON w.id = s.workout_id "
        "GROUP BY e.id ORDER BY e.name COLLATE NOCASE"))
    return jsonify({"exercises": rows, "muscles": seed.MUSCLES, "equipment": seed.EQUIPMENT})


@app.post("/api/exercises")
def add_exercise():
    try:
        f = _exercise_fields(body())
    except ValueError as e:
        return bad(str(e))
    conn = db.get_db()
    if conn.execute("SELECT 1 FROM exercises WHERE name = ?", (f["name"],)).fetchone():
        return bad("There's already an exercise with that name")
    cur = conn.execute("INSERT INTO exercises (name, muscle, equipment, kind, rest_sec, notes, custom) VALUES (?, ?, ?, ?, ?, ?, 1)",
                       (f["name"], f["muscle"], f["equipment"], f["kind"], f["rest_sec"], f.get("notes")))
    conn.commit()
    return jsonify(dict(conn.execute("SELECT * FROM exercises WHERE id = ?", (cur.lastrowid,)).fetchone())), 201


@app.put("/api/exercises/<int:eid>")
def edit_exercise(eid):
    try:
        f = _exercise_fields(body(), partial=True)
    except ValueError as e:
        return bad(str(e))
    conn = db.get_db()
    if not conn.execute("SELECT 1 FROM exercises WHERE id = ?", (eid,)).fetchone():
        return bad("not found", 404)
    if "name" in f and conn.execute("SELECT 1 FROM exercises WHERE name = ? AND id != ?", (f["name"], eid)).fetchone():
        return bad("There's already an exercise with that name")
    if f:
        conn.execute(f"UPDATE exercises SET {', '.join(f'{k} = ?' for k in f)} WHERE id = ?", (*f.values(), eid))
        conn.commit()
    return jsonify(dict(conn.execute("SELECT * FROM exercises WHERE id = ?", (eid,)).fetchone()))


@app.delete("/api/exercises/<int:eid>")
def delete_exercise(eid):
    conn = db.get_db()
    if conn.execute("SELECT 1 FROM workout_sets WHERE exercise_id = ? LIMIT 1", (eid,)).fetchone():
        return bad("This exercise has history, so it can't be deleted. Rename it instead.")
    conn.execute("DELETE FROM routine_exercises WHERE exercise_id = ?", (eid,))
    conn.execute("DELETE FROM exercises WHERE id = ?", (eid,))
    conn.commit()
    return "", 204


# ---------- Records and maths ----------

def e1rm(weight, reps):
    """Estimated one-rep max (Epley). Only trusted up to 12 reps."""
    if not weight or not reps or reps < 1 or reps > 12:
        return None
    return round(weight if reps == 1 else weight * (1 + reps / 30), 1)


def working(sets):
    return [s for s in sets if s.get("set_type") != "warmup"]


def records(sets, kind):
    """The bests in a list of sets. Which ones count depends on the kind of exercise."""
    sets = working(sets)
    out = {}
    if kind in ("weight",):
        weights = [s["weight_kg"] for s in sets if s.get("weight_kg") and s.get("reps")]
        ones = [e1rm(s["weight_kg"], s["reps"]) for s in sets]
        vols = [s["weight_kg"] * s["reps"] for s in sets if s.get("weight_kg") and s.get("reps")]
        if weights:
            out["heaviest"] = max(weights)
        if any(ones):
            out["e1rm"] = max(o for o in ones if o)
        if vols:
            out["best_set_volume"] = round(max(vols), 1)
    if kind in ("bodyweight", "assisted", "weight"):
        reps = [s["reps"] for s in sets if s.get("reps")]
        if reps and kind != "weight":
            out["most_reps"] = max(reps)
        if kind == "bodyweight":
            added = [s["weight_kg"] for s in sets if s.get("weight_kg") and s.get("reps")]
            if added:
                out["heaviest"] = max(added)
    if kind == "duration":
        durs = [s["duration_sec"] for s in sets if s.get("duration_sec")]
        if durs:
            out["longest"] = max(durs)
    if kind == "distance":
        dists = [s["distance_km"] for s in sets if s.get("distance_km")]
        if dists:
            out["farthest"] = max(dists)
    return out


RECORD_NAMES = {"heaviest": "Heaviest weight", "e1rm": "Best estimated 1RM", "best_set_volume": "Best set volume (kg × reps)",
                "most_reps": "Most reps", "longest": "Longest", "farthest": "Farthest"}


def _sets_before(conn, eid, before):
    return db.rows(conn.execute(
        "SELECT s.* FROM workout_sets s JOIN workouts w ON w.id = s.workout_id WHERE s.exercise_id = ? AND w.started_at < ?",
        (eid, before)))


def _previous(conn, eids, before=None):
    """The sets from the last time each exercise was done, for the 'Previous' column."""
    out = {}
    for eid in eids:
        row = conn.execute(
            "SELECT w.id FROM workouts w JOIN workout_sets s ON s.workout_id = w.id WHERE s.exercise_id = ? "
            + ("AND w.started_at < ? " if before else "") + "ORDER BY w.started_at DESC LIMIT 1",
            (eid, before) if before else (eid,)).fetchone()
        if row:
            out[eid] = db.rows(conn.execute(
                "SELECT set_type, weight_kg, reps, rpe, distance_km, duration_sec FROM workout_sets "
                "WHERE workout_id = ? AND exercise_id = ? ORDER BY ex_position, set_index", (row[0], eid)))
        else:
            out[eid] = []
    return out


@app.get("/api/previous")
def previous():
    try:
        ids = [int(x) for x in request.args.get("ids", "").split(",") if x]
    except ValueError:
        return bad("ids must be numbers")
    return jsonify({str(k): v for k, v in _previous(db.get_db(), ids[:50]).items()})


# ---------- Routines ----------

def _routine(conn, rid):
    r = conn.execute("SELECT * FROM routines WHERE id = ?", (rid,)).fetchone()
    if not r:
        return None
    r = dict(r)
    r["exercises"] = db.rows(conn.execute(
        "SELECT re.*, e.name, e.muscle, e.equipment, e.kind, e.rest_sec AS default_rest FROM routine_exercises re "
        "JOIN exercises e ON e.id = re.exercise_id WHERE re.routine_id = ? ORDER BY re.position", (rid,)))
    last = conn.execute("SELECT MAX(started_at) FROM workouts WHERE routine_id = ?", (rid,)).fetchone()[0]
    r["last_done"] = last
    return r


@app.get("/api/routines")
def list_routines():
    conn = db.get_db()
    ids = [r[0] for r in conn.execute("SELECT id FROM routines ORDER BY position, id")]
    return jsonify([_routine(conn, i) for i in ids])


def _save_routine_exercises(conn, rid, items):
    conn.execute("DELETE FROM routine_exercises WHERE routine_id = ?", (rid,))
    for pos, it in enumerate(items):
        eid = it.get("exercise_id")
        if not conn.execute("SELECT 1 FROM exercises WHERE id = ?", (eid,)).fetchone():
            raise ValueError("unknown exercise")
        sets = max(1, min(20, int(it.get("sets") or 3)))
        rest = it.get("rest_sec")
        rest = max(0, min(900, int(rest))) if rest not in (None, "") else None
        reps = (str(it.get("reps") or "").strip()[:10]) or None
        conn.execute("INSERT INTO routine_exercises (routine_id, exercise_id, position, sets, reps, rest_sec, notes) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)", (rid, eid, pos, sets, reps, rest, (it.get("notes") or "").strip()[:300] or None))


@app.post("/api/routines")
def add_routine():
    data = body()
    name = (data.get("name") or "").strip()[:60]
    if not name:
        return bad("name is required")
    conn = db.get_db()
    pos = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM routines").fetchone()[0]
    rid = conn.execute("INSERT INTO routines (name, position, notes) VALUES (?, ?, ?)",
                       (name, pos, (data.get("notes") or "").strip()[:500] or None)).lastrowid
    try:
        _save_routine_exercises(conn, rid, data.get("exercises") or [])
    except (ValueError, TypeError) as e:
        conn.rollback()
        return bad(str(e))
    conn.commit()
    return jsonify(_routine(conn, rid)), 201


@app.put("/api/routines/<int:rid>")
def edit_routine(rid):
    data = body()
    conn = db.get_db()
    if not conn.execute("SELECT 1 FROM routines WHERE id = ?", (rid,)).fetchone():
        return bad("not found", 404)
    if "name" in data:
        name = (data.get("name") or "").strip()[:60]
        if not name:
            return bad("name is required")
        conn.execute("UPDATE routines SET name = ? WHERE id = ?", (name, rid))
    if "notes" in data:
        conn.execute("UPDATE routines SET notes = ? WHERE id = ?", ((data.get("notes") or "").strip()[:500] or None, rid))
    if "exercises" in data:
        try:
            _save_routine_exercises(conn, rid, data["exercises"] or [])
        except (ValueError, TypeError) as e:
            conn.rollback()
            return bad(str(e))
    conn.commit()
    return jsonify(_routine(conn, rid))


@app.delete("/api/routines/<int:rid>")
def delete_routine(rid):
    conn = db.get_db()
    conn.execute("DELETE FROM routines WHERE id = ?", (rid,))
    conn.commit()
    return "", 204


@app.post("/api/routines/order")
def order_routines():
    conn = db.get_db()
    for pos, rid in enumerate(body().get("ids") or []):
        conn.execute("UPDATE routines SET position = ? WHERE id = ?", (pos, rid))
    conn.commit()
    return jsonify({"ok": True})


def _blank_set():
    return {"set_type": "normal", "weight_kg": None, "reps": None, "rpe": None,
            "distance_km": None, "duration_sec": None, "done": False}


def _draft_exercise(ex, prev, sets=None, reps=None, rest=None, notes=None):
    n = sets or len(prev) or 3
    out_sets = []
    for i in range(n):
        s = _blank_set()
        if i < len(prev):
            s["set_type"] = prev[i]["set_type"] if prev[i]["set_type"] in SET_TYPES else "normal"
        out_sets.append(s)
    return {"exercise_id": ex["id"], "name": ex["name"], "kind": ex["kind"], "muscle": ex["muscle"],
            "rest_sec": rest if rest is not None else ex["rest_sec"], "target_reps": reps, "notes": notes,
            "previous": prev, "sets": out_sets}


@app.post("/api/routines/<int:rid>/start")
def start_routine(rid):
    """A new in-progress workout from a routine, with last time's numbers alongside."""
    conn = db.get_db()
    r = _routine(conn, rid)
    if not r:
        return bad("not found", 404)
    prev = _previous(conn, [e["exercise_id"] for e in r["exercises"]])
    exercises = []
    for e in r["exercises"]:
        ex = {"id": e["exercise_id"], "name": e["name"], "kind": e["kind"], "muscle": e["muscle"], "rest_sec": e["default_rest"]}
        exercises.append(_draft_exercise(ex, prev[e["exercise_id"]], e["sets"], e["reps"], e["rest_sec"], e["notes"]))
    draft = {"title": r["name"], "routine_id": rid, "started_at": now_local().strftime("%Y-%m-%dT%H:%M:%S"),
             "notes": "", "exercises": exercises}
    _put_draft(conn, draft)
    return jsonify(draft)


# ---------- The workout in progress (kept on the server so another device can carry on) ----------

def _put_draft(conn, draft):
    conn.execute("INSERT INTO settings (key, value) VALUES ('draft', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (json.dumps(draft),))
    conn.commit()


@app.get("/api/draft")
def get_draft():
    row = db.get_db().execute("SELECT value FROM settings WHERE key = 'draft'").fetchone()
    return jsonify(json.loads(row[0]) if row and row[0] else None)


@app.put("/api/draft")
def save_draft():
    data = body()
    if not isinstance(data.get("exercises"), list):
        return bad("exercises must be a list")
    _put_draft(db.get_db(), data)
    return jsonify({"ok": True})


@app.delete("/api/draft")
def discard_draft():
    conn = db.get_db()
    conn.execute("DELETE FROM settings WHERE key = 'draft'")
    conn.commit()
    return "", 204


# ---------- Workouts ----------

def _num(v, lo, hi, cast=float):
    if v in (None, ""):
        return None
    try:
        v = cast(v)
    except (TypeError, ValueError):
        raise ValueError("numbers only, please")
    if v < lo or v > hi:
        raise ValueError(f"{v} is out of range")
    return v


def _clean_time(text, fallback):
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(str(text)[:19], fmt).strftime("%Y-%m-%dT%H:%M")
        except (TypeError, ValueError):
            continue
    return fallback


def _write_sets(conn, wid, exercises, only_done=True):
    count = 0
    for pos, ex in enumerate(exercises):
        eid = ex.get("exercise_id")
        if not conn.execute("SELECT 1 FROM exercises WHERE id = ?", (eid,)).fetchone():
            raise ValueError("unknown exercise")
        idx = 0
        for s in ex.get("sets") or []:
            if only_done and not s.get("done"):
                continue
            row = (_num(s.get("weight_kg"), -500, 1000), _num(s.get("reps"), 0, 1000, int), _num(s.get("rpe"), 1, 10),
                   _num(s.get("distance_km"), 0, 1000), _num(s.get("duration_sec"), 0, 86400, int))
            if all(v in (None, 0) for v in row[1:]) and not row[0]:
                continue  # an empty set
            conn.execute(
                "INSERT INTO workout_sets (workout_id, exercise_id, ex_position, set_index, set_type, weight_kg, reps, rpe, "
                "distance_km, duration_sec, exercise_notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (wid, eid, pos, idx, s.get("set_type") if s.get("set_type") in SET_TYPES else "normal", *row,
                 ((ex.get("notes") or "").strip()[:500] or None) if idx == 0 else None))
            idx += 1
            count += 1
    return count


def _workout(conn, wid):
    w = conn.execute("SELECT * FROM workouts WHERE id = ?", (wid,)).fetchone()
    if not w:
        return None
    w = dict(w)
    sets = db.rows(conn.execute(
        "SELECT s.*, e.name, e.kind, e.muscle FROM workout_sets s JOIN exercises e ON e.id = s.exercise_id "
        "WHERE s.workout_id = ? ORDER BY s.ex_position, s.set_index", (wid,)))
    exercises = []
    for s in sets:
        if not exercises or exercises[-1]["ex_position"] != s["ex_position"]:
            exercises.append({"ex_position": s["ex_position"], "exercise_id": s["exercise_id"], "name": s["name"],
                              "kind": s["kind"], "muscle": s["muscle"], "notes": s["exercise_notes"], "sets": []})
        exercises[-1]["sets"].append({k: s[k] for k in ("set_type", "weight_kg", "reps", "rpe", "distance_km", "duration_sec")})
    w["exercises"] = exercises
    w.update(_summary(w))
    return w


def _summary(w):
    try:
        mins = int((datetime.fromisoformat(w["ended_at"]) - datetime.fromisoformat(w["started_at"])).total_seconds() // 60)
    except ValueError:
        mins = 0
    vol = sum((s["weight_kg"] or 0) * (s["reps"] or 0) for e in w["exercises"] for s in working(e["sets"])
              if e["kind"] == "weight")
    return {"duration_min": max(mins, 0), "volume_kg": round(vol), "set_count": sum(len(working(e["sets"])) for e in w["exercises"])}


def _prs(conn, w):
    """Which records this workout beat (it has to beat an earlier best, so first-ever sets don't count)."""
    out = []
    for e in w["exercises"]:
        before = records(_sets_before(conn, e["exercise_id"], w["started_at"]), e["kind"])
        now = records(e["sets"], e["kind"])
        for k, v in now.items():
            if k in before and v > before[k]:
                out.append({"exercise": e["name"], "record": RECORD_NAMES[k], "key": k, "value": v, "previous": before[k]})
    return out


def _tell_yotei(w):
    url, token = os.getenv("YOTEI_URL", "").rstrip("/"), os.getenv("YOTEI_TOKEN", "")
    if not url or not token:
        return "off"
    try:
        r = requests.post(f"{url}/api/kintore/workout", timeout=5, headers={"Authorization": f"Bearer {token}"},
                          json={"date": w["started_at"][:10], "title": w["title"],
                                "start": w["started_at"][11:16], "end": w["ended_at"][11:16]})
        return "ticked" if r.ok else "failed"
    except requests.RequestException:
        return "failed"


@app.post("/api/workouts")
def finish_workout():
    """Save the workout in progress. Only ticked sets are kept."""
    data = body()
    conn = db.get_db()
    now = now_local().strftime("%Y-%m-%dT%H:%M")
    title = (data.get("title") or "Workout").strip()[:60] or "Workout"
    started = _clean_time(data.get("started_at"), now)
    ended = _clean_time(data.get("ended_at"), now)
    if ended < started:
        ended = started
    routine_id = data.get("routine_id")
    if routine_id and not conn.execute("SELECT 1 FROM routines WHERE id = ?", (routine_id,)).fetchone():
        routine_id = None
    wid = conn.execute("INSERT INTO workouts (title, routine_id, started_at, ended_at, notes) VALUES (?, ?, ?, ?, ?)",
                       (title, routine_id, started, ended, (data.get("notes") or "").strip()[:1000] or None)).lastrowid
    try:
        n = _write_sets(conn, wid, data.get("exercises") or [])
    except (ValueError, TypeError) as e:
        conn.rollback()
        return bad(str(e))
    if not n:
        conn.rollback()
        return bad("Tick at least one set before finishing.")
    if routine_id and data.get("update_routine"):
        items = [{"exercise_id": e["exercise_id"], "sets": len([s for s in e.get("sets") or [] if s.get("done")]) or len(e.get("sets") or []),
                  "reps": e.get("target_reps"), "rest_sec": e.get("rest_sec"), "notes": e.get("notes")}
                 for e in data.get("exercises") or []]
        _save_routine_exercises(conn, routine_id, items)
    conn.execute("DELETE FROM settings WHERE key = 'draft'")
    conn.commit()
    w = _workout(conn, wid)
    w["prs"] = _prs(conn, w)
    w["yotei"] = _tell_yotei(w)
    return jsonify(w), 201


@app.get("/api/workouts")
def list_workouts():
    conn = db.get_db()
    try:
        limit = max(1, min(100, int(request.args.get("limit", 20))))
    except ValueError:
        limit = 20
    before = request.args.get("before") or "9999"
    ids = [r[0] for r in conn.execute("SELECT id FROM workouts WHERE started_at < ? ORDER BY started_at DESC LIMIT ?",
                                      (before, limit))]
    out = []
    for wid in ids:
        w = _workout(conn, wid)
        w["prs"] = len(_prs(conn, w))
        out.append(w)
    total = conn.execute("SELECT COUNT(*) FROM workouts").fetchone()[0]
    return jsonify({"workouts": out, "total": total})


@app.get("/api/workouts/<int:wid>")
def get_workout(wid):
    conn = db.get_db()
    w = _workout(conn, wid)
    if not w:
        return bad("not found", 404)
    w["prs"] = _prs(conn, w)
    return jsonify(w)


@app.put("/api/workouts/<int:wid>")
def edit_workout(wid):
    data = body()
    conn = db.get_db()
    w = conn.execute("SELECT * FROM workouts WHERE id = ?", (wid,)).fetchone()
    if not w:
        return bad("not found", 404)
    title = (data.get("title") or w["title"]).strip()[:60] or w["title"]
    started = _clean_time(data.get("started_at"), w["started_at"])
    ended = _clean_time(data.get("ended_at"), w["ended_at"])
    conn.execute("UPDATE workouts SET title = ?, started_at = ?, ended_at = ?, notes = ? WHERE id = ?",
                 (title, started, max(started, ended), (data.get("notes") if "notes" in data else w["notes"]) or None, wid))
    if "exercises" in data:
        conn.execute("DELETE FROM workout_sets WHERE workout_id = ?", (wid,))
        try:
            n = _write_sets(conn, wid, data["exercises"] or [], only_done=False)
        except (ValueError, TypeError) as e:
            conn.rollback()
            return bad(str(e))
        if not n:
            conn.rollback()
            return bad("A workout needs at least one set. Delete it instead?")
    conn.commit()
    return get_workout(wid)


@app.delete("/api/workouts/<int:wid>")
def delete_workout(wid):
    conn = db.get_db()
    conn.execute("DELETE FROM workouts WHERE id = ?", (wid,))
    conn.commit()
    return "", 204


@app.post("/api/workouts/<int:wid>/routine")
def routine_from_workout(wid):
    """Save a past workout's exercises as a routine (handy after importing from Hevy)."""
    conn = db.get_db()
    w = _workout(conn, wid)
    if not w:
        return bad("not found", 404)
    name = (body().get("name") or w["title"]).strip()[:60]
    pos = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM routines").fetchone()[0]
    rid = conn.execute("INSERT INTO routines (name, position) VALUES (?, ?)", (name, pos)).lastrowid
    _save_routine_exercises(conn, rid, [{"exercise_id": e["exercise_id"], "sets": len(working(e["sets"])) or len(e["sets"])}
                                        for e in w["exercises"]])
    conn.commit()
    return jsonify(_routine(conn, rid)), 201


# ---------- Exercise history, graphs and records ----------

@app.get("/api/exercises/<int:eid>/history")
def exercise_history(eid):
    conn = db.get_db()
    ex = conn.execute("SELECT * FROM exercises WHERE id = ?", (eid,)).fetchone()
    if not ex:
        return bad("not found", 404)
    ex = dict(ex)
    sets = db.rows(conn.execute(
        "SELECT s.*, w.started_at, w.title FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "WHERE s.exercise_id = ? ORDER BY w.started_at, s.set_index", (eid,)))
    sessions = []
    for s in sets:
        if not sessions or sessions[-1]["workout_id"] != s["workout_id"]:
            sessions.append({"workout_id": s["workout_id"], "date": s["started_at"][:10], "title": s["title"], "sets": []})
        sessions[-1]["sets"].append({k: s[k] for k in ("set_type", "weight_kg", "reps", "rpe", "distance_km", "duration_sec")})
    best_so_far = {}
    for sess in sessions:
        r = records(sess["sets"], ex["kind"])
        work = working(sess["sets"])
        sess.update(r)
        sess["volume"] = round(sum((x["weight_kg"] or 0) * (x["reps"] or 0) for x in work))
        sess["total_reps"] = sum(x["reps"] or 0 for x in work)
        sess["pr"] = [RECORD_NAMES[k] for k, v in r.items() if k in best_so_far and v > best_so_far[k]]
        for k, v in r.items():
            best_so_far[k] = max(best_so_far.get(k, v), v)
    recs = {}
    for k in best_so_far:
        when = next(s for s in sessions if s.get(k) == best_so_far[k])
        recs[k] = {"name": RECORD_NAMES[k], "value": best_so_far[k], "date": when["date"]}
    # Best weight for each rep count (Hevy's "set records")
    by_reps = {}
    for s in working(sets):
        if s["weight_kg"] and s["reps"] and s["reps"] <= 15:
            cur = by_reps.get(s["reps"])
            if not cur or s["weight_kg"] > cur["weight_kg"]:
                by_reps[s["reps"]] = {"reps": s["reps"], "weight_kg": s["weight_kg"], "date": s["started_at"][:10]}
    return jsonify({"exercise": ex, "sessions": sessions, "records": recs,
                    "rep_records": [by_reps[k] for k in sorted(by_reps)]})


@app.get("/api/stats")
def stats():
    conn = db.get_db()
    today = now_local().date()
    monday = today - timedelta(days=today.weekday())
    weeks = []
    for i in range(11, -1, -1):
        lo = monday - timedelta(weeks=i)
        hi = lo + timedelta(days=7)
        ws = [_workout(conn, r[0]) for r in conn.execute(
            "SELECT id FROM workouts WHERE started_at >= ? AND started_at < ?", (lo.isoformat(), hi.isoformat()))]
        weeks.append({"week": lo.isoformat(), "workouts": len(ws), "volume_kg": sum(w["volume_kg"] for w in ws),
                      "minutes": sum(w["duration_min"] for w in ws)})
    since = (today - timedelta(days=30)).isoformat()
    muscles = db.rows(conn.execute(
        "SELECT e.muscle, COUNT(*) AS sets FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "JOIN exercises e ON e.id = s.exercise_id WHERE w.started_at >= ? AND s.set_type != 'warmup' "
        "GROUP BY e.muscle ORDER BY sets DESC", (since,)))
    streak = 0
    for wk in reversed(weeks):
        if wk["workouts"]:
            streak += 1
        elif wk is weeks[-1]:
            continue  # this week isn't over yet
        else:
            break
    total = conn.execute("SELECT COUNT(*) FROM workouts").fetchone()[0]
    return jsonify({"weeks": weeks, "muscles_30d": muscles, "week_streak": streak, "total_workouts": total})


# ---------- Body: measurements and photos ----------

@app.get("/api/measurements")
def list_measurements():
    return jsonify(db.rows(db.get_db().execute("SELECT * FROM measurements ORDER BY date DESC, id DESC")))


def _measure_fields(data):
    out = {}
    try:
        datetime.strptime(str(data.get("date")), "%Y-%m-%d")
    except ValueError:
        raise ValueError("date must be YYYY-MM-DD")
    out["date"] = data["date"]
    for k in MEASURES:
        out[k] = _num(data.get(k), 0, 500)
    out["notes"] = (data.get("notes") or "").strip()[:300] or None
    if all(out[k] is None for k in MEASURES):
        raise ValueError("Fill in at least one measurement")
    return out


@app.post("/api/measurements")
def add_measurement():
    try:
        f = _measure_fields(body())
    except ValueError as e:
        return bad(str(e))
    conn = db.get_db()
    cur = conn.execute(f"INSERT INTO measurements ({', '.join(f)}) VALUES ({', '.join('?' * len(f))})", tuple(f.values()))
    conn.commit()
    return jsonify({"id": cur.lastrowid, **f}), 201


@app.put("/api/measurements/<int:mid>")
def edit_measurement(mid):
    try:
        f = _measure_fields(body())
    except ValueError as e:
        return bad(str(e))
    conn = db.get_db()
    conn.execute(f"UPDATE measurements SET {', '.join(f'{k} = ?' for k in f)} WHERE id = ?", (*f.values(), mid))
    conn.commit()
    return jsonify({"id": mid, **f})


@app.delete("/api/measurements/<int:mid>")
def delete_measurement(mid):
    conn = db.get_db()
    conn.execute("DELETE FROM measurements WHERE id = ?", (mid,))
    conn.commit()
    return "", 204


@app.get("/api/photos")
def list_photos():
    return jsonify(db.rows(db.get_db().execute("SELECT * FROM photos ORDER BY date DESC, id DESC")))


def _store_photo(data):
    """Save a photo, shrunk to 2000px and with its location and other details removed."""
    name = f"{uuid.uuid4().hex}.jpg"
    try:
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((2000, 2000))
        img.save(os.path.join(db.PHOTO_DIR, name), "JPEG", quality=85)
        return name
    except Exception:
        raise ValueError("Couldn't read that photo. Try a JPEG or PNG.")


@app.post("/api/photos")
def add_photo():
    f = request.files.get("photo")
    if not f:
        return bad("No photo sent")
    date = request.form.get("date") or now_local().date().isoformat()
    try:
        datetime.strptime(date, "%Y-%m-%d")
        name = _store_photo(f.read())
    except ValueError as e:
        return bad(str(e) if "photo" in str(e) else "date must be YYYY-MM-DD")
    pose = request.form.get("pose") if request.form.get("pose") in ("Front", "Side", "Back", "Other") else "Front"
    conn = db.get_db()
    cur = conn.execute("INSERT INTO photos (date, filename, pose, notes) VALUES (?, ?, ?, ?)",
                       (date, name, pose, (request.form.get("notes") or "").strip()[:300] or None))
    conn.commit()
    return jsonify({"id": cur.lastrowid, "date": date, "filename": name, "pose": pose}), 201


@app.get("/api/photos/<int:pid>/image")
def photo_image(pid):
    row = db.get_db().execute("SELECT filename FROM photos WHERE id = ?", (pid,)).fetchone()
    if not row:
        return bad("not found", 404)
    resp = send_from_directory(db.PHOTO_DIR, row[0], mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "private, max-age=31536000"
    return resp


@app.delete("/api/photos/<int:pid>")
def delete_photo(pid):
    conn = db.get_db()
    row = conn.execute("SELECT filename FROM photos WHERE id = ?", (pid,)).fetchone()
    if row:
        try:
            os.remove(os.path.join(db.PHOTO_DIR, row[0]))
        except OSError:
            pass
        conn.execute("DELETE FROM photos WHERE id = ?", (pid,))
        conn.commit()
    return "", 204


# ---------- Import and export ----------

@app.post("/api/import/hevy")
def import_hevy():
    f = request.files.get("file")
    if not f:
        return bad("No file sent")
    try:
        result = hevy.import_into(db.get_db(), f.read())
    except ValueError as e:
        return bad(str(e))
    return jsonify(result)


@app.get("/api/export.csv")
def export_csv():
    """Everything, in Hevy's format, so it can go back into Hevy or a spreadsheet."""
    conn = db.get_db()
    out = io.StringIO()
    wr = csv.writer(out)
    wr.writerow(["title", "start_time", "end_time", "description", "exercise_title", "superset_id", "exercise_notes",
                 "set_index", "set_type", "weight_kg", "reps", "distance_km", "duration_seconds", "rpe"])
    types = {"normal": "normal", "warmup": "warmup", "drop": "dropset", "failure": "failure"}
    for s in conn.execute(
            "SELECT w.title, w.started_at, w.ended_at, w.notes, e.name, s.* FROM workout_sets s "
            "JOIN workouts w ON w.id = s.workout_id JOIN exercises e ON e.id = s.exercise_id "
            "ORDER BY w.started_at, s.ex_position, s.set_index"):
        fmt = lambda t: datetime.fromisoformat(t).strftime("%d %b %Y, %H:%M")  # noqa: E731
        wr.writerow([s["title"], fmt(s["started_at"]), fmt(s["ended_at"]), s["notes"] or "", s["name"], "",
                     s["exercise_notes"] or "", s["set_index"], types.get(s["set_type"], "normal"),
                     s["weight_kg"] if s["weight_kg"] is not None else "", s["reps"] if s["reps"] is not None else "",
                     s["distance_km"] if s["distance_km"] is not None else "",
                     s["duration_sec"] if s["duration_sec"] is not None else "", s["rpe"] if s["rpe"] is not None else ""])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=kintore-{now_local().date()}.csv"})


# ---------- Settings ----------

@app.get("/api/settings")
def get_settings():
    out = {k: setting(k) for k in DEFAULTS}
    out["yotei_linked"] = bool(os.getenv("YOTEI_URL") and os.getenv("YOTEI_TOKEN"))
    try:
        out["version"] = subprocess.run(["git", "log", "-1", "--format=%h %cd", "--date=short"], capture_output=True,
                                        text=True, timeout=5, cwd=os.path.dirname(FRONTEND)).stdout.strip()
    except Exception:
        out["version"] = ""
    return jsonify(out)


@app.put("/api/settings")
def put_settings():
    data = body()
    conn = db.get_db()
    for k, v in data.items():
        if k not in DEFAULTS:
            continue
        v = str(v or "").strip()
        if k == "bar_kg":
            try:
                v = str(_num(v, 0, 100))
            except ValueError as e:
                return bad(str(e))
        if k == "plates":
            try:
                plates = sorted({float(p) for p in v.replace(" ", "").split(",") if p}, reverse=True)
            except ValueError:
                return bad("plates must be numbers separated by commas")
            v = ",".join(f"{p:g}" for p in plates)
        if k == "default_rest":
            try:
                v = str(int(_num(v, 0, 900, int)))
            except (ValueError, TypeError):
                return bad("default rest must be seconds")
        if k in ("yotei_url", "hub_url") and v and not v.startswith(("http://", "https://")):
            return bad(f"{k} must start with http:// or https://")
        conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, v))
    conn.commit()
    return get_settings()


@app.cli.command("seed")
def seed_command():
    """Add the starting exercises and the four routines (safe to run again)."""
    conn = db.connect()
    n = seed.seed(conn)
    conn.close()
    print(f"Added {n} exercises.")
