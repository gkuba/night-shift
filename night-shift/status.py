#!/usr/bin/env python3
"""Report a cloud thread's work to Night Shift: one command, one push.

  python3 night-shift/status.py --project "Night Shift" --title "Paint 30 characters" \\
      --state working --note "Painting character 5, Elena" --progress "4/30 characters" \\
      --post "Character 4 is finished: Kenji" --image kenji.png

Run it from a clone of the status repository. Everything but the project and title is optional,
and what is left out stays as it was.

  --state     working, waiting on you, ready for review or done
  --note      what is happening right now, in one sentence
  --progress  how much is finished, like "4/30 characters"; "" removes it
  --steps     the checklist, one step per line, each opening with ✓ (done), ✱ (now) or ○ (to do)
  --post      one finished item; it becomes its own post on the project's page
  --image     a picture for that post (made smaller when Pillow is installed)
  --activity  coding, testing, art, research or writing
  --chat      the https://claude.ai/ address of this thread, for the "Open in Claude" button
  --session   this thread's session id (session_...), so that answers given on the board arrive here
  --question  needed with "waiting on you" and "ready for review": the one thing the person decides or does
  --options   the answers to exactly that question, up to four, one per line or with | between them; each is a button

Without --options, a yes-or-no question gets "Yes" and "No", and "ready for review" gets "I like it" and "Make changes".
If the person has to do something, ask whether it's done and give "Done". Work that needs no answer is "done".
An answer from the board arrives as a message in this thread.

  python3 night-shift/status.py --project "Night Shift" --names

lists who is who on the board: the name of every thread of a project. Each report also writes that list
to /mnt/project-files/night-shift/names.md, where the project's chat can read it.
"""
import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT, KEEP = 450_000, 40
SHARED = Path("/mnt/project-files")   # the folder that a project's chat and threads share


def run(*command):
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def author():
    """(name, email) to commit as: the signed-in GitHub account, else this clone's git setup, else its last author."""
    found = run("gh", "api", "user", "--jq", '"\\(.id) \\(.login)"').split()
    if len(found) == 2 and found[0].isdigit():
        return found[1], f"{found[0]}+{found[1]}@users.noreply.github.com"
    here = ("git", "-C", str(ROOT))
    tries = [[run(*here, "config", "user.name"), run(*here, "config", "user.email")]]
    tries += [line.split("\t") for line in run(*here, "log", "-50", "--format=%an%x09%ae").splitlines()]
    for person in tries:
        # A person's work is committed as that person, not as the assistant.
        if len(person) == 2 and all(person) and not re.search(r"anthropic|claude", " ".join(person), re.I):
            return person
    sys.exit("Sign in to GitHub with gh, or set git's user.name and user.email in this clone.")


def git(*args, check=True, who=()):
    out = subprocess.run(["git", "-C", str(ROOT), *who, *args], capture_output=True, text=True)
    if check and out.returncode:
        sys.exit(f"git {args[0]}: {out.stderr.strip()}")
    return out


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80] or "untitled"


def shrink(path):
    """(bytes, ending) of a picture small enough for the board."""
    data, ending = path.read_bytes(), path.suffix.lower()
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.thumbnail((1200, 1200))
        out = io.BytesIO()
        im.convert("RGBA" if "A" in im.getbands() else "RGB").save(out, "WEBP", quality=86)
        data, ending = out.getvalue(), ".webp"
    except ImportError:
        pass
    if ending not in (".png", ".jpg", ".jpeg", ".webp") or len(data) > LIMIT:
        sys.exit(f"{path.name}: use a png, jpg or webp picture under {LIMIT // 1000} KB.")
    return data, ending


def names(project):
    """The project's threads with their names on the board, as text; also left where the project's chat can read it."""
    try:
        known = json.loads((ROOT / "names.json").read_text())["names"]
    except (OSError, ValueError, KeyError, TypeError):
        known = {}
    lines = []
    for path in sorted((ROOT / "status" / slug(project)).glob("*.json")):
        try:
            item = json.loads(path.read_text())
            name = known.get(path.relative_to(ROOT).as_posix())
            if name:
                lines.append((name, f"{item['title']} | {item.get('state', '')} | {item.get('chat') or 'no link given'}"))
        except (OSError, ValueError, KeyError, AttributeError):
            continue
    text = f"""# Who is who on Night Shift: {project}

Name | thread title | state | thread link
""" + "".join(f"{name} | {rest}\n" for name, rest in sorted(lines)) + f"""
Read {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Names can change on the board: `status.py --project "{project}" --names` renews this list.
"""
    if SHARED.is_dir():
        try:
            (SHARED / "night-shift").mkdir(exist_ok=True)
            (SHARED / "night-shift/names.md").write_text(text)
        except OSError:
            pass
    return text


def refuse():
    """Stop in the repository of the board itself, which may be public."""
    if (ROOT / "page" / "build.py").exists() or (ROOT / "status").is_file():
        sys.exit("This is the Night Shift project itself. Statuses don't belong here: run this from a clone of the status "
                 "repository, which the project's instructions name.")


WAITING = ("waiting", "waiting on you", "ready for review")


def buttons(question, options, state):
    """The answers under a question: the given ones, or a pair that fits. None when it can only be answered in words."""
    given = [o.strip() for o in re.split(r"[|\n]", options or "") if o.strip()][:4]
    if given:
        return given
    if state == "ready for review":
        return ["I like it", "Make changes"]
    last = re.split(r"[.!?:]\s+", question.strip())[-1].lower()
    open_ended = re.search(r"\b(what|which|who|whose|where|why|how|or)\b|^when\b", last)
    return ["Yes", "No"] if last.endswith("?") and not open_ended else []


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--project", required=True)
    ask.add_argument("--title")
    ask.add_argument("--names", action="store_true")
    for name in ("state", "note", "progress", "steps", "post", "image", "activity", "chat", "session", "question", "options", "file"):
        ask.add_argument("--" + name)
    given = ask.parse_args()
    refuse()
    if given.names:
        git("pull", "-q", "--rebase", "--autostash", "origin", "main")
        refuse()
        print(names(given.project))
        return
    if not given.title:
        ask.error("--title is needed")
    state = (given.state or "").lower()
    if state in WAITING and not (given.question or "").strip():
        ask.error(f'--question is needed with "{given.state}": the one thing the person has to decide or do, with '
                  "--options for the answers. If nothing is needed from them, the state is done; if you wait for "
                  "something else, it is working")
    if given.options and not given.question:
        ask.error("--options needs --question")
    if given.image and not given.post:
        ask.error("--image needs --post")
    folder = ROOT / "status" / slug(given.project)
    file = folder / (given.file or slug(given.title) + ".json")
    if file.parent != folder:
        ask.error("--file is a file name, not a path")
    if git("branch", "--show-current").stdout.strip() != "main":
        sys.exit("Run this from a clone that is on the main branch.")
    name, email = author()
    who = ["-c", f"user.name={name}", "-c", f"user.email={email}"]
    git("pull", "-q", "--rebase", "--autostash", "origin", "main", who=who)
    refuse()
    old = json.loads(file.read_text()) if file.exists() else {"state": "working"}
    new = {**old, "project": given.project, "title": given.title,
           "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    for key in ("state", "note", "progress", "activity", "chat", "session"):
        if getattr(given, key) is not None:
            new[key] = getattr(given, key)
    if str(new["state"]).lower() not in WAITING or given.state:
        # A question belongs to one wait only.
        new.pop("question", None), new.pop("options", None)
    if given.question:
        new["question"] = given.question
        new["options"] = buttons(given.question, given.options, str(new["state"]).lower())
    if given.steps is not None:
        new["steps"] = [line.strip() for line in given.steps.splitlines() if line.strip()]
    changed = [file]
    if given.post:
        entry = {"time": new["time"], "text": given.post}
        if given.image:
            data, ending = shrink(Path(given.image))
            shot = folder / "shots" / (hashlib.sha256(data).hexdigest()[:16] + ending)
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(data)
            entry["image"] = shot.name
            changed.append(shot)
        new["posts"] = (old.get("posts") or [])[-KEEP + 1:] + [entry]
    folder.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({k: v for k, v in new.items() if v not in ("", [], None)},
                               ensure_ascii=False, indent=1) + "\n")
    git("add", "--", *map(str, changed))
    git("commit", "-q", "-m", f"Status: {given.title}", "--", *map(str, changed), who=who)
    for attempt in range(5):
        if not git("push", "-q", "origin", "HEAD:main", check=False).returncode:
            print(f"On the board: {given.title}, {new.get('state')}")
            names(given.project)
            if given.question:
                print(f"Buttons: {', '.join(new['options'])}" if new["options"] else
                      "No buttons, so this can only be answered in the chat. If short answers would do, report again with --options.")
            lacking = [f"--{key}" for key in ("chat", "session") if not new.get(key)]
            if lacking:
                print(f"Still missing: {' and '.join(lacking)}. Report again with it, or nobody can answer from the board.")
            if not new.get("activity"):
                print("Still missing: --activity (coding, testing, art, research or writing), the kind of task this is.")
            return
        # Somebody else was faster: put this commit on top of theirs.
        time.sleep(1 + attempt)
        git("pull", "-q", "--rebase", "--autostash", "origin", "main", who=who)
        refuse()
    sys.exit("The push was refused five times. Try again later.")


if __name__ == "__main__":
    main()
