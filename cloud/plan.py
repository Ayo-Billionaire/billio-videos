"""plan.py <data>: print the job id to build now, or nothing. A job is built when the writer marked it ready (state.json stage ready)
or the reviewer asked for a fix (review.json verdict fix, at most 3 rounds; fixes stack since 29 Nov). STOP file in the data repo stops everything."""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import niche
D = sys.argv[1]
if os.path.exists(D + "/STOP"): sys.exit(0)
for d in sorted(glob.glob(D + "/jobs/*/")):
    j = os.path.basename(d.rstrip("/"))
    st = json.load(open(d + "state.json")) if os.path.exists(d + "state.json") else {}
    rv = json.load(open(d + "review.json")) if os.path.exists(d + "review.json") else {}
    if st.get("stage") == "ready" or (st.get("stage") == "built" and rv.get("verdict") == "fix" and rv.get("round", 1) <= 6 and rv.get("applied") != True):
        if not niche.ok(d)[0]: continue   # 14 Dec: never build an off niche script (doctor drops it)
        print(j); break
