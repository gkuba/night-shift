#!/usr/bin/env python3
"""Keep Night Shift up to date: one studio per project, one desk per agent.

  nightshift.py start  "task"              put this chat's lead to work
  nightshift.py hire   ROLE "assignment"   add an agent; prints the name it was given
  nightshift.py update WHO "what happened" [--steps LIST] [--progress 3/10] [--image PNG] [--file PATH]
  nightshift.py done   WHO "result"        [--image PNG] [--file PATH]
  nightshift.py rename WHO "new name"      the name of a character gives the agent that character
  nightshift.py file   "studio"            move this chat's agents to another studio
  nightshift.py status                     who is who in this studio
  nightshift.py sync                       load cloud threads from the status repository
  nightshift.py watch                      keep loading them, and save what is chosen on the page
  nightshift.py open                       show the page
  nightshift.py theme [NAME]               check the themes, or change to one
  nightshift.py repo [ADDRESS|none]        the repository that cloud projects report through
  nightshift.py names once|on|off          share the names of cloud threads with their chats, in names.json
  nightshift.py stats                      what each character has earned
  nightshift.py hook                       record a hook event read from stdin
  nightshift.py autostart on|off           start Night Shift with the computer, or not

WHO is a name or a role. Everything is stored in ~/.local/share/night-shift.
"""
import argparse
import hashlib
import json
import os
import random
import secrets
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import service
import stats
import system
import themes

HOME = Path(os.environ.get("NIGHTSHIFT_HOME") or Path.home() / ".local/share/night-shift")
PROJECTS = Path.home() / "Projects"
SESSIONS = Path.home() / ".claude/sessions"
TEMPLATE = Path(__file__).resolve().parent / "NightShift.html"
THEMES = Path(__file__).resolve().parent / "Themes"   # copied beside the page, next to the user's own
PREFIX, SUFFIX = "window.nightShiftData(", ");\n"
THEMES_PREFIX = "window.nightShiftThemes("
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
KEEP_CHATS = 3        # chats stored per category; the page shows the latest
KEEP_SNAPSHOTS = 150  # per agent
# Where a status repository can live: git@host:owner/name or https://host/owner/name.
REPO = re.compile(r"(?:git@|https://)([A-Za-z0-9][A-Za-z0-9.-]{0,100})[:/]([A-Za-z0-9_.-]{1,100}(?:/[A-Za-z0-9_.-]{1,100}){1,4})")
STATUS_PATH = re.compile(r"status/[A-Za-z0-9._-]{1,80}/[A-Za-z0-9._-]{1,120}\.json")
SHOT_PATH = re.compile(r"status/[A-Za-z0-9._-]{1,80}/shots/[A-Za-z0-9._-]{1,120}\.(png|jpe?g|webp)")
MAX_FILE, MAX_FILES = 32768, 500
MAX_SHOT, MAX_POSTS = 500_000, 40
POLL = 15             # seconds between looks at the status repository while watching
FULL = 120            # seconds between loads even without a push, so old threads drop off
MAX_STEPS = 24        # per agent
STALE = 120           # seconds after which a lock in the copy of the status repository is a leftover
TROUBLE = 300         # seconds without cloud updates before the page says so
MAX_PICKS = 500       # characters remembered for cloud threads that left the board
FRESH = 5             # seconds between notes of what an agent here is doing right now
MARKS = {"✓": "done", "✔": "done", "✅": "done", "✱": "working", "▶": "working", "○": "todo", "☐": "todo"}
ACTIVITIES = ("coding", "testing", "art", "research", "writing")
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".blend", ".psd", ".kra")
PROSE = (".md", ".txt", ".rst", ".docx", ".odt", ".tex")
TESTS = re.compile(r"\b(pytest|unittest|jest|vitest|playwright|ctest|(npm|pnpm|yarn) (run )?test|(cargo|go|dotnet|make) test)\b", re.I)
ARTWORK = re.compile(r"\b(comfyui|blender|imagemagick|magick|inkscape|gimp|krita|aseprite)\b", re.I)
# One name per painted character. The page finds the face by name.
NAMES = themes.PEOPLE


class Problem(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def plain(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def excerpt(text, limit=280):
    """The opening of a message, without markdown, cut at a sentence if possible."""
    text = re.sub(r"```.*?(```|$)", " ", text or "", flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(#+|[-*>]|\d+\.)\s+", "", text, flags=re.M)
    text = " ".join(re.sub(r"\*\*|`", "", text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[:stop + 1] if stop > limit // 3 else cut.rsplit(" ", 1)[0] + "…"


LISTED = re.compile(r"\s*([-*+•]|\d+[.)])\s")
TO_YOU = re.compile(r"\b(should (i|we)|shall (i|we)|want me|do you|would you|can you|could you|may i|are you|did you|have you|which (one|of))\b", re.I)


def closing_question(message):
    """The question a message ends on, or None. One asked and answered along the way doesn't count."""
    parts = re.split(r"\n\s*\n", re.sub(r"```.*?(```|$)", " ", message or "", flags=re.S).strip())
    while parts:
        lines = parts.pop().split("\n")
        # Answers listed under a question are not the end of it.
        while lines and LISTED.match(lines[-1]) and not lines[-1].rstrip().endswith("?"):
            lines.pop()
        if lines:
            break
    else:
        return None
    sentences = re.split(r"(?<=[.!?])\s+", excerpt("\n".join(lines), 100_000))
    found = [n for n, s in enumerate(sentences) if s.rstrip("\"')]*_ ").endswith("?")]
    if found and (found[-1] == len(sentences) - 1 or TO_YOU.search(sentences[found[-1]])):
        return clean(sentences[found[-1]], 300)
    return None


def question(text):
    """A question as the board shows it, with buttons where yes or no answers it."""
    last = re.split(r"[.!?:]\s+", text.strip())[-1].lower()
    open_ended = re.search(r"\b(what|which|who|whose|where|why|how|or)\b|^when\b", last)
    # "Want me to push it, which deploys it?" is still a yes or a no.
    asks_leave = re.match(r"(want|should|shall|may|can|could|would|do|does|did|is|are|have|has|will)\b", last) and not re.search(r"\bor\b", last)
    return {"kind": "question", "text": text,
            "options": ["Yes", "No"] if last.endswith("?") and (asks_leave or not open_ended) else []}


# ---------- storage ----------

class Board:
    """The data file, locked for as long as the board is open."""

    def __enter__(self):
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = open(HOME / ".lock", "a+")
        system.lock(self.lock)
        return self.read()

    def read(self):
        self.file = HOME / "data.js"
        if self.file.exists():
            self.data = json.loads(system.read_text(self.file)[len(PREFIX):-len(SUFFIX)])
        else:
            self.data = {"updated": None, "studios": []}
        # Names from before the painted characters: each one becomes a character, and still answers to the old name.
        old = [(s, a) for s in self.data["studios"] for a in s["agents"]
               if a["name"].split(" ")[0] not in NAMES and not a.get("named_by_hand")]
        if not self.data.get("dealt"):
            # Once: names used to repeat between studios, so the second of a pair gets somebody who is still free.
            seen, free = set(), len(NAMES) - len({a["name"].split(" ")[0] for s in self.data["studios"] for a in s["agents"]} & set(NAMES)) - len(old)
            for s in self.data["studios"]:
                for a in s["agents"]:
                    first = a["name"].split(" ")[0]
                    if first in seen and first in NAMES and free > 0 and not a.get("named_by_hand"):
                        old.append((s, a))
                        free -= 1
                    seen.add(first)
            self.data["dealt"] = True
        for studio, agent in old:
            name = self.deal(studio)
            agent.update(was=agent.get("was") or agent["name"], name=name)
        if old:
            self.save()
        return self

    def __exit__(self, *exc):
        system.unlock(self.lock)
        self.lock.close()

    def count(self):
        """Add to the characters' stats. A problem there must never stop the board."""
        for studio in self.data["studios"]:
            for agent in studio["agents"]:
                # The kind of work stays when the monitor goes dark.
                if agent.get("activity"):
                    agent["kind"] = agent["activity"]
                agent["category"] = list(stats.category(agent))
        try:
            ledger = stats.load(HOME)
            stats.observe(ledger, self.data)
            self.data["stats"] = stats.summary(ledger, self.data)
            stats.store(HOME, ledger)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"night-shift: stats: {error!r}", file=sys.stderr)

    def save(self):
        self.data["updated"] = now()
        self.count()
        for studio in self.data["studios"]:
            if studio["kind"] == "category":
                latest = {}
                for a in studio["agents"]:
                    latest[a["session"]] = max(latest.get(a["session"], ""), a["touched"])
                keep = sorted(latest, key=latest.get)[-KEEP_CHATS:]
                keep += [a["session"] for a in studio["agents"] if a["status"] == "waiting"]
                studio["agents"] = [a for a in studio["agents"] if a["session"] in keep]
        self.data["studios"] = [s for s in self.data["studios"] if s["agents"]]
        # An open page that is older than this one reloads itself.
        version = re.search(r'const VERSION = "([0-9a-f]{12})"', TEMPLATE.read_text(encoding="utf-8"))
        self.data["page"] = version[1] if version else ""
        tmp = self.file.with_suffix(".tmp")
        # ASCII output keeps the file valid as a script whatever the text contains.
        tmp.write_text(PREFIX + json.dumps(self.data, separators=(",", ":")) + SUFFIX, encoding="utf-8")
        system.replace(tmp, self.file)
        self.page()

    def page(self):
        page = HOME / "NightShift.html"
        if not page.exists() or page.read_bytes() != TEMPLATE.read_bytes():
            shutil.copyfile(TEMPLATE, page)
        if not self.file.exists():
            # A new board is empty, but its page and settings have to open.
            self.save()
        try:
            self.themes()
        except OSError as error:
            print(f"night-shift: themes: {error}", file=sys.stderr)
        return page

    def themes(self):
        """Check the theme folders when something in them changed, and tell the page what it can use."""
        home, file = HOME / "Themes", HOME / "themes.js"
        for source in THEMES.glob("*/*") if THEMES.is_dir() else ():
            copy, info = home / source.relative_to(THEMES), source.stat()
            # File systems round times differently, so a copy may be off by up to two seconds.
            old = copy.stat() if copy.exists() else None
            if not old or old.st_size != info.st_size or abs(old.st_mtime - info.st_mtime) > 2:
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, copy)
        home.mkdir(exist_ok=True)
        active = self.data.get("theme", themes.DEFAULT)
        key = hashlib.sha256(json.dumps([active, themes.signature(home)]).encode()).hexdigest()[:16]
        start = f'{THEMES_PREFIX}{{"key":"{key}",'
        if file.exists() and file.read_text(encoding="ascii").startswith(start):
            return
        found = themes.scan(home)
        fresh = {"key": key, "active": active if active in found else themes.DEFAULT, "themes": found}
        tmp = file.with_suffix(".tmp")
        tmp.write_text(THEMES_PREFIX + json.dumps(fresh, separators=(",", ":")) + SUFFIX, encoding="ascii")
        system.replace(tmp, file)

    def studio(self, name, kind):
        for s in self.data["studios"]:
            if s["id"] == plain(name):
                return s
        s = {"id": plain(name), "name": name, "kind": kind, "agents": []}
        self.data["studios"].append(s)
        return s

    def of_session(self, session):
        for s in self.data["studios"]:
            if any(a["session"] == session for a in s["agents"]):
                return s
        return None

    def deal(self, studio):
        """The next character from the shuffled pool all studios share.

        Nobody comes twice until everybody has been dealt. Then the pool is shuffled again:
        whoever has finished their work comes back first, and somebody who is still busy only
        when nobody else is left. A second one in the same studio gets a number."""
        first = lambda name: name.split(" ")[0]
        here = [a["name"] for a in studio["agents"]]
        everyone = studio["agents"] + [a for s in self.data["studios"] if s is not studio for a in s["agents"]]
        taken = {first(a["name"]) for a in everyone}
        busy = {first(a["name"]) for a in everyone if a["status"] != "done"}
        if "pool" not in self.data:
            self.data["pool"] = [n for n in random.sample(NAMES, len(NAMES)) if n not in taken]
        pool = self.data["pool"]
        pool[:] = [n for n in pool if n in NAMES]
        present = {first(n) for n in here}
        rank = lambda n: (n in busy, n in present)
        if not pool or min(map(rank, pool)) > min(map(rank, NAMES)):
            pool += [n for n in random.sample(NAMES, len(NAMES)) if n not in pool]
        base = min(pool, key=rank)
        pool.remove(base)
        name, n = base, 1
        while name.casefold() in {n.casefold() for n in here}:
            n += 1
            name = f"{base} {n}"
        return name

    def cast(self, studio, agent, character):
        """Give an agent the character somebody chose for it. Whoever had that character takes the old one."""
        first = lambda a: a["name"].split(" ")[0]
        if first(agent) == character:
            return
        everyone = [(studio, a) for a in studio["agents"]] + [
            (s, a) for s in self.data["studios"] if s is not studio for a in s["agents"]]
        old = first(agent) if first(agent) in NAMES else None
        other = next(((s, a) for s, a in everyone if first(a) == character and a is not agent), None)
        pool = self.data.setdefault("pool", [])
        for a in (agent, other[1]) if other else (agent,):
            # The chat it belongs to can keep using the name it was first told.
            a.setdefault("was", a["name"])
            a["name"] = ""
        self.call(studio, agent, character)
        if other:
            self.call(*other, old or self.deal(other[0]).split(" ")[0])
        elif character in pool:
            pool.remove(character)
        if old and old not in pool and not any(first(a) == old for _, a in everyone):
            pool.insert(random.randint(0, len(pool)), old)

    def call(self, studio, agent, base):
        """Give an agent without a name this one, with a number if the studio has it already."""
        agent.pop("named_by_hand", None)
        here, name, n = {a["name"].casefold() for a in studio["agents"]}, base, 1
        while name.casefold() in here:
            n += 1
            name = f"{base} {n}"
        agent["name"] = name
        if agent["session"].startswith("cloud:"):
            # A cloud thread can leave the board and come back: it is then the same person again.
            picks = self.data.setdefault("picks", {})
            key = f'{agent["session"]}/{agent["id"]}'
            picks.pop(key, None)
            picks[key] = name
            for extra in list(picks)[:-MAX_PICKS]:
                del picks[extra]

    def add(self, studio, session, role, assignment, agent_id=None):
        name = self.data.get("picks", {}).get(f"{session}/{agent_id}")
        if not name or any(a["name"].casefold() == name.casefold() for a in studio["agents"]):
            name = self.deal(studio)
        elif name in self.data.get("pool", []):
            self.data["pool"].remove(name)
        agent = {"name": name, "role": role, "assignment": assignment, "status": "working",
                 "session": session, "id": agent_id, "touched": now(), "snapshots": []}
        studio["agents"].append(agent)
        return agent

    def lead(self, session, cwd, task=None):
        """This chat's lead, hired on first use."""
        studio = self.of_session(session) or self.studio(*locate(cwd))
        mine = [a for a in studio["agents"] if a["role"] == "Lead" and a["session"] == session]
        agent = mine[0] if mine else None
        if not agent:
            # A finished lead in the same project comes back to the same desk.
            free = [a for a in studio["agents"] if a["role"] == "Lead" and a["status"] == "done"]
            if studio["kind"] == "project" and free:
                agent = free[0]
                agent.update(session=session, assignment=task or "New task")
                agent.pop("named", None)
                agent.pop("was", None)
                agent.pop("kind", None)
                agent.pop("chosen", None)
                agent.pop("sorted", None)
                agent.pop("filed", None)
                set_progress(agent, [], {})
            else:
                agent = self.add(studio, session, "Lead", task or "New task")
        if task and not agent.get("named"):
            agent["assignment"] = task
        return agent


def locate(cwd):
    """(studio name, kind) for a working folder."""
    cwd = Path(cwd).resolve()
    if PROJECTS in cwd.parents:
        return cwd.relative_to(PROJECTS).parts[0], "project"
    try:
        out = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", timeout=5, **system.QUIET)
        top = Path(out.stdout.strip()).parent if out.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        top = None
    if top and top != Path.home():
        return top.name, "project"
    return "Misc", "category"


def as_studio(name):
    """A sidebar group or typed name: a project if a folder matches, else a category."""
    if PROJECTS.is_dir():
        for folder in PROJECTS.iterdir():
            if folder.is_dir() and plain(folder.name) == plain(name):
                return folder.name, "project"
    return name, "category"


def move(board, session, name):
    old = board.of_session(session)
    if not old:
        raise Problem("This chat is not on the board yet.")
    new = board.studio(*as_studio(name))
    if new is old:
        return
    for agent in [a for a in old["agents"] if a["session"] == session]:
        old["agents"].remove(agent)
        if any(a["name"] == agent["name"] for a in new["agents"]):
            agent["name"] = board.add(new, session, "", "")["name"]
            new["agents"].pop()
        new["agents"].append(agent)


def read_steps(value):
    """A checklist as [{text, state}]: a list of lines, or one text, each line opening with ✓, ✱ or ○."""
    lines = value.splitlines() if isinstance(value, str) else value if isinstance(value, list) else []
    steps = []
    for line in lines:
        line = clean(line, 200) if isinstance(line, str) else ""
        if line and line[0] in MARKS and line[1:].strip(" \ufe0f"):
            steps.append({"text": line[1:].strip(" \ufe0f")[:140], "state": MARKS[line[0]]})
    return steps[:MAX_STEPS]


def read_progress(value):
    """{done, of, unit} from text like "24/30 people" or "24 of 30"."""
    found = re.fullmatch(r"\s*(\d{1,7})\s*(?:/|of)\s*(\d{1,7})\s*(.*)", value) if isinstance(value, str) else None
    if not found or not int(found[2]):
        return None
    return {"done": min(int(found[1]), int(found[2])), "of": int(found[2]), "unit": clean(found[3], 24)}


def set_progress(agent, steps=None, progress=None):
    """Put the given steps and count on an agent; None leaves what is there, an empty value clears it."""
    for key, value in (("steps", steps), ("progress", progress)):
        if value:
            agent[key] = value
        elif value is not None:
            agent.pop(key, None)


def add_posts(agent, posts):
    """Put finished items that are not on the board yet into an agent's history, each as its own entry."""
    known = {(s["time"], s["text"]) for s in agent["snapshots"]}
    fresh = [p for p in posts if (p["time"], p["text"]) not in known]
    if fresh:
        agent["snapshots"] = sorted(agent["snapshots"] + [
            {"status": "done", "time": p["time"], "text": p["text"], "images": p["images"], "files": [], "post": True}
            for p in fresh], key=lambda s: s["time"], reverse=True)[:KEEP_SNAPSHOTS]


def post(agent, status, text, images=(), files=()):
    agent["status"], agent["touched"] = status, now()
    if status != "working":
        agent.pop("activity", None)
        agent.pop("doing", None)
    agent["snapshots"].insert(0, {"status": status, "time": now(), "text": text,
                                  "images": list(images), "files": list(files)})
    del agent["snapshots"][KEEP_SNAPSHOTS:]


def chat_title(session):
    for file in SESSIONS.glob("*.json"):
        try:
            data = json.loads(system.read_text(file))
        except (OSError, ValueError):
            continue
        if data.get("sessionId") == session:
            name = data.get("name")
            # Chats started from a project all carry the same name, which says nothing about the work.
            return None if re.match(r"Local session\b", name or "") else name
    return None


def web_link(session):
    """Where a chat here opens in a browser, if Remote Control gives it an address."""
    for file in SESSIONS.glob("*.json"):
        try:
            data = json.loads(system.read_text(file))
        except (OSError, ValueError):
            continue
        remote = data.get("bridgeSessionId")
        if data.get("sessionId") == session and isinstance(remote, str) and SESSION.fullmatch(remote):
            return f"https://claude.ai/code/{remote}"
    return None


# ---------- hook events ----------

def described(event):
    """The short description a subagent was started with."""
    meta = (Path(event.get("transcript_path", "")).with_suffix("") / "subagents"
            / f'agent-{event["agent_id"]}.meta.json')
    for _ in range(10):
        try:
            return json.loads(system.read_text(meta)).get("description")
        except (OSError, ValueError):
            time.sleep(0.1)
    return None


def group_names(value):
    """Every {id, name} pair anywhere inside a tool response."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    found = {}
    if isinstance(value, dict):
        if isinstance(value.get("id"), str) and isinstance(value.get("name"), str):
            found[value["id"]] = value["name"]
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            if isinstance(item, (dict, list, str)):
                found.update(group_names(item))
    return found


def sidebar(event):
    """Follow the sidebar: filing a chat in a group moves it to that studio."""
    known = HOME / "groups.json"
    groups = json.loads(system.read_text(known)) if known.exists() else {}
    tool, given = event.get("tool_name", ""), event.get("tool_input") or {}
    if tool.endswith(("list_groups", "list_sections")):
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        known.write_text(json.dumps({**groups, **group_names(event.get("tool_response"))}), encoding="utf-8")
    elif tool.endswith("move_sessions"):
        me = {"self", os.environ.get("CLAUDE_CODE_HOST_SESSION_ID")}
        name = groups.get(given.get("section_id") or given.get("group_id"))
        if name and me & set(given.get("session_ids") or []):
            with Board() as board:
                lead = board.lead(event["session_id"], event["cwd"])
                # A chat in a project's folder stays there. One that the board only sorted there follows the sidebar.
                if board.of_session(event["session_id"])["kind"] == "category" or lead.get("sorted"):
                    lead["filed"] = True
                    lead.pop("sorted", None)
                    move(board, event["session_id"], name)
                board.save()


def activity(tool, given):
    """(kind of work a tool call shows, whether it may replace the current kind)."""
    tool, path = tool or "", str(given.get("file_path") or given.get("notebook_path") or "").lower()
    if tool in ("WebSearch", "WebFetch"):
        return "research", True
    if tool in ("Read", "Grep", "Glob"):
        # Everyone reads while working: it only counts when nothing else has happened yet.
        return "research", False
    if tool in ("Edit", "Write", "NotebookEdit"):
        return "art" if path.endswith(PICTURES) else "writing" if path.endswith(PROSE) else "coding", True
    if tool in ("Bash", "PowerShell"):
        command = str(given.get("command") or "")
        if TESTS.search(command):
            return "testing", True
        return ("art", True) if ARTWORK.search(command) else ("coding", True)
    return None, False


def doing(tool, given):
    """What a tool call does, in a few plain words."""
    path = Path(str(given.get("file_path") or given.get("notebook_path") or "")).name
    if tool in ("Bash", "PowerShell"):
        return clean(str(given.get("description") or ""), 90)
    if tool in ("Edit", "Write", "NotebookEdit"):
        return clean(f"Editing {path}", 90) if path else ""
    return {"Read": clean(f"Reading {path}", 90) if path else "", "Grep": "Searching the files",
            "Glob": "Searching the files", "WebSearch": "Searching the web",
            "WebFetch": "Reading a web page"}.get(tool, "")


def project_of(tool, given, cwd):
    """The project folder a tool call works in, if there is one. Only reading there or naming it doesn't count."""
    if tool in ("Edit", "Write", "NotebookEdit"):
        text = str(given.get("file_path") or given.get("notebook_path") or "")
    elif tool in ("Bash", "PowerShell") and Path(cwd or "/") == PROJECTS:
        # A chat opened on the folder of all projects goes into the one it works on. A general chat only looks in.
        home = f"{Path.home().as_posix()}/"
        text = str(given.get("command") or "").replace("\\ ", " ").replace("~/", home).replace("$HOME/", home)
    else:
        return None
    projects, flags = PROJECTS.as_posix(), 0
    if system.WINDOWS:
        # C:\Users\..., C:/Users/... and Git Bash's /c/Users/... are one folder, in any case of letters.
        text, flags = re.sub(r"(?<![\w/])/([a-zA-Z])/", r"\1:/", text.replace("\\", "/")), re.I
    if not PROJECTS.is_dir():
        return None
    folders = sorted((f.name for f in PROJECTS.iterdir() if f.is_dir()), key=len, reverse=True)
    into = "" if tool in ("Edit", "Write", "NotebookEdit") else r"(?:\bcd|\bpushd|-C|\bSet-Location)\s+[\"']?"
    return next((f for f in folders if re.search(into + re.escape(f"{projects}/{f}") + r"(?![\w.-])", text, flags)), None)


def mine(board, event):
    """The lead or subagent that an event comes from."""
    agent_id = event.get("agent_id")
    for studio in board.data["studios"]:
        for a in studio["agents"]:
            if a["session"] == event["session_id"] and (
                    a["id"] == agent_id if agent_id else a["role"] == "Lead"):
                return a
    return None


def working_on(event):
    """Note what a lead or subagent is doing right now, and the kind of work for the screen at its desk."""
    tool, given = event.get("tool_name"), event.get("tool_input") or {}
    kind, replace = activity(tool, given)
    if not kind:
        return
    text = doing(tool, given)
    recent = (datetime.now(timezone.utc) - timedelta(seconds=FRESH)).isoformat(timespec="milliseconds")
    project = project_of(tool, given, event.get("cwd"))

    def new_kind(agent):
        return agent.get("activity") != kind and (replace or not agent.get("activity"))

    def mine_lead(board):
        return next((a for s in board.data["studios"] for a in s["agents"]
                     if a["session"] == event["session_id"] and a["role"] == "Lead"), {})

    def homeless(board):
        # A chat started outside any project joins the first project it works on.
        studio = board.of_session(event["session_id"])
        return project and studio and studio["id"] == "misc" and not mine_lead(board).get("filed")

    def news(board):
        agent = mine(board, event)
        return agent and agent["status"] == "working" and (
            new_kind(agent) or homeless(board) or agent["touched"] < recent)

    # Most tool calls change nothing, so look before waiting for the lock. The file is replaced whole.
    if not news(Board().read()):
        return
    with Board() as board:
        if news(board):
            agent = mine(board, event)
            if new_kind(agent):
                agent["activity"] = kind
            if text:
                agent["doing"] = text
            agent["touched"] = now()
            if homeless(board):
                mine_lead(board)["sorted"] = True
                move(board, event["session_id"], project)
            board.save()


def todo(event):
    """Copy an agent's own task list to its desk."""
    tool, given, out = event.get("tool_name"), event.get("tool_input") or {}, event.get("tool_response")
    states = {"completed": "done", "in_progress": "working", "pending": "todo"}
    with Board() as board:
        agent = mine(board, event)
        if not agent:
            return
        steps = agent.get("steps") or []
        if tool == "TodoWrite":
            steps = [{"text": clean(str(t.get("content") or ""), 140), "state": states.get(t.get("status"), "todo")}
                     for t in given.get("todos") or [] if isinstance(t, dict)]
        elif tool == "TaskCreate":
            made = out.get("task") if isinstance(out, dict) else None
            number = made.get("id") if isinstance(made, dict) else (re.search(r"#(\w+)", str(out)) or [None, None])[1]
            if steps and all(s["state"] == "done" for s in steps):
                steps = []
            steps = steps + [{"text": clean(str(given.get("subject") or ""), 140), "state": "todo", "id": str(number)}]
        elif tool == "TaskUpdate":
            for s in steps:
                if s.get("id") == str(given.get("taskId")):
                    s["state"] = states.get(given.get("status"), s["state"])
                    s["text"] = clean(str(given.get("subject") or ""), 140) or s["text"]
                    if given.get("status") == "deleted":
                        steps = [x for x in steps if x is not s]
        set_progress(agent, [s for s in steps if s["text"]][-MAX_STEPS:])
        agent["touched"] = now()
        board.save()


def posted(event):
    """A project thread asks in a message or a card, and its last words only say that it did."""
    given = event.get("tool_input") or {}
    card = event.get("tool_name", "").endswith("request_decision")
    if card:
        asked = next((clean(given[k], 300) for k in ("question", "title", "text") if isinstance(given.get(k), str)),
                     "A decision is waiting in the thread.")
    else:
        asked = closing_question(str(given.get("text") or ""))
    with Board() as board:
        agent = mine(board, event)
        if not agent or event.get("agent_id"):
            return
        if asked:
            agent["asked"] = {"text": asked, "card": card}
        elif not (agent.get("asked") or {}).get("card"):
            agent.pop("asked", None)
        board.save()


def unfinished(agent, event):
    """Whether work goes on after a turn ends: something still runs, or the count is not full yet."""
    running = event.get("background_tasks")
    if isinstance(running, list) and any(
            not isinstance(t, dict) or t.get("status") in (None, "running", "pending") for t in running):
        return True
    count = agent.get("progress")
    return bool(count) and count["done"] < count["of"]


def hook(event):
    if os.environ.get("NIGHTSHIFT_OFF"):
        return   # the board's own message to a chat, not work
    kind, session = event.get("hook_event_name"), event["session_id"]
    if kind == "PostToolUse":
        if event.get("tool_name", "").startswith("mcp__hearthbot__"):
            return posted(event)
        return todo(event) if event.get("tool_name") in ("TodoWrite", "TaskCreate", "TaskUpdate") else sidebar(event)
    if kind == "PreToolUse":
        return working_on(event)
    if kind == "SessionStart":
        if os.environ.get("CLAUDE_PLUGIN_ROOT"):
            service.retire_hand_install(HOME)
            service.ensure(HOME)
        return
    title = chat_title(session)
    about = described(event) if kind == "SubagentStart" else None
    with Board() as board:
        if kind == "UserPromptSubmit":
            known = board.of_session(session)
            lead = board.lead(session, event["cwd"],
                              title or (None if known else excerpt(event.get("prompt"), 90)))
            lead.update(status="working", touched=now())
            for key in ("ask", "asked"):
                lead.pop(key, None)
            lead.pop("activity", None)
            lead.pop("doing", None)
            if all(s["state"] == "done" for s in lead.get("steps") or []):
                set_progress(lead, [], {})
        elif kind in ("Stop", "StopFailure", "Interrupt"):
            lead = board.lead(session, event["cwd"], title)
            text = {"StopFailure": "Stopped by an error.", "Interrupt": "Interrupted."}.get(kind)
            said = event.get("last_assistant_message")
            own = None if text else closing_question(said)
            if own:
                lead["asked"] = {"text": own, "card": False}
            asked = None if text else (lead.get("asked") or {}).get("text")
            if asked:
                # A question waits for the person, whatever else is still running.
                lead.update(ask=question(asked), chat=web_link(session))
                post(lead, "waiting", excerpt(said) if own else asked)
            else:
                lead.pop("ask", None)
                post(lead, "working" if not text and unfinished(lead, event) else "done",
                     text or excerpt(said) or "Finished.")
        elif kind == "SubagentStart":
            board.lead(session, event["cwd"], title)
            studio = board.of_session(session)
            about = about or event.get("agent_type") or "Agent"
            mine = [a for a in studio["agents"] if a["session"] == session]
            agent = next((a for a in mine if a["id"] == event["agent_id"]), None) or next(
                (a for a in mine if not a["id"] and a["role"].casefold() == about.casefold()), None)
            if agent:
                agent.update(id=event["agent_id"], status="working", touched=now())
            else:
                board.add(studio, session, about, about, event["agent_id"])
        elif kind == "SubagentStop":
            studio = board.of_session(session) or {"agents": []}
            agent = next((a for a in studio["agents"] if a["id"] == event.get("agent_id")), None)
            if not agent:
                return
            post(agent, "done", excerpt(event.get("last_assistant_message")) or "Finished.")
        elif kind == "SessionEnd":
            busy = [a for s in board.data["studios"] for a in s["agents"]
                    if a["session"] == session and a["status"] == "working"]
            for agent in busy:
                post(agent, "done", "The chat was closed.")
            if not busy:
                return
        else:
            return
        board.save()


# ---------- cloud snapshot ----------

SESSION = re.compile(r"(?:session|cse)_[A-Za-z0-9]{10,60}")
CHAT = re.compile(r"https://claude\.ai/[A-Za-z0-9/_?=&%.-]{1,300}")
STATES = {"working": "working", "landing": "working", "waiting": "waiting",
          "waiting on you": "waiting", "ready for review": "waiting",
          "done": "done", "idle": "done", "resolved": "done"}


def clean(value, limit):
    """Outside text as one plain line of limited length."""
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())[:limit]


def stamp(value):
    """A time as UTC text, never in the future; now if none is given."""
    taken = datetime.fromisoformat(value.replace("Z", "+00:00")) if value else datetime.now(timezone.utc)
    if not taken.tzinfo:
        taken = taken.astimezone()
    return min(taken.astimezone(timezone.utc), datetime.now(timezone.utc)).isoformat(timespec="milliseconds")


def request(given, state):
    """What a waiting thread asks, and the answers it offers. status.py sees to it that these fit the question."""
    if STATES[state.casefold()] != "waiting":
        return None
    text = lambda value, limit: clean(value, limit) if isinstance(value, str) else ""
    question, options = text(given.get("question"), 300), given.get("options")
    # Older reports joined their answers with a |.
    options = [text(part, 60) for o in options if isinstance(o, str) for part in o.split("|")] if isinstance(options, list) else []
    kind = "review" if question and state.casefold() == "ready for review" else "question" if question else "none"
    return {"kind": kind, "text": question, "options": list(dict.fromkeys(filter(None, options)))[:4] if question else []}


def thread(given, time, key=None):
    title, state = clean(given["title"], 120), clean(given["state"], 30)
    if not title:
        raise ValueError("a thread needs a title")
    doing = given.get("activity")
    posts = []
    for p in given.get("posts") if isinstance(given.get("posts"), list) else []:
        if isinstance(p, dict) and isinstance(p.get("text"), str) and clean(p["text"], 500):
            posts.append({"time": stamp(p.get("time")) if p.get("time") else time, "text": clean(p["text"], 500),
                          "image": p.get("image") if isinstance(p.get("image"), str) else None, "images": []})
    note, status, ask = clean(given.get("note") or "", 500), STATES[state.casefold()], request(given, state)
    # A thread that says it is done and ends on a question is waiting for the answer.
    asked = closing_question(note) if state.casefold() in ("done", "idle") else None
    if asked:
        status, ask = "waiting", question(asked)
    return {"posts": posts[-MAX_POSTS:],
            "key": key or title, "title": title, "state": state, "status": status,
            "activity": doing if doing in ACTIVITIES else None,
            "steps": read_steps(given.get("steps")), "progress": read_progress(given.get("progress")) or {},
            "chat": link if isinstance(link := given.get("chat"), str) and CHAT.fullmatch(link) else None,
            "to": to if isinstance(to := given.get("session"), str) and SESSION.fullmatch(to) else None,
            "ask": ask, "note": note, "time": time}


def snapshot(board, project, taken, threads):
    """Replace a studio's cloud threads; agents from chats here stay."""
    studio = board.studio(as_studio(project)[0], "project")
    studio.update(kind="project", snapshot=taken)
    session = "cloud:" + studio["id"]
    # A thread seen before keeps its name and history; desks follow the list.
    before = {a["id"]: a for a in studio["agents"] if a["session"] == session}
    studio["agents"] = [a for a in studio["agents"] if a["session"] != session]
    held = {"id": studio["id"], "agents": studio["agents"] + list(before.values())}  # nobody's name is dealt twice
    for item in threads:
        agent = before.pop(item["key"], None)
        if agent and not any(a["name"] == agent["name"] for a in studio["agents"]):
            studio["agents"].append(agent)
        else:
            agent = board.add(held, session, "", "", item["key"])
            studio["agents"].append(agent)
        # An answer given on the page counts until the thread reports again.
        answered = item["ask"] and agent.get("answered") == item["time"]
        if not answered:
            agent.pop("answered", None)
        agent.update(role=item["title"], assignment=item["title"], status="working" if answered else item["status"])
        agent.pop("activity", None)
        if item["activity"]:
            agent["kind"] = item["activity"]
            if item["status"] == "working":
                agent["activity"] = item["activity"]
        text = f'{item["state"]}. {item["note"]}' if item["note"] else f'{item["state"]}.'
        finished = {s["text"] for s in agent.get("steps") or [] if s["state"] == "done"}
        fresh = [s["text"] for s in item["steps"] if s["state"] == "done" and s["text"] not in finished]
        known = bool(agent.get("steps"))
        set_progress(agent, item["steps"], item["progress"])
        last = next((s for s in agent["snapshots"] if not s.get("step") and not s.get("post")), {})
        if not answered and (last.get("status"), last.get("text")) != (item["status"], text):
            post(agent, item["status"], text)
            agent["snapshots"][0]["time"] = item["time"]
        if known and not item["posts"]:
            # A finished step belongs in the history too, one entry each.
            for step in fresh:
                post(agent, item["status"], f"Finished: {step}")
                agent["snapshots"][0].update(time=item["time"], step=True)
        agent.update(note="" if answered else item["note"], chat=item["chat"], state=item["state"],
                     to=item["to"], ask=None if answered else item["ask"])
        add_posts(agent, item["posts"])
        agent["snapshots"].sort(key=lambda s: s["time"], reverse=True)
        agent["touched"] = item["time"]
    return studio


def repository():
    """The repository cloud projects report through, or "" when the board stays on this computer."""
    return os.environ.get("NIGHTSHIFT_STATUS_REPO") or Board().read().data.get("repo", "")


def git(*args, feed=None, **more):
    return subprocess.run(["git", "--git-dir", str(HOME / "status.git"), *args], env={**git_env(), **more}, input=feed,
                          capture_output=True, timeout=60, check=True, **system.QUIET).stdout


def git_env():
    """Git in the background must never stop to ask for a password."""
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never",
            "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=10"}


class Cache:
    """Only one program at a time uses the copy of the status repository. A lock git left behind when it was stopped is cleared."""

    def __enter__(self):
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = open(HOME / ".git.lock", "a+")
        system.lock(self.lock)
        for left in (HOME / "status.git").rglob("*.lock"):
            if time.time() - left.stat().st_mtime > STALE:
                left.unlink(missing_ok=True)

    def __exit__(self, *exc):
        system.unlock(self.lock)
        self.lock.close()


def status_files():
    """(path, bytes) of each usable file in the status repository, and (path, object id) of each picture.

    Nothing is checked out: blobs are read directly, so links and hooks in it do nothing."""
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (source := repository()):
        return
    head = git("ls-remote", "--", source, "HEAD").split()
    if not head:
        return
    # The cache must use the remote's object format (SHA-1 or SHA-256).
    wanted = "sha256" if len(head[0]) == 64 else "sha1"
    cache = HOME / "status.git"
    if cache.exists() and git("rev-parse", "--show-object-format").decode().strip() != wanted:
        system.remove_tree(cache)
    if not cache.exists():
        git("init", "-q", "--bare", f"--object-format={wanted}")
    git("fetch", "-q", "--depth=1", "--no-tags", "--", source, "HEAD")
    found = 0
    for entry in git("ls-tree", "-r", "-l", "-z", "FETCH_HEAD").split(b"\0"):
        if not entry:
            continue
        info, path = entry.split(b"\t", 1)
        mode, kind, oid, size = info.decode().split()
        path = path.decode(errors="replace")
        if kind == "blob" and mode.startswith("100") and STATUS_PATH.fullmatch(path) and int(size) <= MAX_FILE:
            yield path, git("cat-file", "blob", oid)
            found += 1
            if found >= MAX_FILES:
                return
        elif kind == "blob" and mode.startswith("100") and SHOT_PATH.fullmatch(path) and int(size) <= MAX_SHOT:
            yield path, oid


def keep_shot(oid):
    """Copy a picture from the status repository to the board's folder, if it really is one."""
    data = git("cat-file", "blob", oid)
    kind = (".png" if data.startswith(b"\x89PNG\r\n\x1a\n") else ".jpg" if data.startswith(b"\xff\xd8\xff")
            else ".webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None)
    if not kind:
        return None
    name = "shots/" + hashlib.sha256(data).hexdigest()[:16] + kind
    if not (HOME / name).exists():
        (HOME / "shots").mkdir(exist_ok=True)
        (HOME / name).write_bytes(data)
    return name


def why(error):
    detail = getattr(error, "stderr", None)
    return clean(detail.decode(errors="replace"), 300) if detail else clean(str(error), 300)


def sync():
    """Load the cloud threads."""
    with Board() as board:
        board.page()
    with Cache():
        files = list(status_files())
        load(files)
        try:
            count_back()
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            print(f"night-shift: earlier work couldn't be counted: {why(error)}", file=sys.stderr)


def load(files):
    # Finished threads drop off after a day, or after a week when they have posts to look back at.
    day, week = ((datetime.now(timezone.utc) - timedelta(days=d)).isoformat(timespec="milliseconds") for d in (1, 7))
    projects, shots = {}, {path: data for path, data in files if isinstance(data, str)}
    for path, data in files:
        if path in shots:
            continue
        try:
            given = json.loads(data)
            name = clean(given["project"], 60)
            item = thread(given, stamp(given["time"]), key=path)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
        for p in item["posts"]:
            oid = shots.get(f'{path.rsplit("/", 1)[0]}/shots/{p["image"]}') if p["image"] else None
            try:
                kept = keep_shot(oid) if oid else None
            except (OSError, subprocess.SubprocessError):
                kept = None
            p["images"] = [kept] if kept else []
        if plain(name) and not (item["status"] == "done" and item["time"] < (week if item["posts"] else day)):
            projects.setdefault(plain(name), (name, []))[1].append(item)
    with Board() as board:
        was = json.dumps(board.data["studios"], sort_keys=True)
        seen = set()
        for name, threads in projects.values():
            threads.sort(key=lambda item: item["key"])
            studio = snapshot(board, name, max(item["time"] for item in threads), threads)
            studio["synced"] = True
            seen.add(studio["id"])
        # A project that left the repository loses its cloud threads.
        for studio in board.data["studios"]:
            if studio.get("synced") and studio["id"] not in seen:
                studio["agents"] = [a for a in studio["agents"] if a["session"] != "cloud:" + studio["id"]]
                del studio["synced"], studio["snapshot"]
        board.data["studios"] = [s for s in board.data["studios"] if s["agents"]]
        if json.dumps(board.data["studios"], sort_keys=True) != was or board.data.pop("trouble", None):
            board.save()


TRIED = []   # one attempt per run: it downloads the history again


def count_back():
    """Once: count the cloud work from before the stats, out of the status repository's history.

    Only threads whose character the board knows can be counted."""
    source = repository()
    if not source or TRIED or stats.load(HOME).get("counted_back"):
        return
    TRIED.append(True)
    board = Board().read().data
    names = {key.split("/", 1)[1]: name for key, name in board.get("picks", {}).items()}
    names.update({a["id"]: a["name"] for s in board["studios"] for a in s["agents"] if a["session"].startswith("cloud:")})
    keys = {a["id"]: a["session"] for s in board["studios"] for a in s["agents"] if a["session"].startswith("cloud:")}
    keys.update({key.split("/", 1)[1]: key.split("/", 1)[0] for key in board.get("picks", {}) if key.split("/", 1)[1] not in keys})
    copy = HOME / "history.git"
    system.remove_tree(copy, ignore_errors=True)
    env = git_env()

    def run_git(*args, timeout=120):
        return subprocess.run(["git", *args], env=env, capture_output=True, timeout=timeout, check=True, **system.QUIET).stdout

    try:
        # Only small files: status files are, and the pictures make the whole history large.
        run_git("clone", "-q", "--bare", "--filter=blob:limit=40k", "--single-branch", "--", source, str(copy), timeout=300)
        log = run_git("--git-dir", str(copy), "log", "--reverse", "--no-renames", "--format=%x01%H", "--name-only", "--", "status")
        versions = []
        for part in log.decode(errors="replace").split("\x01")[1:]:
            commit, *paths = [line for line in part.splitlines() if line]
            versions += [(commit, p) for p in paths if p in names and STATUS_PATH.fullmatch(p)]
        earlier, posts = [], {}
        for commit, path in versions:
            try:
                given = json.loads(run_git("--git-dir", str(copy), "cat-file", "blob", f"{commit}:{path}", timeout=30))
                item = thread(given, stamp(given["time"]), key=path)
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.CalledProcessError):
                continue
            seen = posts.setdefault(path, set())
            seen.update((p["time"], p["text"]) for p in item["posts"])
            earlier.append((path, item, given.get("project")))
    finally:
        system.remove_tree(copy, ignore_errors=True)
    with Board() as board:
        ledger = stats.load(HOME)
        if ledger.get("counted_back"):
            return
        # A cloud thread's history holds everything the board has seen of it, and what came before.
        past = stats.empty()
        for path, item, project in sorted(earlier, key=lambda e: e[1]["time"]):
            name = stats.character(names[path])
            if not name:
                continue
            agent = {"name": name, "session": keys[path], "id": path, "role": item["title"], "assignment": item["title"],
                     "status": item["status"], "activity": item["activity"], "touched": item["time"],
                     "snapshots": [{"time": p["time"], "text": p["text"], "post": True} for p in item["posts"]]}
            stats.see(past, stats.job_of(agent), name, agent, plain(str(project)), news=False)
        ledger["jobs"].update(past["jobs"])
        ledger["counted_back"] = True
        stats.store(HOME, ledger)
        board.save()


# ---------- choices made on the page ----------

def program():
    """Claude Code, in a form that answers can safely be handed to."""
    return system.command("claude")


def signed_in():
    """Whether Claude Code on this computer can pass on answers."""
    try:
        out = subprocess.run([program() or "claude", "auth", "status"], env={**os.environ, "NIGHTSHIFT_OFF": "1"},
                             stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=20,
                             **system.QUIET)
        return json.loads(out.stdout).get("loggedIn") is True
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return False


def setup():
    """What this computer has of the things the board needs. The page explains how to get the rest."""
    def said(*command):
        try:
            return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=20, **system.QUIET).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    version = re.search(r"(\d+)\.(\d+)", said("git", "--version"))
    return {"claude": system.installed("claude"), "startup": service.startup_on(),
            "git": bool(version) and tuple(map(int, version.groups())) >= (2, 29),
            "author": bool(said("git", "config", "user.name") and said("git", "config", "user.email")),
            "reached": bool(repository()) and not Board().read().data.get("trouble")}


def claude(session, text):
    """Hand a message to a cloud chat, as Claude Code's own command does it. Returns what went wrong, or None."""
    if not program():
        return ("Answers need Claude Code's own Windows installer." if system.WINDOWS and system.installed("claude")
                else "Claude Code isn't installed for the board's service.")
    try:
        out = subprocess.run([program(), "-p", text, "--cloud", session, "--output-format", "json"], cwd=HOME,
                             env={**os.environ, "NIGHTSHIFT_OFF": "1"}, stdin=subprocess.DEVNULL,
                             capture_output=True, encoding="utf-8", errors="replace", timeout=90, **system.QUIET)
        said = json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else {}
        if out.returncode == 0 and said.get("ok") is True:
            return None
        return clean(str(said.get("error") or out.stderr or "Claude Code gave no answer."), 200)
    except subprocess.TimeoutExpired:
        return "Claude Code took too long. The answer may still arrive."
    except (OSError, ValueError, AttributeError, IndexError):
        return "Claude Code gave an unexpected answer."


SENDING = threading.Lock()


def answer(wish):
    """Send an answer to a waiting thread. The board stops waiting only when the message went out."""
    def find(board):
        studio = next(s for s in board.data["studios"] if s["id"] == wish["studio"])
        agent = next(a for a in studio["agents"] if a["name"] == wish["name"] and a["session"] == wish["session"])
        if agent["status"] != "waiting" or agent["touched"] != wish["asked"]:
            raise ValueError
        return agent

    # One at a time, so that a double click can't send twice.
    with SENDING:
        agent = find(Board().read())
        reply, note = wish["answer"], clean(wish.get("note") or "", 2000)
        if not agent.get("to") or reply not in agent["ask"]["options"]:
            raise ValueError
        said = f"{reply}. {note}" if note else f"{reply}."
        asked = agent["ask"]["text"] or agent.get("note") or agent["assignment"]
        problem = claude(agent["to"], f'My answer from the Night Shift board to "{asked}": {said}')
        if problem:
            return {"ok": False, "error": problem}
        with Board() as board:
            agent = find(board)
            post(agent, "working", f"You answered: {said}")
            agent.update(touched=wish["asked"], answered=wish["asked"], ask=None, note="")
            board.save()
    return {"ok": True}


def choose(wish):
    """Save a choice from the page: a character for one agent, or studios for projects. Or pass on an answer."""
    if "answer" in wish:
        return answer(wish)
    if wish.get("check") is True:
        # After signing in to Claude Code, without waiting for the next round.
        invite()
        return {"ok": True, "answers": signed_in(), "setup": setup()}
    if "startup" in wish:
        if not isinstance(wish["startup"], bool):
            raise ValueError
        try:
            service.startup(HOME, wish["startup"])
        except (OSError, subprocess.SubprocessError) as error:
            return {"ok": False, "error": why(error), "startup": service.startup_on()}
        return {"ok": True, "startup": service.startup_on()}
    if "repo" in wish:
        if not isinstance(wish["repo"], str) or not isinstance(wish.get("names"), bool):
            raise ValueError
        try:
            return connect(wish["repo"], wish["names"])
        except Problem as problem:
            return {"ok": False, "error": str(problem), "access": isinstance(problem, Closed)}
        except (OSError, subprocess.SubprocessError) as error:
            return {"ok": False, "error": f"The repository was saved, but it can't be used yet: {why(error)}", "access": True, "saved": True}
    with Board() as board:
        studios = {s["id"]: s for s in board.data["studios"]}
        if "rooms" in wish:
            rooms = wish["rooms"]
            if not isinstance(rooms, dict) or not rooms or not all(
                    p in studios and studios[p]["kind"] == "project" and r in themes.ROOMS for p, r in rooms.items()):
                raise ValueError
            board.data["rooms"] = {**board.data.get("rooms", {}), **rooms}
            board.save()
            return {"ok": True}
        studio = studios[wish["studio"]]
        agent = next(a for a in studio["agents"] if a["name"] == wish["name"] and a["session"] == wish["session"])
        if "category" in wish:
            if wish["category"] not in stats.KINDS:
                raise ValueError
            agent["chosen"] = wish["category"]
            board.save()
            return {"ok": True}
        if wish["character"] not in NAMES:
            raise ValueError
        board.cast(studio, agent, wish["character"])
        board.save()
        return {"ok": True, "name": agent["name"]}


class Desk(BaseHTTPRequestHandler):
    """Takes choices from the page, which is a plain file and can't write anything itself.

    Only this computer can connect, and only a request with the key in link.js counts: other web pages can't read it."""
    timeout, key, port, said = 5, "", 0, ""

    def answer(self, code, body):
        body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "null")   # a page opened from a file
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or not 0 < size <= 4096:
                raise PermissionError
            wish = json.loads(self.rfile.read(size))
            if not secrets.compare_digest(str(wish.get("key")).encode(), self.key.encode()):
                raise PermissionError
            result = choose(wish)
        except PermissionError:
            return self.answer(403, {"ok": False})
        except (ValueError, KeyError, TypeError, AttributeError, StopIteration, RecursionError):
            return self.answer(400, {"ok": False})
        self.answer(200, result)

    def log_message(self, *args):
        pass


def listen():
    """Open a door for the page on a free port, and tell the page which one."""
    Desk.key = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Desk)
    server.daemon_threads = True
    Desk.port = server.server_port
    invite()
    threading.Thread(target=server.serve_forever, daemon=True).start()


def invite():
    """Tell the page how to reach the board, and whether answers can be passed on."""
    text = json.dumps({"port": Desk.port, "key": Desk.key, "answers": signed_in(), "claude": system.installed("claude")})
    if text == Desk.said:
        return
    Desk.said = text
    tmp = HOME / "link.tmp"
    tmp.unlink(missing_ok=True)
    # On Windows the mode does nothing: there the user's own folder is what keeps others out.
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(f"window.nightShiftLink({text});\n")
    system.replace(tmp, HOME / "link.js")


# ---------- names, for the chats in the cloud ----------

def share():
    """Put the names of the cloud threads in names.json of the status repository, when they changed.

    Only names go up, next to status files that are there already. Nothing about chats on this computer."""
    own = HOME / "names.id"
    if not own.exists():
        own.write_text(secrets.token_hex(8), encoding="utf-8")
    names = {a["id"]: a["name"] for s in Board().read().data["studios"] for a in s["agents"]
             if a["session"].startswith("cloud:") and STATUS_PATH.fullmatch(a["id"] or "")}
    try:
        there = json.loads(git("cat-file", "blob", "FETCH_HEAD:names.json"))
    except (ValueError, subprocess.CalledProcessError):
        there = {}
    # A second computer deals its own names. The first one that shared stays the one that counts.
    if there.get("names") == names or not names or there.get("board", system.read_text(own)) != system.read_text(own):
        return False
    text = json.dumps({"board": system.read_text(own), "names": dict(sorted(names.items()))}, indent=1, ensure_ascii=False) + "\n"
    push({"names.json": text.encode()}, "Names on the board")
    return True


def push(files, message):
    """Add files to the status repository as one commit on top of what was fetched."""
    index = {"GIT_INDEX_FILE": str(HOME / "names.index")}
    git("read-tree", "FETCH_HEAD", **index)
    for path, data in files.items():
        blob = git("hash-object", "-w", "--stdin", feed=data).decode().strip()
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", **index)
    tree = git("write-tree", **index).decode().strip()
    commit = git("commit-tree", tree, "-p", "FETCH_HEAD", "-m", message).decode().strip()
    # Refused when somebody else pushed in the meantime. The next round starts from their commit.
    git("push", "-q", "--", repository(), f"{commit}:refs/heads/main")


def is_public(source):
    """Whether anybody can read a GitHub repository. None if that can't be found out."""
    host, path = REPO.fullmatch(source).groups()
    if host.lower() != "github.com":
        return None
    try:
        asked = urllib.request.Request("https://api.github.com/repos/" + path.removesuffix(".git"), method="HEAD",
                                       headers={"User-Agent": "status-board"})
        with urllib.request.urlopen(asked, timeout=8):
            return True
    except urllib.error.HTTPError as error:
        return False if error.code == 404 else None
    except OSError:
        return None


class Closed(Problem):
    """The repository is missing, or this computer has no access to it."""


def connect(source, names=None):
    """Report through this repository from now on, or through none. Returns what the page should know."""
    source = source.strip().rstrip("/")
    if source:
        if not REPO.fullmatch(source):
            raise Problem("That isn't a repository address. It looks like https://github.com/you/night-shift-status.git.")
        try:
            head = git_plain("ls-remote", "--symref", "--", source, "HEAD")
        except (OSError, subprocess.SubprocessError) as error:
            raise Closed(f"This computer can't open that repository: {why(error)}")
        if not head.strip():
            raise Problem("The repository is empty. Add a README to it first, then try again.")
        if "ref: refs/heads/main\t" not in head:
            raise Problem("The repository's default branch has to be called main.")
    with Board() as board:
        moved = board.data.get("repo", "") != source
        board.data["repo"] = source
        board.data["names"] = bool(source) and (board.data.get("names", False) if names is None else names)
        if moved or not source:
            board.data.pop("trouble", None)
        board.save()
    if not source:
        with Cache():
            load([])
        return {"ok": True}
    sync()
    with Cache():
        # Threads report with the command in this repository, so it gets this version of it.
        here, fresh = Path(__file__).resolve().parent, {}
        for path, own in (("night-shift/status.py", "status.py"), ("night-shift/README.md", "STATUS.md")):
            try:
                there = git("cat-file", "blob", "FETCH_HEAD:" + path)
            except subprocess.CalledProcessError:
                there = None
            if there != (data := (here / own).read_bytes()):
                fresh[path] = data
        if fresh:
            push(fresh, "Night Shift: how threads report")
    return {"ok": True, "public": is_public(source)}


def git_plain(*args):
    """A git command that needs no copy of the repository."""
    return subprocess.run(["git", *args], env=git_env(), cwd=HOME, capture_output=True, timeout=30, check=True,
                          **system.QUIET).stdout.decode(errors="replace")


def watch():
    """Stay running and load cloud threads as soon as the status repository moves.

    Asking for its newest commit is one small request; files are fetched only when that changes."""
    every = max(5, int(os.environ.get("NIGHTSHIFT_POLL") or POLL))
    seen, loaded, wait, good, said = None, 0.0, every, time.time(), None
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if system.WINDOWS and Path(sys.executable).name.lower() == "pythonw.exe":
        # It has no window to complain in.
        sys.stderr = open(HOME / "watch.log", "w", encoding="utf-8", buffering=1)
    held = system.only_one(HOME)   # open for as long as this runs
    if not held:
        print("night-shift: already watching", file=sys.stderr)
        return
    (HOME / "watch.version").write_text(service.fingerprint(), encoding="utf-8")
    try:
        listen()
    except OSError as error:
        print(f"night-shift: choices on the page can't be saved: {error}", file=sys.stderr)
    while True:
        try:
            source = repository()
            if not source:
                # Nothing to load. Only the page's choices need this program.
                seen, good, said = None, time.time(), None
                if time.monotonic() - loaded >= FULL:
                    loaded = time.monotonic()
                    invite()
                time.sleep(every)
                continue
            head = source, git_plain("ls-remote", "--", source, "HEAD")
            if head != seen or time.monotonic() - loaded >= FULL:
                sync()
                seen, loaded = head, time.monotonic()
                if Desk.port:
                    invite()
            wait, good, said = every, time.time(), None
            try:
                if Board().read().data.get("names"):
                    with Cache():
                        share()
            except subprocess.CalledProcessError as error:
                seen = None
                print(f"night-shift: names: {why(error)}", file=sys.stderr)
        except Exception as error:
            # No network or a sleeping computer is normal: ask less often until it works again.
            if said != (said := why(error)):
                print(f"night-shift: {said}", file=sys.stderr)
            wait = min(wait * 2, FULL)
            if time.time() - good > TROUBLE:
                with Board() as board:
                    if not board.data.get("trouble"):
                        board.data["trouble"] = datetime.fromtimestamp(good, timezone.utc).isoformat(timespec="seconds")
                        board.save()
        time.sleep(wait)


# ---------- commands ----------

def pick(studio, session, who):
    """An agent by name, or by role with this chat's own agents first."""
    agents = studio["agents"]
    # A chat goes on using the names it was told, also after somebody chose another character on the page.
    for a in agents:
        if a["session"] == session and a.get("was", "").casefold() == who.casefold():
            return a
    for a in agents:
        if a["name"].casefold() == who.casefold():
            return a
    for a in agents:
        if a.get("was", "").casefold() == who.casefold():
            return a
    same = [a for a in agents if a["role"].casefold() == who.casefold()]
    mine = [a for a in same if a["session"] == session]
    if mine or same:
        return (mine or same)[-1]
    people = ", ".join(f'{a["name"]} ({a["role"]})' for a in agents) or "nobody yet"
    raise Problem(f'Nobody called "{who}" in {studio["name"]}. Here: {people}.')


def attach_images(paths):
    saved = []
    for item in paths:
        src = Path(item).expanduser()
        if not src.is_file() or src.suffix.lower() not in IMAGE_TYPES:
            raise Problem(f"Not an image file: {src}")
        (HOME / "shots").mkdir(exist_ok=True)
        name = hashlib.sha256(src.read_bytes()).hexdigest()[:16] + src.suffix.lower()
        shutil.copyfile(src, HOME / "shots" / name)
        saved.append(f"shots/{name}")
    return saved


def attach_files(paths):
    saved = []
    for item in paths:
        path = Path(item).expanduser().resolve()
        if not path.exists():
            raise Problem(f"File not found: {path}")
        saved.append({"name": path.name, "url": path.as_uri()})
    return saved


def run(args):
    session = os.environ.get("CLAUDE_CODE_SESSION_ID") or "terminal"
    if args.command == "sync":
        try:
            return sync()
        except (OSError, subprocess.SubprocessError) as error:
            raise Problem(f"Cloud threads can't be loaded: {why(error)}")
    if args.command == "watch":
        return watch()
    if args.command == "autostart":
        if args.text not in ("on", "off"):
            raise Problem("Say on or off.")
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            service.startup(HOME, args.text == "on")
            service.ensure(HOME)
        except (OSError, subprocess.SubprocessError) as error:
            raise Problem(why(error))
        print("Night Shift starts with the computer." if args.text == "on" else "Night Shift no longer starts with the computer.")
        return
    if args.command == "repo":
        if args.text is not None:
            connect("" if args.text == "none" else args.text)
        print(repository() or "No repository. The board stays on this computer.")
        return
    if args.command == "names":
        if not repository():
            raise Problem("Names are shared through a repository. Choose one first: nightshift.py repo ADDRESS")
        if args.text not in ("once", "on", "off"):
            raise Problem("Say once, on or off.")
        try:
            if args.text != "off":
                sync()
                with Cache():
                    print("Shared." if share() else "Nothing new to share.")
        except (OSError, subprocess.SubprocessError) as error:
            raise Problem(f"The names can't be shared: {why(error)}")
        if args.text != "once":
            with Board() as board:
                board.data["names"] = args.text == "on"
                board.save()
        return
    if args.command == "open":
        try:
            service.ensure(HOME)   # the page can only save choices while this runs
        except (OSError, subprocess.SubprocessError) as error:
            print(f"night-shift: the page won't update live: {why(error)}", file=sys.stderr)
    with Board() as board:
        if args.command == "open":
            page = board.page()
            if not board.file.exists():
                board.save()
            print(page)
            system.open_file(page)
            return
        if args.command == "stats":
            board.count()
            for name, p in sorted(board.data.get("stats", {}).get("people", {}).items(), key=lambda x: -x[1]["hours"]):
                print(f'{name:8} level {p["level"]:2} {p["title"]:10} {p["jobs"]:3} jobs {p["hours"]:6}h {p["finished"]:3} finished')
            return
        if args.command == "theme":
            found = themes.scan(HOME / "Themes") if board.page() else {}
            if args.name:
                name = next((n for n in found if plain(n) == plain(args.name)), None)
                if not name:
                    raise Problem(f'There is no theme {args.name}. Put it in {HOME / "Themes" / args.name}.')
                board.data["theme"] = name
                board.save()
                found = {name: found[name]}
            print("\n".join(themes.report(n + (" (in use)" if n == board.data.get("theme", themes.DEFAULT) else ""), f)
                            for n, f in found.items()))
            return
        if args.command == "start":
            lead = board.lead(session, Path.cwd(), args.text)
            # A task given in words stays, whatever the chat is called.
            lead.update(assignment=args.text, named=True, status="working", touched=now())
            set_progress(lead, [], {})
            print(f'{lead["name"]} is leading in {board.of_session(session)["name"]}')
            return board.save()
        studio = board.of_session(session) or board.studio(*locate(Path.cwd()))
        if args.command == "status":
            for desk, a in enumerate(studio["agents"], 1):
                was = f', use {a["was"]} in commands' if a["session"] == session and a.get("was") else ""
                print(f'{desk:02} {a["status"]:7} {a["name"]} ({a["role"]}{was}): {a["assignment"]}')
            return
        if args.command == "file":
            for a in studio["agents"]:
                if a["session"] == session and a["role"] == "Lead":
                    a["filed"] = True
                    a.pop("sorted", None)
            move(board, session, args.text)
        elif args.command == "hire":
            agent = board.add(studio, session, args.who, args.text)
            print(f'{agent["name"]} ({args.who}) is at desk {len(studio["agents"]):02}')
        else:
            agent = pick(studio, session, args.who)
            character = next((n for n in NAMES if n.casefold() == args.text.casefold()), None)
            if args.command == "rename" and character:
                board.cast(studio, agent, character)
            elif args.command == "rename":
                if any(a["name"].casefold() == args.text.casefold() and a is not agent
                       for a in studio["agents"]):
                    raise Problem(f'There is already a {args.text} in {studio["name"]}.')
                agent.update(name=args.text, named_by_hand=True)
            else:
                set_progress(agent, None if args.steps is None else read_steps(args.steps),
                             None if args.progress is None else read_progress(args.progress) or {})
                post(agent, "done" if args.command == "done" else "working", args.text,
                     attach_images(args.image), attach_files(args.file))
        board.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "hire", "update", "done", "rename", "file", "sync", "watch", "status", "open", "theme", "names", "repo", "stats", "autostart", "hook"):
        sub = commands.add_parser(name)
        if name == "theme":
            sub.add_argument("name", nargs="?")
        if name in ("repo", "autostart"):
            sub.add_argument("text", nargs="?")
        if name in ("hire", "update", "done", "rename"):
            sub.add_argument("who")
        if name not in ("sync", "watch", "status", "open", "theme", "repo", "stats", "autostart", "hook"):
            sub.add_argument("text")
        if name in ("update", "done"):
            sub.add_argument("--image", action="append", default=[])
            sub.add_argument("--file", action="append", default=[])
            sub.add_argument("--steps")
            sub.add_argument("--progress")
    system.utf8()
    args = parser.parse_args()
    if args.command == "hook":
        # A problem with the board must never get in the way of the chat.
        try:
            hook(json.load(sys.stdin))
        except Exception as error:
            print(f"night-shift: {error}", file=sys.stderr)
        return
    try:
        run(args)
    except Problem as problem:
        sys.exit(str(problem))


if __name__ == "__main__":
    main()
