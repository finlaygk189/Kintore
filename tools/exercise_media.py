"""Builds frontend/exercises/: photos and how-to steps for Kintore's exercise library.

They come from free-exercise-db (https://github.com/yuhonas/free-exercise-db), which is public domain.
To rebuild:  git clone --depth 1 https://github.com/yuhonas/free-exercise-db /tmp/fedb
             python3 tools/exercise_media.py /tmp/fedb
"""
import json
import os
import shutil
import sys

# Kintore's name (Hevy's naming) -> free-exercise-db's name
MATCH = {
    "Bench Press (Barbell)": "Barbell Bench Press - Medium Grip",
    "Bench Press (Dumbbell)": "Dumbbell Bench Press",
    "Bench Press (Smith Machine)": "Smith Machine Bench Press",
    "Incline Bench Press (Barbell)": "Barbell Incline Bench Press - Medium Grip",
    "Incline Bench Press (Dumbbell)": "Incline Dumbbell Press",
    "Incline Bench Press (Smith Machine)": "Smith Machine Incline Bench Press",
    "Decline Bench Press (Barbell)": "Decline Barbell Bench Press",
    "Chest Press (Machine)": "Leverage Chest Press",
    "Chest Fly (Dumbbell)": "Dumbbell Flyes",
    "Butterfly (Pec Deck)": "Butterfly",
    "Cable Fly Crossovers": "Cable Crossover",
    "Low Cable Fly Crossovers": "Low Cable Crossover",
    "Chest Dip": "Dips - Chest Version",
    "Push Up": "Pushups",
    "Deadlift (Barbell)": "Barbell Deadlift",
    "Bent Over Row (Barbell)": "Bent Over Barbell Row",
    "Bent Over Row (Dumbbell)": "Bent Over Two-Dumbbell Row",
    "Dumbbell Row": "One-Arm Dumbbell Row",
    "T Bar Row": "T-Bar Row with Handle",
    "Seated Cable Row - V Grip (Cable)": "Seated Cable Rows",
    "Seated Row (Machine)": "Leverage Iso Row",
    "Iso-Lateral Row (Machine)": "Leverage Iso Row",
    "Lat Pulldown (Cable)": "Wide-Grip Lat Pulldown",
    "Lat Pulldown - Close Grip (Cable)": "Close-Grip Front Lat Pulldown",
    "Lat Pulldown (Machine)": "Wide-Grip Lat Pulldown",
    "Straight Arm Lat Pulldown (Cable)": "Straight-Arm Pulldown",
    "Pull Up": "Pullups",
    "Chin Up": "Chin-Up",
    "Pull Up (Assisted)": "Band Assisted Pull-Up",
    "Back Extension (Hyperextension)": "Hyperextensions (Back Extensions)",
    "Shrug (Dumbbell)": "Dumbbell Shrug",
    "Shrug (Barbell)": "Barbell Shrug",
    "Overhead Press (Barbell)": "Standing Military Press",
    "Shoulder Press (Dumbbell)": "Dumbbell Shoulder Press",
    "Seated Shoulder Press (Machine)": "Machine Shoulder (Military) Press",
    "Arnold Press (Dumbbell)": "Arnold Dumbbell Press",
    "Lateral Raise (Dumbbell)": "Side Lateral Raise",
    "Lateral Raise (Cable)": "Cable Seated Lateral Raise",
    "Lateral Raise (Machine)": "Side Lateral Raise",
    "Front Raise (Dumbbell)": "Front Dumbbell Raise",
    "Rear Delt Reverse Fly (Dumbbell)": "Seated Bent-Over Rear Delt Raise",
    "Rear Delt Reverse Fly (Machine)": "Reverse Machine Flyes",
    "Face Pull": "Face Pull",
    "Upright Row (Cable)": "Upright Cable Row",
    "Bicep Curl (Barbell)": "Barbell Curl",
    "EZ Bar Biceps Curl": "EZ-Bar Curl",
    "Bicep Curl (Dumbbell)": "Dumbbell Bicep Curl",
    "Hammer Curl (Dumbbell)": "Hammer Curls",
    "Incline Dumbbell Curl": "Incline Dumbbell Curl",
    "Preacher Curl (Barbell)": "Preacher Curl",
    "Preacher Curl (Machine)": "Machine Preacher Curls",
    "Bicep Curl (Cable)": "Standing Biceps Cable Curl",
    "Concentration Curl": "Concentration Curls",
    "Triceps Pushdown": "Triceps Pushdown",
    "Triceps Rope Pushdown": "Triceps Pushdown - Rope Attachment",
    "Overhead Triceps Extension (Cable)": "Cable Rope Overhead Triceps Extension",
    "Triceps Extension (Dumbbell)": "Dumbbell One-Arm Triceps Extension",
    "Skullcrusher (Barbell)": "EZ-Bar Skullcrusher",
    "Close Grip Bench Press": "Close-Grip Barbell Bench Press",
    "Triceps Dip": "Dips - Triceps Version",
    "Triceps Dip (Assisted)": "Dip Machine",
    "Single Arm Triceps Pushdown (Cable)": "Triceps Pushdown",
    "Squat (Barbell)": "Barbell Squat",
    "Front Squat": "Front Barbell Squat",
    "Squat (Smith Machine)": "Smith Machine Squat",
    "Hack Squat (Machine)": "Hack Squat",
    "Leg Press (Machine)": "Leg Press",
    "Leg Extension (Machine)": "Leg Extensions",
    "Bulgarian Split Squat": "Split Squat with Dumbbells",
    "Lunge (Dumbbell)": "Dumbbell Lunges",
    "Goblet Squat": "Goblet Squat",
    "Romanian Deadlift (Barbell)": "Romanian Deadlift",
    "Romanian Deadlift (Dumbbell)": "Romanian Deadlift",
    "Seated Leg Curl (Machine)": "Seated Leg Curl",
    "Lying Leg Curl (Machine)": "Lying Leg Curls",
    "Hip Thrust (Barbell)": "Barbell Hip Thrust",
    "Hip Thrust (Machine)": "Barbell Hip Thrust",
    "Hip Abduction (Machine)": "Thigh Abductor",
    "Hip Adduction (Machine)": "Thigh Adductor",
    "Standing Calf Raise (Machine)": "Standing Calf Raises",
    "Seated Calf Raise": "Seated Calf Raise",
    "Calf Press (Machine)": "Calf Press On The Leg Press Machine",
    "Crunch": "Crunches",
    "Cable Crunch": "Cable Crunch",
    "Crunch (Machine)": "Ab Crunch Machine",
    "Hanging Leg Raise": "Hanging Leg Raise",
    "Lying Leg Raise": "Flat Bench Lying Leg Raise",
    "Russian Twist (Weighted)": "Russian Twist",
    "Ab Wheel": "Ab Roller",
    "Plank": "Plank",
    "Side Plank": "Side Bridge",
    "Dead Bug": "Dead Bug",
    "Treadmill": "Running, Treadmill",
    "Running": "Running, Treadmill",
    "Cycling": "Bicycling, Stationary",
    "Rowing Machine": "Rowing, Stationary",
    "Stair Machine": "Stairmaster",
    "Farmers Walk": "Farmer's Walk",
    "Wrist Curl (Barbell)": "Seated Palm-Up Barbell Wrist Curl",
}


def build(src):
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "..", "frontend", "exercises")
    db = {x["name"]: x for x in json.load(open(os.path.join(src, "dist", "exercises.json")))}
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    index = {}
    for ours, theirs in MATCH.items():
        x = db[theirs]
        folder = x["id"]
        os.makedirs(os.path.join(out, folder), exist_ok=True)
        imgs = []
        for i, img in enumerate(x["images"][:2]):
            dst = f"{folder}/{i}.jpg"
            if not os.path.exists(os.path.join(out, dst)):
                from PIL import Image  # shrink for phones: 600px wide is plenty in the app
                im = Image.open(os.path.join(src, "exercises", img)).convert("RGB")
                im.thumbnail((600, 600))
                im.save(os.path.join(out, dst), "JPEG", quality=72, optimize=True, progressive=True)
            imgs.append(dst)
        index[ours] = {"images": imgs, "steps": x["instructions"], "level": x.get("level"),
                       "also": x.get("secondaryMuscles") or [], "source": theirs}
    json.dump(index, open(os.path.join(out, "index.json"), "w"), indent=1, ensure_ascii=False)
    return index


if __name__ == "__main__":
    idx = build(sys.argv[1] if len(sys.argv) > 1 else "/tmp/fedb")
    print(f"{len(idx)} exercises")
