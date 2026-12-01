"""song.py: the song. Takes from YuE2-3B, each heard back by a speech recogniser; the take whose written words came
out best is the one the video is made to (the plugin cannot listen, so that is the measure; a person picks by ear on
the page and that pick wins). A song the person brought is heard the same way and used as it is.

YuE2 runs in the plugin's own conda env, started from here as a separate program for the length of one job. It was
chosen by ear: ACE-Step 1.5 XL was heard beside it (2026-11-29, both its models) and had an off-key piano and distorted
voices, where YuE2 is worth listening to. YuE2 decides the song's length itself, from the lyrics and the style.
Its licence lets an individual creator publish and sell what it makes (MODEL_LICENSE, permission of 2026-09-16)."""
import json, os, shutil, subprocess, threading, zlib
from pathlib import Path
from . import comfy, lib, plan

HERE = Path(__file__).parent
REPOS = ("m-a-p/YuE2-3B", "m-a-p/YuE2-Vae")            # the song model's weights, about 8 GB, open to all
EARS = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"   # the speech recogniser (faster-whisper's large-v3-turbo), 1.6 GB
EARS_FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.*", "preprocessor_config.json"]
_child = [None]


def whole(repo): return lib.MODELS / "fetched" / (repo.replace("/", "--") + ".ok")


def cached(repo):
    """The folder of a Hugging Face repo in this computer's cache, or None. Only one that was fetched to the end counts
    (fetch() leaves a mark): a download that broke off leaves a folder with some of the files in it."""
    if not whole(repo).exists(): return None
    try:
        from huggingface_hub import constants
        snaps = Path(constants.HF_HUB_CACHE) / ("models--" + repo.replace("/", "--")) / "snapshots"
        full = [s for s in snaps.iterdir() if s.is_dir() and any(s.iterdir())] if snaps.is_dir() else []
        return max(full, key=lambda s: s.stat().st_mtime) if full else None
    except Exception:
        return None


def ready():
    """None, or what is missing before a song can be made."""
    if not lib.env_python(): return "the plugin's environment is not built yet (Settings > Plugins > Music Video > Build)"
    gone = [r for r in REPOS if not cached(r)]
    if gone: return f"the song model is not downloaded yet ({', '.join(gone)}): the Setup tab fetches it"


def fetch(what, handle=None, cancel=None):
    """Download the song model ('song') or the speech recogniser ('ears') through Sapphire's own download door."""
    from core import hf_fetch
    for r in ((EARS,) if what == "ears" else REPOS):
        out = hf_fetch.fetch(r, patterns=EARS_FILES if what == "ears" else ["*"], handle=handle, cancel=cancel)
        lib.write(whole(r), "fetched to the end\n")
    return out


def _tree(pid):
    import psutil
    try: p = psutil.Process(pid); return p.children(recursive=True) + [p]
    except psutil.Error: return []


def _end(ps):
    """Kill these processes at once (a model holding the card has nothing to save) and wait up to 10 s for them."""
    import psutil
    for p in ps:
        try: p.kill()
        except psutil.Error: pass
    psutil.wait_procs(ps, timeout=10)


def stop():
    """End the song model or the recogniser and anything it started (on Windows a child outlives its parent)."""
    p = _child[0]
    if p and p.poll() is None:
        ps = _tree(p.pid)
        threading.Thread(target=_end, args=(ps,), daemon=True).start()


def leftovers():
    """This plugin's song models and recognisers that no job of this Sapphire is running: ones that outlived a
    Sapphire that crashed, was closed or restarted mid-song. Each holds the card until it is ended. Found by the
    script it runs, so nothing else on the computer is touched."""
    import psutil
    mine = {os.path.normcase(str(HERE / f)) for f in ("yue2_takes.py", "hear.py")}
    live = _child[0].pid if _child[0] and _child[0].poll() is None else None
    out = []
    for p in psutil.process_iter(["cmdline"]):
        try:
            if p.pid != live and mine & {os.path.normcase(a) for a in p.info["cmdline"] or ()}: out += _tree(p.pid)
        except psutil.Error: pass
    return out


def sweep():
    """End every leftover (see leftovers()). Returns how many processes were ended."""
    ps = leftovers()
    if ps: _end(ps)
    return len(ps)


def heard_in(f):
    """The languages a take's words file was heard in, or None when it has none."""
    w = f.with_suffix(".words.json")
    if not w.exists(): return None
    d = lib.read_json(w, [])
    return d.get("langs") if isinstance(d, dict) else ["en"]


def hear(files, langs=("en",)):
    """Word times for each take, kept beside it as <take>.words.json: [[word, start, end]]. The recogniser runs as a
    program of its own (hear.py), so a crash in its CUDA code ends that program and not Sapphire. If the card has no
    room it works on the CPU; if even the program dies on the card, it is run once more with the card hidden."""
    import sys
    langs = list(langs); todo = [f for f in files if heard_in(f) != langs]       # heard anew when the song's languages change
    if not todo: return
    where = str(cached(EARS) or fetch("ears"))                     # in the cache already: no network is touched
    job = todo[0].parent / "hear.json"; lib.write_json(job, {"model": where, "files": [str(f) for f in todo], "langs": langs})
    for f in todo: f.with_suffix(".words.json").unlink(missing_ok=True)
    for hide in (False, True):
        env = {**os.environ, "PYTHONUTF8": "1", **({"CUDA_VISIBLE_DEVICES": ""} if hide else {})}
        p = _child[0] = subprocess.Popen([sys.executable, str(HERE / "hear.py"), str(job)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                         text=True, encoding="utf-8", errors="replace", **lib.QUIET)
        if lib.STOP.is_set(): p.terminate()
        err = p.communicate()[1]; _child[0] = None; sweep()
        comfy.halt()
        if all(f.with_suffix(".words.json").exists() for f in todo): return
    raise RuntimeError("The speech recogniser could not hear the song: " + " ".join((err or "").split())[-500:])


seconds = lib.seconds


def precision():
    """'full' (YuE2 as it was made: its weights in bf16) or 'fp8' (the part that writes the song in FP8; RTX 40 and
    newer). A person picks it on the Setup tab, by ear."""
    return "fp8" if lib.settings().get("song_precision") == "fp8" else "full"


def key(song):
    """The name the takes of these words, this style and this precision go by: other ones make other takes.
    Full precision keeps the names takes had before the choice existed."""
    parts = [song["style"], song["lyrics"]] + (["fp8"] if precision() == "fp8" else [])
    return f"{zlib.crc32(json.dumps(parts).encode()):08x}"


def sing(job, files, log):
    """YuE2 as a separate program in the plugin's env, for one job. Its lines are passed on as it prints them."""
    env = {**os.environ, "HF_HUB_DISABLE_XET": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1"}      # its weights are here, whole: it asks nobody
    p = _child[0] = subprocess.Popen([str(lib.env_python()), str(HERE / "yue2_takes.py"), str(job)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", errors="replace", **lib.QUIET)
    if lib.STOP.is_set(): p.terminate()                            # a Stop that came before there was a child to end
    err = []; t = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True); t.start()
    for line in p.stdout:
        if line.startswith(("  take_", "  note:")): log(line.strip())
    p.wait(); t.join(5); _child[0] = None; sweep()                 # anything it started goes with it, and the card is free
    comfy.halt()
    if p.returncode or not all(f.exists() for f in files):
        said = " ".join("".join(err).split())[-600:]
        if "OutOfMemoryError" in said:
            raise lib.Wrong("The song model ran out of room on the card. Close other programs that use it (a local LLM, a game), press Free the card on the Setup tab, and make it again. Its words: " + said[-300:])
        raise RuntimeError("The song model did not make the song: " + said)


def make(sp, picks, log=print):
    """Make (or find) the takes, hear them, choose one. Returns {'file', 'secs', 'heard', 'takes': {name: share heard}}."""
    song, d = sp["song"], sp["work"] / "song"; d.mkdir(parents=True, exist_ok=True)
    if song["file"]:
        src = song["file"]; f = d / f"given_{src.stat().st_size}_{int(src.stat().st_mtime)}{src.suffix.lower()}"      # another file brought: another name, heard anew
        if not f.exists(): shutil.copy(src, f)
        files = [f]
    else:
        k = key(song)
        files = [d / f"take_{k}_{1001 + i}.flac" for i in range(song["takes"] or comfy.counts()[0])]; todo = [(1001 + i, str(f.resolve())) for i, f in enumerate(files) if not f.exists()]
        if todo:
            if ready(): raise lib.Wrong("No song can be made yet: " + ready())
            log(f"song: {len(todo)} takes from YuE2-3B (about a minute each)"); comfy.let_go(log)      # the card is ComfyUI's until asked; it loads again by itself
            job = d / "job.json"; job.write_text(json.dumps({"style": song["style"], "lyrics": song["lyrics"], "takes": todo, "precision": precision()}), encoding="utf-8")
            sing(job, files, log)
    if any(heard_in(f) != song["langs"] for f in files): comfy.let_go()      # the recogniser wants a little of the card
    hear(files, song["langs"])
    _, ls = plan.lines(song["lyrics"]); shares = {}
    for f in files:
        try: shares[f.stem] = round(plan.align(ls, lib.read_json(f.with_suffix(".words.json"), []), seconds(f))[1], 3)
        except lib.Wrong: shares[f.stem] = 0.0                     # a take in which almost nothing can be heard: never the pick
    best = picks.get("_song") if picks.get("_song") in shares else max(shares, key=shares.get)
    f = next(f for f in files if f.stem == best)
    facts = {"file": f"song/{f.name}", "secs": round(seconds(f), 3), "heard": shares[best], "takes": shares, "given": bool(song["file"])}
    lib.write_json(sp["work"] / "song.json", facts)
    log("song: " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in shares.items()) + f" of the written words heard; using {best}")
    return facts
