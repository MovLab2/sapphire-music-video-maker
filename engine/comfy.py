"""comfy.py: the one door to ComfyUI, through the ComfyUI plugin's own client (its address, its waits, its words for
what went wrong). The built-in graphs are made in code, so no workflow file is needed for them.

One job is in ComfyUI at a time. stop() takes it out and makes the next call here raise Stopped."""
import time
from . import lib
from .lib import Stopped

L = lambda node, i=0: [node, i]
_stop, _pid = lib.STOP, [None]


def cf():
    from plugins.comfyui import comfy
    return comfy


def client():
    """(the ComfyUI plugin's client, that plugin's settings)."""
    from core.plugin_loader import plugin_loader
    s = plugin_loader.get_plugin_settings("comfyui") or {}
    return cf().Comfy(s.get("comfy_url")), s


def stop():
    _stop.set(); lib.kill()
    if _pid[0]:
        try: client()[0].cancel(_pid[0])
        except Exception: pass


def _queued(c, pid):
    """ComfyUI has the job. A Stop that came while it was being sent takes it straight out again."""
    _pid[0] = pid
    if _stop.is_set():
        try: c.cancel(pid)
        except Exception: pass


def go(): _stop.clear()


def halt():
    if _stop.is_set(): raise Stopped()


def upload(data, name, mime="application/octet-stream"):
    """Put a file (bytes or a path) in ComfyUI's input folder. Returns the name its loaders take."""
    halt()
    if not isinstance(data, (bytes, bytearray)):
        with open(data, "rb") as f: data = f.read()
    return client()[0].put(data, name, mime)


def run(graph, video=False):
    """Queue a graph and wait. Returns the files it saved: [{'filename', 'subfolder', 'type', 'kind'}]."""
    halt(); c, s = client()
    try: wait = max(float(s.get("video_timeout") or 1200), 1800) if video else float(s.get("timeout") or 300)
    except (TypeError, ValueError): wait = 1800 if video else 300
    try:
        out, _ = c.run(graph, wait, lambda pid: _queued(c, pid))
    except Exception:
        halt(); raise                                            # a job stopped on purpose fails inside ComfyUI: say Stopped, not its error
    finally:
        _pid[0] = None
    halt()
    return cf().outputs_of(out)


def fetch(f, dest=None):
    """One file a run saved: its bytes, or written to dest."""
    return client()[0].fetch(f, dest)


def has(folder): return client()[0].has(folder)


def find(folder, names, listed=None):
    """The name ComfyUI knows a model file by: the first of `names` (file names, best first) that is in its folder
    `folder`, in any subfolder of it. None when there is none. `listed`: that folder's files, when asked already."""
    by = {}
    for f in (has(folder) if listed is None else listed): by.setdefault(str(f).replace("\\", "/").rsplit("/", 1)[-1].lower(), f)
    return next((by[n.lower()] for n in names if n.lower() in by), None)


def free(): client()[0].free()


def counts():
    """(song takes, drafts of each still) when the file does not say. A card under 24 GB is a slow one (a 5060 Ti makes
    a song take in about ten minutes): there, 2 takes and 1 draft, since a draft that is not liked is drawn again with
    one click. Otherwise 4 and 2, as before."""
    got = card()
    return (2, 1) if got and 0 < got[2] < 23 else (4, 2)


def card(log=None):
    """(GB ComfyUI itself holds, GB free on the card, GB on the card), as ComfyUI sees them (everything on the card
    counts, not only ComfyUI), said in the log. None when ComfyUI does not answer."""
    try: dev = (client()[0].stats().get("devices") or [{}])[0]
    except Exception: return None
    held, free, total = (dev.get(k, 0) / 2 ** 30 for k in ("torch_vram_total", "vram_free", "vram_total"))
    if log: log(f"card: {free:.1f} of {total:.0f} GB free" + (f", ComfyUI holds {held:.1f} GB" if held >= 0.5 else ""))
    return held, free, total


def let_go(log=None, wait=30):
    """Ask ComfyUI to let go of the card, and wait until it has: /free only raises a flag that its worker reads
    between jobs, so the card is not free yet when it answers. Gives up waiting after `wait` s and says so."""
    try: client()[0].free()
    except Exception: return None
    end = time.time() + wait
    while True:
        halt(); got = card()
        if got is None or got[0] < 1: break
        if time.time() > end:
            if log: log(f"card: ComfyUI still holds {got[0]:.1f} GB after {wait} s (busy with a job of its own?)")
            break
        time.sleep(1)
    return card(log)
