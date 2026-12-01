"""setup.py: what has to be there before a video can be made, said as a checklist, and the downloads that fill it in.

The plugin ships no model. The video and picture models are files in ComfyUI's own models folder, fetched from the
places their makers publish them (the same addresses ComfyUI's own templates name). ComfyUI says where its folders
are, so when it runs on this computer nobody has to point at one. On another computer nothing can be written from
here, and the list of files and addresses is shown instead.

The video model's repo asks for a Hugging Face account: the person agrees to its licence on its page once and pastes
a token here. The token is sent to huggingface.co and nowhere else."""
import hashlib, json, logging, os, re, shutil, threading, time, uuid
from pathlib import Path
from urllib.parse import urlsplit

from plugins.musicvideo.engine import comfy, lib, shoot, song, stills

logger = logging.getLogger(__name__)
HF = "https://huggingface.co/{repo}/resolve/main/{path}"
LTX, QWEN = "Lightricks/LTX-2.5", "Comfy-Org/Qwen-Image-2.1"
GB = {"ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors": 21.5, "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors": 15.4,
      "ltx-2.5-video-vae-bf16.safetensors": 1.5, "ltx-2.5-audio-vae-bf16.safetensors": 0.4, "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors": 1.0,
      "qwen_image_2.1_int8_convrot.safetensors": 7.3, "qwen3vl_8b_int8_convrot.safetensors": 9.4, "qwen_image_2.1_vae_bf16.safetensors": 0.7}
FILES = {"video": [(role, folder, names[0], LTX) for role, (folder, names) in shoot.ROLES.items()],      # (role, folder, the name fetched, repo)
         "stills": [("model", "diffusion_models", "qwen_image_2.1_int8_convrot.safetensors", QWEN), ("clip", "text_encoders", "qwen3vl_8b_int8_convrot.safetensors", QWEN),
                    ("vae", "vae", "qwen_image_2.1_vae_bf16.safetensors", QWEN)]}
STEPS = ("ears", "song", "stills", "video")             # Get everything fetches them in this order: the small ones first
TITLE = {"video": "the video model (LTX-2.5)", "stills": "the picture model (Qwen-Image-2.1)", "song": "the song model (YuE2)", "ears": "the speech recogniser"}
PAGES = {"video": f"https://huggingface.co/{LTX}", "stills": f"https://huggingface.co/{QWEN}", "song": "https://huggingface.co/m-a-p/YuE2-3B"}
LICENCE = {"video": "LTX-2.5: free to use below ten million dollars of yearly revenue (LTX-2 Community License).",
           "stills": "Qwen-Image-2.1: a research licence. Its makers have said the pictures are yours, but the licence itself does not allow commercial use of the model.",
           "song": "YuE2-3B: CC BY-NC 4.0, with an added permission for individual creators to publish and sell what they make with it. Companies need a licence."}
NODES = ("UNETLoader VAELoader CLIPLoader LatentUpscaleModelLoader CLIPTextEncode LTXVConditioning KSamplerSelect EmptyLTXVLatentVideo RandomNoise ManualSigmas "
         "LTXVEmptyLatentAudio LoadAudio LTXVAudioVAEEncode SolidMask SetLatentNoiseMask LTXVConcatAVLatent SamplerCustomAdvanced LTXVSeparateAVLatent "
         "LTXVDualCFGGuider LTXVLatentUpsampler LoadImage ImageBatch LTXVAddGuide LTXVCropGuides ResizeImageMaskNode LTXVPreprocess LTXVImgToVideoInplace "
         "VAEDecodeTiled CreateVideo SaveVideo ImageFromBatch SaveImage QwenImage21Cache TextEncodeQwenImage21 EmptyLatentImage KSampler VAEDecode").split()
_sh = lib.shared(); _dl = _sh.dl         # kept across a reload of the plugin, as the download's thread is: one lock, one thread, one plan
_lock = _sh.__dict__.setdefault("dlock", threading.Lock())
_nodes = [0.0, None]


def _env():
    """The state of the plugin's own environment: 'ready', 'stale', 'missing', 'building', 'error' or 'no-conda'."""
    try:
        from core import plugin_envs
        spec = json.loads((Path(__file__).parent / "plugin.json").read_text(encoding="utf-8")).get("environment") or {}
        return plugin_envs.env_status(lib.NAME, spec)
    except Exception as e:
        logger.warning(f"[musicvideo] the environment's state could not be read: {type(e).__name__}: {e}")
        return "error"


def _local(url):
    return (urlsplit(url).hostname or "") in ("127.0.0.1", "localhost", "::1")


def _where(folders, folder):
    """The place on this disk where ComfyUI keeps one kind of model, or None."""
    return next((Path(p) for p in folders.get(folder) or [] if Path(p).is_dir()), None)


def check():
    """The checklist. Every entry has `ok` and words a person can act on."""
    out = {"downloading": dict(_dl) if _dl["running"] or _dl["error"] else None, "licence": LICENCE, "pages": PAGES, "card": None}
    s = lib.settings(); out["token"] = bool(str(s.get("hf_token") or "").strip())
    out["judge"] = str(s.get("judge") or ""); out["auto_judge"] = s.get("auto_judge") is not False
    out["makers"] = {"stills": str(s.get("stills_workflow") or ""), "video": str(s.get("video_workflow") or ""), "workflows": []}
    out["rules"] = str(s.get("house_rules") or "")
    out["precision"] = song.precision()
    try:
        c, cs = comfy.client(); have = hasattr(c, "put") and hasattr(c, "has")
        out["plugin"] = {"ok": have, "words": "" if have else "The ComfyUI plugin is older than 2.4.0. Update Sapphire."}
    except Exception as e:
        out["plugin"] = {"ok": False, "words": f"The ComfyUI plugin could not be reached ({type(e).__name__}). It ships with Sapphire: turn it on in Settings > Plugins."}
        c = None
    folders, local = {}, False
    try:
        if not out["plugin"]["ok"]: raise RuntimeError("no client")
        st = c.stats(); dev = (st.get("devices") or [{}])[0]; local = _local(c.url); vram = dev.get("vram_total", 0) / 2 ** 30
        out["comfy"] = {"ok": True, "words": f"ComfyUI {st['system'].get('comfyui_version', '')} at {c.shown}, {vram:.0f} GB card", "local": local}
        out["card"] = card(vram, ram=st["system"].get("ram_total", 0) / 2 ** 30, name=re.sub(r"^cuda:\d+\s*|\s*:\s*\w+$", "", str(dev.get("name") or "")).strip())      # "cuda:0 NVIDIA GeForce RTX 5090 : cudaMallocAsync"
        folders = c.folders() if local else {}
    except Exception as e:
        out["comfy"] = {"ok": False, "words": str(e) if type(e).__name__ == "ComfyError" else "ComfyUI could not be asked. Set its address in Settings > Plugins > ComfyUI.", "local": False}
    up = out["comfy"]["ok"]; listed = {}

    def has(folder):                                                 # each of ComfyUI's folders is asked once
        if folder not in listed:
            try: listed[folder] = list(c.has(folder))
            except Exception: listed[folder] = None                  # it did not say: not the same as "has nothing"
        return listed[folder] or []
    if up:
        if time.time() - _nodes[0] > (120 if _nodes[1] is not None else 30):      # asked again after two minutes; after half a minute when it would not say
            try: _nodes[:] = [time.time(), set(c.info())]
            except Exception: _nodes[:] = [time.time(), None]
        gone = [n for n in NODES if _nodes[1] is not None and n not in _nodes[1]]
        out["nodes"] = {"ok": not gone and _nodes[1] is not None, "words": "ComfyUI would not list its nodes just now." if _nodes[1] is None else "" if not gone else
                        f"This ComfyUI is too old for the built-in models: it lacks {', '.join(gone[:6])}{' ...' if len(gone) > 6 else ''}. Update ComfyUI."}
        cfm = comfy.cf()
        for name, path in cfm.workflows().items():
            try:
                g, meta = cfm.read(path); out["makers"]["workflows"].append({"name": name, "kind": cfm.kind(g), "slots": len(cfm.image_slots(g, meta))})
            except Exception: pass
    else: out["nodes"] = {"ok": False, "words": ""}
    for what in ("video", "stills"):
        files, own = [], bool(out["makers"][what])
        for role, folder, name, repo in FILES[what]:                 # a copy the person has, under any of the names it may have and in any subfolder, counts
            got = (comfy.find(folder, shoot.ROLES[role][1], has(folder)) if what == "video" else stills.match(role, has(folder))) if up else None
            files.append({"folder": folder, "name": name, "have": bool(got), "as": str(got or ""), "gb": GB.get(name, 0), "url": HF.format(repo=repo, path=f"{folder}/{name}"),
                          "to": str(_where(folders, folder) or "")})
        missing = [f for f in files if not f["have"]]
        unknown = up and any(listed.get(f["folder"], []) is None for f in files)
        can = up and local and not unknown and all(f["to"] for f in missing)
        out[what] = {"ok": own or (up and not missing), "own": own, "files": files, "gb": round(sum(f["gb"] for f in missing), 1), "can_download": bool(can and missing),
                     "gated": what == "video",
                     "words": ("Uses your own workflow." if own else "" if up and not missing else "ComfyUI has to answer first." if not up else
                               "ComfyUI did not say just now which models it has, so nothing is fetched (it may have one already). Try again in a moment." if unknown else
                               "" if can else "ComfyUI runs on another computer, or does not say where its models are: fetch these files there, into its models folder.")}
    env = _env(); got = all(song.cached(r) for r in song.REPOS)
    out["env"] = {"ok": env in ("ready", "stale"), "state": env, "gb": 6.0}
    out["song"] = {"ok": env in ("ready", "stale") and got, "env": env, "weights": bool(got), "gb": 7.8,
                   "words": {"missing": "The plugin's environment is not built yet.", "building": "The environment is being built.", "error": "The environment's build failed: the Plugins page has the log.",
                             "no-conda": "The song model needs conda (Miniconda), which was not found on this computer."}.get(env, "") or ("" if got else "The song model is not downloaded yet.")}
    out["ears"] = {"ok": bool(song.cached(song.EARS)), "gb": 1.6, "words": "" if song.cached(song.EARS) else "The speech recogniser that times the shots to the sung words is not downloaded yet."}
    try: lib.tool("ffmpeg"); lib.tool("ffprobe"); out["ffmpeg"] = {"ok": True, "words": ""}
    except RuntimeError as e: out["ffmpeg"] = {"ok": False, "words": str(e)}
    out["pictures"] = sorted(p.stem for p in lib.pictures().glob("*.png")) if lib.pictures().is_dir() else []
    out["ready"] = all(out[k]["ok"] for k in ("plugin", "comfy", "video", "stills", "ffmpeg", "ears")) and (out["nodes"]["ok"] or (out["video"]["own"] and out["stills"]["own"]))
    out["song_ready"] = out["song"]["ok"]
    out["todo"] = [{"what": k, "title": TITLE[k], "gb": out[k]["gb"]} for k in STEPS if _wants(out, k)]
    if not out["todo"] and not _dl["running"] and _dl["error"]: _dl["error"] = ""; out["downloading"] = None      # what it was about is here now
    out["todo_gb"] = round(sum(t["gb"] for t in out["todo"]) + (out["env"]["gb"] if out["env"]["state"] in ("missing", "stale", "error") else 0), 1)
    return out


def _wants(c, k):
    """Whether Get everything has `k` to fetch."""
    if k == "ears": return not c["ears"]["ok"]
    if k == "song": return not c["song"]["weights"]
    return not c[k]["ok"] and not c[k]["own"]


def card(gb, name="", ram=0):
    """What this card and computer can make, in words: {'gb', 'ok', 'words'}. Measured 2026-12-01 on a 32 GB card held
    down to each size: the song model peaks near 10 GB; the video model runs at the same speed per second of video on
    12, 16, 24 and 32 GB, keeping what the card cannot hold in the computer's memory (shoot.span picks how many
    seconds are filmed at a time so that memory is never short)."""
    if not gb: return None
    who, clip = name or "This card", shoot.span(gb, ram)
    mem = f" in a computer with {ram:.0f} GB of memory" if ram else ""
    words = f"{who}, {gb:.0f} GB{mem}: takes are filmed {clip:.0f} seconds at a time."
    if gb < 23: words += " The video model is bigger than the card, so ComfyUI keeps part of it in the computer's memory; that costs almost no speed. Close other programs that use the card (a local chat model) while a video is made."
    if ram and ram < 32: words += " Under 32 GB of memory the computer may still page to disk, and every take crawls."
    return {"gb": round(gb), "ok": gb >= 11, "words": words + ("" if gb >= 11 else " Under 12 GB the video model was never tried.")}


def missing_words(upto="video", name=None):
    """One sentence for a tool's refusal: what is not set up yet for a job that goes as far as `upto`. '' when it can run.
    A video made to a song the person brought (`name` is that video) does not need the song model."""
    from plugins.musicvideo.engine import spec
    c = check(); need = ["ffmpeg", "ears"]
    if not (name and spec.song_file(name)): need.append("song")
    if upto in ("stills", "video"): need += ["plugin", "comfy", "stills"] + ([] if c["stills"]["own"] else ["nodes"])
    if upto == "video": need += ["video"] + ([] if c["video"]["own"] else ["nodes"])
    gone = [k for k in dict.fromkeys(need) if not c[k]["ok"]]
    if not gone: return ""
    return ("Music videos are not set up yet (" + ", ".join({"plugin": "the ComfyUI plugin", "comfy": "ComfyUI does not answer", "nodes": c["nodes"]["words"] or "ComfyUI's nodes", "video": "the video model",
            "stills": "the picture model", "ears": "the speech recogniser", "ffmpeg": "ffmpeg", "song": "the song model"}[k] for k in gone) + "). A person finishes it on the Apps > Music Video page, Setup tab.")


# -- downloads ------------------------------------------------------------------------------------------------
# A download is a plan: one step ('ears', 'song', 'stills', 'video') or all that is missing (Get everything). The
# plan is kept where a reload of the plugin cannot lose it: the environment's build ends in a reload, and the plan is
# taken up again by the plugin's start (resume()); a file picks up where it left off. Only a person's Stop drops it.

def download(what):
    """Start fetching `what` ('all', or one of STEPS) on a thread of its own. One download at a time."""
    if what not in STEPS + ("all",): raise lib.Wrong("Not something that can be downloaded")
    with _lock:                                                      # two clicks at once must not both pass
        if _dl["running"]: raise lib.Wrong("A download is running already. It can be stopped, or wait for it.")
        _dl.update(running=True, what=what, file="", done=0, total=0, error="", stop=False, plan=[], errors=[], env="", run=uuid.uuid4().hex)
    try:
        c = check()
        if what == "all":
            plan = [k for k in STEPS if _wants(c, k)]
            _dl["env"] = _build_env(c)
            if not plan and not _dl["env"]: raise lib.Wrong("Everything is here already.")
        else:
            _ready(what, c); plan = [what]
    except BaseException:
        _dl["running"] = False; raise
    _sh.plan = plan; _dl["plan"] = list(plan); _go(_dl["run"])


def _go(run):
    t = _sh.dlthread = threading.Thread(target=_run, args=(run,), name="musicvideo-download", daemon=True); t.start()


def _build_env(c):
    """Start building the plugin's environment when it is missing or out of date. Returns words for the page, '' when
    nothing was started. The build runs beside the downloads; it never starts under a job, which runs from it."""
    state = c["env"]["state"]
    if state == "building": return "The environment is being built."
    if state == "no-conda": _dl["errors"].append("The song model needs conda (Miniconda), which was not found on this computer."); return ""
    if state not in ("missing", "stale", "error"): return ""
    from plugins.musicvideo import jobs
    if jobs._now[0]: _dl["errors"].append("The environment is not built while a video is being made (the job runs from it): press Get everything again after it ends."); return ""
    from core import plugin_envs
    from core.plugin_loader import plugin_loader
    spec = json.loads((Path(__file__).parent / "plugin.json").read_text(encoding="utf-8")).get("environment") or {}
    try: free = shutil.disk_usage(plugin_envs.envs_dir()).free / 2 ** 30
    except Exception: free = None
    if free is not None and free < c["env"]["gb"] + 2:
        _dl["errors"].append(f"The disk the environment goes on has {free:.0f} GB free; it needs about {c['env']['gb']:.0f} GB."); return ""
    def done(ok):
        if ok:
            try: plugin_loader.reload_plugin(lib.NAME)
            except Exception as e: logger.warning(f"[musicvideo] environment built, the reload failed: {e}")
    return "Building the environment (some minutes)." if plugin_envs.start_build(lib.NAME, spec, on_done=done) else ""


def _ready(what, c=None):
    """What a download of `what` has to fetch, or Wrong with why it cannot start."""
    if what not in FILES:
        try:
            from huggingface_hub import constants
            free = shutil.disk_usage(Path(constants.HF_HUB_CACHE).parent if not Path(constants.HF_HUB_CACHE).exists() else constants.HF_HUB_CACHE).free / 2 ** 30
        except Exception: free = None
        need = {"song": 7.8, "ears": 1.6}[what]
        if free is not None and free < need + 3: raise lib.Wrong(f"The disk the model cache is on has {free:.0f} GB free and {TITLE[what]} needs {need:.0f} GB.")
        return []
    c = c or check()
    if not c[what]["can_download"]: raise lib.Wrong(c[what]["words"] or "Nothing is missing.")
    todo = [f for f in c[what]["files"] if not f["have"]]
    locked = next((f["to"] for f in todo if not os.access(f["to"], os.W_OK)), None)
    if locked: raise lib.Wrong(f"Sapphire may not write into {locked}. Give this user the right to write there, or fetch the files into it yourself (the links are on the Setup tab).")
    part = lambda f: (Path(f["to"]) / (f["name"] + ".part")).stat().st_size / 2 ** 30 if (Path(f["to"]) / (f["name"] + ".part")).exists() else 0.0
    free = min(shutil.disk_usage(f["to"]).free for f in todo) / 2 ** 30; need = sum(max(f["gb"] - part(f), 0) for f in todo)      # what came down already is not needed again
    if free < need + 2: raise lib.Wrong(f"The disk ComfyUI's models are on has {free:.0f} GB free and the rest of the files need {need:.0f} GB.")
    if what == "video" and not str(lib.settings().get("hf_token") or "").strip():
        raise lib.Wrong(f"It needs a Hugging Face account: open {PAGES['video']} and press Agree, make a token with read access, and paste it on the Setup tab. Then press Get everything again.")
    return todo


def stop_download(keep=False):
    """A person's Stop drops the plan. `keep`: the plugin is going away for a reload, and takes it up again after."""
    _dl["stop"] = True
    if not keep: _sh.plan = []


def resume():
    """The plugin's start: a plan a reload broke off goes on, once the thread that had it has ended."""
    if not getattr(_sh, "plan", None): return
    old = getattr(_sh, "dlthread", None)

    def later():
        if old is not None and old is not threading.current_thread(): old.join()      # the step it is on ends at its next look at the stop flag
        with _lock:
            if _dl["running"] or not _sh.plan: return                 # a person started another, or a Stop came
            _dl.update(running=True, stop=False, run=uuid.uuid4().hex); run = _dl["run"]
        _run(run)
    t = _sh.dlthread = threading.Thread(target=later, name="musicvideo-download-resume", daemon=True); t.start()


def _run(run):
    stopped = lambda: _dl["stop"] or _dl.get("run") != run          # a Stop, a reload, or a newer run
    try:
        while _sh.plan:
            if stopped(): raise lib.Stopped()
            step = _sh.plan[0]; _dl.update(what=step, file="", done=0, total=0)
            try: _one(step, _ready(step), stopped)
            except lib.Stopped: raise
            except Exception as e:
                if type(e).__name__ == "Cancelled": raise lib.Stopped() from None
                words = str(e) if isinstance(e, lib.Wrong) or type(e).__name__ == "FetchError" else f"it failed ({type(e).__name__}: {e})"
                logger.warning(f"[musicvideo] download of {step}: {words}")
                _dl["errors"].append(f"{TITLE[step][0].upper()}{TITLE[step][1:]}: {words}")
            if _sh.plan and _sh.plan[0] == step: _sh.plan.pop(0)
            _dl["plan"] = list(_sh.plan)
        if _dl.get("run") == run: _dl.update(running=False, error="\n".join(_dl["errors"])[:1200])
    except lib.Stopped:
        if _dl.get("run") == run: _dl.update(running=False, error="")
    except Exception as e:
        if _dl.get("run") == run: _dl.update(running=False, error=f"The download failed ({type(e).__name__}: {e})"[:600])


def _one(what, todo, stopped=lambda: False):
    """One step of a plan, with its row in the notifications."""
    from core import notify
    if what in ("song", "ears"):
        with notify.progress(f"Downloading {TITLE[what]}", source="musicvideo", go={"hash": "#apps/musicvideo"}) as p:
            song.fetch(what, p, cancel=stopped)
        return
    rid = notify.begin(f"Downloading {TITLE[what]}", source="musicvideo", go={"hash": "#apps/musicvideo"})
    try:
        for i, f in enumerate(todo, 1):
            _fetch(f, lambda done, total, f=f, i=i: (_dl.update(file=f["name"], done=done, total=total),
                                                     notify.tick(rid, done=done, total=total, text=f"{f['name'][:40]} ({i} of {len(todo)}): {done / 2 ** 30:.1f} of {total / 2 ** 30:.1f} GB")))
        notify.finish(rid, body=f"{len(todo)} files are in ComfyUI's models folder.")
    except lib.Stopped:
        notify.finish(rid, body="Stopped. What came down is kept: Download goes on from there."); raise
    except BaseException as e:
        notify.finish(rid, failed=True, body=str(e)[:300]); raise


def _sha(path):
    """sha256 of a file, read in pieces; a Stop ends it."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            if _dl["stop"]: raise lib.Stopped()
            h.update(chunk)
    return h.hexdigest()


def _fetch(f, tell):
    """One model file into ComfyUI's folder: to <name>.part, picked up where it left off, checked against the sha256
    Hugging Face gives for it, renamed when whole. A file that is there already is never written over."""
    from core import net
    dest = Path(f["to"]) / f["name"]; part = dest.with_name(dest.name + ".part"); token = str(lib.settings().get("hf_token") or "").strip()
    if dest.exists(): return
    fails, want = 0, ""
    while True:
        if _dl["stop"]: raise lib.Stopped()
        at = part.stat().st_size if part.exists() else 0
        head = {"Range": f"bytes={at}-"} if at else {}
        if token: head["Authorization"] = f"Bearer {token}"
        r = None
        try:
            r = net.get(f["url"], headers=head, stream=True, timeout=(20, 60), allow_redirects=True)
            for h in [x.headers for x in getattr(r, "history", None) or []] + [r.headers]:
                tag = str(h.get("X-Linked-Etag") or "").strip('"').lower()
                if len(tag) == 64: want = tag                        # Hugging Face's sha256 of the file
            if r.status_code in (401, 403):
                raise lib.Wrong(f"Hugging Face would not hand over {f['name']}. " + (f"Open {PAGES['video']} while signed in and press Agree, then check the token has read access." if token else
                                                                                   "It needs a Hugging Face token: paste one on the Setup tab."))
            if r.status_code == 416:                                 # nothing after what is here: the part is the whole file, or more than it
                size = str(r.headers.get("Content-Range") or "").rsplit("/", 1)[-1]
                if size.isdigit() and int(size) == at: break
                fails += 1; part.unlink(missing_ok=True)
                if fails >= 6: raise RuntimeError("the server will not send it")
                continue
            if r.status_code not in (200, 206): raise RuntimeError(f"HTTP {r.status_code}")
            if r.status_code == 200: at = 0
            total = at + int(r.headers.get("Content-Length") or 0); began = at
            with open(part, "ab" if at else "wb") as out:
                for chunk in r.iter_content(1 << 20):
                    if _dl["stop"]: raise lib.Stopped()
                    out.write(chunk); at += len(chunk); tell(at, total)
                    if at - began > 64 << 20: fails = 0              # it is moving again: earlier drops are forgiven
            if total and at < total: raise RuntimeError("the connection closed early")
            break
        except (lib.Wrong, lib.Stopped): raise
        except OSError as e:
            if getattr(e, "winerror", None) in (32, 33) and fails < 6: fails += 1; time.sleep(3); continue      # Windows: another program holds the .part a moment
            if e.errno in (13, 28, 30): raise lib.Wrong(f"{f['name']} cannot be written to {f['to']} ({e.strerror}).") from None      # no right to write, disk full, read-only: trying again changes nothing
            fails += 1
            if fails >= 6: raise RuntimeError(f"{f['name']} would not come down after {fails} tries ({type(e).__name__}: {e}). What is there is kept: press Download again to go on.") from None
            time.sleep(min(30, 3 * fails))
        except Exception as e:
            fails += 1
            if fails >= 6: raise RuntimeError(f"{f['name']} would not come down after {fails} tries ({type(e).__name__}: {e}). What is there is kept: press Download again to go on.") from None
            time.sleep(min(30, 3 * fails))
        finally:
            if r is not None and hasattr(r, "close"): r.close()
    if want:
        _dl.update(file=f"{f['name']} (checking it)")
        if _sha(part) != want:
            part.unlink(missing_ok=True)
            raise RuntimeError(f"{f['name']} came down damaged (it does not match what Hugging Face says it is), so it was thrown away. Press Download again.")
    for i in range(5):                                               # on Windows a virus scanner may hold a new file for a moment
        if dest.exists(): part.unlink(missing_ok=True); return        # someone put the file there meanwhile: theirs stays
        try: part.replace(dest); return
        except PermissionError:
            if i == 4: raise lib.Wrong(f"{f['name']} came down whole, but something on this computer (a virus scanner?) holds it, so it could not be renamed. Press Download again in a minute.") from None
            time.sleep(3)
