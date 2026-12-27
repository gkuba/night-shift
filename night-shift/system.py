"""What differs between Linux and Windows. Everything else in the board is the same on both."""
import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

WINDOWS = os.name == "nt"
if WINDOWS:
    import msvcrt
    import winreg
else:
    import fcntl

# Without this a program started from the windowless watcher on Windows flashes a console window each time.
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
# Where Windows keeps what starts when you sign in.
RUN_KEY, RUN_NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "NightShift"


def try_lock(file):
    """Lock an open file without waiting. The lock ends with unlock, or when the program ends."""
    try:
        if WINDOWS:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def lock(file):
    """Lock an open file, waiting as long as it takes."""
    if not WINDOWS:
        return fcntl.flock(file, fcntl.LOCK_EX)
    while not try_lock(file):
        time.sleep(0.02)


def unlock(file):
    if WINDOWS:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(file, fcntl.LOCK_UN)


def patiently(work):
    """Windows refuses to read or replace a file for the moment somebody else has it open, so try again."""
    for _ in range(100):
        try:
            return work()
        except PermissionError:
            if not WINDOWS:
                raise
            time.sleep(0.02)
    return work()


def replace(source, target):
    patiently(lambda: os.replace(source, target))


def read_text(path):
    return patiently(lambda: Path(path).read_text(encoding="utf-8"))


def remove_tree(path, ignore_errors=False):
    """Delete a folder. Git's files are read-only, which Windows won't delete as they are."""
    if WINDOWS:
        for file in Path(path).rglob("*"):
            if file.is_file():
                file.chmod(stat.S_IREAD | stat.S_IWRITE)
    shutil.rmtree(path, ignore_errors=ignore_errors)


def utf8():
    """Windows would read a chat's text, and print the board's, in an old single-language encoding."""
    if WINDOWS:
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if stream:
                stream.reconfigure(encoding="utf-8", errors="replace")


def open_file(path):
    """Show a file in the program that is set for it, for a page the web browser."""
    if WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)


def command(name):
    """A program to hand outside text to. On Windows only a real .exe: a .cmd script passes its
    arguments through the command shell, which would run parts of the text."""
    places = os.pathsep.join([os.environ.get("PATH", ""), str(Path.home() / ".local/bin"), str(Path.home() / ".claude/local")])
    return shutil.which(name + ".exe" if WINDOWS else name, path=places)


def installed(name):
    """Whether a program is there at all, in whatever form."""
    places = os.pathsep.join([os.environ.get("PATH", ""), str(Path.home() / ".local/bin"), str(Path.home() / ".claude/local")])
    return bool(shutil.which(name, path=places))


# ---------- the watcher on Windows ----------

def only_one(home):
    """Make this the one watcher. Returns what to keep open while it runs, or None if another one is running."""
    held = open(home / ".watch.lock", "a+")
    if not try_lock(held):
        held.close()
        return None
    (home / "watch.pid").write_text(str(os.getpid()), encoding="utf-8")
    return held


def stop_watcher(home):
    """End the running watcher, if there is one."""
    with open(home / ".watch.lock", "a+") as held:
        if not try_lock(held):
            # The lock is taken, so the number in watch.pid is that of a watcher that runs now.
            try:
                os.kill(int((home / "watch.pid").read_text(encoding="utf-8")), signal.SIGTERM)
            except (OSError, ValueError):
                pass
            lock(held)
        unlock(held)


def windowless():
    """The Python that runs without a console window."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet) if quiet.exists() else sys.executable


def autostart(script, home, on):
    """Start the watcher now and at every sign-in, or end both. No administrator rights needed."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        line = [windowless(), str(script), "watch"]
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(line))
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
    stop_watcher(home)
    if not on:
        return
    how = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    more = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    try:
        # Break away, so that it goes on when the program that ran this command closes.
        subprocess.Popen(line, creationflags=how | subprocess.CREATE_BREAKAWAY_FROM_JOB, **more)
    except OSError:
        subprocess.Popen(line, creationflags=how, **more)
