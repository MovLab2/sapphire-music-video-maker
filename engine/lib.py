"""lib.py: what every part of the plugin shares: where things are kept, its settings, ffmpeg, and two kinds of "no".

Where things are kept:
  user/musicvideo/<video>/          the video's file (video.yaml), picks, state, a song the person brought,
                                    and what was made for keeps: <video>.mp4, thumbnail.jpg, report.md
  user/musicvideo/_pictures/        the pictures of people a video's cast may name (`ref:`)
  user/models/musicvideo/work/<video>/   every song take, still, clip and sheet. All of it can be made again from
                                    the file, and one video is about a gigabyte: backups skip user/models.
"""
import json, os, re, shutil, subprocess, threading, time
from pathlib import Path

from core.paths import PROJECT_ROOT

NAME = "musicvideo"
DATA = PROJECT_ROOT / "user" / NAME
MODELS = PROJECT_ROOT / "user" / "models" / NAME
AUDIO = (".flac", ".mp3", ".wav", ".m4a", ".ogg", ".opus", ".aac")
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}      # no console flashing up on Windows
STOP = threading.Event()                 # set while the running job is being stopped; engine/comfy.py raises on it
_procs = set()                           # the ffmpeg children running now, so a Stop can end a long encode


def shared():
    """What has to outlive a reload of the plugin (its modules are made anew, its threads are not): the worker thread
    and the download that is running. One small module kept by name."""
    import sys, types
    m = sys.modules.get("_sapphire_musicvideo_shared")
    if m is None:
        m = sys.modules["_sapphire_musicvideo_shared"] = types.ModuleType("_sapphire_musicvideo_shared")
        m.worker = None; m.plan = []; m.dl = {"running": False, "what": "", "file": "", "done": 0, "total": 0, "error": "", "stop": False, "plan": [], "errors": [], "env": ""}
    return m


class Wrong(Exception):
    """Something asked for cannot be made as asked. The message is for whoever asked: a person or the AI."""


class Stopped(Exception):
    """Somebody pressed Stop."""


RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)")


def slug(s):
    """A video's, a shot's or a picture's name as a folder and a file stem: a-z, 0-9, _. Never a name Windows keeps for itself."""
    out = re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")[:60].strip("_")
    return out + "_" if RESERVED.fullmatch(out) else out


def settings():
    try:
        from core.plugin_loader import plugin_loader
        return plugin_loader.get_plugin_settings(NAME) or {}
    except Exception:
        return {}


def video_dir(name): return DATA / slug(name)
def work_dir(name): return MODELS / "work" / slug(name)
def pictures(): return DATA / "_pictures"


def picture(name):
    """The file of a picture by its name, or None. Looked up in the folder, never joined into a path."""
    d, want = pictures(), slug(name)
    return next((p for p in sorted(d.glob("*.png")) if p.stem == want), None) if want and d.is_dir() else None


def env_python():
    """The python of the plugin's own env (the song model lives there), or None when it is not built."""
    try:
        from core import plugin_envs
        p = plugin_envs.env_python(NAME)
        return Path(p) if p else None
    except Exception:
        return None


def tool(name):
    """ffmpeg or ffprobe: the one in the plugin's env, else one on the path. Raises when there is none."""
    py = env_python()
    if py:
        for p in ((py.parent / "Library" / "bin" / f"{name}.exe", py.parent / "Scripts" / f"{name}.exe") if os.name == "nt" else (py.parent / name,)):
            if p.exists(): return str(p)
    found = shutil.which(name)
    if not found: raise RuntimeError(f"{name} is not there. Build the plugin's environment (it brings its own), or install ffmpeg.")
    return found


def ff(*a):
    p = subprocess.Popen([tool("ffmpeg"), "-y", "-v", "error", *map(str, a)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, **QUIET)
    _procs.add(p)
    try: out, err = p.communicate()
    finally: _procs.discard(p)
    if p.returncode and STOP.is_set(): raise Stopped()
    if p.returncode: raise RuntimeError("ffmpeg failed: " + err.decode("utf-8", "replace").strip()[-600:])
    return out


def kill():
    """End every ffmpeg child that is running (a Stop, or the plugin going away); one that will not end is killed."""
    for p in list(_procs):
        try: p.terminate()
        except OSError: pass
    def hard(ps):
        time.sleep(5)
        for p in ps:
            if p.poll() is None:
                try: p.kill()
                except OSError: pass
    left = [p for p in _procs if p.poll() is None]
    if left: threading.Thread(target=hard, args=(left,), daemon=True).start()


def seconds(f):
    """How long a sound or a video is."""
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace", **QUIET)
    try: return float(r.stdout.strip())
    except ValueError: raise RuntimeError(f"{Path(f).name} cannot be read as sound or video") from None


def replace(src, dst, tries=40):
    """Rename src over dst, waiting out a Windows virus scanner or indexer that holds one of them (up to ~20 s)."""
    for i in range(tries):
        try: os.replace(src, dst); return
        except PermissionError:
            if i == tries - 1: raise
            time.sleep(0.5)


def busy(path):
    """Delete `path` if it can be; True when something holds it (Windows: a page showing it). Never raises."""
    try: Path(path).unlink(missing_ok=True); return False
    except OSError: return True


def final(name):
    """A video's finished file, or None: the newest of <slug>.mp4 and <slug>.<n>.mp4 (publish() writes the second kind
    when a player holds the first open on Windows)."""
    d, s = video_dir(name), slug(name)
    got = [p for p in d.glob(f"{s}*.mp4") if p.stem == s or (p.stem.startswith(s + ".") and p.stem[len(s) + 1:].isdigit())] if d.is_dir() else []
    return max(got, key=lambda p: p.stat().st_mtime) if got else None


def publish(tmp, out):
    """Put a finished video in place. On Windows a page that is playing the old one holds it open and it cannot be
    replaced: the new one is then kept under a name of its own, and the old ones are cleared when nothing holds them."""
    try: replace(tmp, out, tries=10)
    except PermissionError:
        out = out.with_name(f"{out.stem}.{int(time.time())}.mp4"); replace(tmp, out)
    for old in out.parent.glob(f"{slug(out.stem.split('.')[0])}*.mp4"):
        if old != out and not old.name.startswith("."):
            try: old.unlink()
            except OSError: pass                                       # still held: cleared next time
    return out


def write(path, data):
    """A file written whole or not at all."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    tmp.write_bytes(data) if isinstance(data, (bytes, bytearray)) else tmp.write_text(data, encoding="utf-8", newline="")
    try: replace(tmp, path, tries=10)
    except OSError:
        tmp.unlink(missing_ok=True); raise


def read_json(path, default=None):
    try: return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError): return {} if default is None else default


def write_json(path, data): write(path, json.dumps(data, indent=1))
