"""niche.py: the series niche guard (Ayo, 14 Dec 2026). Lives in the pipeline repo, which the writer cannot edit.

The series is success and achievement motivation: a coach pushing someone who chases a dream to stop waiting, own it,
stay disciplined, push through failure and act today (the videos below 140, from the books and the Goal Billionaire podcast).
In December the writer's own scripts drifted into life events: moving back to parents, a first baby, a gym, swimming,
a manager's feedback, cups of tea. Every original script must pass this before it is built (doctor.py, plan.py) and
again before it is booked (publish.py). Book and podcast passages are judged by their source and are not checked here.

ok(job_dir) -> (True, "") or (False, reason)."""
import json, os, re, sys

OFFNICHE = re.compile(r"\b(parents?|mum|mom|dad|father|mother|bab(?:y|ies)|pregnan\w*|child(?:ren|hood)?|kids?|sons?|daughters?|"
                      r"husband|wife|marri\w*|wedding|divorce\w*|boyfriend|girlfriend|partner|swim\w*|pool|gym|driving|driver|"
                      r"classmates?|bedroom|accent|illness|ill|sick|hospital|doctor|injur\w*|apolog\w*|sorry|manager|boss|"
                      r"grief|funeral|tea|kettle|coffee|sofa|bedtime|window|jaw|pet|dog|cat|holiday|christmas|birthday|wedding|"
                      r"school|exam|classroom|teacher|neighbou?rs?|house|flat|moved? (?:back|out) (?:home|of|into)|moved (?:back|out|away|to)|moving (?:back|out|home|house|away|to a new))\b", re.I)
SOFT = re.compile(r"\b(maybe|perhaps|allowed to|it is okay|it's okay|gentle|gently|kind to yourself|take it slowly|"
                  r"breathe|hug|cry|tears|lonely|ashamed|embarrass\w*|stung|sting\w*|unclench)\b", re.I)

# 22 Dec 2026 (Ayo: "make more of what did well, and stop any of those that didn't do well completely"). From 208 videos:
# belief and calm held most viewers, no excuses and hard times had the biggest hits; goals, ambition and money lost them.
# From job 273 every video, any source, names one of these in source.json "theme"; anything else is never built or booked.
THEMES = ("believe", "calm", "hard times", "no excuses")
THEMES_FROM = 273
STOPPED = re.compile(r"\b(money|income|salary|wages?|wealth\w*|rich|riches|ambition\w*|ambitious|"
                     r"(?:big|bigger|biggest|small|smaller|safe) goals?|goals? (?:big|bigger)|set (?:a|your|one) (?:new )?goals?|"
                     r"success mindset|playing it safe|plan (?:your|the) (?:day|week)|priorit\w+|split\w* your focus)\b", re.I)


def lines_of(d):
    j = os.path.basename(os.path.normpath(d))
    try:
        o = json.load(open(os.path.join(d, "opts.json")))
    except Exception:
        return []
    v = o.get(j) or (list(o.values())[0] if o else [])
    return [x for x in v if isinstance(x, str)]


def is_original(d):
    try:
        return str(json.load(open(os.path.join(d, "source.json"))).get("source", "")).startswith("original")
    except Exception:
        return True   # no source record: treat as the writer's own and check it


def check(lines):
    if not lines:
        return False, "niche: no script found"
    text = " ".join(lines)
    off = sorted({m.group(0).lower() for m in OFFNICHE.finditer(text)})
    if off:
        return False, "niche: life event words (" + ", ".join(off) + ")"
    if re.match(r"(you|your|someone|sometimes|a close|an old|money|there is something|people)\b", lines[0], re.I) and re.search(r",\s+and\s+", lines[0]):
        return False, "niche: line 1 sets a personal scene ('" + lines[0][:60] + "'); the series opens on a truth or a push"
    soft = [m.group(0).lower() for m in SOFT.finditer(text)]
    if len(soft) >= 2:
        return False, "niche: soothing tone (" + ", ".join(soft) + "); the series pushes, it does not comfort"
    if sum(1 for l in lines if re.match(r"(maybe|perhaps)\b", l, re.I)):
        return False, "niche: 'maybe' lines guess at the viewer's private life"
    return True, ""


def stopped(lines):
    """The topics Ayo stopped on 22 Dec 2026: goals, ambition, money."""
    # a passing word is fine (video 87 says "business", 227 says "goal" and both did well): line 1, or twice, means it is the topic
    first = STOPPED.search(lines[0]) if lines else None
    hits = [m.group(0).lower() for m in STOPPED.finditer(" ".join(lines))]
    hit = sorted(set(hits)) if first or len(hits) >= 2 else []
    return (False, "theme: a stopped topic, goals, ambition or money (" + ", ".join(hit) + ")") if hit else (True, "")


def theme_ok(d):
    try:
        if int(os.path.basename(os.path.normpath(d))) < THEMES_FROM: return True, ""
    except ValueError:
        return True, ""
    try:
        t = str(json.load(open(os.path.join(d, "source.json"))).get("theme", "")).strip().lower()
    except Exception:
        t = ""
    if t not in THEMES:
        return False, "theme: '" + t + "' is not one of " + ", ".join(THEMES)
    return stopped(lines_of(d))


def ok(d):
    good, why = theme_ok(d)
    if not good or not is_original(d):
        return good, why
    return check(lines_of(d))


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(os.path.basename(os.path.normpath(d)), *ok(d))
