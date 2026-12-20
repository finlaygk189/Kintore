"""Starting exercise library and routines. Names follow Hevy's, so imported history lines up."""

# (name, muscle, equipment, kind, rest seconds)
EXERCISES = [
    # Chest
    ("Bench Press (Barbell)", "Chest", "Barbell", "weight", 150),
    ("Bench Press (Dumbbell)", "Chest", "Dumbbell", "weight", 120),
    ("Bench Press (Smith Machine)", "Chest", "Machine", "weight", 120),
    ("Incline Bench Press (Barbell)", "Chest", "Barbell", "weight", 150),
    ("Incline Bench Press (Dumbbell)", "Chest", "Dumbbell", "weight", 120),
    ("Incline Bench Press (Smith Machine)", "Chest", "Machine", "weight", 120),
    ("Decline Bench Press (Barbell)", "Chest", "Barbell", "weight", 120),
    ("Chest Press (Machine)", "Chest", "Machine", "weight", 90),
    ("Chest Fly (Dumbbell)", "Chest", "Dumbbell", "weight", 90),
    ("Butterfly (Pec Deck)", "Chest", "Machine", "weight", 90),
    ("Cable Fly Crossovers", "Chest", "Cable", "weight", 90),
    ("Low Cable Fly Crossovers", "Chest", "Cable", "weight", 90),
    ("Chest Dip", "Chest", "Bodyweight", "bodyweight", 120),
    ("Push Up", "Chest", "Bodyweight", "bodyweight", 60),
    # Back
    ("Deadlift (Barbell)", "Back", "Barbell", "weight", 180),
    ("Bent Over Row (Barbell)", "Back", "Barbell", "weight", 120),
    ("Bent Over Row (Dumbbell)", "Back", "Dumbbell", "weight", 90),
    ("Dumbbell Row", "Back", "Dumbbell", "weight", 90),
    ("T Bar Row", "Back", "Barbell", "weight", 120),
    ("Seated Cable Row - V Grip (Cable)", "Back", "Cable", "weight", 90),
    ("Seated Row (Machine)", "Back", "Machine", "weight", 90),
    ("Iso-Lateral Row (Machine)", "Back", "Machine", "weight", 90),
    ("Lat Pulldown (Cable)", "Back", "Cable", "weight", 90),
    ("Lat Pulldown - Close Grip (Cable)", "Back", "Cable", "weight", 90),
    ("Lat Pulldown (Machine)", "Back", "Machine", "weight", 90),
    ("Straight Arm Lat Pulldown (Cable)", "Back", "Cable", "weight", 60),
    ("Pull Up", "Back", "Bodyweight", "bodyweight", 120),
    ("Chin Up", "Back", "Bodyweight", "bodyweight", 120),
    ("Pull Up (Assisted)", "Back", "Machine", "assisted", 90),
    ("Back Extension (Hyperextension)", "Back", "Bodyweight", "bodyweight", 60),
    ("Shrug (Dumbbell)", "Traps", "Dumbbell", "weight", 60),
    ("Shrug (Barbell)", "Traps", "Barbell", "weight", 60),
    # Shoulders
    ("Overhead Press (Barbell)", "Shoulders", "Barbell", "weight", 150),
    ("Shoulder Press (Dumbbell)", "Shoulders", "Dumbbell", "weight", 120),
    ("Seated Shoulder Press (Machine)", "Shoulders", "Machine", "weight", 90),
    ("Arnold Press (Dumbbell)", "Shoulders", "Dumbbell", "weight", 90),
    ("Lateral Raise (Dumbbell)", "Shoulders", "Dumbbell", "weight", 60),
    ("Lateral Raise (Cable)", "Shoulders", "Cable", "weight", 60),
    ("Lateral Raise (Machine)", "Shoulders", "Machine", "weight", 60),
    ("Front Raise (Dumbbell)", "Shoulders", "Dumbbell", "weight", 60),
    ("Rear Delt Reverse Fly (Dumbbell)", "Shoulders", "Dumbbell", "weight", 60),
    ("Rear Delt Reverse Fly (Machine)", "Shoulders", "Machine", "weight", 60),
    ("Face Pull", "Shoulders", "Cable", "weight", 60),
    ("Upright Row (Cable)", "Shoulders", "Cable", "weight", 60),
    # Biceps
    ("Bicep Curl (Barbell)", "Biceps", "Barbell", "weight", 60),
    ("EZ Bar Biceps Curl", "Biceps", "Barbell", "weight", 60),
    ("Bicep Curl (Dumbbell)", "Biceps", "Dumbbell", "weight", 60),
    ("Hammer Curl (Dumbbell)", "Biceps", "Dumbbell", "weight", 60),
    ("Incline Dumbbell Curl", "Biceps", "Dumbbell", "weight", 60),
    ("Preacher Curl (Barbell)", "Biceps", "Barbell", "weight", 60),
    ("Preacher Curl (Machine)", "Biceps", "Machine", "weight", 60),
    ("Bicep Curl (Cable)", "Biceps", "Cable", "weight", 60),
    ("Concentration Curl", "Biceps", "Dumbbell", "weight", 60),
    # Triceps
    ("Triceps Pushdown", "Triceps", "Cable", "weight", 60),
    ("Triceps Rope Pushdown", "Triceps", "Cable", "weight", 60),
    ("Overhead Triceps Extension (Cable)", "Triceps", "Cable", "weight", 60),
    ("Triceps Extension (Dumbbell)", "Triceps", "Dumbbell", "weight", 60),
    ("Skullcrusher (Barbell)", "Triceps", "Barbell", "weight", 90),
    ("Close Grip Bench Press", "Triceps", "Barbell", "weight", 120),
    ("Triceps Dip", "Triceps", "Bodyweight", "bodyweight", 90),
    ("Triceps Dip (Assisted)", "Triceps", "Machine", "assisted", 90),
    ("Single Arm Triceps Pushdown (Cable)", "Triceps", "Cable", "weight", 60),
    # Legs
    ("Squat (Barbell)", "Quads", "Barbell", "weight", 180),
    ("Front Squat", "Quads", "Barbell", "weight", 150),
    ("Squat (Smith Machine)", "Quads", "Machine", "weight", 150),
    ("Hack Squat (Machine)", "Quads", "Machine", "weight", 120),
    ("Leg Press (Machine)", "Quads", "Machine", "weight", 120),
    ("Leg Extension (Machine)", "Quads", "Machine", "weight", 60),
    ("Bulgarian Split Squat", "Quads", "Dumbbell", "weight", 90),
    ("Lunge (Dumbbell)", "Quads", "Dumbbell", "weight", 90),
    ("Goblet Squat", "Quads", "Dumbbell", "weight", 90),
    ("Romanian Deadlift (Barbell)", "Hamstrings", "Barbell", "weight", 150),
    ("Romanian Deadlift (Dumbbell)", "Hamstrings", "Dumbbell", "weight", 120),
    ("Seated Leg Curl (Machine)", "Hamstrings", "Machine", "weight", 60),
    ("Lying Leg Curl (Machine)", "Hamstrings", "Machine", "weight", 60),
    ("Hip Thrust (Barbell)", "Glutes", "Barbell", "weight", 120),
    ("Hip Thrust (Machine)", "Glutes", "Machine", "weight", 90),
    ("Hip Abduction (Machine)", "Glutes", "Machine", "weight", 60),
    ("Hip Adduction (Machine)", "Adductors", "Machine", "weight", 60),
    ("Standing Calf Raise (Machine)", "Calves", "Machine", "weight", 60),
    ("Seated Calf Raise", "Calves", "Machine", "weight", 60),
    ("Calf Press (Machine)", "Calves", "Machine", "weight", 60),
    # Core
    ("Crunch", "Abs", "Bodyweight", "bodyweight", 45),
    ("Cable Crunch", "Abs", "Cable", "weight", 45),
    ("Crunch (Machine)", "Abs", "Machine", "weight", 45),
    ("Hanging Leg Raise", "Abs", "Bodyweight", "bodyweight", 60),
    ("Lying Leg Raise", "Abs", "Bodyweight", "bodyweight", 45),
    ("Russian Twist (Weighted)", "Abs", "Dumbbell", "weight", 45),
    ("Ab Wheel", "Abs", "Other", "bodyweight", 60),
    ("Plank", "Abs", "Bodyweight", "duration", 45),
    ("Side Plank", "Abs", "Bodyweight", "duration", 45),
    ("Dead Bug", "Abs", "Bodyweight", "bodyweight", 45),
    # Cardio and other
    ("Treadmill", "Cardio", "Machine", "distance", 0),
    ("Running", "Cardio", "Other", "distance", 0),
    ("Cycling", "Cardio", "Machine", "distance", 0),
    ("Rowing Machine", "Cardio", "Machine", "distance", 0),
    ("Stair Machine", "Cardio", "Machine", "duration", 0),
    ("Farmers Walk", "Forearms", "Dumbbell", "weight", 90),
    ("Wrist Curl (Barbell)", "Forearms", "Barbell", "weight", 45),
]

MUSCLES = ["Chest", "Back", "Traps", "Shoulders", "Biceps", "Triceps", "Forearms", "Quads", "Hamstrings",
           "Glutes", "Adductors", "Calves", "Abs", "Cardio", "Other"]
EQUIPMENT = ["Barbell", "Dumbbell", "Machine", "Cable", "Bodyweight", "Other"]

# The four-day split Yotei follows. Names match Yotei's so finishing one ticks the right session.
ROUTINES = [
    ("Chest & biceps", [
        ("Bench Press (Barbell)", 3, "6-10"), ("Incline Bench Press (Dumbbell)", 3, "8-12"),
        ("Cable Fly Crossovers", 3, "10-15"), ("EZ Bar Biceps Curl", 3, "8-12"),
        ("Hammer Curl (Dumbbell)", 3, "10-12"), ("Incline Dumbbell Curl", 2, "10-15")]),
    ("Legs", [
        ("Squat (Barbell)", 3, "5-8"), ("Leg Press (Machine)", 3, "8-12"),
        ("Romanian Deadlift (Barbell)", 3, "8-10"), ("Leg Extension (Machine)", 3, "10-15"),
        ("Seated Leg Curl (Machine)", 3, "10-15"), ("Standing Calf Raise (Machine)", 4, "10-15")]),
    ("Back & triceps", [
        ("Lat Pulldown (Cable)", 3, "8-12"), ("Bent Over Row (Barbell)", 3, "6-10"),
        ("Seated Cable Row - V Grip (Cable)", 3, "10-12"), ("Triceps Rope Pushdown", 3, "10-15"),
        ("Overhead Triceps Extension (Cable)", 3, "10-15"), ("Triceps Dip", 2, "8-12")]),
    ("Shoulders & core", [
        ("Shoulder Press (Dumbbell)", 3, "6-10"), ("Lateral Raise (Dumbbell)", 4, "12-20"),
        ("Rear Delt Reverse Fly (Machine)", 3, "12-15"), ("Face Pull", 3, "12-15"),
        ("Hanging Leg Raise", 3, "10-15"), ("Cable Crunch", 3, "12-15"), ("Plank", 2, None)]),
]

KEYWORDS = [  # guesses for exercises imported from Hevy that aren't in the library
    ("calf", "Calves"), ("curl", "Biceps"), ("tricep", "Triceps"), ("skull", "Triceps"), ("pushdown", "Triceps"),
    ("bench", "Chest"), ("fly", "Chest"), ("chest", "Chest"), ("push up", "Chest"), ("pec", "Chest"),
    ("row", "Back"), ("pulldown", "Back"), ("pull up", "Back"), ("chin", "Back"), ("deadlift", "Back"),
    ("shrug", "Traps"), ("lateral", "Shoulders"), ("shoulder", "Shoulders"), ("overhead press", "Shoulders"),
    ("delt", "Shoulders"), ("face pull", "Shoulders"), ("squat", "Quads"), ("leg press", "Quads"),
    ("lunge", "Quads"), ("extension", "Quads"), ("leg curl", "Hamstrings"), ("hip thrust", "Glutes"),
    ("glute", "Glutes"), ("abduct", "Glutes"), ("adduct", "Adductors"), ("crunch", "Abs"), ("plank", "Abs"),
    ("leg raise", "Abs"), ("ab ", "Abs"), ("run", "Cardio"), ("cycl", "Cardio"), ("treadmill", "Cardio"),
    ("walk", "Cardio"), ("wrist", "Forearms"),
]


def guess(name):
    low = name.lower()
    muscle = next((m for k, m in KEYWORDS if k in low), "Other")
    equipment = ("Barbell" if "barbell" in low or "ez bar" in low else "Dumbbell" if "dumbbell" in low else
                 "Cable" if "cable" in low else "Machine" if "machine" in low or "smith" in low else "Other")
    return muscle, equipment


def seed(conn, routines_for=1):
    """Add the library and routines. Safe to run again: nothing already there is touched."""
    added = 0
    for name, muscle, equipment, kind, rest in EXERCISES:
        cur = conn.execute("INSERT OR IGNORE INTO exercises (name, muscle, equipment, kind, rest_sec) VALUES (?, ?, ?, ?, ?)",
                           (name, muscle, equipment, kind, rest))
        added += cur.rowcount
    if routines_for and not conn.execute("SELECT 1 FROM routines WHERE user_id = ?", (routines_for,)).fetchone():
        for pos, (rname, items) in enumerate(ROUTINES):
            rid = conn.execute("INSERT INTO routines (name, position, user_id) VALUES (?, ?, ?)", (rname, pos, routines_for)).lastrowid
            for i, (ex, sets, reps) in enumerate(items):
                eid = conn.execute("SELECT id FROM exercises WHERE name = ?", (ex,)).fetchone()[0]
                conn.execute("INSERT INTO routine_exercises (routine_id, exercise_id, position, sets, reps) VALUES (?, ?, ?, ?, ?)",
                             (rid, eid, i, sets, reps))
    conn.commit()
    return added
