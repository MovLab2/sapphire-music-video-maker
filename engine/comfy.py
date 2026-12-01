"""comfy.py: the one door to ComfyUI, through the ComfyUI plugin's own client (its address, its waits, its words for
what went wrong). The built-in graphs are made in code, so no workflow file is needed for them.

One job is in ComfyUI at a time. stop() takes it out and makes the next call here raise Stopped."""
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
