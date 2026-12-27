"""The program that keeps the page live: start it, keep it current, and start it with the computer.

Claude Code puts a plugin in a new folder with every update, so what runs and what starts with the
computer is a copy in the board's data folder, at a path that stays."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import system

UNIT = "night-shift-watch.service"
HERE = Path(__file__).resolve().parent
NOT_COPIED = {".claude-plugin", "hooks", "__pycache__"}


def fingerprint(folder=HERE):
    """Changes when any file of the program does."""
    seen = hashlib.sha256()
    for file in sorted(folder.rglob("*")):
        if file.is_file() and not NOT_COPIED & set(file.relative_to(folder).parts):
            seen.update(file.relative_to(folder).as_posix().encode() + file.read_bytes())
    return seen.hexdigest()[:16]


def install(home):
    """Put this version of the program in the data folder. Returns the script to run."""
    app = home / "app"
    if app.resolve() != HERE and (not app.is_dir() or fingerprint(app) != fingerprint()):
        shutil.copytree(HERE, app, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*NOT_COPIED))
    return app / "nightshift.py"


# ---------- starting with the computer ----------

def unit_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user" / UNIT


def systemctl(*args):
    """Ask systemd about this user's services. False where there is no systemd."""
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, stdin=subprocess.DEVNULL,
                              timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def startup_on():
    """Whether Night Shift starts with the computer."""
    if not system.WINDOWS:
        return systemctl("is-enabled", "--quiet", UNIT)
    try:
        with system.winreg.OpenKey(system.winreg.HKEY_CURRENT_USER, system.RUN_KEY) as key:
            return bool(system.winreg.QueryValueEx(key, system.RUN_NAME))
    except OSError:
        return False


def startup(home, on):
    """Start Night Shift with the computer from now on, or no longer. Raises OSError if that fails.

    What is running keeps running either way."""
    if system.WINDOWS:
        with system.winreg.CreateKey(system.winreg.HKEY_CURRENT_USER, system.RUN_KEY) as key:
            if on:
                line = [system.windowless(), str(install(home)), "watch"]
                system.winreg.SetValueEx(key, system.RUN_NAME, 0, system.winreg.REG_SZ, subprocess.list2cmdline(line))
            else:
                try:
                    system.winreg.DeleteValue(key, system.RUN_NAME)
                except FileNotFoundError:
                    pass
        return
    if not on:
        if startup_on() and not systemctl("disable", UNIT):
            raise OSError("systemd didn't turn the service off.")
        return
    quote = lambda path: '"' + str(path).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
    text = ("[Unit]\nDescription=Night Shift: keep the board live\n\n"
            f"[Service]\nExecStart={quote(sys.executable)} {quote(install(home))} watch\n"
            "Restart=on-failure\nRestartSec=30\nNice=10\n\n[Install]\nWantedBy=default.target\n")
    file = unit_file()
    if not file.exists() or file.read_text(encoding="utf-8") != text:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        systemctl("daemon-reload")
    if not systemctl("enable", UNIT):
        raise OSError("This computer has no systemd to start it with.")


# ---------- keeping it running ----------

def running(home):
    with open(home / ".watch.lock", "a+") as held:
        if not system.try_lock(held):
            return True
        system.unlock(held)
    return False


def spawn(home, script):
    """Start the watcher on its own, so that it goes on when the chat that started it closes."""
    # It is nobody's chat: what Claude Code set for this one stays behind.
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_PLUGIN_ROOT",
                        "CLAUDE_PLUGIN_DATA", "CLAUDE_PROJECT_DIR")}
    line = [system.windowless(), str(script), "watch"]
    with open(home / "watch.log", "w") as out:
        more = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": out, "env": env,
                "cwd": home, "close_fds": True}
        if not system.WINDOWS:
            return subprocess.Popen(line, start_new_session=True, **more)
        how = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            # Break away, so that it goes on when the program that ran this command closes.
            subprocess.Popen(line, creationflags=how | subprocess.CREATE_BREAKAWAY_FROM_JOB, **more)
        except OSError:
            subprocess.Popen(line, creationflags=how, **more)


def ensure(home):
    """Have one watcher running, of this version."""
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    script = install(home)
    on = startup_on()
    if on:
        # Also moves an older hand install over to the copy that is kept current.
        startup(home, True)
    service = not system.WINDOWS and systemctl("is-active", "--quiet", UNIT)
    try:
        current = (home / "watch.version").read_text(encoding="utf-8") == fingerprint(script.parent)
    except OSError:
        current = False
    if service:
        if not current:
            # A watcher that a chat started may hold the lock the service needs.
            system.stop_watcher(home)
            systemctl("restart", UNIT)
    elif not (current and running(home)):
        system.stop_watcher(home)
        if not (on and not system.WINDOWS and systemctl("start", UNIT)):
            spawn(home, script)


# ---------- the install by hand, from before the plugin ----------

def retire_hand_install(home):
    """Take out the hooks and the skill folder that were set up by hand, or everything would happen twice."""
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    settings = claude / "settings.json"
    try:
        text = settings.read_text(encoding="utf-8") if settings.exists() else "{}"
        data = json.loads(text)
        hooks = data.get("hooks") or {}
        ours = lambda h: all(word in str(h.get("command", "")) for word in ("night-shift", "nightshift.py", " hook"))
        found = False
        for event, entries in list(hooks.items()):
            kept = []
            for entry in entries:
                left = [h for h in entry.get("hooks", []) if not ours(h)]
                found = found or len(left) != len(entry.get("hooks", []))
                if left or not entry.get("hooks"):
                    kept.append({**entry, "hooks": left})
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
        if found:
            (claude / "settings.json.before-night-shift").write_text(text, encoding="utf-8")
            if not hooks:
                data.pop("hooks")
            tmp = claude / "settings.night-shift.tmp"
            tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            system.replace(tmp, settings)
    except (OSError, ValueError, AttributeError, TypeError) as error:
        print(f"night-shift: the old hooks are still in {settings}: {error}", file=sys.stderr)
        return
    old = claude / "skills" / "night-shift"
    if (old / "nightshift.py").is_file() and old.resolve() != HERE and not old.is_symlink():
        kept = home / "hand-install"
        home.mkdir(parents=True, exist_ok=True, mode=0o700)
        system.remove_tree(kept, ignore_errors=True)
        shutil.move(str(old), str(kept))
