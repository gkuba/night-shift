#!/usr/bin/env python3
"""Find and check theme folders.

  themes.py FOLDER     check one theme, for example Themes/Anime

A theme is a folder of pictures with fixed names. Only pictures and small layout files are
ever read, and nothing in a theme is run. A file that fails a check is left out, so the
board shows the default picture in its place. See docs/Make-a-theme.md.
"""
import difflib
import json
import math
import re
import stat
import struct
import sys
import zlib

PEOPLE = """Maya Marcus Iris Kenji Elena Walter Zoe Mateo Felix Nora Danny Freya Omar Yuki Theo
Lucia Ravi Ingrid Miles Amara Hugo Leila Boris Mei Gunnar Ruby Tomas Clara Owen Chloe""".split()
ROOMS = [f"studio{n}" for n in range(1, 7)]
DESKS = 5
DEFAULT, GUIDES = "Default", "Guides"
TYPES = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WebP"}
MAX_PICTURE, MAX_LAYOUT, MAX_CHARACTERS, MAX_FILES = 15_000_000, 4096, 60_000, 1000
CHARACTERS = "characters"
FIELDS = ("who", "style", "look", "wears", "head", "details", "sits")
# kind: allowed sizes
OLD_ROOMS = [(2496, 1632), (3328, 2176)]   # rooms of themes made before the flat view
KINDS = {
    "room": [(1672, 941), (3344, 1882), *OLD_ROOMS],
    "wall": [(3072, 612)],
    "face": [(800, 800), (1024, 1024)],
    "face-small": [(144, 144)],
}
# Pictures older themes hold that the board no longer shows. They are left alone, not reported.
RETIRED = re.compile(r"studio\d-front-\d|(studio\d-)?[a-z]+-desk|studio[78](-wall|-lit|-glow)?")
# Where the portraits sit when a room has no layout file: [left, top] and width, in percent of the picture.
SPOTS = [([36.6, 39.2], 3.4), ([58.7, 39.2], 3.4), ([26.6, 46.4], 4.8), ([73.2, 46.4], 4.8), ([51.6, 52.5], 6)]
OLD_SPOTS = [([41, 41], 6), ([63, 41], 6), ([30, 53], 6), ([74, 53], 6), ([42, 66], 6)]


def names():
    """Every picture name a theme may hold, with its kind."""
    out = {}
    for room in ROOMS:
        out.update({room: "room", f"{room}-lit": "room", f"{room}-glow": "room", f"{room}-wall": "wall"})
    for person in (p.lower() for p in PEOPLE):
        out.update({f"{person}-face": "face", f"{person}-face-small": "face-small"})
    return out


NAMES = names()


# ---------- pictures ----------

def png(data):
    at, kinds = 8, []
    while at < len(data) and b"IEND" not in kinds:
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 4:at + 8 + length]
        if struct.unpack(">I", data[at + 8 + length:at + 12 + length])[0] != zlib.crc32(body):
            raise ValueError
        kinds.append(kind)
        at += 12 + length
    if kinds[0] != b"IHDR" or b"IDAT" not in kinds or kinds[-1] != b"IEND":
        raise ValueError
    width, height, _, colour = struct.unpack(">IIBB", data[16:26])
    return width, height, colour in (4, 6) or b"tRNS" in kinds


def jpeg(data):
    if b"\xff\xd9" not in data[-64:]:
        raise ValueError
    at = 2
    while at + 9 < len(data):
        if data[at] != 0xFF:
            raise ValueError
        marker = data[at + 1]
        if marker == 0xFF:
            at += 1
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5:at + 9])
            return width, height, False
        else:
            at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
    raise ValueError


def webp(data):
    if struct.unpack("<I", data[4:8])[0] + 8 > len(data):
        raise ValueError
    kind = data[12:16]
    if kind == b"VP8X":
        return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1,
                bool(data[20] & 16))
    if kind == b"VP8L" and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1, bool(bits >> 28 & 1)
    if kind == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF, False
    raise ValueError


def measure(data):
    """Type, width, height and transparency, read from the picture itself and not its name."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ("PNG", *png(data))
    if data[:3] == b"\xff\xd8\xff":
        return ("JPEG", *jpeg(data))
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("WebP", *webp(data))
    raise ValueError


def picture_problem(path, size, kind):
    if size > MAX_PICTURE:
        return f"is {size / 1e6:.0f} MB, the limit is {MAX_PICTURE // 1_000_000} MB"
    try:
        found, width, height, clear = measure(path.read_bytes())
    except (OSError, ValueError, IndexError, struct.error):
        return "is not a complete PNG, JPG or WebP picture"
    if found != TYPES[path.suffix.lower()]:
        return f"is really a {found} picture, so its ending is wrong"
    sizes = KINDS[kind]
    if (width, height) not in sizes:
        return f"is {width} x {height}, it must be " + " or ".join(f"{w} x {h}" for w, h in sizes)
    return None


# ---------- layout files ----------

def layout(path):
    """A room's desks: where each portrait sits and the corners of its screens, in percent of the picture."""
    def point(value):
        if not (isinstance(value, list) and len(value) == 2
                and all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 100 for v in value)):
            raise ValueError
        return [round(float(v), 3) for v in value]

    def shape(value):
        if not (isinstance(value, list) and 3 <= len(value) <= 12):
            raise ValueError
        return [point(p) for p in value]

    desks = json.loads(path.read_bytes())
    if not isinstance(desks, list) or len(desks) not in (DESKS, DESKS + 1):
        raise ValueError
    out = []
    for desk in desks:
        if not isinstance(desk, dict):
            raise ValueError
        if set(desk) <= {"at", "screen"} and "screen" in desk:   # an older theme's file: chair and one screen
            screen = shape(desk["screen"])
            at = point(desk["at"]) if "at" in desk else [screen[3][0] - 3, screen[3][1] + 14]
            out.append({"at": [at[0], max(at[1] - 9, 0)], "size": 6.0, "screens": [screen]})
            continue
        if not {"at"} <= set(desk) <= {"at", "size", "screens", "scroll", "glow"}:
            raise ValueError
        size, screens = desk.get("size", 5), desk.get("screens", [])
        if type(size) not in (int, float) or not 1 <= size <= 15 or not isinstance(screens, list) or len(screens) > 6:
            raise ValueError
        scroll, glow = desk.get("scroll", []), desk.get("glow")
        if not (isinstance(scroll, list) and all(type(n) is int and 0 <= n < len(screens) for n in scroll)):
            raise ValueError
        out.append({"at": point(desk["at"]), "size": float(size), "screens": [shape(c) for c in screens], "scroll": scroll})
        if glow is not None:   # an ellipse: center, then half its width and height
            if not isinstance(glow, list) or len(glow) != 4:
                raise ValueError
            out[-1]["glow"] = point(glow[:2]) + point(glow[2:])
    return out


def characters(path):
    """What a theme says about its people: short plain texts and one color each."""
    given, out = json.loads(path.read_bytes()), {}
    if not isinstance(given, dict):
        raise ValueError
    for name, facts in given.items():
        if name.lower() not in (p.lower() for p in PEOPLE) or not isinstance(facts, dict):
            raise ValueError
        found = {k: facts[k] for k in (*FIELDS, "color") if k in facts}
        if not all(isinstance(v, str) and len(v) <= 200 and v.isprintable() for v in found.values()):
            raise ValueError
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", found.get("color", "#000000")):
            raise ValueError
        out[name.lower()] = found
    return out


# ---------- a theme ----------

def look(folder):
    """The files in a theme folder. Links are not followed."""
    entries = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name):
        if path.name.startswith("."):
            continue
        entries.append((path, path.lstat()))
        if len(entries) > MAX_FILES:
            break
    return entries


def check(folder):
    """What the board can use from a folder, what is wrong with the rest, and what is still missing."""
    files, rooms, people, problems, sizes = {}, {}, {}, [], {}
    entries = look(folder)
    if len(entries) > MAX_FILES:
        return {"files": {}, "rooms": {}, "people": {}, "problems": [f"More than {MAX_FILES} files. This is not a theme folder."], "missing": []}
    for path, info in entries:
        stem, ending = path.stem.lower(), path.suffix.lower()
        shown = path.name if path.name.isprintable() else ascii(path.name)
        if len(shown) > 80:
            shown = shown[:79] + "…"
        if not stat.S_ISREG(info.st_mode):
            problems.append(f"{shown} is a folder or a link, only files count")
        elif ending == ".json" and stem in ROOMS:
            try:
                if info.st_size > MAX_LAYOUT:
                    raise ValueError
                rooms[stem] = layout(path)
            except (OSError, ValueError, TypeError, RecursionError):
                problems.append(f"{shown} is not a valid layout file")
        elif ending == ".json" and stem == CHARACTERS:
            try:
                if info.st_size > MAX_CHARACTERS:
                    raise ValueError
                people = characters(path)
            except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                problems.append(f"{shown} is not a valid character file")
        elif ending == ".json" and RETIRED.fullmatch(stem):
            continue
        elif ending not in TYPES:
            problems.append(f"{shown} is not used, a theme holds only PNG, JPG and WebP pictures")
        elif RETIRED.fullmatch(stem):
            continue
        elif stem not in NAMES:
            near = difflib.get_close_matches(stem, NAMES, 1, 0.75)
            problems.append(f"{shown} has an unknown name" + (f", did you mean {near[0]}?" if near else ""))
        elif stem in files:
            problems.append(f"{shown} is there twice, {files[stem][0]} is used")
        else:
            wrong = picture_problem(path, info.st_size, NAMES[stem])
            if wrong:
                problems.append(f"{shown} {wrong}")
            else:
                files[stem] = [path.name, info.st_mtime_ns // 1_000_000]
                if NAMES[stem] == "room":
                    sizes[stem] = measure(path.read_bytes())[1:3]
    missing = [room for room in ROOMS if room not in files]
    missing += [f"{p.lower()}-face" for p in PEOPLE if f"{p.lower()}-face" not in files]
    out = {}
    for room in ROOMS:
        if room in files:
            width, height = sizes[room]
            spots = OLD_SPOTS if (width, height) in OLD_ROOMS else SPOTS
            out[room] = {"ratio": round(width / height, 4),
                         "desks": rooms.get(room) or [{"at": at, "size": size, "screens": []} for at, size in spots]}
            for extra in (f"{room}-lit", f"{room}-glow"):
                if extra in files and sizes[extra] != sizes[room]:
                    problems.append(f"{files[extra][0]} must be the same size as {files[room][0]}")
                    del files[extra]
        else:
            files.pop(f"{room}-lit", None)
            files.pop(f"{room}-glow", None)
    return {"files": files, "rooms": out, "people": people, "problems": problems, "missing": missing}


def report(name, found):
    done = sum(room in found["files"] for room in ROOMS), sum(f"{p.lower()}-face" in found["files"] for p in PEOPLE)
    lines = [f"{name}: {done[0]} of {len(ROOMS)} studios and {done[1]} of {len(PEOPLE)} people ready"]
    lines += [f"  problem: {text}" for text in found["problems"]]
    if found["missing"]:
        gone = [m.removesuffix("-face").capitalize() if m.endswith("-face") else m for m in found["missing"]]
        lines.append("  not there yet, the default is shown: " + ", ".join(gone))
    return "\n".join(lines)


def folders(home):
    """Every theme folder, the default first."""
    try:
        found = [p for p in home.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")
                 and p.name != GUIDES and p.name.isprintable() and len(p.name) <= 60]
    except OSError:
        return []
    return sorted(found, key=lambda p: (p.name != DEFAULT, p.name.casefold()))


def signature(home):
    """Changes whenever a file in any theme does."""
    out = []
    for folder in folders(home):
        try:
            out.append([folder.name, [[p.name, i.st_size, i.st_mtime_ns] for p, i in look(folder)]])
        except OSError:
            pass
    return out


def scan(home):
    out = {}
    for folder in folders(home):
        try:
            out[folder.name] = check(folder)
        except OSError as error:
            out[folder.name] = {"files": {}, "rooms": {}, "people": {}, "problems": [f"The folder can't be read: {error.strerror}"], "missing": []}
    return out


if __name__ == "__main__":
    from pathlib import Path
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    sys.stdout.reconfigure(errors="replace")   # Windows consoles can't show every letter
    result = check(Path(sys.argv[1]))
    print(report(Path(sys.argv[1]).resolve().name, result))
    sys.exit(bool(result["problems"]))
