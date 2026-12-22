"""Kintore: a free, private gym tracker. Routines, workouts, PRs, graphs, body measurements and photos.

Runs next to Yotei on the same server. The owner logs in with the password in .env; mates join with an
invite link and get their own account. Workouts show in everyone's Social feed; body measurements and
photos never leave their owner's account. Finishing a workout as the owner ticks that day's gym session in Yotei.
"""
import csv
import io
import json
import os
import secrets
import subprocess
import threading
import time
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv
from flask import Flask, Response, g, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import db  # noqa: E402  (needs the .env loaded first)
import suite_sso  # noqa: E402
import hevy  # noqa: E402
import seed  # noqa: E402
import webpush  # noqa: E402

LONDON = ZoneInfo("Europe/London")
FRONTEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend")
SET_TYPES = {"normal", "warmup", "drop", "failure"}
KINDS = {"weight", "bodyweight", "assisted", "duration", "distance"}
MEASURES = ["weight_kg", "body_fat", "waist_cm", "chest_cm", "arm_cm", "thigh_cm", "neck_cm", "hips_cm"]
USER_DEFAULTS = {"bar_kg": "20", "plates": "25,20,15,10,5,2.5,1.25", "default_rest": "90"}
SERVER_DEFAULTS = {"yotei_url": "", "hub_url": ""}  # only the owner can change these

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
# Each app on the server keeps its login in its own cookie: cookies ignore the port, so with the default
# name ("session") logging into one app logged you out of the others.
app.config["SESSION_COOKIE_NAME"] = "kintore_session"


def now_local():
    return datetime.now(LONDON).replace(tzinfo=None)


def body():
    return request.get_json(silent=True) or {}


def bad(msg, code=400):
    return jsonify({"error": msg}), code


def me():
    return g.uid


def is_admin():
    return bool(g.get("admin"))


def user_setting(key, uid=None):
    row = db.get_db().execute("SELECT value FROM user_settings WHERE user_id = ? AND key = ?", (uid or me(), key)).fetchone()
    return row[0] if row and row[0] is not None else USER_DEFAULTS.get(key, "")


def put_user_setting(key, value, uid=None):
    db.get_db().execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
                        "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value", (uid or me(), key, value))


def server_setting(key):
    row = db.get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row and row[0] is not None else SERVER_DEFAULTS.get(key, "")


# ---------- Logging in ----------
# The owner (user 1) uses the password in .env, typed on its own. Everyone else types their username too.

PUBLIC_API = {"/api/login", "/api/health", "/api/join", "/api/invite-check", "/api/reset", "/api/reset-check"}


def _owner_password():
    return os.getenv("KINTORE_PASSWORD", "")


@app.before_request
def require_login():
    uid = session.get("uid")
    if uid == 1 and suite_sso.revoked(session):
        session.clear()  # "Sign out everywhere" was used
        uid = None
    if not uid and _owner_password() and suite_sso.owner_signed_in(request):  # already signed in to another of your apps
        session.permanent = True
        uid = session["uid"] = 1
        suite_sso.stamp(session)
    if not uid and session.get("ok"):  # logged in before accounts existed: that was the owner
        uid = session["uid"] = 1
    if not _owner_password() and not uid:
        uid = 1  # no password set (running on a PC to try it): everything is the owner's
    if uid:
        row = db.get_db().execute("SELECT id, is_admin FROM users WHERE id = ?", (uid,)).fetchone()
        if row:
            g.uid, g.admin = row["id"], bool(row["is_admin"])
            return None
        session.clear()  # the account was removed
    path = request.path
    if path.startswith("/api/") and path not in PUBLIC_API:
        return jsonify({"error": "Please log in"}), 401
    if path in ("/", "/index.html"):
        return redirect("/login" + (f"?{request.query_string.decode()}" if request.query_string else ""))
    return None


@app.get("/login")
def login_page():
    if session.get("uid") or (_owner_password() and suite_sso.owner_signed_in(request)):
        return redirect("/")
    return app.send_static_file("login.html")


@app.get("/join")
def join_page():
    return app.send_static_file("join.html")


@app.get("/reset")
def reset_page():
    return app.send_static_file("reset.html")


@app.post("/api/login")
def login():
    data = body()
    username = (data.get("username") or "").strip()
    password = str(data.get("password") or "")
    conn = db.get_db()
    owner = conn.execute("SELECT * FROM users WHERE id = 1").fetchone()
    uid = None
    if (not username or username.lower() == owner["username"].lower()) and _owner_password() \
            and secrets.compare_digest(password, _owner_password()):
        uid = 1
    elif username:
        row = conn.execute("SELECT * FROM users WHERE username = ? AND id != 1", (username,)).fetchone()
        if row and row["password_hash"] and check_password_hash(row["password_hash"], password):
            uid = row["id"]
    if not uid:
        time.sleep(0.6)  # slow down guessing
        return bad("That name and password didn't match.", 401)
    session.clear()
    session.permanent = True
    session["uid"] = uid
    if uid == 1:  # you: sign in to the other apps too
        suite_sso.stamp(session)
        return suite_sso.set_cookie(jsonify({"ok": True}))
    return jsonify({"ok": True})


@app.post("/api/logout")
def logout():
    was_owner = session.get("uid") == 1
    session.clear()
    resp = jsonify({"ok": True})
    return suite_sso.clear_cookie(resp) if was_owner else resp


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


@app.get("/")
def index():
    return app.send_static_file("index.html")


def _user_row(conn, uid):
    r = conn.execute("SELECT id, username, display_name, is_admin, created_at FROM users WHERE id = ?", (uid,)).fetchone()
    return dict(r) if r else None


SEKAI_FRIENDS = os.environ.get("SEKAI_FRIENDS", "/opt/sekai/friends")


def sekai_link(u):
    """Where this person's own Sekai lives, for the apps menu: the main one for the owner, or the copy
    made with `sekai-friend add <name>` under their username or first name."""
    host = request.host.rsplit(":", 1)[0] if not request.host.startswith("[") else request.host.split("]")[0] + "]"
    if u["id"] == 1:
        return f"{'https' if host.endswith('.ts.net') else 'http'}://{host}/"  # your Sekai: https on the Tailscale name
    first = (u.get("display_name") or "").split(" ")[0].lower()
    for name in dict.fromkeys(n for n in (u["username"], first) if n):
        try:
            with open(os.path.join(SEKAI_FRIENDS, f"{name}.env")) as f:
                env = dict(line.strip().split("=", 1) for line in f if "=" in line)
        except (OSError, ValueError):
            continue
        if env.get("APP_ORIGIN", "").startswith("https://"):
            return env["APP_ORIGIN"] + "/"
    return ""


@app.get("/api/me")
def get_me():
    u = dict(_user_row(db.get_db(), me()))
    u["sekai_url"] = sekai_link(u)
    return jsonify(u)


USERNAME_OK = set("abcdefghijklmnopqrstuvwxyz0123456789_.-")


def _check_username(conn, name, uid=None):
    name = (name or "").strip().lower()
    if not (2 <= len(name) <= 24) or set(name) - USERNAME_OK:
        raise ValueError("Usernames are 2-24 letters, numbers, dots, dashes or underscores.")
    clash = conn.execute("SELECT id FROM users WHERE username = ?", (name,)).fetchone()
    if clash and clash[0] != uid:
        raise ValueError("That username is taken.")
    return name


def _check_display(name):
    name = (name or "").strip()
    if not (1 <= len(name) <= 30):
        raise ValueError("Pick a name (30 characters at most).")
    return name


@app.put("/api/me")
def edit_me():
    data = body()
    conn = db.get_db()
    try:
        if "username" in data:
            conn.execute("UPDATE users SET username = ? WHERE id = ?", (_check_username(conn, data["username"], me()), me()))
        if "display_name" in data:
            conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (_check_display(data["display_name"]), me()))
        if data.get("password"):
            if me() == 1:
                raise ValueError("Your password is the one in the server's .env file (shared with Yotei).")
            if len(data["password"]) < 8:
                raise ValueError("Passwords need at least 8 characters.")
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(data["password"]), me()))
    except ValueError as e:
        conn.rollback()
        return bad(str(e))
    conn.commit()
    return get_me()


# ---------- Invites and people (the owner manages these) ----------

@app.post("/api/admin/invites")
def make_invite():
    if not is_admin():
        return bad("Only the server's owner can invite people.", 403)
    code = secrets.token_urlsafe(12)
    now = now_local()
    conn = db.get_db()
    conn.execute("INSERT INTO invites (code, created_at, expires_at) VALUES (?, ?, ?)",
                 (code, now.isoformat(timespec="minutes"), (now + timedelta(days=7)).isoformat(timespec="minutes")))
    conn.commit()
    return jsonify({"code": code, "expires_at": (now + timedelta(days=7)).date().isoformat()}), 201


@app.get("/api/admin/users")
def admin_users():
    if not is_admin():
        return bad("Only the server's owner can see this.", 403)
    conn = db.get_db()
    users = db.rows(conn.execute(
        "SELECT u.id, u.username, u.display_name, u.is_admin, u.created_at, COUNT(w.id) AS workouts "
        "FROM users u LEFT JOIN workouts w ON w.user_id = u.id GROUP BY u.id ORDER BY u.id"))
    now = now_local().isoformat(timespec="minutes")
    invites = db.rows(conn.execute("SELECT code, expires_at FROM invites WHERE used_by IS NULL AND expires_at > ? ORDER BY created_at DESC", (now,)))
    resets = db.rows(conn.execute("SELECT code, user_id, expires_at FROM password_resets WHERE expires_at > ? ORDER BY created_at DESC", (now,)))
    return jsonify({"users": users, "invites": invites, "resets": resets})


@app.post("/api/admin/users/<int:uid>/reset")
def make_reset(uid):
    """A one-time link (48 hours) for a mate who forgot their login: it shows their username and lets them pick a new password."""
    if not is_admin():
        return bad("Only the server's owner can do this.", 403)
    if uid == 1:
        return bad("Your password is the one in the server's .env file (shared with Yotei).")
    conn = db.get_db()
    if not conn.execute("SELECT 1 FROM users WHERE id = ?", (uid,)).fetchone():
        return bad("That person isn't on Kintore any more.", 404)
    conn.execute("DELETE FROM password_resets WHERE user_id = ?", (uid,))  # only the newest link works
    code, now = secrets.token_urlsafe(16), now_local()
    expires = (now + timedelta(hours=48)).isoformat(timespec="minutes")
    conn.execute("INSERT INTO password_resets (code, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                 (code, uid, now.isoformat(timespec="minutes"), expires))
    conn.commit()
    return jsonify({"code": code, "expires_at": expires}), 201


@app.delete("/api/admin/resets/<code>")
def cancel_reset(code):
    if not is_admin():
        return bad("Only the server's owner can do this.", 403)
    conn = db.get_db()
    conn.execute("DELETE FROM password_resets WHERE code = ?", (code,))
    conn.commit()
    return "", 204


def _valid_reset(conn, code):
    return conn.execute("SELECT r.code, u.id, u.username, u.display_name FROM password_resets r JOIN users u ON u.id = r.user_id "
                        "WHERE r.code = ? AND r.expires_at > ? AND u.id != 1",
                        (code or "", now_local().isoformat(timespec="minutes"))).fetchone()


@app.get("/api/reset-check")
def reset_check():
    row = _valid_reset(db.get_db(), request.args.get("code"))
    if not row:
        time.sleep(0.6)
        return jsonify({"ok": False})
    return jsonify({"ok": True, "username": row["username"], "display_name": row["display_name"]})


@app.post("/api/reset")
def reset_password():
    data = body()
    conn = db.get_db()
    row = _valid_reset(conn, data.get("code"))
    if not row:
        time.sleep(0.6)
        return bad("This link has expired or been used. Ask for a new one.", 400)
    if len(str(data.get("password") or "")) < 8:
        return bad("Passwords need at least 8 characters.")
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(data["password"]), row["id"]))
    conn.execute("DELETE FROM password_resets WHERE user_id = ?", (row["id"],))
    conn.commit()
    session.clear()
    session.permanent = True
    session["uid"] = row["id"]
    return jsonify({"ok": True})


@app.delete("/api/admin/invites/<code>")
def cancel_invite(code):
    if not is_admin():
        return bad("Only the server's owner can do this.", 403)
    conn = db.get_db()
    conn.execute("DELETE FROM invites WHERE code = ? AND used_by IS NULL", (code,))
    conn.commit()
    return "", 204


@app.delete("/api/admin/users/<int:uid>")
def remove_user(uid):
    """Remove a mate and everything of theirs (workouts, routines, body log and photos)."""
    if not is_admin():
        return bad("Only the server's owner can do this.", 403)
    if uid == 1:
        return bad("That's you.")
    conn = db.get_db()
    for (fn,) in conn.execute("SELECT filename FROM photos WHERE user_id = ?", (uid,)).fetchall():
        try:
            os.remove(os.path.join(db.PHOTO_DIR, fn))
        except OSError:
            pass
    for table in ("photos", "measurements", "workouts", "routines"):
        conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    conn.commit()
    return "", 204


def _valid_invite(conn, code):
    return conn.execute("SELECT * FROM invites WHERE code = ? AND used_by IS NULL AND expires_at > ?",
                        (code or "", now_local().isoformat(timespec="minutes"))).fetchone()


@app.get("/api/invite-check")
def invite_check():
    ok = _valid_invite(db.get_db(), request.args.get("code"))
    return jsonify({"ok": bool(ok)})


@app.post("/api/join")
def join():
    data = body()
    conn = db.get_db()
    inv = _valid_invite(conn, data.get("code"))
    if not inv:
        time.sleep(0.6)
        return bad("This invite link has expired or been used. Ask for a new one.", 400)
    try:
        username = _check_username(conn, data.get("username"))
        display = _check_display(data.get("display_name"))
        if len(str(data.get("password") or "")) < 8:
            raise ValueError("Passwords need at least 8 characters.")
    except ValueError as e:
        return bad(str(e))
    uid = conn.execute("INSERT INTO users (username, display_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                       (username, display, generate_password_hash(data["password"]), now_local().isoformat(timespec="minutes"))).lastrowid
    conn.execute("UPDATE invites SET used_by = ? WHERE code = ?", (uid, inv["code"]))
    conn.commit()
    session.clear()
    session.permanent = True
    session["uid"] = uid
    return jsonify({"ok": True}), 201


# ---------- Exercises (one shared library) ----------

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
            out["rest_sec"] = max(0, min(900, int(data.get("rest_sec", user_setting("default_rest")))))
        except (TypeError, ValueError):
            raise ValueError("rest_sec must be a number of seconds")
    if "notes" in data:
        out["notes"] = (data.get("notes") or "").strip()[:500] or None
    return out


@app.get("/api/exercises")
def list_exercises():
    conn = db.get_db()
    rows = db.rows(conn.execute(
        "SELECT e.*, "
        "(SELECT COUNT(DISTINCT s.workout_id) FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        " WHERE s.exercise_id = e.id AND w.user_id = ?) AS times, "
        "(SELECT MAX(w.started_at) FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        " WHERE s.exercise_id = e.id AND w.user_id = ?) AS last_done "
        "FROM exercises e ORDER BY e.name COLLATE NOCASE", (me(), me())))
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
        return bad("Someone has done this exercise, so it can't be deleted. Rename it instead.")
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
    if kind == "weight":
        weights = [s["weight_kg"] for s in sets if s.get("weight_kg") and s.get("reps")]
        ones = [e1rm(s["weight_kg"], s["reps"]) for s in sets]
        vols = [s["weight_kg"] * s["reps"] for s in sets if s.get("weight_kg") and s.get("reps")]
        if weights:
            out["heaviest"] = max(weights)
        if any(ones):
            out["e1rm"] = max(o for o in ones if o)
        if vols:
            out["best_set_volume"] = round(max(vols), 1)
    if kind in ("bodyweight", "assisted"):
        reps = [s["reps"] for s in sets if s.get("reps")]
        if reps:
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


def _sets_before(conn, eid, before, uid):
    return db.rows(conn.execute(
        "SELECT s.* FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "WHERE s.exercise_id = ? AND w.started_at < ? AND w.user_id = ?", (eid, before, uid)))


def _previous(conn, eids, uid):
    """The sets from the last time each exercise was done, for the 'Previous' column."""
    out = {}
    for eid in eids:
        row = conn.execute(
            "SELECT w.id FROM workouts w JOIN workout_sets s ON s.workout_id = w.id "
            "WHERE s.exercise_id = ? AND w.user_id = ? ORDER BY w.started_at DESC LIMIT 1", (eid, uid)).fetchone()
        out[eid] = db.rows(conn.execute(
            "SELECT set_type, weight_kg, reps, rpe, distance_km, duration_sec FROM workout_sets "
            "WHERE workout_id = ? AND exercise_id = ? ORDER BY ex_position, set_index", (row[0], eid))) if row else []
    return out


@app.get("/api/previous")
def previous():
    try:
        ids = [int(x) for x in request.args.get("ids", "").split(",") if x]
    except ValueError:
        return bad("ids must be numbers")
    return jsonify({str(k): v for k, v in _previous(db.get_db(), ids[:50], me()).items()})


# ---------- Routines ----------

def _routine(conn, rid, uid=None):
    """A routine, if it belongs to uid (or to anyone, when uid is None)."""
    r = conn.execute("SELECT * FROM routines WHERE id = ?" + (" AND user_id = ?" if uid else ""),
                     (rid, uid) if uid else (rid,)).fetchone()
    if not r:
        return None
    r = dict(r)
    r["exercises"] = db.rows(conn.execute(
        "SELECT re.*, e.name, e.muscle, e.equipment, e.kind, e.rest_sec AS default_rest FROM routine_exercises re "
        "JOIN exercises e ON e.id = re.exercise_id WHERE re.routine_id = ? ORDER BY re.position", (rid,)))
    r["last_done"] = conn.execute("SELECT MAX(started_at) FROM workouts WHERE routine_id = ? AND user_id = ?",
                                  (rid, r["user_id"])).fetchone()[0]
    return r


def _routines_of(conn, uid):
    ids = [x[0] for x in conn.execute("SELECT id FROM routines WHERE user_id = ? ORDER BY position, id", (uid,))]
    return [_routine(conn, i) for i in ids]


@app.get("/api/routines")
def list_routines():
    return jsonify(_routines_of(db.get_db(), me()))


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
        sup = (str(it.get("superset") or "").strip()[:2]) or None
        conn.execute("INSERT INTO routine_exercises (routine_id, exercise_id, position, sets, reps, rest_sec, notes, superset) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (rid, eid, pos, sets, reps, rest, (it.get("notes") or "").strip()[:300] or None, sup))


def _new_routine(conn, uid, name, notes=None):
    pos = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM routines WHERE user_id = ?", (uid,)).fetchone()[0]
    return conn.execute("INSERT INTO routines (name, position, notes, user_id) VALUES (?, ?, ?, ?)",
                        (name, pos, notes, uid)).lastrowid


@app.post("/api/routines")
def add_routine():
    data = body()
    name = (data.get("name") or "").strip()[:60]
    if not name:
        return bad("name is required")
    conn = db.get_db()
    rid = _new_routine(conn, me(), name, (data.get("notes") or "").strip()[:500] or None)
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
    if not _routine(conn, rid, me()):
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
    conn.execute("DELETE FROM routines WHERE id = ? AND user_id = ?", (rid, me()))
    conn.commit()
    return "", 204


@app.post("/api/routines/order")
def order_routines():
    conn = db.get_db()
    for pos, rid in enumerate(body().get("ids") or []):
        conn.execute("UPDATE routines SET position = ? WHERE id = ? AND user_id = ?", (pos, rid, me()))
    conn.commit()
    return jsonify({"ok": True})


@app.post("/api/routines/<int:rid>/copy")
def copy_routine(rid):
    """Copy a mate's routine into your own."""
    conn = db.get_db()
    r = _routine(conn, rid)
    if not r:
        return bad("not found", 404)
    name = (body().get("name") or r["name"]).strip()[:60]
    new = _new_routine(conn, me(), name, r["notes"])
    _save_routine_exercises(conn, new, r["exercises"])
    conn.commit()
    return jsonify(_routine(conn, new)), 201


def _blank_set(t="normal"):
    return {"set_type": t, "weight_kg": None, "reps": None, "rpe": None, "distance_km": None, "duration_sec": None, "done": False}


@app.post("/api/routines/<int:rid>/start")
def start_routine(rid):
    """A new in-progress workout from a routine, with last time's numbers alongside."""
    conn = db.get_db()
    r = _routine(conn, rid, me())
    if not r:
        return bad("not found", 404)
    prev = _previous(conn, [e["exercise_id"] for e in r["exercises"]], me())
    exercises = []
    for e in r["exercises"]:
        p = prev[e["exercise_id"]]
        n = e["sets"] or len(p) or 3
        exercises.append({
            "exercise_id": e["exercise_id"], "name": e["name"], "kind": e["kind"], "muscle": e["muscle"],
            "rest_sec": e["rest_sec"] if e["rest_sec"] is not None else e["default_rest"], "target_reps": e["reps"],
            "notes": e["notes"], "superset": e["superset"], "previous": p,
            "sets": [_blank_set(p[i]["set_type"] if i < len(p) and p[i]["set_type"] in SET_TYPES else "normal") for i in range(n)]})
    draft = {"title": r["name"], "routine_id": rid, "started_at": now_local().strftime("%Y-%m-%dT%H:%M:%S"),
             "notes": "", "exercises": exercises}
    _put_draft(conn, draft)
    return jsonify(draft)


# ---------- The workout in progress (kept on the server so another device can carry on) ----------

def _put_draft(conn, draft):
    put_user_setting("draft", json.dumps(draft))
    conn.commit()


@app.get("/api/draft")
def get_draft():
    v = user_setting("draft")
    return jsonify(json.loads(v) if v else None)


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
    conn.execute("DELETE FROM user_settings WHERE user_id = ? AND key = 'draft'", (me(),))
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
        sup = (str(ex.get("superset") or "").strip()[:2]) or None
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
                "distance_km, duration_sec, exercise_notes, superset) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (wid, eid, pos, idx, s.get("set_type") if s.get("set_type") in SET_TYPES else "normal", *row,
                 ((ex.get("notes") or "").strip()[:500] or None) if idx == 0 else None, sup))
            idx += 1
            count += 1
    return count


def _workout(conn, wid):
    w = conn.execute("SELECT w.*, u.display_name AS user_name FROM workouts w JOIN users u ON u.id = w.user_id WHERE w.id = ?",
                     (wid,)).fetchone()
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
                              "kind": s["kind"], "muscle": s["muscle"], "notes": s["exercise_notes"],
                              "superset": s["superset"], "sets": []})
        exercises[-1]["sets"].append({k: s[k] for k in ("set_type", "weight_kg", "reps", "rpe", "distance_km", "duration_sec")})
    w["exercises"] = exercises
    w["mine"] = w["user_id"] == me()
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
    """Which of its owner's records this workout beat (it has to beat an earlier best, so first-ever sets don't count)."""
    out = []
    for e in w["exercises"]:
        before = records(_sets_before(conn, e["exercise_id"], w["started_at"], w["user_id"]), e["kind"])
        now = records(e["sets"], e["kind"])
        for k, v in now.items():
            if k in before and v > before[k]:
                out.append({"exercise": e["name"], "record": RECORD_NAMES[k], "key": k, "value": v, "previous": before[k]})
    return out


def _social(conn, w, full=False):
    w["likes"] = conn.execute("SELECT COUNT(*) FROM likes WHERE workout_id = ?", (w["id"],)).fetchone()[0]
    w["liked"] = bool(conn.execute("SELECT 1 FROM likes WHERE workout_id = ? AND user_id = ?", (w["id"], me())).fetchone())
    w["liked_by"] = [r[0] for r in conn.execute(
        "SELECT u.display_name FROM likes l JOIN users u ON u.id = l.user_id WHERE l.workout_id = ? ORDER BY u.display_name", (w["id"],))]
    cs = db.rows(conn.execute(
        "SELECT c.id, c.text, c.created_at, c.user_id, u.display_name AS user_name FROM comments c JOIN users u ON u.id = c.user_id "
        "WHERE c.workout_id = ? ORDER BY c.created_at, c.id", (w["id"],)))
    for c in cs:
        c["can_delete"] = c["user_id"] == me() or w["user_id"] == me()
    w["comment_count"] = len(cs)
    w["comments"] = cs if full else cs[-2:]
    return w


def _tell_yotei(w):
    if w["user_id"] != 1:
        return "off"  # Yotei is the owner's planner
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


# Your gym plan from Yotei (owner only): times, clashes with shifts, and moving a session to Yotei's suggested time.
# Kintore asks as you, with the shared sign-in cookie (suite_sso.py), so nothing else needs setting up.

def _yotei(method, path, payload=None):
    url = os.getenv("YOTEI_URL", "").rstrip("/")
    if g.uid != 1 or not url:
        return None, 404
    try:
        r = requests.request(method, f"{url}{path}", json=payload, timeout=8,
                             cookies={suite_sso.COOKIE: suite_sso.make()})
        return r.json(), r.status_code
    except (requests.RequestException, ValueError):
        return {"error": "Couldn't reach Yotei."}, 502


@app.get("/api/yotei-plan")
def yotei_plan():
    data, code = _yotei("GET", "/api/gym/plan")
    return (jsonify(data), code) if data is not None else (jsonify({"sessions": []}), 404)


@app.post("/api/yotei-plan/move")
def yotei_plan_move():
    data, code = _yotei("POST", "/api/gym/move", {"key": body().get("key"), "date": body().get("date")})
    return (jsonify(data), code) if data is not None else (jsonify({"error": "Yotei isn't linked."}), 404)


@app.post("/api/workouts")
def finish_workout():
    """Save the workout in progress. Only ticked sets are kept."""
    data = body()
    conn = db.get_db()
    now = now_local().strftime("%Y-%m-%dT%H:%M")
    title = (data.get("title") or "Workout").strip()[:60] or "Workout"
    started = _clean_time(data.get("started_at"), now)
    ended = max(started, _clean_time(data.get("ended_at"), now))
    routine_id = data.get("routine_id")
    if routine_id and not _routine(conn, routine_id, me()):
        routine_id = None
    wid = conn.execute("INSERT INTO workouts (title, routine_id, started_at, ended_at, notes, user_id) VALUES (?, ?, ?, ?, ?, ?)",
                       (title, routine_id, started, ended, (data.get("notes") or "").strip()[:1000] or None, me())).lastrowid
    try:
        n = _write_sets(conn, wid, data.get("exercises") or [])
    except (ValueError, TypeError) as e:
        conn.rollback()
        return bad(str(e))
    if not n:
        conn.rollback()
        return bad("Tick at least one set before finishing.")
    if routine_id and data.get("update_routine"):
        items = [{"exercise_id": e["exercise_id"],
                  "sets": len([s for s in e.get("sets") or [] if s.get("done")]) or len(e.get("sets") or []),
                  "reps": e.get("target_reps"), "rest_sec": e.get("rest_sec"), "notes": e.get("notes"), "superset": e.get("superset")}
                 for e in data.get("exercises") or []]
        _save_routine_exercises(conn, routine_id, items)
    conn.execute("DELETE FROM user_settings WHERE user_id = ? AND key = 'draft'", (me(),))
    conn.commit()
    w = _workout(conn, wid)
    w["prs"] = _prs(conn, w)
    w["yotei"] = _tell_yotei(w)
    return jsonify(w), 201


def _list(conn, where, args, limit, before):
    ids = [r[0] for r in conn.execute(
        f"SELECT id FROM workouts WHERE {where} AND started_at < ? ORDER BY started_at DESC LIMIT ?", (*args, before, limit))]
    out = []
    for wid in ids:
        w = _workout(conn, wid)
        w["prs"] = _prs(conn, w)
        out.append(_social(conn, w))
    return out


def _limit():
    try:
        return max(1, min(100, int(request.args.get("limit", 20))))
    except ValueError:
        return 20


@app.get("/api/workouts")
def list_workouts():
    conn = db.get_db()
    out = _list(conn, "user_id = ?", (me(),), _limit(), request.args.get("before") or "9999")
    for w in out:
        w["prs"] = len(w["prs"])
    total = conn.execute("SELECT COUNT(*) FROM workouts WHERE user_id = ?", (me(),)).fetchone()[0]
    return jsonify({"workouts": out, "total": total})


@app.get("/api/workouts/<int:wid>")
def get_workout(wid):
    """Anyone on the server can open a workout (it's in the feed); only its owner can change it."""
    conn = db.get_db()
    w = _workout(conn, wid)
    if not w:
        return bad("not found", 404)
    w["prs"] = _prs(conn, w)
    return jsonify(_social(conn, w, full=True))


@app.put("/api/workouts/<int:wid>")
def edit_workout(wid):
    data = body()
    conn = db.get_db()
    w = conn.execute("SELECT * FROM workouts WHERE id = ? AND user_id = ?", (wid, me())).fetchone()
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
    conn.execute("DELETE FROM workouts WHERE id = ? AND user_id = ?", (wid, me()))
    conn.commit()
    return "", 204


@app.post("/api/workouts/<int:wid>/routine")
def routine_from_workout(wid):
    """Save a workout's exercises as one of your routines (yours, or a mate's from the feed)."""
    conn = db.get_db()
    w = _workout(conn, wid)
    if not w:
        return bad("not found", 404)
    name = (body().get("name") or w["title"]).strip()[:60]
    rid = _new_routine(conn, me(), name)
    _save_routine_exercises(conn, rid, [{"exercise_id": e["exercise_id"], "sets": len(working(e["sets"])) or len(e["sets"]),
                                         "superset": e["superset"]} for e in w["exercises"]])
    conn.commit()
    return jsonify(_routine(conn, rid)), 201


# ---------- Social ----------

@app.get("/api/feed")
def feed():
    """Everyone's workouts, newest first."""
    return jsonify({"workouts": _list(db.get_db(), "1 = 1", (), _limit(), request.args.get("before") or "9999")})


@app.put("/api/workouts/<int:wid>/like")
def like(wid):
    conn = db.get_db()
    if not conn.execute("SELECT 1 FROM workouts WHERE id = ?", (wid,)).fetchone():
        return bad("not found", 404)
    conn.execute("INSERT OR IGNORE INTO likes (workout_id, user_id) VALUES (?, ?)", (wid, me()))
    conn.commit()
    return jsonify({"liked": True, "likes": conn.execute("SELECT COUNT(*) FROM likes WHERE workout_id = ?", (wid,)).fetchone()[0]})


@app.delete("/api/workouts/<int:wid>/like")
def unlike(wid):
    conn = db.get_db()
    conn.execute("DELETE FROM likes WHERE workout_id = ? AND user_id = ?", (wid, me()))
    conn.commit()
    return jsonify({"liked": False, "likes": conn.execute("SELECT COUNT(*) FROM likes WHERE workout_id = ?", (wid,)).fetchone()[0]})


@app.post("/api/workouts/<int:wid>/comments")
def add_comment(wid):
    text = (body().get("text") or "").strip()
    if not text or len(text) > 500:
        return bad("Comments are 1-500 characters.")
    conn = db.get_db()
    if not conn.execute("SELECT 1 FROM workouts WHERE id = ?", (wid,)).fetchone():
        return bad("not found", 404)
    conn.execute("INSERT INTO comments (workout_id, user_id, text, created_at) VALUES (?, ?, ?, ?)",
                 (wid, me(), text, now_local().isoformat(timespec="minutes")))
    conn.commit()
    return get_workout(wid)


@app.delete("/api/comments/<int:cid>")
def delete_comment(cid):
    conn = db.get_db()
    row = conn.execute("SELECT c.user_id, w.user_id AS owner FROM comments c JOIN workouts w ON w.id = c.workout_id WHERE c.id = ?",
                       (cid,)).fetchone()
    if row and me() in (row["user_id"], row["owner"]):
        conn.execute("DELETE FROM comments WHERE id = ?", (cid,))
        conn.commit()
    return "", 204


def _week_start():
    today = now_local().date()
    return (today - timedelta(days=today.weekday())).isoformat()


@app.get("/api/people")
def people():
    conn = db.get_db()
    wk = _week_start()
    out = []
    for u in db.rows(conn.execute("SELECT id, username, display_name, created_at FROM users ORDER BY display_name COLLATE NOCASE")):
        u["workouts"] = conn.execute("SELECT COUNT(*) FROM workouts WHERE user_id = ?", (u["id"],)).fetchone()[0]
        u["this_week"] = conn.execute("SELECT COUNT(*) FROM workouts WHERE user_id = ? AND started_at >= ?", (u["id"], wk)).fetchone()[0]
        u["last_workout"] = conn.execute("SELECT MAX(started_at) FROM workouts WHERE user_id = ?", (u["id"],)).fetchone()[0]
        u["routines"] = conn.execute("SELECT COUNT(*) FROM routines WHERE user_id = ?", (u["id"],)).fetchone()[0]
        u["me"] = u["id"] == me()
        out.append(u)
    return jsonify(out)


@app.get("/api/people/<int:uid>")
def person(uid):
    """A mate's page: their routines and recent workouts. Never their body log or photos."""
    conn = db.get_db()
    u = _user_row(conn, uid)
    if not u:
        return bad("not found", 404)
    u.pop("is_admin", None)
    u["routines"] = _routines_of(conn, uid)
    u["recent"] = _list(conn, "user_id = ?", (uid,), 10, "9999")
    u["workouts"] = conn.execute("SELECT COUNT(*) FROM workouts WHERE user_id = ?", (uid,)).fetchone()[0]
    u["me"] = uid == me()
    return jsonify(u)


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
        "WHERE s.exercise_id = ? AND w.user_id = ? ORDER BY w.started_at, s.set_index", (eid, me())))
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
    by_reps = {}
    for s in working(sets):
        if s["weight_kg"] and s["reps"] and s["reps"] <= 15:
            cur = by_reps.get(s["reps"])
            if not cur or s["weight_kg"] > cur["weight_kg"]:
                by_reps[s["reps"]] = {"reps": s["reps"], "weight_kg": s["weight_kg"], "date": s["started_at"][:10]}
    return jsonify({"exercise": ex, "sessions": sessions, "records": recs,
                    "rep_records": [by_reps[k] for k in sorted(by_reps)]})


def _muscle_sets(conn, lo, hi="9999"):
    return db.rows(conn.execute(
        "SELECT e.muscle, COUNT(*) AS sets FROM workout_sets s JOIN workouts w ON w.id = s.workout_id "
        "JOIN exercises e ON e.id = s.exercise_id WHERE w.user_id = ? AND w.started_at >= ? AND w.started_at < ? "
        "AND s.set_type != 'warmup' GROUP BY e.muscle ORDER BY sets DESC", (me(), lo, hi)))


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
            "SELECT id FROM workouts WHERE user_id = ? AND started_at >= ? AND started_at < ?", (me(), lo.isoformat(), hi.isoformat()))]
        weeks.append({"week": lo.isoformat(), "workouts": len(ws), "volume_kg": sum(w["volume_kg"] for w in ws),
                      "minutes": sum(w["duration_min"] for w in ws)})
    streak = 0
    for wk in reversed(weeks):
        if wk["workouts"]:
            streak += 1
        elif wk is weeks[-1]:
            continue  # this week isn't over yet
        else:
            break
    total = conn.execute("SELECT COUNT(*) FROM workouts WHERE user_id = ?", (me(),)).fetchone()[0]
    first = conn.execute("SELECT MIN(started_at) FROM workouts WHERE user_id = ?", (me(),)).fetchone()[0]
    return jsonify({"weeks": weeks, "week_streak": streak, "total_workouts": total,
                    "muscles_7d": _muscle_sets(conn, (today - timedelta(days=6)).isoformat()),
                    "muscles_30d": _muscle_sets(conn, (today - timedelta(days=29)).isoformat()),
                    "first_year": int(first[:4]) if first else None})


# ---------- Today (for the hub's Today page, via Yotei) ----------

@app.get("/api/today")
def today_summary():
    """Today's gym at a glance. ?plan=<Yotei's gym session title> finds the matching routine."""
    conn = db.get_db()
    today = now_local().date()
    monday = today - timedelta(days=today.weekday())
    done = [{"title": r["title"], "time": r["started_at"][11:16]} for r in conn.execute(
        "SELECT title, started_at FROM workouts WHERE user_id = ? AND substr(started_at, 1, 10) = ? ORDER BY started_at",
        (me(), today.isoformat()))]
    week = conn.execute("SELECT COUNT(*) FROM workouts WHERE user_id = ? AND started_at >= ?",
                        (me(), monday.isoformat())).fetchone()[0]
    last = conn.execute("SELECT title, started_at FROM workouts WHERE user_id = ? ORDER BY started_at DESC LIMIT 1", (me(),)).fetchone()
    plan = (request.args.get("plan") or "").strip().lower()
    routine = None
    if plan:
        for r in _routines_of(conn, me()):
            if r["name"].strip().lower() == plan or plan in r["name"].strip().lower():
                routine = {"id": r["id"], "name": r["name"], "exercises": len(r.get("exercises") or [])}
                break
    return jsonify({"done_today": done, "week_workouts": week, "in_progress": bool(user_setting("draft")),
                    "last": {"title": last["title"], "date": last["started_at"][:10]} if last else None,
                    "routine": routine})


# ---------- Calendar ----------

@app.get("/api/calendar")
def calendar():
    """Your workouts in a month, by day (?month=YYYY-MM)."""
    month = request.args.get("month") or now_local().strftime("%Y-%m")
    try:
        first = datetime.strptime(month, "%Y-%m")
    except ValueError:
        return bad("month must be YYYY-MM")
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    days = {}
    for w in db.get_db().execute(
            "SELECT id, title, started_at, ended_at FROM workouts WHERE user_id = ? AND started_at >= ? AND started_at < ? ORDER BY started_at",
            (me(), first.strftime("%Y-%m-%d"), nxt.strftime("%Y-%m-%d"))):
        days.setdefault(w["started_at"][:10], []).append({"id": w["id"], "title": w["title"], "time": w["started_at"][11:16]})
    return jsonify({"month": month, "days": days, "workouts": sum(len(v) for v in days.values())})


# ---------- Yearly recap ----------

@app.get("/api/recap")
def recap():
    conn = db.get_db()
    try:
        year = int(request.args.get("year") or now_local().year)
    except ValueError:
        return bad("year must be a number")
    lo, hi = f"{year}-01-01", f"{year + 1}-01-01"
    ids = [r[0] for r in conn.execute(
        "SELECT id FROM workouts WHERE user_id = ? AND started_at >= ? AND started_at < ? ORDER BY started_at", (me(), lo, hi))]
    ws = [_workout(conn, i) for i in ids]
    if not ws:
        return jsonify({"year": year, "workouts": 0})
    by_month, by_day, hours, weeks = [0] * 12, [0] * 7, [0] * 24, set()
    for w in ws:
        d = datetime.fromisoformat(w["started_at"])
        by_month[d.month - 1] += 1
        by_day[d.weekday()] += 1
        hours[d.hour] += 1
        weeks.add(d.isocalendar()[:2])
    best = run = 0  # longest run of weeks in a row with a workout
    prev = None
    for wk in sorted(weeks):
        mon = datetime.fromisocalendar(wk[0], wk[1], 1)
        run = run + 1 if prev and (mon - prev).days == 7 else 1
        best = max(best, run)
        prev = mon
    ex_count, by_ex = {}, {}
    for w in ws:
        for e in w["exercises"]:
            ex_count[e["name"]] = ex_count.get(e["name"], 0) + 1
            if e["kind"] == "weight":
                r = records(e["sets"], "weight").get("e1rm")
                if r:
                    by_ex.setdefault(e["name"], []).append(r)
    gains = [{"exercise": n, "from": v[0], "to": max(v), "pct": round(100 * (max(v) - v[0]) / v[0])}
             for n, v in by_ex.items() if len(v) >= 3 and max(v) > v[0]]
    gains.sort(key=lambda x: -x["pct"])
    days = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
    return jsonify({
        "year": year, "workouts": len(ws), "minutes": sum(w["duration_min"] for w in ws),
        "volume_kg": sum(w["volume_kg"] for w in ws), "sets": sum(w["set_count"] for w in ws),
        "prs": sum(len(_prs(conn, w)) for w in ws), "week_streak": best, "weeks_trained": len(weeks),
        "by_month": by_month, "favourite_day": days[by_day.index(max(by_day))], "favourite_hour": hours.index(max(hours)),
        "top_exercises": [{"name": n, "times": c} for n, c in sorted(ex_count.items(), key=lambda x: -x[1])[:5]],
        "gains": gains[:3], "first": ws[0]["started_at"][:10], "muscles": _muscle_sets(conn, lo, hi)})


# ---------- Body: measurements and photos (private to each person) ----------

@app.get("/api/measurements")
def list_measurements():
    return jsonify(db.rows(db.get_db().execute("SELECT * FROM measurements WHERE user_id = ? ORDER BY date DESC, id DESC", (me(),))))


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
    f["user_id"] = me()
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
    conn.execute(f"UPDATE measurements SET {', '.join(f'{k} = ?' for k in f)} WHERE id = ? AND user_id = ?", (*f.values(), mid, me()))
    conn.commit()
    return jsonify({"id": mid, **f})


@app.delete("/api/measurements/<int:mid>")
def delete_measurement(mid):
    conn = db.get_db()
    conn.execute("DELETE FROM measurements WHERE id = ? AND user_id = ?", (mid, me()))
    conn.commit()
    return "", 204


@app.get("/api/photos")
def list_photos():
    return jsonify(db.rows(db.get_db().execute("SELECT * FROM photos WHERE user_id = ? ORDER BY date DESC, id DESC", (me(),))))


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
    except ValueError:
        return bad("date must be YYYY-MM-DD")
    try:
        name = _store_photo(f.read())
    except ValueError as e:
        return bad(str(e))
    pose = request.form.get("pose") if request.form.get("pose") in ("Front", "Side", "Back", "Other") else "Front"
    conn = db.get_db()
    cur = conn.execute("INSERT INTO photos (date, filename, pose, notes, user_id) VALUES (?, ?, ?, ?, ?)",
                       (date, name, pose, (request.form.get("notes") or "").strip()[:300] or None, me()))
    conn.commit()
    return jsonify({"id": cur.lastrowid, "date": date, "filename": name, "pose": pose}), 201


@app.get("/api/photos/<int:pid>/image")
def photo_image(pid):
    row = db.get_db().execute("SELECT filename FROM photos WHERE id = ? AND user_id = ?", (pid, me())).fetchone()
    if not row:
        return bad("not found", 404)
    resp = send_from_directory(db.PHOTO_DIR, row[0], mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "private, max-age=31536000"
    return resp


@app.delete("/api/photos/<int:pid>")
def delete_photo(pid):
    conn = db.get_db()
    row = conn.execute("SELECT filename FROM photos WHERE id = ? AND user_id = ?", (pid, me())).fetchone()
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
        result = hevy.import_into(db.get_db(), f.read(), me())
    except ValueError as e:
        return bad(str(e))
    return jsonify(result)


@app.get("/api/export.csv")
def export_csv():
    """Your workouts, in Hevy's format, so they can go back into Hevy or a spreadsheet."""
    conn = db.get_db()
    out = io.StringIO()
    wr = csv.writer(out)
    wr.writerow(["title", "start_time", "end_time", "description", "exercise_title", "superset_id", "exercise_notes",
                 "set_index", "set_type", "weight_kg", "reps", "distance_km", "duration_seconds", "rpe"])
    types = {"normal": "normal", "warmup": "warmup", "drop": "dropset", "failure": "failure"}
    blank = lambda v: "" if v is None else v  # noqa: E731
    fmt = lambda t: datetime.fromisoformat(t).strftime("%d %b %Y, %H:%M")  # noqa: E731
    for s in conn.execute(
            "SELECT w.title, w.started_at, w.ended_at, w.notes, e.name, s.* FROM workout_sets s "
            "JOIN workouts w ON w.id = s.workout_id JOIN exercises e ON e.id = s.exercise_id "
            "WHERE w.user_id = ? ORDER BY w.started_at, s.ex_position, s.set_index", (me(),)):
        sup = "ABCDEFGHIJ".find(s["superset"]) if s["superset"] else -1
        wr.writerow([s["title"], fmt(s["started_at"]), fmt(s["ended_at"]), s["notes"] or "", s["name"], sup if sup >= 0 else "",
                     s["exercise_notes"] or "", s["set_index"], types.get(s["set_type"], "normal"),
                     blank(s["weight_kg"]), blank(s["reps"]), blank(s["distance_km"]), blank(s["duration_sec"]), blank(s["rpe"])])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=kintore-{now_local().date()}.csv"})


# ---------- Settings ----------

@app.get("/api/settings")
def get_settings():
    out = {k: user_setting(k) for k in USER_DEFAULTS}
    out.update({k: server_setting(k) for k in SERVER_DEFAULTS})
    out["is_admin"] = is_admin()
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
        v = str(v or "").strip()
        if k == "bar_kg":
            try:
                v = str(_num(v, 0, 100))
            except ValueError as e:
                return bad(str(e))
        elif k == "plates":
            try:
                plates = sorted({float(p) for p in v.replace(" ", "").split(",") if p}, reverse=True)
            except ValueError:
                return bad("plates must be numbers separated by commas")
            v = ",".join(f"{p:g}" for p in plates)
        elif k == "default_rest":
            try:
                v = str(int(_num(v, 0, 900, int)))
            except (ValueError, TypeError):
                return bad("default rest must be seconds")
        if k in USER_DEFAULTS:
            put_user_setting(k, v)
        elif k in SERVER_DEFAULTS and is_admin():
            if v and not v.startswith(("http://", "https://")):
                return bad(f"{k} must start with http:// or https://")
            conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, v))
    conn.commit()
    return get_settings()


# ---------- Notifications (Web Push) ----------
# The rest timer tells the server when the rest ends; the server sends "rest over" to that person's phones then.
# Sent from here rather than the page because a locked phone stops the page, but still gets push messages.

def _vapid_pem(conn=None):
    own = conn is None
    conn = conn or db.connect()
    row = conn.execute("SELECT value FROM settings WHERE key = 'vapid_private'").fetchone()
    if row:
        pem = row[0]
    else:
        pem = webpush.new_private_key_pem()
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('vapid_private', ?)", (pem,))
        conn.commit()
        pem = conn.execute("SELECT value FROM settings WHERE key = 'vapid_private'").fetchone()[0]
    if own:
        conn.close()
    return pem


def _push_to(conn, uid, data, ttl=120):
    """Send to every phone the person has turned notifications on for. Returns how many it reached."""
    pem = _vapid_pem(conn)
    sent = 0
    for sub in db.rows(conn.execute("SELECT endpoint, p256dh, auth FROM push_subs WHERE user_id = ?", (uid,))):
        try:
            status = webpush.send(pem, sub, data, ttl)
        except Exception as e:  # noqa: BLE001  one phone failing shouldn't stop the rest
            app.logger.warning("push failed: %s", e)
            continue
        if status in (404, 410):  # that phone unsubscribed or the app was removed
            conn.execute("DELETE FROM push_subs WHERE endpoint = ?", (sub["endpoint"],))
        elif status < 300:
            sent += 1
        else:
            app.logger.warning("push refused (%s) for %s", status, sub["endpoint"][:40])
    conn.commit()
    return sent


def _push_sender():
    while True:
        time.sleep(0.5)
        try:
            conn = db.connect()
            now = time.time()
            for t in db.rows(conn.execute("SELECT user_id, due, name FROM push_timers WHERE due <= ?", (now,))):
                # Claim it first, so it's only ever sent once.
                if conn.execute("DELETE FROM push_timers WHERE user_id = ? AND due = ?", (t["user_id"], t["due"])).rowcount != 1:
                    continue
                conn.commit()
                if now - t["due"] > 60:
                    continue  # the server was down when it was due; too late to be useful
                _push_to(conn, t["user_id"], {"title": "Rest over", "body": f"Time for your next set: {t['name']}" if t["name"] else "Time for your next set.",
                                              "tag": "kintore-rest"})
            conn.close()
        except Exception as e:  # noqa: BLE001  keep the sender alive whatever happens
            app.logger.warning("push sender: %s", e)


threading.Thread(target=_push_sender, name="push-sender", daemon=True).start()


@app.get("/api/push")
def push_info():
    n = db.get_db().execute("SELECT COUNT(*) FROM push_subs WHERE user_id = ?", (me(),)).fetchone()[0]
    return jsonify({"key": webpush.public_key(_vapid_pem(db.get_db())), "devices": n})


@app.post("/api/push/subscribe")
def push_subscribe():
    d = body()
    endpoint = str(d.get("endpoint") or "")
    keys = d.get("keys") or {}
    p256dh, auth = str(keys.get("p256dh") or ""), str(keys.get("auth") or "")
    if not webpush.allowed_endpoint(endpoint) or not p256dh or not auth:
        return bad("That browser's notification details didn't look right.")
    try:
        if len(webpush.unb64(p256dh)) != 65 or len(webpush.unb64(auth)) != 16:
            raise ValueError
    except ValueError:
        return bad("That browser's notification details didn't look right.")
    conn = db.get_db()
    conn.execute("INSERT INTO push_subs (endpoint, user_id, p256dh, auth, created_at) VALUES (?, ?, ?, ?, ?) "
                 "ON CONFLICT(endpoint) DO UPDATE SET user_id = excluded.user_id, p256dh = excluded.p256dh, auth = excluded.auth",
                 (endpoint, me(), p256dh, auth, now_local().isoformat(timespec="seconds")))
    conn.commit()
    return jsonify({"ok": True})


@app.post("/api/push/unsubscribe")
def push_unsubscribe():
    conn = db.get_db()
    conn.execute("DELETE FROM push_subs WHERE endpoint = ? AND user_id = ?", (str(body().get("endpoint") or ""), me()))
    conn.commit()
    return jsonify({"ok": True})


@app.post("/api/push/test")
def push_test():
    n = _push_to(db.get_db(), me(), {"title": "Kintore", "body": "Notifications are working. You'll get one when your rest is over.", "tag": "kintore-test"})
    if not n:
        return bad("Couldn't reach this phone. Try turning notifications off and on again.")
    return jsonify({"sent": n})


@app.put("/api/push/timer")
def push_timer_set():
    d = body()
    try:
        secs = float(d.get("in_sec"))
    except (TypeError, ValueError):
        return bad("in_sec should be a number of seconds.")
    if not 0 < secs <= 3600:
        return push_timer_clear()
    conn = db.get_db()
    conn.execute("INSERT INTO push_timers (user_id, due, name) VALUES (?, ?, ?) "
                 "ON CONFLICT(user_id) DO UPDATE SET due = excluded.due, name = excluded.name",
                 (me(), time.time() + secs, str(d.get("name") or "")[:80]))
    conn.commit()
    return jsonify({"ok": True})


@app.delete("/api/push/timer")
def push_timer_clear():
    conn = db.get_db()
    conn.execute("DELETE FROM push_timers WHERE user_id = ?", (me(),))
    conn.commit()
    return jsonify({"ok": True})


# ---------- Updating (owner only) ----------
# If Yotei is on this server its update script updates everything (Yotei, Kintore, the hub and Sekai);
# otherwise Kintore updates itself.

APP_DIR = os.path.dirname(FRONTEND)


def _update_script():
    yotei = os.path.join(os.getenv("YOTEI_DIR") or os.path.expanduser("~/Yotei"), "deploy", "update.sh")
    if os.path.exists(yotei):
        return yotei, os.path.expanduser("~/yotei-update.log")
    return os.path.join(APP_DIR, "deploy", "update.sh"), os.path.expanduser("~/kintore-update.log")


def _git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=5, cwd=APP_DIR).stdout.strip()
    except Exception:
        return ""


@app.get("/api/version")
def version():
    out = {"commit": _git("rev-parse", "--short", "HEAD"), "message": _git("log", "-1", "--format=%s"),
           "date": _git("log", "-1", "--format=%cs"), "log": []}
    if is_admin():
        try:
            with open(_update_script()[1], encoding="utf-8", errors="replace") as f:
                out["log"] = f.read().splitlines()[-12:]
        except OSError:
            pass
    return jsonify(out)


@app.post("/api/update")
def update_now():
    """Run the update as its own job, so it carries on while Kintore restarts."""
    if not is_admin():
        return bad("Only the server's owner can update it.", 403)
    script, log = _update_script()
    import getpass
    cmd = ["sudo", "-n", "systemd-run", "--no-block", "--collect", f"--unit=kintore-update-{int(time.time())}",
           "-p", f"User={getpass.getuser()}", "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
           "/bin/bash", script]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())
    except Exception:
        # Without admin rights, run it directly. It may stop when Kintore restarts; the 04:00 update finishes the job.
        with open(log, "a") as f:
            subprocess.Popen(["/bin/bash", script], stdout=f, stderr=f, start_new_session=True, cwd=APP_DIR)
    return jsonify({"started": True, "commit": _git("rev-parse", "--short", "HEAD")}), 202


@app.cli.command("seed")
def seed_command():
    """Add the starting exercises and the owner's four routines (safe to run again)."""
    conn = db.connect()
    n = seed.seed(conn)
    conn.close()
    print(f"Added {n} exercises.")
