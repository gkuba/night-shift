"""Install the plugin the way a new person would, over an older hand install, and see that the board comes up.

Runs on Linux and Windows with Claude Code installed. It changes this user's Claude settings and starts
programs, so run it in a throwaway home folder or on a test machine only. No account is needed."""
import json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "night-shift"))
sys.dont_write_bytecode = True
import service, system

home, windows = Path.home(), os.name == "nt"
data, claude_dir = home / ".local/share/night-shift", home / ".claude"
claude = shutil.which("claude", path=os.environ["PATH"] + os.pathsep + str(home / ".local/bin"))
env = {**os.environ, "ANTHROPIC_API_KEY": "sk-ant-none", "PYTHONDONTWRITEBYTECODE": "1"}
failed = []


def check(what, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + what + ("" if ok else f": {detail}"), flush=True)
    ok or failed.append(what)


def wait(test, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if test():
                return True
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.5)
    return False


def run(*args):
    return subprocess.run(args, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=300,
                          stdin=subprocess.DEVNULL, cwd=ROOT)


def post(wish):
    link = json.loads((data / "link.js").read_text()[len("window.nightShiftLink("):-3])
    ask = urllib.request.Request(f"http://127.0.0.1:{link['port']}/", json.dumps({"key": link["key"], **wish}).encode())
    with urllib.request.urlopen(ask, timeout=60) as answer:
        return json.load(answer)


def agents():
    text = (data / "data.js").read_text(encoding="utf-8")
    return [a for s in json.loads(text[len("window.nightShiftData("):-3])["studios"] for a in s["agents"]]


# an older install by hand, next to a hook that has nothing to do with Night Shift
shutil.copytree(ROOT / "night-shift", claude_dir / "skills/night-shift", dirs_exist_ok=True)
old = {"type": "command", "command": 'python3 "$HOME/.claude/skills/night-shift/nightshift.py" hook'}
other = {"type": "command", "command": "echo"}
(claude_dir / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [old]}, {"hooks": [other]}],
                                                                "Stop": [{"hooks": [old]}]}}))

out = run(claude, "plugin", "marketplace", "add", str(ROOT))
check("marketplace add", out.returncode == 0, out.stdout + out.stderr)
out = run(claude, "plugin", "install", "night-shift@night-shift")
check("plugin install", out.returncode == 0, out.stdout + out.stderr)

run(claude, "-p", "Fix the café ✓ sign")
# Without an account that chat is over at once, which cuts off the hooks that run in the background. So hand one
# the message a real chat sends, through the very command the plugin declares.
command = json.loads((ROOT / "night-shift/hooks/hooks.json").read_text())["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
git_bash = Path(os.environ.get("ProgramFiles", "")) / "Git/bin/bash.exe"
event = json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "t", "cwd": str(ROOT), "prompt": "Fix the café ✓ sign"})
out = subprocess.run([str(git_bash) if windows else "bash", "-c", command], input=event.encode(), capture_output=True,
                     env={**env, "CLAUDE_PLUGIN_ROOT": (ROOT / "night-shift").as_posix()}, timeout=60)
check("the hook command puts a chat on the board", out.returncode == 0 and wait(lambda: any("café" in a["assignment"] for a in agents())),
      out.stderr)
check("the updater runs", wait(lambda: post({"check": True})["ok"]), (data / "watch.log").read_text() if (data / "watch.log").exists() else "no log")
check("it runs from the data folder", (data / "app/nightshift.py").is_file())
hooks = json.loads((claude_dir / "settings.json").read_text())["hooks"]
check("old hooks are gone, other hooks stay", hooks == {"UserPromptSubmit": [{"hooks": [other]}]}, hooks)
check("old skill folder is moved aside", not (claude_dir / "skills/night-shift").exists() and (data / "hand-install/nightshift.py").is_file())

check("off to begin with", post({"check": True})["setup"]["startup"] is False)
first = (data / "watch.pid").read_text()
said = post({"startup": True})
check("switch on", said == {"ok": True, "startup": True}, said)
check("the same updater keeps running", (data / "watch.pid").read_text() == first)
if windows:
    print("     starts:", subprocess.run(["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "/v", "NightShift"], capture_output=True, text=True).stdout.strip())
else:
    print("     starts:", service.unit_file().read_text())
if not windows and subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).returncode:
    print("SKIP the systemd restart checks: no user systemd here")
elif not windows:
    # What a restart of the computer does.
    system.stop_watcher(data)
    subprocess.run(["systemctl", "--user", "start", service.UNIT], check=True)
    check("the service runs it", wait(lambda: service.systemctl("is-active", "--quiet", service.UNIT) and post({"check": True})["ok"]))
    (data / "watch.version").write_text("older")
    before = (data / "watch.pid").read_text()
    out = run(claude, "-p", "Again")
    check("a chat after an update restarts the service", wait(lambda: (data / "watch.pid").read_text() != before and post({"check": True})["ok"]))
    check("and starts no second copy", subprocess.run(["pgrep", "-fc", "nightshift.py watch"], capture_output=True, text=True).stdout.strip() == "1")
said = post({"startup": False})
check("switch off", said == {"ok": True, "startup": False}, said)
check("it keeps running after switching off", wait(lambda: post({"check": True})["ok"], 10))

system.stop_watcher(data)
run(claude, "-p", "Once more")
check("a chat starts it again", wait(lambda: post({"check": True})["ok"]))
system.stop_watcher(data)
out = run(claude, "plugin", "uninstall", "night-shift@night-shift")
check("plugin uninstall", out.returncode == 0, out.stdout + out.stderr)
sys.exit(1 if failed else 0)
