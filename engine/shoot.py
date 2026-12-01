"""shoot.py: the picture. Each stretch of the plan is made by LTX-2.5 in ComfyUI to its stretch of the song, so the
lips follow the voice; then the stretches are laid end to end, the cutaways laid over, and the song put under it all.

A stretch starts from a still. With `prev` it carries straight on from the stretch before instead: that stretch's last
9 frames are given as this one's first 9, so pose, mouth and motion run through the join, and the 8 doubled frames are
dropped when the two are laid together. Two passes, as ComfyUI's own LTX-2.5 template: half size, LTX's latent
upscaler, a 3-step refine (one pass left her face too small to hold in a wide shot).
A stretch is made again only when something it depends on changed: its words, its still, its place in the song, or the
stretch it carries on from.

A person may name a video workflow of their own in the plugin's settings instead (maker()). It is run through the
ComfyUI plugin with the still as its picture. It is not given the song and cannot carry a take on, so nobody's lips
follow the words and every take starts from a still and is as long as that workflow's own clip: a video cut to the
song, not sung."""
import hashlib, json, math, re, time, zlib
from . import comfy, lib, stills
from .comfy import L

FPS, LAP, W, H = 24, 8, 1920, 1088
NEG = "pc game, console game, video game, cartoon, childish, ugly"
ROLES = {                                          # each file the graph loads: its folder, and the names it may have there (best first; the first is the one Setup fetches)
    "unet": ("diffusion_models", ["ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", "ltx-2.5-22b-distilled-transformer-nvfp4.safetensors",
                                  "ltx-2.5-22b-distilled-transformer-bf16.safetensors"]),
    "vvae": ("vae", ["ltx-2.5-video-vae-bf16.safetensors"]),
    "avae": ("vae", ["ltx-2.5-audio-vae-bf16.safetensors"]),
    "clip": ("text_encoders", ["gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors"]),
    "up": ("latent_upscale_models", ["ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"])}
MODELS = [(folder, names[0]) for folder, names in ROLES.values()]
BUILT_IN = {"maker": "", "lips": True, "carry": True, "clip": 12.0, "note": ""}


def models(listed=None):
    """The LTX-2.5 files ComfyUI has, by role: the names its loaders take. A file a person already has under one of the
    names in ROLES, in any subfolder, is used as it is and never fetched again."""
    out = {}
    for role, (folder, names) in ROLES.items():
        out[role] = comfy.find(folder, names, None if listed is None else listed(folder))
        if not out[role]: raise lib.Wrong(f"ComfyUI has no LTX-2.5 {role} in models/{folder} (a file named {names[0]}): the Setup tab fetches it")
    return out
ff = lib.ff


NEED = ((23, {12: 23, 8: 23, 5: 13}), (15, {12: 33, 8: 30, 5: 23}), (11, {8: 35, 5: 27}), (0, {5: 27}))


def span(vram, ram):
    """Seconds of picture the built-in model films in one go on this card (GB) and computer (GB of memory). Measured
    2026-12-01 on a 5090 held down to each size, ComfyUI's own memory in GB, `NEED`: a smaller card leaves more of the
    model in the computer's memory, and a longer stretch needs more of both (12 GB ran out of card at 12 s). The longest
    that fits in the card and in the memory less 8 GB (the system, a browser, Sapphire) is used: a computer that runs
    short pages to disk and every take crawls. Speed per second of video is the same at every length."""
    if not vram: return BUILT_IN["clip"]
    need = next(n for least, n in NEED if vram >= least)
    return float(next((x for x in (12, 8, 5) if x in need and need[x] <= (ram or 999) - 8), 5))


def room():
    """(GB on ComfyUI's card, GB of memory in ComfyUI's computer), or (0, 0) when it does not answer."""
    try:
        st = comfy.client()[0].stats(); dev = (st.get("devices") or [{}])[0]
        return dev.get("vram_total", 0) / 2 ** 30, st["system"].get("ram_total", 0) / 2 ** 30
    except Exception:
        return 0, 0


def maker():
    """Who films the takes, and what it can do: {'maker', 'lips', 'carry', 'clip' (seconds it makes in one go), 'note'}."""
    s = lib.settings(); name = str(s.get("video_workflow") or "").strip()
    if not name:
        vram, ram = room(); clip = span(vram, ram)
        note = "" if clip >= BUILT_IN["clip"] else f"On a {vram:.0f} GB card in a computer with {ram:.0f} GB of memory, takes are filmed {clip:.0f} seconds at a time (each carried on from the last), so the computer never runs out of memory."
        return {**BUILT_IN, "clip": clip, "note": note}
    cfm = comfy.cf(); wname, path = cfm.pick(name); graph, meta = cfm.read(path)
    if cfm.kind(graph) != "video": raise lib.Wrong(f"The workflow '{wname}' picked for video does not make a video")
    if not cfm.image_slots(graph, meta): raise lib.Wrong(f"The video workflow '{wname}' takes no picture, so nothing would tie a clip to her. Pick one that starts from a picture")
    ctl = {re.sub(r"[^a-z]", "", str(c.get("name", "")).lower()): c for c in cfm.controls(graph, meta) if not c.get("off")}
    fps = next((float(ctl[k]["value"]) for k in ("framerate", "fps") if k in ctl and ctl[k].get("value")), 24.0)
    length = next(((ctl[k], k in ("frames", "length")) for k in ("duration", "seconds", "frames", "length") if k in ctl and ctl[k].get("value")), None)
    own = float(length[0]["value"]) / (fps if length[1] else 1.0) if length else 0.0
    try: asked = float(s.get("video_clip_seconds") or 0)
    except (TypeError, ValueError): asked = 0.0
    clip = min(max(asked or own or 5.0, 2.0), 30.0)
    return {"maker": f"own:{wname}", "key": f"own:{wname}:{hashlib.sha1(open(path, 'rb').read()).hexdigest()[:10]}", "path": str(path), "lips": False, "carry": False, "clip": math.floor(clip * 3) / 3, "fps": fps,
            "length": length and {"name": length[0]["name"], "frames": length[1], "min": length[0].get("min"), "max": length[0].get("max"), "whole": length[0].get("whole")},
            "note": f"The video workflow '{wname}' is not given the song: nobody's lips follow the words, and every take starts from a still and runs {clip:.0f} seconds at most."}


def own(m, name, secs, prompt, still, seed, dest):
    """One clip from a person's own video workflow, started from the still. Its length is set where the workflow lets it be."""
    cfm = comfy.cf(); c, _ = comfy.client(); graph, meta = cfm.read(m["path"]); wname = m["maker"][4:]; extras = None
    if m["length"]:
        want = secs * m["fps"] + 1 if m["length"]["frames"] else secs
        lo, hi = m["length"]["min"], m["length"]["max"]
        if m["length"]["whole"] or m["length"]["frames"]: want = math.ceil(want)
        if lo is not None: want = max(want, lo)
        if hi is not None: want = min(want, hi)
        extras = {m["length"]["name"]: want}
    with open(still, "rb") as f: pic = f.read()
    run, _, _ = cfm.plan(c, graph, meta, wname, prompt, seed, None, extras, [pic])
    got = [x for x in comfy.run(run, video=True) if x["kind"] in ("video", "file")]
    if not got: raise RuntimeError(f"The workflow '{wname}' saved no video")
    comfy.fetch(got[0], dest)


def stretch(sp, name, song, start, secs, prompt, still=None, prev=None, mute=False, lead=0.0, again=False, m=BUILT_IN, token=""):
    """Make the stretch `name`: `secs` of picture from `start` in the song. Returns (its facts, True if it was made now).
    Facts: raw = the video file, skip = frames at its head that are not its own (the overlap or the lead), keep = its own frames.
    `again` films it anew, once per `token` (the job's): a job taken up again after a restart does not film it twice."""
    d = sp["work"] / "shots"; d.mkdir(parents=True, exist_ok=True); note, tag = d / f"{name}.json", f"{sp['slug']}_{name}"
    before = lib.read_json(d / f"{prev}.json") if prev else None
    key = hashlib.sha1(json.dumps([round(start, 4), secs, prompt, still and hashlib.sha1(still.read_bytes()).hexdigest(), before and before["made"], mute, lead,
                                   song.name, song.stat().st_size, m.get("key", m["maker"])]).encode()).hexdigest()
    old = lib.read_json(note); redo = bool(again) and (not token or old.get("redo") != token); turn = old.get("turn", 0) + (1 if redo else 0)
    if old.get("key") == key and old.get("turn", 0) == turn and (d / old["raw"]).exists(): return old, False
    keep = round(secs * FPS); lap = LAP if prev else round(lead * FPS); frames = lap + keep + 1; asked = token if redo else old.get("redo", "")
    if m["maker"]:
        t = time.time(); own(m, name, secs, prompt, still, zlib.crc32(name.encode()) % 1000000 + turn, d / f"{name}.raw.mp4")
        out = {"name": name, "start": start, "secs": secs, "skip": 0, "keep": keep, "key": key, "turn": turn, "redo": asked, "raw": f"{name}.raw.mp4", "tail": [],
               "took": round(time.time() - t), "made": time.time()}
        lib.write_json(note, out); return out, True
    assert keep % 8 == 0 and lap % 8 == 0 and frames <= 305, (name, secs, lead)
    fm = m.get("files") or models()
    g = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": fm["unet"], "weight_dtype": "default"}},
        "vvae": {"class_type": "VAELoader", "inputs": {"vae_name": fm["vvae"]}},
        "avae": {"class_type": "VAELoader", "inputs": {"vae_name": fm["avae"]}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": fm["clip"], "type": "ltxv", "device": "default"}},
        "up": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": fm["up"]}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": L("clip")}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": L("clip")}},
        "cond": {"class_type": "LTXVConditioning", "inputs": {"frame_rate": FPS, "positive": L("pos"), "negative": L("neg")}},
        "euler": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "empty": {"class_type": "EmptyLTXVLatentVideo", "inputs": {"width": W // 2, "height": H // 2, "length": frames, "batch_size": 1}},
        "n1": {"class_type": "RandomNoise", "inputs": {"noise_seed": zlib.crc32(name.encode()) % 1000000 + turn}},
        "s1": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"}},
        "n2": {"class_type": "RandomNoise", "inputs": {"noise_seed": 42}},
        "s2": {"class_type": "ManualSigmas", "inputs": {"sigmas": "0.85, 0.7250, 0.4219, 0.0"}}}
    if mute:                                                       # no song for the model, so nobody's lips follow the voice; the sound it makes is thrown away
        g["a4"] = {"class_type": "LTXVEmptyLatentAudio", "inputs": {"frames_number": frames, "frame_rate": FPS, "batch_size": 1, "audio_vae": L("avae")}}
    else:                                                          # this stretch of the song, given whole and kept as it is
        wav = d / f"{name}.wav"; ff("-ss", f"{start - lap / FPS:.4f}", "-t", f"{frames / FPS:.4f}", "-i", song, "-ar", 48000, "-ac", 2, wav)
        g["a1"] = {"class_type": "LoadAudio", "inputs": {"audio": comfy.upload(wav, f"mvm_{tag}.wav", "audio/wav")}}
        g["a2"] = {"class_type": "LTXVAudioVAEEncode", "inputs": {"audio": L("a1"), "audio_vae": L("avae")}}
        g["a3"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": W, "height": H}}
        g["a4"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": L("a2"), "mask": L("a3")}}
        wav.unlink()
    sample = lambda n, guide, lat, noise, sig: (
        g.update({f"av{n}": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": lat, "audio_latent": L("a4")}},
                  f"k{n}": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": L(noise), "guider": L(guide), "sampler": L("euler"), "sigmas": L(sig), "latent_image": L(f"av{n}")}},
                  f"sep{n}": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": L(f"k{n}")}}}))
    guider = lambda cond: {"class_type": "LTXVDualCFGGuider", "inputs": {"video_cfg": 1.0, "audio_cfg": 1.0, "model": L("unet"), "positive": L(cond), "negative": L(cond, 1)}}
    upsample = lambda src: {"class_type": "LTXVLatentUpsampler", "inputs": {"samples": src, "upscale_model": L("up"), "vae": L("vvae")}}
    if prev:                                                       # carry on: the tail of the stretch before is the head of this one, in both passes
        tail = [d / f for f in before.get("tail") or []]
        if len(tail) != LAP + 1 or not all(f.exists() for f in tail): raise lib.Wrong(f"The last frames of '{prev}' are gone, so '{name}' cannot carry on from it. Film that shot again.")
        for i, f in enumerate(tail):
            g[f"t{i}"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(f, f"mvm_{sp['slug']}_{f.name}", "image/png")}}
            if i: g[f"b{i}"] = {"class_type": "ImageBatch", "inputs": {"image1": L(f"b{i - 1}") if i > 1 else L("t0"), "image2": L(f"t{i}")}}
        guide = lambda lat: {"class_type": "LTXVAddGuide", "inputs": {"positive": L("cond"), "negative": L("cond", 1), "vae": L("vvae"), "latent": lat, "image": L(f"b{LAP}"), "frame_idx": 0, "strength": 1.0}}
        crop = lambda n: {"class_type": "LTXVCropGuides", "inputs": {"positive": L(f"g{n}"), "negative": L(f"g{n}", 1), "latent": L(f"sep{n}")}}
        g["g1"], g["guide1"] = guide(L("empty")), guider("g1"); sample(1, "guide1", L("g1", 2), "n1", "s1"); g["c1"] = crop(1)
        g["x2"] = upsample(L("c1", 2))
        g["g2"], g["guide2"] = guide(L("x2")), guider("g2"); sample(2, "guide2", L("g2", 2), "n2", "s2"); g["c2"] = crop(2)
        final = L("c2", 2)
    else:                                                          # from the still
        g["img"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(still, f"mvm_{tag}.png", "image/png")}}
        g["fit"] = {"class_type": "ResizeImageMaskNode", "inputs": {"resize_type": "scale dimensions", "resize_type.width": W, "resize_type.height": H,
                                                                    "resize_type.crop": "center", "scale_method": "lanczos", "input": L("img")}}
        g["pre"] = {"class_type": "LTXVPreprocess", "inputs": {"img_compression": 18, "image": L("fit")}}
        place = lambda lat, strength: {"class_type": "LTXVImgToVideoInplace", "inputs": {"vae": L("vvae"), "image": L("pre"), "latent": lat, "strength": strength, "bypass": False}}
        g["guide"] = guider("cond")
        g["in1"] = place(L("empty"), 0.7); sample(1, "guide", L("in1"), "n1", "s1")
        g["x2"] = upsample(L("sep1"))
        g["in2"] = place(L("x2"), 1.0); sample(2, "guide", L("in2"), "n2", "s2")
        final = L("sep2")
    g["dec"] = {"class_type": "VAEDecodeTiled", "inputs": {"tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 16, "samples": final, "vae": L("vvae")}}
    g["vid"] = {"class_type": "CreateVideo", "inputs": {"fps": FPS, "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none", "images": L("dec")}}
    g["save"] = {"class_type": "SaveVideo", "inputs": {"filename_prefix": f"video/mvm_{tag}", "format": "auto", "format.codec": "auto", "codec": "auto", "video": L("vid")}}
    g["tail"] = {"class_type": "ImageFromBatch", "inputs": {"image": L("dec"), "batch_index": frames - (LAP + 1), "length": LAP + 1}}   # its last 9 frames, kept exactly, for the stretch after
    g["tailsave"] = {"class_type": "SaveImage", "inputs": {"images": L("tail"), "filename_prefix": f"mvm_tail/{tag}"}}
    t = time.time(); files = comfy.run(g, video=True)
    out = {"name": name, "start": start, "secs": secs, "skip": lap, "keep": keep, "key": key, "turn": turn, "redo": asked, "raw": f"{name}.raw.mp4", "tail": []}
    for i, f in enumerate(sorted((f for f in files if f["filename"].endswith(".png")), key=lambda f: f["filename"])):      # kept here, not in ComfyUI's output folder: that one may be cleared, or on another computer
        comfy.fetch(f, d / f"{name}.tail{i}.png"); out["tail"].append(f"{name}.tail{i}.png")
    comfy.fetch(next(f for f in files if f["filename"].endswith((".mp4", ".webm"))), d / out["raw"])
    out.update(took=round(time.time() - t), made=time.time()); lib.write_json(note, out)
    return out, True


def join(d, names, out):
    """One continuous picture from the stretches named ([(name, played backwards)]), no sound. Returns its length in frames."""
    parts, total = [], 0
    for n, back in names:
        f = json.loads((d / f"{n}.json").read_text()); part = d / f"{n}.part{'.r' if back else ''}.mp4"
        if not part.exists() or part.stat().st_mtime < (d / f["raw"]).stat().st_mtime:
            tmp = part.with_name(f".{part.name}.making.mp4")             # a Stop mid-encode must not leave a short part that looks whole
            ff("-i", d / f["raw"], "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},tpad=stop_mode=clone:stop={f['keep']},"      # any maker's clip: this rate, this size, long enough
               f"trim=start_frame={f['skip']}:end_frame={f['skip'] + f['keep']},setpts=PTS-STARTPTS" + (",reverse" if back else ""),
               "-an", "-c:v", "libx264", "-crf", 12, "-preset", "medium", "-pix_fmt", "yuv420p", "-r", FPS, tmp)
            lib.replace(tmp, part)
        parts.append(part); total += f["keep"]
    lst = out.with_suffix(".txt"); lst.write_text("".join("file '" + p.absolute().as_posix().replace("'", "'\\''") + "'\n" for p in parts), encoding="utf-8")
    ff("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", out)
    return total


def video(sp, p, song, picks, again=(), log=print, m=BUILT_IN, tick=None, token=""):
    """Make every stretch of the plan that is not made yet, then the finished video. Returns its path.
    tick(done, of) is called as each stretch is there."""
    d, order = sp["work"] / "shots", []; of = sum(len(t["stretches"]) for t in p["takes"]) + len(p["over"]); done = 0
    for t in p["takes"]:
        prev, x, still = None, t["start"], stills.path(sp, t["still"], picks, t["alt"])
        for s in t["stretches"]:
            f, new = stretch(sp, s["name"], song, x, s["secs"], s["prompt"], still=None if prev else still, prev=prev, mute=t["mute"],
                             lead=0.0 if prev else t["lead"], again=bool({s["name"], t["name"], t["shot"]} & set(again)), m=m, token=token)
            if new: log(f"  {s['name']}: {x:.2f} +{s['secs']:.2f} s, took {f['took']} s")
            order.append((s["name"], t["reverse"])); prev = s["name"]; x += s["secs"]; done += 1
            if tick: tick(done, of)
    for o in p["over"]:
        f, new = stretch(sp, o["name"], song, o["start"], o["secs"], o["prompt"], still=stills.path(sp, o["still"], picks), mute=o["mute"], again=o["name"] in again, m=m, token=token)
        if new: log(f"  {o['name']}: over {o['start']:.2f} +{o['secs']:.2f} s, took {f['took']} s")
        done += 1
        if tick: tick(done, of)
    frames = join(d, order, d / "_base.mp4"); dur = frames / FPS
    cmd, chain, last = ["-i", d / "_base.mp4"], [], "0:v"
    for k, o in enumerate(p["over"]):
        join(d, [(o["name"], False)], d / f"_over_{o['name']}.mp4"); cmd += ["-i", d / f"_over_{o['name']}.mp4"]
        a = o["start"] - 1 / 48                                    # half a frame early, so the frame at `start` is the cutaway's first and never the take beneath
        chain.append(f"[{k + 1}:v]tpad=stop_mode=clone:stop=2,setpts=PTS-STARTPTS+{a:.6f}/TB[o{k}];[{last}][o{k}]overlay=enable='between(t,{a:.6f},{a + o['secs']:.6f})':eof_action=pass[b{k}]")
        last = f"b{k}"
    chain.append(f"[{last}]fade=t=in:st=0:d=1.0,fade=t=out:st={dur - 2.5:.3f}:d=2.5[v];[{len(p['over']) + 1}:a]apad,atrim=0:{dur:.3f},afade=t=out:st={dur - 2.5:.3f}:d=2.5[a]")
    out = sp["dir"] / f"{sp['slug']}.mp4"; tmp = out.with_name(f".{sp['slug']}.making.mp4")
    ff(*cmd, "-i", song, "-filter_complex", ";".join(chain), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", 16, "-preset", "slow", "-pix_fmt", "yuv420p",
       "-r", FPS, "-c:a", "aac", "-b:a", "320k", tmp)
    out = lib.publish(tmp, out)                                     # the video before this one stays whole until the new one is
    lib.write_json(sp["dir"] / "made_plan.json", {k: p.get(k) for k in ("takes", "over", "end")})      # the timing this video was made with, for the page's clips
    log(f"video: {dur:.2f} s, {len(order)} stretches in {len(p['takes'])} takes, {len(p['over'])} laid over")
    return out
