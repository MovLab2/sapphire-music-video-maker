"""spec.py: one video's file. Read it and say plainly what is wrong with it; write it back in one fixed layout for the
page's form. The format is in the plugin's GUIDE.md.

The file is the only truth about a video. The form on the page and the raw text are two views of it: raw() is what
the form edits, dump() is how the form's data becomes the file again (comments in a hand-written file are not kept)."""
import math, re
import yaml

from . import lib
from .lib import Wrong, slug

KINDS = ("close", "medium", "full", "wide", "scene")       # how much of her the picture holds; "scene" has nobody in it
HOLE = re.compile(r"\{(\w+)\}")
BLANK = "title: {title}\n\nsong:\n  style: \n  lyrics: |\n    [Verse]\n\n    [Chorus]\n\nfilm: Cinematic, shallow depth of field, photorealistic\n\ncast: {{}}\n\nplaces: {{}}\n\nshots: []\n"
SHOT = ("name", "at", "shot", "frame", "action", "cutaway", "still", "hold", "mute", "singer", "refs", "reverse", "camera")
LOOK = "a plain black t-shirt and blue jeans, hair loose"   # what is left out is filled with these, so a bare file still makes a video
STYLE = "Pop, mid-tempo, clean {voice} lead vocal, drums, bass, warm synths"


def seconds(v):
    """170, '170' or '2:50' as seconds; None when it is not a time."""
    if isinstance(v, (int, float)) and not isinstance(v, bool): return float(v) if math.isfinite(v) else None
    m = re.fullmatch(r"\s*(\d+):(\d\d(?:\.\d+)?)\s*", str(v))
    if m: return int(m.group(1)) * 60 + float(m.group(2))
    try: f = float(str(v))
    except ValueError: return None
    return f if math.isfinite(f) else None


def _clean(v):
    """A loaded value made safe for JSON and for text: emoji that YAML left as two halves joined, bytes as text,
    numbers that are not finite dropped, dates and sets as plain values."""
    if isinstance(v, str):
        try: v.encode("utf-8"); return v
        except UnicodeEncodeError: return v.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(v, dict): return {(_clean(k) if isinstance(k, str) else k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)): return [_clean(x) for x in v]
    if isinstance(v, float) and not math.isfinite(v): return None
    if isinstance(v, (bytes, bytearray)): return bytes(v).decode("utf-8", "replace")
    if v is None or isinstance(v, (bool, int, float)): return v
    return str(v)


def raw(text):
    """The file as plain data for the form: {'title', 'song', 'film', 'cast', 'places', 'shots', ...}. Raises Wrong
    when the text is not a file at all (the form cannot show it; the text tab can)."""
    try:
        for ev in yaml.parse(text or "", Loader=yaml.SafeLoader):             # an alias can multiply a small file into gigabytes
            if isinstance(ev, yaml.AliasEvent) or getattr(ev, "anchor", None):
                raise Wrong("The file uses YAML anchors or aliases (& and *), which are not allowed here: write each value out")
        d = _clean(yaml.safe_load(text or ""))
    except yaml.YAMLError as e:
        raise Wrong(f"The text is not valid YAML: {' '.join(str(e).split())}") from None
    except RecursionError:
        raise Wrong("The text is nested too deep to be a video's file") from None
    if d is None: d = {}
    if not isinstance(d, dict): raise Wrong("The text holds no fields (it should start with 'title:')")
    d = dict(d); shots = []
    if d.get("shots") is not None and not isinstance(d["shots"], list): raise Wrong("'shots:' should be a list: each shot on a line of its own that starts with '- '")
    for s in d.get("shots") or []:
        if isinstance(s, dict):
            s = dict(s)
            if True in s and "at" not in s: s["at"] = s.pop(True)        # YAML reads a bare `on:` as the word true
            if "on" in s and "at" not in s: s["at"] = s.pop("on")
            s = {str(k): v for k, v in s.items()}
        shots.append(s)
    d["shots"] = shots
    for k in ("song", "cast", "places", "thumbnail"):
        if d.get(k) is not None and not isinstance(d[k], dict): raise Wrong(f"'{k}:' should hold fields of its own, indented under it")
    for name, c in (d.get("cast") or {}).items():
        if c is not None and not isinstance(c, dict): raise Wrong(f"cast.{name}: should hold fields of its own (ref, who, look), indented under it")
    return d


def form_loses(text):
    """Words for the page when a save from its form would drop part of this file (its comments); '' otherwise. Fields
    the form does not show are kept by dump()."""
    in_block = None
    for line in text.splitlines():                                   # a '#' inside the lyrics (a block of text) is not a comment
        ind = len(line) - len(line.lstrip())
        if in_block is not None and (not line.strip() or ind > in_block): continue
        in_block = ind if re.search(r":\s*[|>][-+]?\s*$", line) else None
        if line.lstrip().startswith("#"):
            return "This file has comments. A save from the form drops them: edit it on the Code tab to keep them."
    return ""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(str, lambda d, s: d.represent_scalar("tag:yaml.org,2002:str", s, style="|" if "\n" in s else None))


TOP = ("title", "song", "film", "drafts", "cast", "places", "shots", "thumbnail")


def dump(d):
    """The form's data as the file's text, always in the same order, with nothing empty in it. Fields it does not know
    are kept as they are, after the ones it does; comments are not."""
    keep = lambda v: v not in (None, "", [], {})
    text = lambda v: "\n".join(l.rstrip() for l in str(v).strip().splitlines())
    out = {"title": str(d.get("title") or "").strip()}
    song = d.get("song") or {}; s = {}
    for k in ("style", "lyrics", "language", "delivery", "takes", "file"):
        if keep(song.get(k)): s[k] = text(song[k]) + ("\n" if k == "lyrics" else "") if isinstance(song[k], str) else song[k]
    s.update({str(k): v for k, v in song.items() if k not in s and k not in ("style", "lyrics", "language", "delivery", "takes", "file") and keep(v)})
    out["song"] = s
    if keep(d.get("film")): out["film"] = text(d["film"])
    if keep(d.get("drafts")): out["drafts"] = d["drafts"]
    cast = {}
    for name, c in (d.get("cast") or {}).items():
        c = c or {}; cast[str(name)] = {k: (text(c[k]) if isinstance(c[k], str) else c[k]) for k in ("ref", "who", "look", "noun", "card") if keep(c.get(k)) or c.get(k) is False}
        cast[str(name)].update({str(k): v for k, v in c.items() if k not in ("ref", "who", "look", "noun", "card") and keep(v)})
    out["cast"] = cast
    out["places"] = {str(k): text(v) for k, v in (d.get("places") or {}).items() if keep(v)}
    shots = []
    for sh in d.get("shots") or []:
        if not isinstance(sh, dict): shots.append(sh); continue       # kept where it is, so the unnamed shots after it keep their numbers
        row = {}
        for k in SHOT:
            v = sh.get(k)
            if k in ("mute", "refs", "reverse"):
                if v is True and k != "refs" or v is False and k != "reverse" or v is not None and not isinstance(v, bool): row[k] = v
            elif keep(v): row[k] = text(v) if isinstance(v, str) else v
        row.update({str(k): v for k, v in sh.items() if k not in SHOT and keep(v)})
        shots.append(row)
    out["shots"] = shots
    th = {k: v for k, v in (d.get("thumbnail") or {}).items() if keep(v)}
    if th: out["thumbnail"] = th
    out.update({str(k): v for k, v in d.items() if k not in TOP and keep(v)})
    return yaml.dump(out, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=10 ** 6, default_flow_style=False)


def song_file(name):
    """A song the person brought for this video, or None."""
    d = lib.video_dir(name)
    return next((p for p in sorted(d.glob("song.*")) if p.suffix.lower() in lib.AUDIO), None) if d.is_dir() else None


def parse(text, name):
    """The video `name` from its file's text, checked. Raises Wrong with everything that needs fixing."""
    d = raw(text); name = slug(name); bad = []; filled = []
    song = dict(d.get("song") or {}); style = " ".join(str(song.get("style") or "").split()); lyrics = str(song.get("lyrics") or "").strip()
    title = " ".join(str(d.get("title") or "").split()) or name.replace("_", " ").strip().title() or "Video"
    if not d.get("title"): filled.append(f"title: not written, so '{title}'")
    file = song_file(name) if song.get("file") else None
    if song.get("file") and not file: bad.append("song.file: no song has been brought for this video yet (add one on the page, or take the line out)")
    if not lyrics: bad.append("song.lyrics: the words, with [Verse] / [Chorus] marks on lines of their own")
    if not d.get("cast") and not d.get("shots"):                     # only words: somebody sings them
        d["cast"] = {"singer": {}}; filled.append("cast: nobody written, so one singer, a grown woman")
    cast = {}
    for k in ("cast", "places"):
        for n in d.get(k) or {}:
            if not isinstance(n, str) or not re.fullmatch(r"[a-z0-9_]+", n):
                bad.append(f"{k}: the name '{n}' will not do. A name is lowercase letters, digits and _ (and not yes, no, on, off, true or false, which YAML reads as something else)")
    for who, c in (d.get("cast") or {}).items():
        c = dict(c or {}); ref = None
        if c.get("ref"):
            ref = lib.picture(c["ref"])
            if not ref: bad.append(f"cast.{who}.ref: there is no picture named '{c['ref']}' (pictures are added on the page)")
        if not c.get("look"): filled.append(f"cast.{who}.look: not written, so '{LOOK}' (the same in every shot)")
        noun = str(c.get("noun") or "woman")
        cast[str(who)] = {"ref": ref, "who": str(c.get("who") or "").strip(" .") or f"a grown {noun}", "look": str(c.get("look") or LOOK).strip(" ."),
                          "noun": noun, "card": c.get("card", True) is not False}
    if not style and not file:
        style = STYLE.format(voice="male" if next(iter(cast.values()), {}).get("noun") == "man" else "female"); filled.append(f"song.style: not written, so '{style}'")
    places = {str(k): str(v).strip(" .") for k, v in (d.get("places") or {}).items()}
    auto = not d.get("shots") and bool(lyrics)
    if auto:                                                         # no shots: one for each section of the song
        d["shots"] = [{"name": f"part_{i}"} for i in range(1, max(1, len(re.findall(r"^\s*\[[^\]]+\]\s*$", lyrics, re.M))) + 1)]      # no 'at:': each takes the next section
        filled.append(f"shots: none written, so one for each section of the song ({len(d['shots'])})")
    first_c, first_p = next(iter(cast), None), next(iter(places), None)
    both = set(cast) & set(places)
    if both: bad.append(f"cast and places share the name {sorted(both)[0]}")
    shots, seen = [], set()
    for i, s in enumerate(d.get("shots") or [], 1):
        if not isinstance(s, dict): bad.append(f"shots[{i}]: not a shot (it needs 'at:' and 'frame:')"); continue
        sname = slug(s.get("name") or f"s{i:02d}"); at = f"shot '{sname}'"
        if sname in seen: bad.append(f"{at}: the name is used twice")
        if sname.startswith("cast_") or sname.startswith("_"): bad.append(f"{at}: a shot's name cannot begin with cast_ or _")
        seen.add(sname)
        frame = " ".join(str(s.get("frame") or "").split()); action = " ".join(str(s.get("action") or "").split()); reuse = s.get("still") and slug(s["still"])
        where = s.get("at")
        if where in (None, ""):
            where = None; auto or filled.append(f"{at}: no 'at:', so it begins at the next section no shot took (or 5 s after the shot before)")
        if not frame and not reuse:
            frame = (f"A medium shot: {{{first_c}}} faces the camera, seen from the waist up" + (f", in {{{first_p}}}." if first_p else ".") if first_c
                     else f"A wide view of {{{first_p}}}. No people." if first_p else action)
            if frame: auto or filled.append(f"{at}: no 'frame:', so \"{frame}\"")
            else: bad.append(f"{at}: 'frame:' is missing (one sentence: what the picture shows before anything moves)")
        for h in HOLE.findall(frame + " " + action):
            if h not in cast and h not in places: bad.append(f"{at}: {{{h}}} is not in cast or places")
        who = [h for h in dict.fromkeys(HOLE.findall(frame)) if h in cast]
        kind = str(s.get("shot") or ("medium" if who else "scene")).lower()
        if kind not in KINDS: bad.append(f"{at}: shot: '{kind}' is not one of {', '.join(KINDS)}")
        cutaway = s.get("cutaway") or 0
        if cutaway is True: cutaway = 4.0
        try: cutaway = float(cutaway)
        except (TypeError, ValueError): bad.append(f"{at}: cutaway: a number of seconds"); cutaway = 0.0
        if cutaway and not 2 <= cutaway <= 10: bad.append(f"{at}: a cutaway lasts 2 to 10 seconds")
        hold = seconds(s["hold"]) if s.get("hold") not in (None, "") else None
        if s.get("hold") not in (None, "") and (hold is None or not 3 <= hold <= 60): bad.append(f"{at}: hold: 3 to 60 seconds (how long one take may run before it starts again from a still)")
        shots.append({"name": sname, "at": where, "kind": kind, "frame": frame, "action": action, "who": who, "cutaway": cutaway,
                      "mute": s.get("mute"), "reverse": bool(s.get("reverse")), "refs": s.get("refs", True) is not False, "still": reuse,
                      "singer": s.get("singer"), "camera": s.get("camera"), "hold": hold, "_kind_given": bool(s.get("shot"))})
    names = {s["name"] for s in shots}; by = {s["name"]: s for s in shots}
    for s in shots:
        if s["still"] and (s["still"] not in names or by[s["still"]]["still"]):
            bad.append(f"shot '{s['name']}': still: '{s['still']}' is not the name of another shot with a picture of its own")
        elif s["still"]:                                              # a reprise shows what its picture shows
            src = by[s["still"]]; s["who"] = s["who"] or src["who"]; s["frame"] = s["frame"] or src["frame"]
            if not s.pop("_kind_given"): s["kind"] = src["kind"]                 # and is framed as its picture is
    for s in shots: s.pop("_kind_given", None)
    if not [s for s in shots if not s["cutaway"]]: bad.append("shots: the video needs at least one shot that is not a cutaway")
    thumb = dict(d.get("thumbnail") or {})
    if thumb.get("still") and slug(thumb["still"]) not in names: bad.append(f"thumbnail.still: '{thumb['still']}' is not the name of a shot")
    pic = thumb.get("still") and slug(thumb["still"]); pic = pic and pic in by and (by[pic]["still"] or pic)       # a reprise has no picture of its own: its source's
    langs = [x.strip().lower() for x in re.split(r"[,\s]+", str(song.get("language") or "en")) if x.strip()]
    if not langs or any(not re.fullmatch(r"[a-z]{2}", x) for x in langs) or len(langs) > 3:
        bad.append("song.language: the languages it is sung in, as two-letter codes: en, es, or en, es for both"); langs = ["en"]
    try:                                                               # not written: chosen by the card when it is made (comfy.counts)
        takes = min(max(int(song["takes"]), 1), 8) if song.get("takes") else None
        drafts = min(max(int(d["drafts"]), 1), 4) if d.get("drafts") else None
    except (TypeError, ValueError): bad.append("song.takes and drafts are whole numbers"); takes = drafts = None
    if bad: raise Wrong("The file needs fixing:\n  " + "\n  ".join(bad))
    return {"title": title, "slug": name, "filled": filled, "dir": lib.video_dir(name), "work": lib.work_dir(name),
            "film": str(d.get("film") or "Cinematic, shallow depth of field, photorealistic").strip(" ."),
            "song": {"style": style, "lyrics": lyrics, "file": file, "takes": takes, "delivery": str(song.get("delivery") or "sings"), "langs": langs},
            "cast": cast, "places": places, "shots": shots, "drafts": drafts,
            "thumbnail": {"still": pic or None, "text": str(thumb.get("text") or "").strip() or title}}


def path(name): return lib.video_dir(name) / "video.yaml"


def load(name):
    f = path(name)
    if not f.exists(): raise Wrong(f"There is no video named '{slug(name)}'")
    return parse(f.read_text(encoding="utf-8"), name)
