"""jobs.py: the videos and the making of them.

A video is a folder, user/musicvideo/<name>/, with its file (video.yaml), its picks and its state. Making one is a
job: the song, the plan, the stills, the video, the checks, the thumbnail. ONE job runs at a time on one worker
thread (ComfyUI and the song model share a card), the rest wait in a queue kept on disk, and a job that was running
when Sapphire stopped goes on when she is back: every stage keeps what it made, so going on costs nothing twice.

Whoever started a job from a chat (the AI, through her tools) is told in that chat when it ends, with the sheets
to look at. A job started on the page tells nobody; the page shows it.

The page and her tools read and change a video only through this file, so they can never disagree."""
import base64, hashlib, json, logging, shutil, threading, time, uuid, zlib
import yaml
from pathlib import Path

from plugins.musicvideo.engine import check, comfy, lib, plan, shoot, song, spec, stills, thumb
from plugins.musicvideo.engine.lib import Stopped, Wrong, slug

logger = logging.getLogger(__name__)
UPTO = ("song", "stills", "video")          # how far a job goes
_sh = lib.shared()                          # the lock and the job running now outlive a reload of the plugin, as the worker does
_lock, _now = _sh.__dict__.setdefault("jlock", threading.RLock()), _sh.__dict__.setdefault("jnow", [None])
_wake, _thread, _alive = threading.Event(), [None], [True]
ROUTE = "/api/plugin/musicvideo"


# -- a video's files ------------------------------------------------------------------------------------------

def names():
    d = lib.DATA
    return sorted(p.name for p in d.iterdir() if p.is_dir() and not p.name.startswith("_") and (p / "video.yaml").exists()) if d.is_dir() else []


def must(name):
    """The video's name as it is kept, or Wrong. A name is looked up in the list, never joined into a path."""
    n = slug(name)
    if n not in names(): raise Wrong(f"There is no video named '{str(name)[:60]}'. The videos: {', '.join(names()) or 'none yet'}")
    return n


def rev(text): return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
def state(name): return lib.read_json(lib.video_dir(name) / "state.json")
def picks(name): return lib.read_json(lib.video_dir(name) / "picks.json")


def put(name, **kw):
    with _lock:
        st = state(name); st.update(kw)
        try: lib.write_json(lib.video_dir(name) / "state.json", st)
        except OSError:
            if not set(kw) <= {"log", "text", "stage", "done", "total", "at"}: raise
            logger.warning(f"[musicvideo] a progress line for {name} could not be written (the file is held); the job goes on")
        return st


def read(name):
    name = must(name); text = spec.path(name).read_text(encoding="utf-8")
    return text, rev(text)


def create(title, text=None):
    """A new video. Returns its name. With no text it starts as an empty file with the title in it."""
    title = " ".join(str(title or "").split())[:120]
    title = title or "Untitled video"                                         # a file with no title still gets a folder
    with _lock:
        base = slug(title).lstrip("_") or "video"; name, n = base, 2            # a title with no a-z or 0-9 in it still gets a folder
        while name in names(): name = f"{base[:59 - len(str(n))]}_{n}"; n += 1
        if text is None: text = spec.BLANK.format(title=yaml.safe_dump(title, allow_unicode=True, width=10 ** 6).removesuffix("\n...\n").strip())
        elif len(text) > 200_000: raise Wrong("The file is too long")
        else: spec.raw(text)
        text = text.replace("\r\n", "\n")
        lib.write(spec.path(name), text)
    return name


TEST = Path(__file__).parent / "examples" / "test.yaml"


def test_video():
    """The test video that ships with the plugin, made anew and queued to the end: about 30 seconds that go through
    every model in turn (song, speech check, stills, video, joins, thumbnail). Refused in words when something is not
    set up. Returns its name; it is deleted like any other video."""
    from plugins.musicvideo import setup
    gone = setup.missing_words("video")
    if gone: raise Wrong(gone)
    name = create("Test Video", TEST.read_text(encoding="utf-8"))
    queue(name); return name


def save(name, text=None, data=None, was=None):
    """Write the video's file: `text` as it is, or the form's `data` in the file's one layout. `was` is the rev the
    writer started from; a file that changed since is not overwritten. Returns {'rev', 'error'}: the file is kept
    even when it still needs fixing (somebody is in the middle of writing it), and `error` says what."""
    with _lock:
        name = must(name); old, now = read(name)
        if was and was != now: raise Wrong("The file changed since you loaded it (somebody else edited it). Load it again, then make your change.")
        if text is None: text = spec.dump(data if isinstance(data, dict) else {})
        text = text.replace("\r\n", "\n")
        if len(text) > 200_000: raise Wrong("The file is too long")
        spec.raw(text)                                                # text that is no file at all is not kept
        if text != old: lib.write(spec.path(name), text)
    return {"rev": rev(text), "error": problems(name, text), "warnings": warnings(text, name)}


def filled(name, text):
    """What the file leaves out and a default stands in for, in words. Never raises."""
    try: return spec.parse(text, name)["filled"]
    except Exception: return []


def warnings(text, name=None):
    """What is allowed in the file but likely a mistake, and (given the video's name) what a default stands in for. Never raises."""
    import re
    try: d = spec.raw(text)
    except Exception: return []
    out, frames = [], " ".join(str(s.get("frame") or "") for s in d.get("shots") or [] if isinstance(s, dict))
    for who in d.get("cast") or {}:
        if "{" + str(who) + "}" not in frames: out.append(f"cast.{who}: no shot names {{{who}}}, so it is never used. An animal, a prop or a crowd goes into the frame words instead")
    for line in str((d.get("song") or {}).get("lyrics") or "").splitlines():
        if re.fullmatch(r"\s*[(\[]?\s*(instrumental|solo|break|guitar solo|interlude|music)\s*[)\]]?\s*", line, re.I) and not line.strip().startswith("["):
            out.append(f"song.lyrics: \"{line.strip()}\" is sung as words. Leave a section with no lines under its mark for an instrumental")
    return out + (filled(name, text) if name else [])


def problems(name, text):
    """What the file still needs, in words; '' when it can be made. Never raises: a file nobody foresaw must still open."""
    try: spec.parse(text, name); return ""
    except Wrong as e: return str(e)
    except Exception as e:
        logger.warning(f"[musicvideo] a file the checks did not foresee: {type(e).__name__}: {e}")
        return f"The file needs fixing: something in it is not what a video's file holds ({type(e).__name__}). Compare it with the format in the guide."


def shot(name, sname, fields=None, remove=False, after=None):
    """Change, add or remove one shot of a video's file, by fields: what a small model can do without writing the
    whole file. A shot that is not there yet is added after `after` (a shot's name), or at the end."""
    with _lock:                                                      # read and write as one: an edit from the page in between is not lost
        return _shot(name, sname, fields, remove, after)


FLAGS = ("mute", "refs", "reverse")


def _shot(name, sname, fields, remove, after):
    name = must(name); text, r = read(name); d = spec.raw(text); shots = d["shots"]; key = slug(sname)
    if not key: raise Wrong("Say which shot (its name)")
    if isinstance(fields, str):                                      # small models often send the fields as text
        try: fields = json.loads(fields) if fields.strip() else {}
        except ValueError: raise Wrong('fields should be an object, for example {"frame": "...", "action": "..."}') from None
    if fields is not None and not isinstance(fields, dict): raise Wrong('fields should be an object, for example {"frame": "...", "action": "..."}')
    fields = {k: ({"true": True, "false": False}.get(v.strip().lower(), v) if k in FLAGS and isinstance(v, str) else v) for k, v in (fields or {}).items()}
    if not remove and not fields: raise Wrong("Nothing to change: give fields (for example frame, action, at), or remove: true")
    at = next((i for i, s in enumerate(shots) if isinstance(s, dict) and slug(s.get("name") or "") == key), None)
    if remove:
        if at is None: raise Wrong(f"There is no shot '{sname}'")
        shots.pop(at)
    else:
        allowed = set(spec.SHOT) - {"name"}; fields = dict(fields or {})
        bad = [k for k in fields if k not in allowed]
        if bad: raise Wrong(f"'{bad[0]}' is not a field of a shot. The fields: {', '.join(sorted(allowed))}")
        if at is None:
            row = {"name": key}; pos = len(shots)
            if after:
                pos = next((i + 1 for i, s in enumerate(shots) if isinstance(s, dict) and slug(s.get("name") or "") == slug(after)), None)
                if pos is None: raise Wrong(f"There is no shot '{after}' to put it after")
            shots.insert(pos, row); at = pos
        for k, v in fields.items():
            if v in (None, ""): shots[at].pop(k, None)
            else: shots[at][k] = v
    out = save(name, data=d, was=r)
    if not remove:
        now = next((s for s in spec.raw(read(name)[0])["shots"] if isinstance(s, dict) and slug(s.get("name") or "") == key), None)
        out["shot"] = now
    return out


def delete(name):
    name = must(name)
    with _lock:
        if (_now[0] or {}).get("video") == name: raise Wrong("It is being made right now. Stop it first.")
        q = _queue()
        for j in q:
            if j["video"] == name: _tell(j, name, f"The video '{name}' was deleted by a person before its job began.")
        _save_queue([j for j in q if j["video"] != name])
        for d in (lib.video_dir(name), lib.work_dir(name)):
            if d.is_dir() and d.parent in (lib.DATA, lib.MODELS / "work"): shutil.rmtree(d, ignore_errors=True)
        if lib.video_dir(name).is_dir():                              # Windows: a page playing the video holds it open
            raise Wrong("Part of it could not be deleted because something has it open (a player on the page?). Close it and delete again.")


def song_put(name, filename, data):
    """A song the person brings for this video. The file's `song.file` line says to use it."""
    name = must(name); ext = "." + str(filename).rsplit(".", 1)[-1].lower()
    if ext not in lib.AUDIO: raise Wrong(f"A song is one of {', '.join(lib.AUDIO)}")
    with _lock:
        if (_now[0] or {}).get("video") == name: raise Wrong("It is being made right now: change its song after the job ends.")
        song_drop(name); lib.write(lib.video_dir(name) / f"song{ext}", data)


def song_drop(name):
    with _lock:
        name = must(name)
        if (_now[0] or {}).get("video") == name: raise Wrong("It is being made right now: change its song after the job ends.")
        for old in lib.video_dir(name).glob("song.*"):
            try: old.unlink()
            except OSError as e: raise Wrong(f"The song could not be removed ({e.strerror}): is a player holding it?") from None


PIC_MAX_PX = 64_000_000                       # 8000 x 8000; checked before the pixels are read, whatever the rest of Sapphire set


def _image(data):
    """A picture from bytes: PNG, JPEG or WEBP only (never a format that runs a program to open), of a sane size."""
    import io
    from PIL import Image
    try: img = Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"])
    except Exception: raise Wrong("That file is not a picture (PNG, JPEG or WEBP)") from None
    if img.width * img.height > PIC_MAX_PX: raise Wrong(f"That picture is too large ({img.width} x {img.height}); 8000 x 8000 at most")
    try:
        img.load()
        if max(img.size) > 4096: img.thumbnail((4096, 4096))
        return img.convert("RGBA" if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info else "RGB")
    except Exception: raise Wrong("That picture cannot be read") from None


def _png(img):
    import io
    buf = io.BytesIO(); img.save(buf, "PNG"); return buf.getvalue()


def picture_put(pic, data):
    """A picture of a person a cast may name, kept as PNG."""
    n = slug(pic)
    if not n: raise Wrong("The picture needs a name")
    lib.write(lib.pictures() / f"{n}.png", _png(_image(data))); return n


def _same_picture(path, img):
    """Whether the picture kept at `path` shows the same pixels as `img`."""
    from PIL import Image
    try:
        with Image.open(path) as have: return have.size == img.size and have.convert(img.mode).tobytes() == img.tobytes()
    except Exception: return False


def _place_for(stem, img):
    """(the name to keep `img` under, whether it is there already): its own name when free or holding the same
    picture, else stem_2, stem_3 ... cut so each stays a name of its own."""
    for k in range(1, 100):
        cand = stem if k == 1 else slug(f"{stem[:59 - len(str(k))]}_{k}")
        have = lib.picture(cand)
        if have is None or have.stem != cand: return cand, False
        if _same_picture(have, img): return cand, True
    raise Wrong(f"Too many pictures here are named like '{stem}'")


def export(name, whole=False):
    """The video's file, or (whole) a .zip of all another Sapphire needs to make it again: the file, the pictures its
    cast names, and the song brought for it. Returns (file name, bytes, type). Nothing made is in it: it is made anew."""
    import io, zipfile
    name = must(name); text, _ = read(name)
    if not whole: return f"{name}.yaml", text.encode("utf-8"), "application/x-yaml"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("video.yaml", text)
        try: cast = spec.raw(text).get("cast") or {}
        except Wrong: cast = {}
        for c in cast.values():
            p = lib.picture(str(c.get("ref") or "")) if isinstance(c, dict) else None
            if p and f"pictures/{p.name}" not in z.namelist(): z.write(p, f"pictures/{p.name}")
        s = spec.song_file(name)
        if s: z.write(s, f"song{s.suffix.lower()}", compress_type=zipfile.ZIP_STORED)
    return f"{name}.zip", buf.getvalue(), "application/zip"


def import_file(filename, data):
    """A new video from an exported file (.yaml) or bundle (.zip). Returns its name. Nothing here is written over: a
    picture in the bundle that differs from the one of the same name here is kept under a new name and the file is
    changed to use it, and a title that is taken already gets a number. Everything is checked before anything is written."""
    try: return _import(filename, data)
    except Wrong: raise
    except Exception as e:
        logger.warning(f"[musicvideo] import of {filename!r}: {type(e).__name__}: {e}")
        raise Wrong(f"That file cannot be brought in ({type(e).__name__}): bring a .yaml or a .zip exported from here") from None


def _import(filename, data):
    import io, zipfile
    song, pics = None, []
    if data[:4] == b"PK\x03\x04":
        try: z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile: raise Wrong("That .zip cannot be opened") from None
        if len(z.infolist()) > 400: raise Wrong("The .zip holds too many files to be a video's")
        info = {i.filename: i for i in z.infolist() if not i.is_dir()}
        top = [n for n in info if "/" not in n and n.lower().endswith((".yaml", ".yml"))]
        main = "video.yaml" if "video.yaml" in info else top[0] if len(top) == 1 else None
        if not main: raise Wrong("The .zip has no video.yaml in it")
        if info[main].file_size > 200_000: raise Wrong("The file is too long")
        text = z.read(main).decode("utf-8", "replace").replace("\r\n", "\n"); d = spec.raw(text)
        refs = {slug(c.get("ref") or "") for c in (d.get("cast") or {}).values() if isinstance(c, dict)} - {""}
        for n in info:                                                # only the pictures its cast uses
            if n.startswith("pictures/") and n.count("/") == 1 and n.lower().endswith(".png") and slug(n[9:-4]) in refs:
                if info[n].file_size > 64 << 20: raise Wrong(f"The picture {n[9:]} is too large")
                pics.append((slug(n[9:-4]), _image(z.read(n))))
        sname = next((n for n in info if "/" not in n and n.lower().startswith("song.") and "." + n.rsplit(".", 1)[-1].lower() in lib.AUDIO), None)
        if sname:
            if info[sname].file_size > 200 << 20: raise Wrong("The song in it is larger than 200 MB")
            song = (sname, z.read(sname))
    else:
        try: text = data.decode("utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError: raise Wrong("That is not a video's file: bring a .yaml or a .zip exported from here") from None
        if len(text) > 200_000: raise Wrong("The file is too long")
        d = spec.raw(text)
    title = " ".join(str(d.get("title") or Path(str(filename)).stem or "Imported").split())[:110]
    with _lock:                                                       # from here on it is written: one import at a time
        renames = {}
        for stem, img in pics:
            target, there = _place_for(stem, img)
            if not there: lib.write(lib.pictures() / f"{target}.png", _png(img))
            if target != stem: renames[stem] = target
        for c in (d.get("cast") or {}).values():
            if isinstance(c, dict) and slug(c.get("ref") or "") in renames: c["ref"] = renames[slug(c["ref"])]
        taken, was = {str(r["title"]).lower() for r in listing()}, title
        if title.lower() in taken:
            base, k = title, 2
            while title.lower() in taken: title, k = f"{base} ({k})", k + 1
            d["title"] = title
        if renames or title != was: text = spec.dump(d)               # only then is the file written anew (and loses its comments)
        name = create(title, text)
    if song: song_put(name, *song)
    return name


def picture_names():
    d = lib.pictures()
    return sorted(p.stem for p in d.glob("*.png") if p.stem == slug(p.stem)) if d.is_dir() else []


def picture_drop(pic):
    p = lib.picture(pic)
    if p: p.unlink()


# -- the queue --------------------------------------------------------------------------------------------------

def _queue(): return lib.read_json(lib.DATA / "_queue.json", [])
def _save_queue(q): lib.write_json(lib.DATA / "_queue.json", q)


def queue(name, upto="video", stills_again=(), shots_again=(), chat=None):
    """Ask for a video to be made, as far as `upto`. Names in stills_again are drawn anew, names in shots_again
    filmed anew. Refused now, in words, when the file needs fixing. Returns where it stands in the queue (0 = next)."""
    name = must(name)
    if upto not in UPTO: raise Wrong(f"'{upto}' is not one of {', '.join(UPTO)}")
    sp = spec.load(name); known = {s["name"] for s in sp["shots"]} | {f"cast_{c}_{k}" for c in sp["cast"] for k in ("fig", "face")}
    bad = [n for n in list(stills_again) + list(shots_again) if slug(n) not in known]
    if bad: raise Wrong(f"'{bad[0]}' is not a shot of this video. Its shots: {', '.join(s['name'] for s in sp['shots'])}")
    src = {s["name"]: s["still"] or s["name"] for s in sp["shots"]}                 # a reprise has no picture of its own: its source's is drawn
    with _lock:
        q = _queue()
        if (_now[0] or {}).get("video") == name or any(j["video"] == name for j in q):
            raise Wrong("This video is already being made or waiting its turn. Stop it first, or wait for it.")
        q.append({"video": name, "upto": upto, "stills": sorted({src.get(slug(n), slug(n)) for n in stills_again}), "shots": [slug(n) for n in shots_again], "chat": chat or "",
                  "id": uuid.uuid4().hex[:10]})
        _save_queue(q); put(name, status="queued", error="", text="waiting its turn", at=time.time())
        where = len(q) - 1 + (1 if _now[0] else 0)
    _start(); return where


def stop(name):
    name = must(name)
    with _lock:
        q = _queue()
        for j in q:
            if j["video"] == name: _tell(j, name, f"The job for the video '{name}' was taken out of the queue by a person before it began.")
        if any(j["video"] == name for j in q):
            _save_queue([j for j in q if j["video"] != name]); put(name, status="stopped", text="taken out of the queue")
        running = (_now[0] or {}).get("video") == name
        if running: _now[0]["stop"] = True
    if running: comfy.stop(); song.stop()                              # outside the lock: ComfyUI may take a while to answer


def free_card():
    """The person's button: end a song model left running from before, ask ComfyUI to let go of its models, and say
    how much of the card is free then, so whatever else holds it shows."""
    if _now[0]: raise Wrong("A video is being made. Press Stop on it first: that ends its song model too.")
    n = song.sweep()
    words = [f"Ended {n} song-model process(es) left running from before." if n else "No song model was left running."]
    try:
        c, _ = comfy.client(); c.free(); time.sleep(2); dev = (c.stats().get("devices") or [{}])[0]
        free, total = dev.get("vram_free", 0) / 2 ** 30, dev.get("vram_total", 0) / 2 ** 30
        words.append(f"ComfyUI let go of its models: {free:.1f} of {total:.0f} GB of the card is free.")
        if total and free < 0.8 * total: words.append("Something else holds the rest: a local LLM, Sapphire's own voice or ears on this card, or another program.")
    except Exception:
        words.append("ComfyUI did not answer, so it could not be asked to let go.")
    return {"ok": True, "words": " ".join(words)}


def _start():
    with _lock:
        if _thread[0] is None or not _thread[0].is_alive():
            sh = lib.shared(); before = sh.worker                    # the worker of this plugin as it was before a reload, if it is still winding down
            _alive[0] = True; _thread[0] = sh.worker = threading.Thread(target=_loop, args=(before,), name="musicvideo-jobs", daemon=True); _thread[0].start()
    _wake.set()


def resume():
    """Called when the plugin starts: a job that was running when Sapphire stopped goes back to the head of the queue."""
    with _lock:
        q = _queue()
        for n in names():
            if state(n).get("status") == "running" and not any(j["video"] == n for j in q):
                q.insert(0, {"video": n, **{k: state(n).get("job", {}).get(k, d) for k, d in (("upto", "video"), ("stills", []), ("shots", []), ("chat", ""), ("id", ""))}})
        _save_queue(q)
    if q: _start()


def shutdown():
    """The plugin is going away (a reload, Sapphire stopping): the job stops where it is and is NOT marked stopped, so resume() takes it up."""
    _alive[0] = False; comfy.stop(); song.stop(); _wake.set()
    t = _thread[0]
    if t and t.is_alive() and t is not threading.current_thread(): t.join(20)


def _loop(before=None):
    if before is not None and before.is_alive(): before.join()         # never two at once on one card and one set of files
    while _alive[0]:
        with _lock:
            q = _queue(); job = q.pop(0) if q else None
            if job: _save_queue(q); _now[0] = job
        if not job:
            _wake.wait(5); _wake.clear(); continue
        try: _run(job)
        except Exception as e:
            logger.error(f"[musicvideo] the job for {job.get('video')} fell over: {type(e).__name__}: {e}", exc_info=True)
        finally:
            with _lock: _now[0] = None


# -- one job ----------------------------------------------------------------------------------------------------

def _row(title):
    try:
        from core import notify
        return notify.begin(title, source="musicvideo", go={"hash": "#apps/musicvideo"})
    except Exception:
        return None


def _row_tick(rid, **kw):
    try:
        from core import notify
        if rid: notify.tick(rid, **kw)
    except Exception: pass


def _row_end(rid, **kw):
    try:
        from core import notify
        if rid: notify.finish(rid, **kw)
    except Exception: pass


def _made(sp):
    d = sp["work"] / "shots"
    return {p.stem: lib.read_json(p).get("made") for p in d.glob("*.json")} if d.is_dir() else {}


def _run(job):
    name = job["video"]; comfy.go(); log_lines = []; rid = None; t0 = time.time()
    try: title = spec.raw(spec.path(name).read_text(encoding="utf-8")).get("title") or name
    except Exception: title = name

    def log(line):
        log_lines.append(str(line).strip()); del log_lines[:-60]
        put(name, text=str(line).strip()[:200], log=log_lines[-60:])

    def stage(what, done=None, total=None):
        if job.get("stop") or not _alive[0]: raise Stopped()
        put(name, stage=what, done=done, total=total, text=what)
        _row_tick(rid, done=done, total=total, text=f"{what}" + (f" {done} of {total}" if total else ""))

    put(name, status="running", stage="", error="", done=None, total=None, log=[], at=t0, job={k: job.get(k) for k in ("upto", "stills", "shots", "chat", "id")})
    token = job.get("id") or ""
    rid = _row(f"Making the video '{str(title)[:60]}'")
    try:
        text, r = read(name); sp = spec.parse(text, name); pk = picks(name); before = _made(sp)
        n = song.sweep()
        if n: log(f"ended {n} song-model process(es) left running from before; they were holding the card")
        stage("the song"); s = song.make(sp, pk, log); track = sp["work"] / s["file"]
        m = shoot.maker(); p = plan.build(sp, lib.read_json(track.with_suffix(".words.json"), []), s["secs"], m)
        lib.write_json(sp["work"] / "plan.json", p); lib.write(sp["work"] / "plan.txt", plan.table(p) + "\n")
        notes = [n for n in (m["note"],) if n]
        if job["upto"] == "song": return _end(job, name, rid, f"the song is made ({s['secs']:.0f} s)", made_rev=None, where=_where(sp, p))
        song.sweep(); comfy.card(log)                                 # the song model is gone: the card is ComfyUI's now
        stage("the stills"); sm = stills.maker(); notes += [n for n in (sm["note"],) if n]
        stills.make(sp, pk, job.get("stills") or (), log, token)
        put(name, makers=notes)
        if job["upto"] == "stills": return _end(job, name, rid, "the stills are drawn", made_rev=None)
        of = sum(len(t["stretches"]) for t in p["takes"]) + len(p["over"]); stage("the video", 0, of)
        video = shoot.video(sp, p, track, pk, job.get("shots") or (), log, m, lambda d, n: stage("the video", d, n), token)
        after = _made(sp); new = {k for k, v in after.items() if before.get(k) != v}
        fresh = {t["shot"] for t in p["takes"] if any(x["name"] in new for x in t["stretches"])} | {o["name"] for o in p["over"] if o["name"] in new}
        with _lock:
            st = state(name); old_notes = _notes(st)
            put(name, notes={k: v for k, v in old_notes.items() if k not in fresh}, watched=False if new or not st.get("made") else st.get("watched", False))
        stage("the checks"); found = check.look(sp, p, video, log)
        put(name, flags=found["flags"], checks=found["lines"])
        _judge(job, name, sp, p, video, fresh if st.get("made") else None, stage)
        stage("the thumbnail"); thumb.make(sp, pk, log)
        lib.write(sp["dir"] / "report.md", _report(sp, p, s, video, found, notes))
        return _end(job, name, rid, f"the video is made ({p['end']:.0f} s, {(time.time() - t0) / 60:.0f} min)", made_rev=r, video=video)
    except Stopped:
        if _alive[0]:
            put(name, status="stopped", text="stopped"); _row_end(rid, body="Stopped.", title=f"Stopped: the video '{str(title)[:60]}'")
            _tell(job, name, f"The job for the video '{name}' was stopped by a person. What was made so far is kept.")
        else: _row_end(rid, body="Sapphire is stopping; it goes on when she is back.")
    except Exception as e:
        words = str(e) if isinstance(e, Wrong) or type(e).__name__ == "ComfyError" else f"{type(e).__name__}: {e}"
        if not isinstance(e, Wrong): logger.error(f"[musicvideo] making {name} failed: {words}", exc_info=True)
        put(name, status="failed", error=words[:2000], text="failed"); _row_end(rid, failed=True, body=words[:300])
        _tell(job, name, f"The job for the video '{name}' failed: {words[:1500]}")


def _where(sp, p):
    """Where every shot landed on the song, in words for whoever directs, with what is likely to go wrong."""
    names, ls = plan.lines(sp["song"]["lyrics"]); kinds = {s["name"]: s for s in sp["shots"]}; spans = {}
    for t in p["takes"]:
        a, b = spans.get(t["shot"], (t["start"], t["start"])); spans[t["shot"]] = (min(a, t["start"]), max(b, t["start"] + sum(x["secs"] for x in t["stretches"])))
    out = []
    for n, (a, b) in spans.items():
        sung = [l for l in p["lines"] if a - 0.5 <= l["start"] < b - 0.5]
        line = f"- {n}: {a:.0f}-{b:.0f} s ({b - a:.0f} s)" + (f", from \"{sung[0]['text']}\" to \"{sung[-1]['text']}\"" if sung else ", no words")
        secs = list(dict.fromkeys(l["sec"] for l in sung))
        if len(secs) > 1: line += f", over {', '.join(secs)}"
        if kinds[n]["who"] and b - a > 30: line += ". LONG: one picture of her this long drifts and bores; give the sections in it shots of their own"
        out.append(line)
    out += [f"- {o['name']}: laid over at {o['start']:.0f} s for {o['secs']:.0f} s" for o in p["over"]]
    out += [f"- {plan.moved_words(m)}. Give it an 'at:' of its own if that is not where it belongs" for m in p.get("moved") or []]
    return "\n".join(out)


def where_now(name):
    """Where each shot would land, planned at once from the song that is already made for these words and this style.
    '' when there is no such song yet (other words or another style make a new one)."""
    try:
        sp = spec.load(name); sj = lib.read_json(sp["work"] / "song.json"); f = sp["work"] / str(sj.get("file") or "_")
        if not f.exists() or not (sj.get("given") or song.key(sp["song"]) in f.name): return ""
        p = plan.build(sp, lib.read_json(f.with_suffix(".words.json"), []), sj["secs"], shoot.maker())
        return _where(sp, p)
    except Exception as e:
        return f"(The shots cannot be placed on the song yet: {e})" if isinstance(e, Wrong) else ""


def _end(job, name, rid, words, made_rev, video=None, where=""):
    st = put(name, status="done", text=words, stage="", done=None, total=None, **({"made": time.time(), "rev": made_rev} if video else {}))
    _row_end(rid, body=words[0].upper() + words[1:] + ".")
    if not job.get("chat"): return
    flags = st.get("flags") or {}; notes = {k: v["ai"] for k, v in _notes(st).items() if (v.get("ai") or {}).get("ok") is False}
    text = f"The job for the video '{name}' is done: {words}."
    text += " (The person already has a notification that opens the page: do not message them on any device about it; spend your tool calls on the video.)"
    images = []
    if job["upto"] == "song":
        text += f" Where each shot landed on the song:\n{where}\nChange the file now if a shot sits wrong (video_write), then video_make upto stills."
    elif job["upto"] == "stills":
        text += " The sheet of every still and its drafts is attached. Pick a draft with video_pick, draw one anew with video_redo, then call video_make to film it."
        images = _sheets(name, "stills")
        try:
            from plugins.musicvideo import describe
            words = describe.stills(name)
            if words: text += "\n\n" + words
        except Exception as e:
            logger.warning(f"[musicvideo] the stills could not be described: {type(e).__name__}: {e}")
    elif video:
        if flags or notes:
            text += " To look at: " + "; ".join([f"{k}: {' / '.join(v)}" for k, v in flags.items()] + [f"{k}: the judge says {v.get('why')}" for k, v in notes.items()]) + "."
        else: text += " The checks found nothing."
        text += " The contact sheets are attached (one frame every 3 seconds). Look at a single shot with video_look. A person has to watch the whole video before it is posted: say so."
        images = _sheets(name, "video")[:4]
    _tell(job, name, text, images)


def _sheets(name, kind):
    d = lib.work_dir(name) / "sheets"
    return [p.read_bytes() for p in sorted(d.glob("stills.jpg" if kind == "stills" else "video_*.jpg"))] if d.is_dir() else []


def _tell(job, name, text, images=()):
    """Wake the AI in the chat the job was started from."""
    if not job.get("chat"): return
    try:
        from core.chat import inbox
        from core import images as ci
        pics = [{"data": base64.b64encode(ci.for_chat(raw)).decode("ascii"), "media_type": "image/jpeg"} for raw in images] or None      # shrunk: a sheet as it is kept is wider than a model takes
        inbox.tell(job["chat"], text, source="musicvideo", header_line=inbox.header("Music Video", "job", "a job you started has ended"), images=pics)
    except Exception as e:
        logger.warning(f"[musicvideo] could not tell the chat that the job ended: {type(e).__name__}: {e}")


def _report(sp, p, s, video, found, notes):
    out = [f"# {sp['title']}", "", f"- video: `{video.name}`, {p['end']:.2f} s",
           f"- song: `{s['file']}`, {100 * s['heard']:.0f}% of the written words heard (takes: {', '.join(f'{k} {100 * v:.0f}%' for k, v in s['takes'].items())})"]
    out += [f"- {n}" for n in notes] + ["", "## Checks", ""] + [f"- {x}" for x in found["lines"]]
    out += ["", "Nobody has listened to it and no check sees everything: a person watches the whole video before it is posted.", "", "## Plan", "", "```", plan.table(p), "```", ""]
    return "\n".join(out)


# -- the judge ----------------------------------------------------------------------------------------------------

JUDGE = ("These are 8 frames, in order, from one shot of a music video, each with its time. The shot was meant to show: {frame} "
         "Look for what would make a person have it made again: (1) the person is not the same from the first frame to the last (another face, other hair, other clothes); "
         "(2) the camera moved in until the face fills the picture, when the first frame showed more; (3) a body that is wrong: an extra or missing arm, leg, hand or finger, "
         "a second person who was not there, a smeared double in a window or a mirror; (4) a picture that is broken or melted.{rules} "
         "Small things are fine. Answer with one line of JSON and nothing else: {{\"ok\": true or false, \"why\": \"at most 20 words, naming the frame\"}}")


def _judge(job, name, sp, p, video, only, stage):
    """The vision model picked as judge looks at every take it has not seen as it is now (a take filmed anew, or one a
    stopped or restarted run never got to) and leaves a note on the shot. `only` is not used to choose: what it has
    seen is kept by take, with the time the take was made."""
    s = lib.settings(); key = str(s.get("judge") or "").strip()
    if not key or s.get("auto_judge") is False: return
    import re
    from core import image_describe
    rules = " ".join(str(s.get("house_rules") or "").split()); rules = f" (5) the person's own rules for every video are broken: {rules[:800]}" if rules else ""
    shots = {x["name"]: x for x in sp["shots"]}; made = _made(sp); seen = dict(state(name).get("judged") or {})
    stamp = {t["name"]: max([made.get(x["name"]) or 0 for x in t["stretches"]] or [0]) for t in p["takes"]} | {o["name"]: made.get(o["name"]) or 0 for o in p["over"]}
    todo = [t for t in check.spans(sp, p) if seen.get(t["name"]) != stamp.get(t["name"])]; fails = 0
    for i, t in enumerate(todo):
        stage("the judge", i, len(todo))
        try:
            text, who, why = image_describe.ask(key, check.take_sheet(video, t["start"], t["secs"], avoid=[] if t.get("over") else check.covers(p)), JUDGE.format(frame=shots[t["shot"]]["frame"], rules=rules), private=False, max_tokens=300)
        except Exception as e:
            text, who, why = "", "", f"{type(e).__name__}"
        found = re.search(r"\{.*\}", text or "", re.S)
        try: v = json.loads(found.group(0)) if found else None
        except ValueError: v = None
        if not isinstance(v, dict) or not isinstance(v.get("ok"), bool):
            if text: continue                                        # it answered, but not as asked: that take is left
            fails += 1; put(name, judge_note=f"The judge could not be asked ({why or 'no answer'})")
            if fails >= 3: return                                    # three in a row: it is not there today; the rest wait for the next run
            continue
        fails = 0
        with _lock:
            notes = _notes(state(name)); mine = notes.setdefault(t["shot"], {}); old = mine.get("ai")
            if v["ok"] and old and old.get("ok") is False and old.get("run") == job.get("id"): continue      # one bad take is the shot's note
            mine["ai"] = {"ok": v["ok"], "why": " ".join(str(v.get("why") or "").split())[:200], "by": "ai", "who": who, "take": t["name"], "run": job.get("id")}
            judged = dict(state(name).get("judged") or {}); judged[t["name"]] = stamp.get(t["name"])
            put(name, notes=notes, judge_note="", judged=judged)


# -- what a person or the AI decides ------------------------------------------------------------------------------

def pick(name, what, value):
    """Use draft `value` of the still `what`, or with what='song' the take named."""
    name = must(name); wd = lib.work_dir(name)
    with _lock:
        pk = picks(name)
        if what == "song":
            if not (wd / "song").is_dir() or not any(f.stem == str(value) for f in (wd / "song").glob("*") if f.suffix.lower() in lib.AUDIO):
                raise Wrong(f"There is no take of the song named '{value}'")
            pk["_song"] = str(value)                                    # a key no shot's name can be
        else:
            still = _source(name, what); n = len(stills.drafts(wd / "stills", still))
            if not n: raise Wrong(f"There is no still named '{what}' yet")
            try: v = int(value)
            except (TypeError, ValueError): raise Wrong("A draft is a number") from None
            if not 1 <= v <= n: raise Wrong(f"The still '{what}' has drafts 1 to {n}")
            pk[still] = v
        lib.write_json(lib.video_dir(name) / "picks.json", pk); return pk


def _rows(data):
    """The file's shots as (name, shot), named as the checks name them: a shot with no name is s01, s02 ... by its place."""
    return [(slug(s.get("name") or f"s{i:02d}"), s) for i, s in enumerate((data or {}).get("shots") or [], 1) if isinstance(s, dict)]


def _source(name, shot):
    """The still a shot is drawn from: its own, or for a reprise the one it names."""
    try: rows = dict(_rows(spec.raw(read(name)[0])))
    except Wrong: rows = {}
    s = rows.get(slug(shot))
    return slug(s.get("still") or "") or slug(shot) if s else slug(shot)


def _notes(st):
    """{shot: {who said it ('person', 'her', 'ai' = the judge): {'ok', 'why', 'by'}}}. Each keeps their own: nobody's
    note is written over by another's."""
    out = {}
    for shot, v in (st.get("notes") or {}).items():
        if isinstance(v, dict): out[shot] = {v.get("by") or "ai": v} if "ok" in v else {k: n for k, n in v.items() if isinstance(n, dict)}
    return out


def verdict(name, shot, ok, why="", by="person"):
    """A note on a shot from a person or from the AI ('her'): it is fine, or it is not and why. None takes theirs away."""
    name = must(name)
    with _lock:
        notes = _notes(state(name)); mine = notes.setdefault(slug(shot), {})
        if ok is None: mine.pop(by, None)
        else: mine[by] = {"ok": bool(ok), "why": " ".join(str(why).split())[:200], "by": by}
        put(name, notes=notes)


def watched(name, yes):
    put(must(name), watched=bool(yes))


# -- what the page shows ------------------------------------------------------------------------------------------

def listing():
    out = []
    for n in names():
        st = state(n)
        try: title = spec.raw(spec.path(n).read_text(encoding="utf-8")).get("title") or n
        except Exception: title = n
        out.append({"name": n, "title": str(title), "status": st.get("status") or "new", "made": bool(st.get("made")), "watched": bool(st.get("watched")),
                    "thumb": _url(n, "thumb", "thumbnail.jpg", lib.video_dir(n) / "thumbnail.jpg")})
    return out


def _url(name, kind, file, path):
    return f"{ROUTE}/file/{name}/{kind}/{file}?v={int(path.stat().st_mtime)}" if path.exists() else ""


def view(name):
    """Everything the page shows of one video."""
    name = must(name); text, r = read(name); st = state(name); pk = picks(name); wd, vd = lib.work_dir(name), lib.video_dir(name); data = err = None
    try: data = spec.raw(text)
    except Exception as e: err = str(e) if isinstance(e, Wrong) else f"The text cannot be read as a video's file ({type(e).__name__})."
    err = err or problems(name, text)
    try: secs, ls = plan.lines(str(((data or {}).get("song") or {}).get("lyrics") or "")); anchors = {"sections": secs, "lines": [l["text"] for l in ls]}
    except Exception: anchors = {"sections": [], "lines": []}
    sj = lib.read_json(wd / "song.json"); takes = []
    for f in sorted((wd / "song").glob("*")) if (wd / "song").is_dir() else []:
        if f.suffix.lower() in lib.AUDIO and f.stem in (sj.get("takes") or {}):
            takes.append({"name": f.stem, "heard": sj["takes"][f.stem], "used": sj.get("file") == f"song/{f.name}", "url": _url(name, "song", f.name, f)})
    drafts = lambda n: [{"n": int(p.stem.rsplit("-", 1)[1]), "url": _url(name, "small", p.name, p), "full": _url(name, "still", p.name, p)} for p in stills.drafts(wd / "stills", n)]
    p = lib.read_json(wd / "plan.json"); final = lib.final(name); shots = {}
    for t in (p.get("takes") or []) + (p.get("over") or []):
        row = shots.setdefault(t.get("shot") or t["name"], {"takes": []})
        secs = t.get("secs") or round(sum(s["secs"] for s in t["stretches"]), 3)
        row["takes"].append({"name": t["name"], "start": t["start"], "secs": secs, "still": t["still"]})
    picked = lambda n: pk.get(n) if isinstance(pk.get(n), int) else 1
    noted = _notes(st)
    for n, s in _rows(data):
        row = shots.setdefault(n, {"takes": []}); src = slug(s.get("still") or "") or n
        row.update(drafts=drafts(src), picked=picked(src), src=src, flags=(st.get("flags") or {}).get(n, []), notes=[noted[n][k] for k in ("person", "her", "ai") if k in noted.get(n, {})])
    cards = {}
    for c in ((data or {}).get("cast") or {}):
        if str(c) != slug(c): continue                                 # never a pattern of its own in a glob
        cards[str(c)] = {k: {"drafts": drafts(f"cast_{c}_{k}"), "picked": picked(f"cast_{c}_{k}")} for k in ("fig", "face")}
    queued = [j["video"] for j in _queue()]; mp = lib.read_json(vd / "made_plan.json") if final else {}; spans = None
    if mp:                                                            # each shot's place in the finished video, which may be older than plan.json
        spans = {}
        for t in (mp.get("takes") or []) + (mp.get("over") or []):
            n = t.get("shot") or t["name"]; secs = t.get("secs") or sum(x["secs"] for x in t["stretches"]); a, b = spans.get(n, (t["start"], t["start"]))
            spans[n] = [round(min(a, t["start"]), 3), round(max(b, t["start"] + secs), 3)]
    return {"name": name, "text": text, "rev": r, "data": data, "error": err, "anchors": anchors, "pictures": picture_names(),
            "state": {k: st.get(k) for k in ("status", "stage", "done", "total", "text", "error", "watched", "made", "rev", "checks", "makers", "judge_note", "log")},
            "waiting": queued.index(name) + (1 if _now[0] else 0) if name in queued else None,
            "song": {"takes": takes, "given": bool(spec.song_file(name)), "secs": sj.get("secs"), "picked": pk.get("_song") if isinstance(pk.get("_song"), str) else None},
            "shots": shots, "cards": cards, "plan": bool(p), "spans": spans, "form_loses": spec.form_loses(text) if data is not None else "", "filled": filled(name, text) if not err else [],
            "video": {"url": _url(name, "video", final.name, final), "secs": (mp or p).get("end")} if final else None,
            "thumb": _url(name, "thumb", "thumbnail.jpg", vd / "thumbnail.jpg")}


def file(name, kind, fname):
    """The path of one of a video's files for the browser, or None. Looked up in its folder, never joined into a path."""
    name = slug(name)
    if name not in names(): return None
    wd, vd = lib.work_dir(name), lib.video_dir(name)
    if kind == "small":                                              # a still at the size a page full of them can load: made once, kept beside it
        src = file(name, "still", fname)
        if not src: return None
        out = src.parent / "small" / (src.stem + ".jpg")
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            import io
            from PIL import Image
            img = Image.open(src).convert("RGB"); img.thumbnail((480, 480)); buf = io.BytesIO(); img.save(buf, "JPEG", quality=85); lib.write(out, buf.getvalue())
        return out
    where = {"still": (wd / "stills", "*.png"), "song": (wd / "song", "*"), "sheet": (wd / "sheets", "*.jpg"), "video": (vd, "*.mp4"), "thumb": (vd, "thumbnail.jpg")}.get(kind)
    if not where or not where[0].is_dir(): return None
    return next((p for p in where[0].glob(where[1]) if p.name == fname and p.is_file() and (kind != "song" or p.suffix.lower() in lib.AUDIO)), None)
