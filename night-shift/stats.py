"""Lifetime stats for each character, kept in stats.json apart from the board.

A character earns from the work it does, in every project. What it earned stays with it: after a
change of character on a job, only what happens from then on counts for the new one. The board
drops old threads, so the ledger remembers for itself what it has counted."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

import system
import themes

KINDS = ("coding", "testing", "art", "research", "writing")
TITLES = {"coding": "Coder", "testing": "Tester", "art": "Artist", "research": "Researcher", "writing": "Writer"}
GAP = 45 * 60          # seconds; a longer silence while working is not counted
PER_HOUR, PER_ITEM = 10, 5
KEEP_SEEN, KEEP_UPS = 400, 30
# For work that doesn't say what kind it is, the task's own words decide.
GUESS = [(k, re.compile(p, re.I)) for k, p in (
    ("testing", r"\b(tests?|testing|verif\w*|check\w*|qa|review\w*|audit\w*)\b"),
    ("art", r"\b(art|paint\w*|draw\w*|icons?|images?|pictures?|portraits?|logos?|sprites?|design\w*|look|video)\b"),
    ("research", r"\b(research\w*|search\w*|find\w*|explor\w*|investigat\w*|compare\w*|read\w*)\b"),
    ("writing", r"\b(writ\w*|docs?|document\w*|readme|notes?|plan\w*|report\w*|text|story)\b"),
    ("coding", r"\b(code|coding|fix\w*|build\w*|implement\w*|refactor\w*|bugs?|api|server|page|site|app|install\w*|deploy\w*)\b"))]


def empty():
    return {"jobs": {}, "ups": []}


def load(home):
    try:
        ledger = json.loads((home / "stats.json").read_text(encoding="utf-8"))
        return ledger if isinstance(ledger.get("jobs"), dict) else empty()
    except FileNotFoundError:
        return empty()


def store(home, ledger):
    tmp = home / "stats.tmp"
    tmp.write_text(json.dumps(ledger, separators=(",", ":")), encoding="utf-8")
    system.replace(tmp, home / "stats.json")


def character(name):
    """"Maya 2" is Maya. A name given by hand that is no painted person earns nothing."""
    base = name.split(" ")[0]
    return base if base in themes.PEOPLE else None


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def category(agent):
    """(kind, how it is known): "chosen" on the page, "reported" by the agent or seen in its work, or a "guess"."""
    if agent.get("chosen") in KINDS:
        return agent["chosen"], "chosen"
    known = agent.get("activity") or agent.get("kind")
    if known in KINDS:
        return known, "reported"
    guess = next((k for k, words in GUESS if words.search(agent.get("assignment") or "")), "")
    return guess, "guess" if guess else ""


def refile(rec, kind):
    """A corrected category moves what the job has earned so far."""
    for got in rec["got"].values():
        for part in ("seconds", "finished"):
            if got[part]:
                got[part] = {kind: sum(got[part].values())}
    rec["kind"] = kind


def share():
    """What one character got out of one job."""
    return {"seconds": {}, "finished": {}, "days": {}, "night": False, "last": 0}


def gathered(ledger, only=None):
    """Each character's totals: the sum of what it got out of every job."""
    people = {}
    for rec in ledger["jobs"].values():
        for name, got in rec["got"].items():
            if only and name != only:
                continue
            who = people.setdefault(name, {**share(), "jobs": 0})
            who["jobs"] += 1
            for part in ("seconds", "finished"):
                for kind, value in got[part].items():
                    who[part][kind] = who[part].get(kind, 0) + value
            for day, (seconds, done) in got["days"].items():
                total_day = who["days"].setdefault(day, [0, 0])
                total_day[0] += seconds
                total_day[1] += done
            who["night"] = who["night"] or got["night"]
            who["last"] = max(who["last"], got["last"])
    return people


def project_of(job, rec):
    """The studio a job was done in. A cloud job's key names it, for jobs recorded before this was kept."""
    session = job.split("|", 1)[0]
    return rec.get("project") or (session[6:] if session.startswith("cloud:") else "")


def projects(ledger, names):
    """For each character, what it did in each project: [project, hours, jobs, finished], most hours first."""
    found = {}
    for job, rec in ledger["jobs"].items():
        studio = project_of(job, rec)
        for name, got in rec["got"].items():
            row = found.setdefault(name, {}).setdefault(studio, [0, 0, 0])
            row[0] += sum(got["seconds"].values())
            row[1] += 1
            row[2] += sum(got["finished"].values())
    return {name: [[names.get(s, s), round(seconds / 3600, 1), jobs, done]
                   for s, (seconds, jobs, done) in sorted(rows.items(), key=lambda r: r[1], reverse=True)]
            for name, rows in found.items()}


def level(xp):
    """Level 2 at 20 points, then each level asks 20 more than the one before."""
    n = 1
    while xp >= 10 * n * (n + 1):
        n += 1
    return n


def points(who, kind):
    return who["seconds"].get(kind, 0) / 3600 * PER_HOUR + who["finished"].get(kind, 0) * PER_ITEM


def total(who):
    return sum(points(who, k) for k in (*KINDS, "other"))


def level_of(ledger, name):
    who = gathered(ledger, name).get(name)
    return level(total(who)) if who else 1


def day_of(got, at):
    local = datetime.fromtimestamp(at)
    day = got["days"].setdefault(local.date().isoformat(), [0, 0])
    # Only recent days matter, for the mood.
    old = (local - timedelta(days=7)).date().isoformat()
    got["days"] = {d: v for d, v in got["days"].items() if d >= old}
    return local, day


def see(ledger, job, name, agent, project, news=True):
    """Count what happened on one job since it was last seen."""
    at, working = when(agent["touched"]), agent["status"] == "working"
    old = ledger["jobs"].get(job)
    rec = old or {"who": name, "got": {}, "at": at, "on": False, "kind": "other", "seen": [], "done": False}
    ledger["jobs"][job] = rec
    if rec.get("chosen") and not agent.get("chosen"):
        agent["chosen"] = rec["chosen"]   # a cloud thread that left the board and came back
    if agent.get("chosen") and agent["chosen"] != rec.get("chosen"):
        refile(rec, agent["chosen"])
        rec["chosen"] = agent["chosen"]
    if rec["who"] != name:
        # A new character on this job: nothing from before the change is theirs.
        rec.update(who=name, at=max(at, datetime.now(timezone.utc).timestamp()) if news else at, on=False)
    kind = category(agent)[0] or "other"
    gap = at - rec["at"] if rec["on"] and 0 < at - rec["at"] <= GAP else 0
    marks = []
    for shot in agent.get("snapshots") or []:
        if shot.get("post") or shot.get("step"):
            mark = hashlib.sha256(f'{shot["time"]}\n{shot["text"]}'.encode()).hexdigest()[:12]
            if mark not in rec["seen"]:
                marks.append((mark, when(shot["time"])))
    # A whole job counts once when it is done, however many turns it takes.
    completed = agent["status"] == "done" and not rec["done"]
    # The job is theirs once they have it to begin with, or earn something on it later.
    if name not in rec["got"] and (not rec["got"] or working or gap or marks or completed):
        before = level_of(ledger, name) if news else 1
        rec["got"][name] = share()
    elif name in rec["got"]:
        before = level_of(ledger, name) if news and (gap or marks or completed) else None
    else:
        before = None
    got = rec["got"].get(name)
    if got:
        if gap:
            what = rec["kind"]
            got["seconds"][what] = got["seconds"].get(what, 0) + gap
            local, day = day_of(got, at)
            day[0] += gap
            got["night"] = got["night"] or local.hour < 5
        for mark, done_at in marks + ([(None, at)] if completed else []):
            got["finished"][kind] = got["finished"].get(kind, 0) + 1
            day_of(got, done_at)[1][1] += 1
        got["last"] = max(got["last"], at)
        rec["seen"] = (rec["seen"] + [m for m, _ in marks])[-KEEP_SEEN:]
        rec["done"] = rec["done"] or completed
    rec.update(at=max(at, rec["at"]), on=working, kind=kind if working else rec["kind"])
    agent["category"] = list(category(agent))
    if news and old and before and (gap or marks or completed):
        after = level_of(ledger, name)
        if after > before:
            ledger["ups"] = (ledger["ups"] + [{"who": name, "level": after, "time": agent["touched"], "project": project}])[-KEEP_UPS:]


def job_of(agent):
    return f'{agent["session"]}|{agent.get("id") or agent["role"]}'


def observe(ledger, data):
    """Look over every agent on the board."""
    for studio in data["studios"]:
        # Kept, so that a project is still named after its studio has left the board.
        ledger.setdefault("projects", {})[studio["id"]] = studio["name"]
        for agent in studio["agents"]:
            name = character(agent["name"])
            if name:
                see(ledger, job_of(agent), name, agent, studio["id"])
                ledger["jobs"][job_of(agent)]["project"] = studio["id"]


def mood(who, working, now):
    today = who["days"].get(datetime.fromtimestamp(now).date().isoformat(), [0, 0])
    if today[0] >= 6 * 3600:
        return "Tired"
    if today[1] >= 3:
        return "On a roll"
    if working:
        return "Busy"
    return "Fresh" if now - who["last"] < 3 * 86400 else "Resting"


def badges(who):
    seconds, done = sum(who["seconds"].values()), sum(who["finished"].values())
    return [name for name, has in (
        ("First finish", done >= 1), ("10 finished", done >= 10), ("100 finished", done >= 100),
        ("10 hours", seconds >= 36000), ("100 hours", seconds >= 360000), ("Night owl", who["night"]),
        ("All-rounder", all(who["seconds"].get(k, 0) >= 3600 for k in KINDS))) if has]


def summary(ledger, data, now=None):
    """What the page shows."""
    now = now or datetime.now(timezone.utc).timestamp()
    busy = {character(a["name"]) for s in data["studios"] for a in s["agents"] if a["status"] == "working"}
    people = {}
    worked = projects(ledger, ledger.get("projects", {}))
    for name, who in gathered(ledger).items():
        xp = total(who)
        best = max(KINDS, key=lambda k: points(who, k))
        n = level(xp)
        low, high = 10 * n * (n - 1), 10 * n * (n + 1)
        skills = {}
        for k in KINDS:
            p = points(who, k)
            m = level(p)
            skills[k] = [m if p else 0, int((p - 10 * m * (m - 1)) / (20 * m) * 100) if p else 0]
        people[name] = {"jobs": who["jobs"], "hours": round(sum(who["seconds"].values()) / 3600, 1),
                        "finished": sum(who["finished"].values()), "level": n, "next": int((xp - low) / (high - low) * 100),
                        "title": TITLES[best] if points(who, best) else "Newcomer", "skills": skills,
                        "mood": mood(who, name in busy, now), "badges": badges(who), "projects": worked[name]}
    return {"people": people, "ups": ledger["ups"][-10:]}
