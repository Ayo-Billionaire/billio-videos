"""publish.py: schedule every reviewed, passed video in the next slot that is free on ALL three channels (00, 06, 12, 18 Lagos).
TikTok + Instagram go into the cloud refill list (Worker billionaire-refill feeds Buffer, 10 per channel cap). YouTube is uploaded
directly with a publish time (yt_upload.py). Never posts now, never stacks a slot, never posts the same job twice.
Env: DATA (data repo path), BUFFER_KEY, BUFFER_ORG, CF_ACCOUNT, CF_TOKEN, YT_KEY. --dry reads everything and changes nothing."""
import datetime as dt, glob, json, os, sys, urllib.parse, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import yt_upload, niche
UTC, LAGOS = dt.timezone.utc, dt.timezone(dt.timedelta(hours=1)); LEAD = dt.timedelta(minutes=40)   # 29 Nov: was 2 h, which left midnight empty; slots under 2 h away go straight to Buffer below
NS = "0d1a574e1ba84c1b8d832bcff4ce7550"; MEDIA = "https://noqode-media.noqodepro.workers.dev/v/"
E_ = os.environ.get; DRY = "--dry" in sys.argv
TEST_MIN = int(E_("TEST_MIN") or 0)
BOOK_AHEAD = 12   # 15 Dec: slots booked ahead (3 days); the rest of the passed videos are the reserve
SLOT_AT = E_("SLOT_AT") or ""   # 29 Nov: hand rescue of an empty slot: force this slot, TikTok + IG straight into Buffer as scheduled posts   # hand-started test: post the first passed video this many minutes from now
def now(): return dt.datetime.now(UTC)
def parse(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC).replace(second=0, microsecond=0)
def iso(t): return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
def http(url, data=None, headers=None, method=None, timeout=120):
    r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0", **(headers or {})}, method=method), timeout=timeout)
    return r.read()
def buf(q, v=None):
    d = json.loads(http("https://api.buffer.com", json.dumps({"query": q, "variables": v or {}}).encode(), {"Authorization": "Bearer " + E_("BUFFER_KEY"), "Content-Type": "application/json"}, "POST"))
    if d.get("errors") or not d.get("data"): raise SystemExit("Buffer error " + str(d.get("errors"))[:200])
    return d["data"]
def kv(key, data=None, method=None):
    u = f"https://api.cloudflare.com/client/v4/accounts/{E_('CF_ACCOUNT')}/storage/kv/namespaces/{NS}/values/" + urllib.parse.quote(key, safe="")
    return http(u, data, {"Authorization": "Bearer " + E_("CF_TOKEN"), "Content-Type": "application/octet-stream"}, method or ("PUT" if data is not None else "GET"), 300)
WROTE = {}   # 29 Nov: KV reads can be up to a minute stale; items this run wrote are always kept, so a stale read never drops them
def refill_list():
    try: got = json.loads(kv("vrefill:queue"))
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
        got = []
    ids = {i["id"] for i in got}
    return got + [i for k, i in WROTE.items() if k not in ids and parse(i["when"]) > now()]
def channels():
    return {c["service"]: c["id"] for c in buf("query($i:ChannelsInput!){channels(input:$i){id service isDisconnected isLocked}}", {"i": {"organizationId": E_("BUFFER_ORG")}})["channels"] if not c["isDisconnected"] and not c["isLocked"]}
def busy(ch, yt_slots):
    b = set(yt_slots); after = ""
    while True:
        p = buf('{posts(first:100%s,input:{organizationId:%s,filter:{status:[scheduled,sending]}}){pageInfo{hasNextPage endCursor} edges{node{dueAt channelId}}}}' % (after, json.dumps(E_("BUFFER_ORG"))))["posts"]
        b |= {parse(e["node"]["dueAt"]) for e in p["edges"] if e["node"]["dueAt"] and e["node"]["channelId"] in ch.values()}
        if not p["pageInfo"]["hasNextPage"]: break
        after = ',after:"%s"' % p["pageInfo"]["endCursor"]
    b |= {parse(i["when"]) for i in refill_list()}
    return b
def next_slot(taken, at):
    t = at.astimezone(LAGOS).replace(hour=0, minute=0, second=0, microsecond=0)
    for _ in range(400):
        if t >= at + LEAD and t.astimezone(UTC) not in taken: return t.astimezone(UTC)
        t += dt.timedelta(hours=6)
    raise SystemExit("no free slot in 100 days")
def captions(c):
    tags = " ".join("#" + t.lstrip("#").lower().replace(" ", "") for t in c["hashtags"])
    body = "\n".join(l for l in c["caption"].strip().splitlines() if not l.strip().startswith("#")).strip()
    social = f'{body}\n\n{tags}'
    return social, c["title"].strip(), f'{c["youtube_description"].strip()}\n\n{tags}', [t.lstrip("#") for t in c["hashtags"]]
def ready(data):
    out = []
    for d in sorted(glob.glob(data + "/jobs/*/")):
        st = json.load(open(d + "state.json")) if os.path.exists(d + "state.json") else {}
        rv = json.load(open(d + "review.json")) if os.path.exists(d + "review.json") else {}
        if st.get("stage") == "built" and rv.get("verdict") == "pass" and not os.path.exists(d + "published.json"):
            if not niche.ok(d)[0]: print(os.path.basename(d.rstrip("/")), "not booked:", niche.ok(d)[1]); continue   # 14 Dec: last line of defence
            out.append(d)
    return out
def publish(d, slot, ch, video):
    n = open(d + "number.txt").read().strip(); c = json.load(open(d + "caption.json")); social, title, desc, tags = captions(c)
    slug = f"{n}-{c.get('slug', 'billio')}".lower(); slug = "".join(x for x in slug if x.isalnum() or x == "-")[:60] + ".mp4"
    if DRY: print("DRY", n, "->", slot.astimezone(LAGOS).strftime("%a %d %b %H:%M"), slug, len(social), "chars"); return None
    kv("vid:" + slug, open(video, "rb").read())
    # 29 Nov: Cloudflare KV can answer 404 for up to a minute after a write (140 failed this way). Wait and retry.
    got = -1
    for wait in (0, 15, 30, 45, 60, 90):
        time.sleep(wait)
        try: got = len(http(MEDIA + slug, timeout=180)); break
        except urllib.error.HTTPError as e:
            if e.code != 404: raise
            print("media not visible yet, retrying", n)
    if got < 0: raise SystemExit(f"media URL still 404 after 4 minutes for {slug}")
    if got != os.path.getsize(video): raise SystemExit(f"media URL served {got} bytes, file is {os.path.getsize(video)}")
    base = {"schedulingType": "automatic", "mode": "customScheduled", "dueAt": iso(slot), "assets": [{"video": {"url": MEDIA + slug}}], "text": social}
    items = [{"id": slug[:-4] + ":tiktok", "platform": "tiktok", "when": iso(slot), "input": {**base, "channelId": ch["tiktok"]}},
             {"id": slug[:-4] + ":instagram", "platform": "instagram", "when": iso(slot), "input": {**base, "channelId": ch["instagram"], "metadata": {"instagram": {"type": "reel", "shouldShareToFeed": True}}}}]
    direct = SLOT_AT or (not TEST_MIN and slot - now() < dt.timedelta(hours=2))   # the hourly refill Worker could miss a slot this close
    if direct:
        for i in items:
            try: kv("vrefill:done:" + i["id"]); print("already posted", i["platform"]); continue
            except urllib.error.HTTPError as e:
                if e.code != 404: raise
            c = buf("mutation($i:CreatePostInput!){createPost(input:$i){... on PostActionSuccess{post{id status dueAt}} ... on MutationError{message}}}", {"i": i["input"]})["createPost"]
            if not c.get("post"): raise SystemExit(i["platform"] + " Buffer refused: " + str(c.get("message")))
            kv("vrefill:done:" + i["id"], json.dumps({"post": c["post"]["id"], "at": iso(now()), "slot": iso(slot)}).encode())
            print("BUFFER", i["platform"], c["post"]["id"], c["post"]["status"], c["post"]["dueAt"])
    elif TEST_MIN:   # straight into Buffer (same mutation as the refill Worker), marked done so the Worker never repeats it
        for i in items:
            try: kv("vrefill:done:" + i["id"]); print("already posted", i["platform"]); continue   # a retry never posts twice
            except urllib.error.HTTPError as e:
                if e.code != 404: raise
            ti = {k: v for k, v in i["input"].items() if k != "dueAt"} | {"mode": "shareNow"}   # Buffer Free holds 10 scheduled per channel; shareNow is outside that cap
            c = buf("mutation($i:CreatePostInput!){createPost(input:$i){... on PostActionSuccess{post{id status dueAt}} ... on MutationError{message}}}", {"i": ti})["createPost"]
            if not c.get("post"): raise SystemExit(i["platform"] + " Buffer refused: " + str(c.get("message")))
            kv("vrefill:done:" + i["id"], json.dumps({"post": c["post"]["id"], "at": iso(now()), "test": True}).encode())
            print("BUFFER", i["platform"], c["post"]["id"], c["post"]["status"], c["post"]["dueAt"])
    else:
        q = [i for i in refill_list() if parse(i["when"]) > now() and i["id"] not in {x["id"] for x in items}]
        kv("vrefill:queue", json.dumps(sorted(q + items, key=lambda i: (i["when"], i["id"]))).encode())
        for wait in (5, 15, 30, 45, 60):   # 29 Nov: the read back can be stale for up to a minute after the write (141 failed this way)
            time.sleep(wait)
            try: back = {i["id"] for i in json.loads(kv("vrefill:queue"))}
            except urllib.error.HTTPError: back = set()
            if {x["id"] for x in items} <= back: break
            print("refill list not visible yet, retrying", n)
        else: raise SystemExit("refill list read back is missing the new items after 2.5 minutes")
        WROTE.update({x["id"]: x for x in items})
    yslot = max(slot, now() + dt.timedelta(minutes=32)) if (TEST_MIN or SLOT_AT) else slot   # yt_upload refuses a publish time under 30 min away
    job = {"file": video, "title": title, "description": desc, "tags": tags, "when": iso(yslot)}
    json.dump(job, open(d + "yt.json", "w")); yt_upload.main([d + "yt.json"])
    rec = {"slot": iso(slot), "slug": slug, "at": iso(now())}; json.dump(rec, open(d + "published.json", "w"), indent=1); return rec
def record(data, d):
    """Make the writer see this video as published: spoken script and pictures."""
    k = open(d + "key.txt").read().strip(); n = open(d + "number.txt").read().strip(); lines = json.load(open(d + "opts.json"))[k]
    p = json.load(open(data + "/writer/published.json")); p["spoken"][f"{n}-cloud"] = " ".join(lines); json.dump(p, open(data + "/writer/published.json", "w"), indent=0)
    cat = json.load(open(data + "/pool/catalog.json"))
    for i in json.load(open(d + "picks.json")).values():
        if i in cat and n not in cat[i]["used"]: cat[i]["used"].append(n)
    json.dump(cat, open(data + "/pool/catalog.json", "w"), indent=0)
    u = json.load(open(data + "/writer/used-episodes.json")); e = json.load(open(d + "source.json")).get("episode")
    if e is not None and int(e) not in u: u.append(int(e)); json.dump(sorted(u), open(data + "/writer/used-episodes.json", "w"))
def cleanup(data):
    """Delete hosted video files two days after their slot (KV free space is 1 GB)."""
    for f in glob.glob(data + "/jobs/*/published.json"):
        r = json.load(open(f))
        if not r.get("cleaned") and parse(r["slot"]) < now() - dt.timedelta(days=2):
            if not DRY: kv("vid:" + r["slug"], method="DELETE"); r["cleaned"] = iso(now()); json.dump(r, open(f, "w"), indent=1)
            print("cleaned", r["slug"])
def main():
    data = E_("DATA"); todo = ready(data); cleanup(data)
    if not todo: print("nothing to publish"); return
    ch = channels()
    if not {"tiktok", "instagram"} <= set(ch): raise SystemExit("TikTok or Instagram missing or locked in Buffer")
    h = {"Authorization": "Bearer " + yt_upload.token(json.loads(E_("YT_KEY")))}; titles, ys = yt_upload.existing(h)
    taken = busy(ch, {parse(s + ":00Z") for s in ys})
    # 15 Dec (Ayo: "do what is best so this doesnt happen again"): book at most 3 days (12 slots) ahead. Every other passed
    # video waits unbooked as the RESERVE, so a pulled or failed video's slot is refilled from it on the next hourly run,
    # and pulling a batch never empties the calendar again (14 Dec: 9 of 10 pulled, nothing left, posting stopped).
    ahead = sum(1 for f in glob.glob(data + "/jobs/*/published.json") if parse(json.load(open(f))["slot"]) > now())
    room = 1 if (TEST_MIN or SLOT_AT) else max(0, min(4, BOOK_AHEAD - ahead))
    print("booked ahead", ahead, "reserve waiting", max(0, len(todo) - room))
    for d in todo[:room]:
        video = d + "result/test.mp4"
        if not os.path.exists(video): print("no video file for", d); continue
        slot = parse(SLOT_AT) if SLOT_AT else (now() + dt.timedelta(minutes=TEST_MIN)).replace(second=0, microsecond=0) if TEST_MIN else next_slot(taken, now())
        if SLOT_AT and slot in taken: raise SystemExit("forced slot is already taken")
        rec = publish(d, slot, ch, video); taken.add(slot)
        if rec: record(data, d); print("SCHEDULED", open(d + "number.txt").read().strip(), slot.astimezone(LAGOS).strftime("%a %d %b %H:%M Lagos"))
if __name__ == "__main__": main()
