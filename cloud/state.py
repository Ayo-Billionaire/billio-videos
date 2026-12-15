"""state.py <data> <job> <built|failed|fixapply> [reason]: record a stage in jobs/<job>/state.json (and apply a reviewer fix)."""
import datetime as dt, json, os, sys
D, j, what = sys.argv[1:4]; d = f"{D}/jobs/{j}/"; now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
st = json.load(open(d + "state.json")) if os.path.exists(d + "state.json") else {}
if what == "fixapply":
    rv = json.load(open(d + "review.json")); art = json.load(open(d + "art.json")) if os.path.exists(d + "art.json") else {}
    # 29 Nov: the old cover fix [235, 392, 520, 520] put the picture's top at the big word's top (380), so the word stayed
    # covered and every video failed its last round. "safe" (and the old box) now means the band ABOVE the small words:
    # card y 18 to 318, while the small words start at y 340 or lower and the big word below them. At most 10 pictures
    # may be made small (the iNQ check needs the median picture to fill 45 % of the card); extra ones are skipped and noted.
    SAFE, OLD = [45, 18, 900, 300], [235, 392, 520, 520]
    small = lambda a: isinstance(a.get("art"), list) and a["art"][2] * a["art"][3] < 0.45 * 990 * 912
    for k, v in rv.get("art", {}).items():
        v = {"art": SAFE} if v == "safe" else dict(v)
        if v.get("art") in ("safe", OLD): v["art"] = SAFE
        if "art" in v and not small(art.get(k, {})) and sum(1 for a in art.values() if small(a)) >= 10:
            rv.setdefault("skipped", []).append(k); v.pop("art")
        art.setdefault(k, {}).update(v)
    json.dump(art, open(d + "art.json", "w"))
    if rv.get("picks"):
        pk = json.load(open(d + "picks.json")); cat = json.load(open(os.path.dirname(os.path.dirname(d.rstrip("/"))) + "/pool/catalog.json"))
        me = open(d + "number.txt").read().strip() if os.path.exists(d + "number.txt") else j
        # 9 Dec (Ayo "ok"): reviewer swaps kept picking pictures other videos already used, so 193, 195, 202 and 203 went over
        # extract.py's limit of 4 reused pictures and were dropped. Such a swap is now skipped (old picture stays, noted in
        # review.json "skipped_reused"), like a swap over the 2 MB build limit; the next review round can name an unused one.
        # 15 Dec (Ayo: reuse like iNQ): only a picture used by one of the 20 videos either side is refused, like extract.py
        near = lambda u: str(u) != str(me) and str(u).isdigit() and str(me).isdigit() and abs(int(u) - int(me)) < 20
        other = lambda i: i in cat and any(near(u) for u in cat[i].get("used", []))
        for k, v in rv["picks"].items():
            if v not in cat or not (0 < cat[v].get("bytes", 0) <= 1_900_000): continue   # a swap over the 2 MB build limit is skipped
            if other(v) or v in pk.values():
                rv.setdefault("skipped_reused", []).append(k); continue
            pk[k] = v
        json.dump(pk, open(d + "picks.json", "w"))
    if rv.get("plan_colours"):
        pf = d + "plan.final.json"
        if os.path.exists(pf):
            pl = json.load(open(pf))
            for k, c in rv["plan_colours"].items(): pl[int(k) - 1][5] = c
            json.dump(pl, open(pf, "w"))
        else: json.dump(rv["plan_colours"], open(d + "colours.json", "w"))
    rv["applied"] = True; json.dump(rv, open(d + "review.json", "w"), indent=1); st.update(stage="ready", fixed=st.get("fixed", 0) + 1)
else:
    st.update(stage=what, at=now); st["reason"] = sys.argv[4][:300] if len(sys.argv) > 4 else ""
    if what == "built" and os.path.exists(d + "review.json"):
        rv = json.load(open(d + "review.json"))
        # record.sh resets to origin/main first, so the "applied" mark from the fix step is gone here: a fix review that
        # reached a successful build is always retired, or plan.py rebuilds the same fix every hour (it did, 26 Nov).
        if rv.get("verdict") == "fix":
            st["fixed"] = st.get("fixed", 0) + 1; rv["applied"] = True
            json.dump(rv, open(d + f"review-{st['fixed']}.json", "w"), indent=1); os.remove(d + "review.json")
json.dump(st, open(d + "state.json", "w"), indent=1); print(j, st["stage"])
