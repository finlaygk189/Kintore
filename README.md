# 筋トレ Kintore

A free, private gym tracker in the style of Hevy, with everything Hevy charges Pro for and no limits. It runs on my own server over Tailscale, next to [Yotei](https://github.com/finlaygk189/Yotei) and Sekai.

- **Routines.** As many as you like, with target sets and reps. It starts with my four-day split (Chest & biceps, Legs, Back & triceps, Shoulders & core), and "Up next" follows on from the last one done.
- **Logging.** Last time's numbers sit next to each set; tap them to copy them in. Empty boxes take last time's numbers when you tick a set. Sets can be warm-up, drop or failure. Exercises can be weight, bodyweight, assisted, timed or distance. Works on any device: the workout in progress is saved on the phone and on the server.
- **Rest timer.** It starts when you tick a set, you can set it per exercise, and it has −15/+15 and skip. It beeps when rest is over, and it stays right even if the phone locks. Turn on Settings › Notifications and you also get a "Rest over" notification on a locked phone or in another app (on iPhone: open the https address, Add to Home Screen, and turn it on from the Home Screen app).
- **Plate maths.** Shows what goes on each side of the bar, using the plates your gym has.
- **Records.** Heaviest weight, estimated 1RM, best set, most reps, longest and farthest. You see them when you finish a workout, plus the best weight for each rep count.
- **Graphs.** Unlimited history: 1RM, heaviest, volume and reps over 3 months, a year or all time. Also workouts a week and a week streak.
- **Body.** Weight, body fat and tape measurements with graphs. Progress photos too: they're shrunk, location data is removed, they're kept on the server behind the login, and you can compare two side by side.
- **Hevy import.** In Hevy, export your workouts as CSV and pick the file in Settings. Running it again only adds new workouts. You can export everything back out in the same format.
- **Works with no signal.** Open the app from your home screen on the secure (https) address and it works in a gym with no signal: start a routine (last time's numbers included), log sets, finish. Finished workouts wait on the phone and upload by themselves when you're back online.
- **Exercise photos and how-to steps** for the whole built-in library, from [free-exercise-db](https://github.com/yuhonas/free-exercise-db) (public domain). Rebuild with `tools/exercise_media.py`.
- **Calendar** in History: the days you trained each month. Tap a day to open that workout.
- **Supersets.** Link exercises in a routine or mid-workout. The rest timer waits until you've done the last exercise in the superset.
- **Muscle heatmap.** A front and back body showing how many sets each muscle got in the last 7 days.
- **Yearly recap.** Workouts, hours, tonnes lifted, PRs, longest streak, favourite day, biggest gains, most-done exercises.
- **Social.** Invite mates with a one-use link from Settings › People. They get their own login, history and routines. The Social tab has a feed of everyone's workouts with PRs, likes and comments, plus a People page where you can copy a mate's routine. Body measurements and photos stay private to each person. Mates need to be on your Tailscale: share the machine with them from the Tailscale admin console.
- **Yotei.** Finishing a workout ticks that day's gym session in Yotei, named after the routine, so the split carries on correctly. Yotei's gym sessions get a "Start in Kintore" button.

## Running it

On the server (Yotei already set up at `~/Yotei`):

```bash
cd ~ && git clone https://github.com/finlaygk189/Kintore.git
cd Kintore && bash deploy/setup.sh
```

You log in with Yotei's password (leave the username box empty); mates use their username and password. Setup links the two apps, adds a hub tile, backs up nightly at 03:40 to `~/kintore-backups`, and serves on port 5070. With Tailscale HTTPS certificates on, it's also at `https://<machine>.<tailnet>.ts.net:8445`. Yotei's 04:00 update keeps it up to date, and Settings › Update › Update now (owner only) updates the whole server straight away.

On a PC, for trying things out:

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate   # Windows (source .venv/bin/activate elsewhere)
pip install -r requirements.txt
flask seed && flask run    # http://localhost:5070
```

Flask + SQLite back end, plain JavaScript front end with no build step. Your data (`kintore.db`, `photos/`) and `.env` never go into git.
