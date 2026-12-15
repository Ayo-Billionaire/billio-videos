"""alerts.py <data>: email Ayo only when something needs him. Each alert once a day at most. Env BREVO_KEY, ALERT_FROM, ALERT_TO."""
import datetime as dt, glob, json, os, sys, urllib.request
D = sys.argv[1]; now = dt.datetime.now(dt.timezone.utc); E = os.environ.get; A = D + "/alerts.json"
seen = json.load(open(A)) if os.path.exists(A) else {}
def p(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
msgs = []
def say(key, text, every_h=24):
    last = seen.get(key)
    if last and now - p(last) < dt.timedelta(hours=every_h): return
    msgs.append(text); seen[key] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
jobs = {os.path.basename(d.rstrip("/")): d for d in glob.glob(D + "/jobs/*/")}
st = lambda d: json.load(open(d + "state.json")) if os.path.exists(d + "state.json") else {}
future = [json.load(open(f))["slot"] for f in glob.glob(D + "/jobs/*/published.json")]
ahead = sum(1 for s in future if p(s) > now)
# 9 Dec (Ayo "ok", "why is it giving a false alarm?"): one dropped video while 2+ days (8 slots) are booked changes nothing
# for him, so it is noted silently. It still emails when fewer than 8 are booked; "failrun" (3 in a row), "slots" and
# "stock" below cover a real gap either way.
for j, d in jobs.items():
    s = st(d)
    if s.get("stage") != "failed" or ("failed:" + j) in seen: continue
    if ahead >= 8: seen["failed:" + j] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    else: say("failed:" + j, f"Video job {j} failed to build ({s.get('reason') or 'see the GitHub run'}). It was dropped, nothing was posted. Only {ahead} videos are booked ahead.", 24 * 365)
rvw = lambda d: json.load(open(d + "review.json")) if os.path.exists(d + "review.json") else {}
# 29 Nov: a built video whose review is a final fail can never post; counting it as stock hid an empty queue for a day
dead = lambda d: rvw(d).get("verdict") == "fail" and rvw(d).get("why") in ("script", "offensive", "render")
stock = sum(1 for d in jobs.values() if st(d).get("stage") in ("ready", "built") and not os.path.exists(d + "published.json") and not dead(d))
live = p(open(D + "/LIVE_SINCE").read().strip()) if os.path.exists(D + "/LIVE_SINCE") else now
warm = now - live > dt.timedelta(hours=30)   # the first day has no stock yet; stock and writer alerts start after it
day = sum(1 for s in future if now < p(s) <= now + dt.timedelta(hours=12))
# 30 Nov: the 24 h version fired in normal running (the slot a day away is booked after the next review, hours ahead of time).
# A real gap is the next 2 slots (12 h) not booked; "ahead < 3" covers the 3-forward rule.
if warm and day < 2: say("slots", f"Only {day} of the next 2 video slots (12 hours) have a video booked. {stock} videos are being made or fixed.", 6)
recent = sorted((st(d).get("at", ""), st(d).get("stage")) for d in jobs.values() if st(d).get("stage") in ("failed",) or os.path.exists(d + "published.json"))[-3:]
if len(recent) == 3 and all(x[1] == "failed" for x in recent): say("failrun", "The last 3 videos in a row were dropped. Something in the build or the review is broken; ask Claude to fix the Billionaire videos.", 24)
if warm and ahead + stock < 8: say("stock", f"Only {ahead} videos are scheduled ahead and {stock} are being made. Less than two days of videos left.")
# 15 Dec (Ayo: posting stopped a day before anyone acted): say how long the videos last, early, while there is time to fix it.
cover_h = (ahead + stock) * 6
if warm and cover_h < 96: say("cover", f"POSTING STOPS IN ABOUT {cover_h} HOURS: {ahead} videos booked, {stock} built or being made, target 24. The writer or the build is not keeping up; ask Claude to fix the Billionaire videos now.", 6)
newest = max([p(st(d)["created"]) for d in jobs.values() if st(d).get("created")] or [now - dt.timedelta(days=99)])
if warm and now - newest > dt.timedelta(hours=13) and ahead + stock < 24: say("writer", "The script writer added no video in its last 2 runs while the stock is short. Check the Claude routine 'Billionaire video writer'.")
cat = json.load(open(D + "/pool/catalog.json")); free = sum(1 for c in cat.values() if not [u for u in c["used"] if str(u).isdigit() and int(u) > max([int(x) for v in cat.values() for x in v["used"] if str(x).isdigit()] or [0]) - 20])
if free < 300: say("pictures", f"Only {free} pictures free to reuse left. The weekly picture job should add more; check the 'pictures' GitHub job.", 24 * 3)
kd = D + "/writer/keywords-date.txt"; ks = D + "/writer/keywords-status.txt"
if os.path.exists(kd):
    age = (now.date() - dt.date.fromisoformat(open(kd).read().strip())).days
    if age > 14: say("keywords-old", f"The TikTok keyword list is {age} days old. The Mac refreshes it when it is on; turn the Mac on and leave Chrome open for an hour. Videos still post, with older hashtags.", 24 * 3)
if os.path.exists(ks) and open(ks).read().startswith("FAIL"): say("keywords-fail", "The Mac could not refresh the TikTok keyword list: " + open(ks).read()[5:].strip()[:300] + " Videos still post with the last list.", 24)
# 9 Dec: a build that failed because the job was dropped (state "failed" just recorded) is the drop above, not a second
# problem; only a posting failure or a build failure that recorded no drop sends the "run" email.
jb = E("JOB") or ""; js = st(jobs[jb]) if jb in jobs else {}
dropped = js.get("stage") == "failed" and bool(js.get("at")) and now - p(js["at"]) < dt.timedelta(hours=2)
if E("PUB_FAILED") == "1" or (E("BUILD_FAILED") == "1" and not dropped) or (E("RUN_FAILED") == "1" and E("PUB_FAILED") is None):
    say("run", "The hourly video pipeline failed. Look at the latest 'pipeline' run on GitHub (billio-videos).", 6)
if msgs and not os.path.exists(D + "/STOP"):
    body = {"sender": {"email": E("ALERT_FROM"), "name": "Billionaire videos"}, "to": [{"email": E("ALERT_TO")}], "subject": ("URGENT " if any(m.startswith("POSTING STOPS") for m in msgs) else "") + "Billionaire videos: " + ("1 problem" if len(msgs) == 1 else f"{len(msgs)} problems"), "textContent": "\n\n".join(f"{n+1}. {m}" for n, m in enumerate(msgs)) + "\n\nTo stop everything, ask Claude to add the STOP file to billio-data."}
    if os.environ.get("SANDBOX") == "1": body["headers"] = {"X-Sib-Sandbox": "drop"}
    r = urllib.request.urlopen(urllib.request.Request("https://api.brevo.com/v3/smtp/email", json.dumps(body).encode(), {"api-key": E("BREVO_KEY"), "content-type": "application/json", "accept": "application/json"}), timeout=60)
    print("alert sent", r.status, len(msgs))
json.dump(seen, open(A, "w"), indent=1); print("alerts checked", len(msgs))
