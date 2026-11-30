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
for j, d in jobs.items():
    s = st(d)
    if s.get("stage") == "failed": say("failed:" + j, f"Video job {j} failed to build ({s.get('reason') or 'see the GitHub run'}). It was dropped, nothing was posted.", 24 * 365)
future = [json.load(open(f))["slot"] for f in glob.glob(D + "/jobs/*/published.json")]
ahead = sum(1 for s in future if p(s) > now)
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
newest = max([p(st(d)["created"]) for d in jobs.values() if st(d).get("created")] or [now - dt.timedelta(days=99)])
if warm and now - newest > dt.timedelta(hours=36): say("writer", "The script writer has not added a video for over 36 hours. Check the Claude routine 'Billionaire video writer'.")
cat = json.load(open(D + "/pool/catalog.json")); free = sum(1 for c in cat.values() if not c["used"])
if free < 300: say("pictures", f"Only {free} unused pictures left. The weekly picture job should add more; check the 'pictures' GitHub job.", 24 * 3)
kd = D + "/writer/keywords-date.txt"; ks = D + "/writer/keywords-status.txt"
if os.path.exists(kd):
    age = (now.date() - dt.date.fromisoformat(open(kd).read().strip())).days
    if age > 14: say("keywords-old", f"The TikTok keyword list is {age} days old. The Mac refreshes it when it is on; turn the Mac on and leave Chrome open for an hour. Videos still post, with older hashtags.", 24 * 3)
if os.path.exists(ks) and open(ks).read().startswith("FAIL"): say("keywords-fail", "The Mac could not refresh the TikTok keyword list: " + open(ks).read()[5:].strip()[:300] + " Videos still post with the last list.", 24)
if os.environ.get("RUN_FAILED") == "1": say("run", "The hourly video pipeline failed. Look at the latest 'pipeline' run on GitHub (billio-videos).", 6)
if msgs and not os.path.exists(D + "/STOP"):
    body = {"sender": {"email": E("ALERT_FROM"), "name": "Billionaire videos"}, "to": [{"email": E("ALERT_TO")}], "subject": "Billionaire videos: " + ("1 problem" if len(msgs) == 1 else f"{len(msgs)} problems"), "textContent": "\n\n".join(f"{n+1}. {m}" for n, m in enumerate(msgs)) + "\n\nTo stop everything, ask Claude to add the STOP file to billio-data."}
    if os.environ.get("SANDBOX") == "1": body["headers"] = {"X-Sib-Sandbox": "drop"}
    r = urllib.request.urlopen(urllib.request.Request("https://api.brevo.com/v3/smtp/email", json.dumps(body).encode(), {"api-key": E("BREVO_KEY"), "content-type": "application/json", "accept": "application/json"}), timeout=60)
    print("alert sent", r.status, len(msgs))
json.dump(seen, open(A, "w"), indent=1); print("alerts checked", len(msgs))
