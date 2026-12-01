"""stills.py: the first frame of every take, drawn by Qwen-Image-2.1 through ComfyUI.

Each cast member first gets two cards in this video's wardrobe, a whole figure and a face, drawn from their reference
picture. Every still they appear in is then drawn from ONE of those cards (the figure for a full or wide shot, the face
for the rest), which keeps one face and one dress across a dozen framings. Never both: two pictures of one person make
the model draw two people side by side. What was learned and is kept here:
 - a still she sings from says "lips softly closed", so the take can start with her mouth as it is at the cut;
 - with her as a reference the model turns her to face the camera: a shot of someone from behind asks for `refs: false`;
 - several people in one picture get one card each and are told apart by "the woman from image 2".
Drafts are kept as stills/<name>-<n>.png. picks.json says which draft is used (the first unless told); the others take
turns when a shot is cut into several takes."""
import hashlib, io, json, zlib
from pathlib import Path
from PIL import Image, ImageDraw
from . import comfy, lib, spec
from .comfy import L

BACKDROP = (205, 205, 208)
WANT = {"model": ("diffusion_models", ("qwen_image_2.1", "qwen-image-2.1"), ("turbo", "uc")), "clip": ("text_encoders", ("qwen3vl",), ("minimax", "32b")),
        "vae": ("vae", ("qwen_image_2.1_vae",), ())}
SIZE = {"wide": (1344, 736), "tall": (832, 1216)}


def match(key, listed):
    """The file of the role `key` among a folder's files `listed` (by name, in any subfolder), or None."""
    folder, has, hasnt = WANT[key]
    fit = [f for f in listed if any(h in f.lower() for h in has) and not any(n in f.lower() for n in hasnt)]
    return sorted(fit, key=len)[0] if fit else None


def files(listed=None):
    """The Qwen-Image-2.1 files ComfyUI has, found by name: a person's own copy under another name counts."""
    out = {}
    for key, (folder, has, hasnt) in WANT.items():
        out[key] = match(key, comfy.has(folder) if listed is None else listed(folder))
        if not out[key]: raise lib.Wrong(f"ComfyUI has no Qwen-Image-2.1 {key} in models/{folder} (a file named {has[0]}*): the Setup tab fetches it")
    return out


def maker():
    """Who draws the stills, and what it can do: {'maker', 'draw', 'slots' (reference pictures it takes), 'note'}.
    The built-in one is Qwen-Image-2.1. A person may name one of their own image workflows in the plugin's settings:
    it is run through the ComfyUI plugin, and takes as many reference pictures as it has room for."""
    name = str(lib.settings().get("stills_workflow") or "").strip()
    if not name: return {**files(), "maker": "", "draw": draw, "slots": 3, "note": ""}
    cfm = comfy.cf(); wname, path = cfm.pick(name); graph, meta = cfm.read(path)
    if cfm.kind(graph) != "image": raise lib.Wrong(f"The workflow '{wname}' picked for stills does not make a picture")
    slots = len(cfm.image_slots(graph, meta))
    note = ("" if slots >= 2 else "The stills workflow takes one reference picture: her figure card only." if slots == 1 else
            "The stills workflow takes no reference picture: she is drawn from words alone, and her face will differ from shot to shot.")
    return {"maker": f"own:{wname}", "key": f"own:{wname}:{hashlib.sha1(Path(path).read_bytes()).hexdigest()[:10]}", "path": str(path), "draw": own, "slots": slots, "note": note}


def own(f, prompt, seed, size, refs):
    """One picture from a person's own workflow, through the ComfyUI plugin's own path."""
    cfm = comfy.cf(); c, _ = comfy.client(); graph, meta = cfm.read(f["path"]); name = f["maker"][4:]
    pics = [flat(r) for r in refs[:f["slots"]]] or None
    try: run, _, _ = cfm.plan(c, graph, meta, name, prompt, seed, "landscape" if size[0] > size[1] else "portrait", None, pics)
    except cfm.ComfyError:                                         # a workflow with a shape of its own: taken as it comes
        run, _, _ = cfm.plan(c, graph, meta, name, prompt, seed, None, None, pics)
    got = [x for x in comfy.run(run) if x["kind"] == "image"]
    if not got: raise RuntimeError(f"The workflow '{name}' saved no picture")
    return comfy.fetch(got[0])


def flat(path):
    """A reference picture as PNG bytes; one with transparency is laid on a plain backdrop, which the model reads as 'no background'."""
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        img = img.convert("RGBA"); out = Image.new("RGB", img.size, BACKDROP); out.paste(img, mask=img.getchannel("A")); img = out
    buf = io.BytesIO(); img.convert("RGB").save(buf, format="PNG"); return buf.getvalue()


def draw(f, prompt, seed, size, refs):
    """One picture. `refs` are files the model sees as image 1, image 2 ..."""
    enc = {"prompt": prompt, "negative_prompt": "", "resolution": 1024 if refs else 0, "clip": L("clip"), "vae": L("vae")}
    g = {"unet": {"class_type": "UNETLoader", "inputs": {"unet_name": f["model"], "weight_dtype": "default"}},
         "cache": {"class_type": "QwenImage21Cache", "inputs": {"model": L("unet"), "device": "auto", "dtype": "default"}},
         "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": f["clip"], "type": "qwen_image", "device": "default"}},
         "vae": {"class_type": "VAELoader", "inputs": {"vae_name": f["vae"]}},
         "enc": {"class_type": "TextEncodeQwenImage21", "inputs": enc},
         "lat": {"class_type": "EmptyLatentImage", "inputs": {"width": size[0], "height": size[1], "batch_size": 1}},
         "ks": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 25, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0,
                                                      "model": L("cache"), "positive": L("enc"), "negative": L("enc", 1), "latent_image": L("lat")}},
         "dec": {"class_type": "VAEDecode", "inputs": {"samples": L("ks"), "vae": L("vae")}},
         "save": {"class_type": "SaveImage", "inputs": {"images": L("dec"), "filename_prefix": "mvmaker/still"}}}
    for i, r in enumerate(refs, 1):
        data = flat(r); g[f"img{i}"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(data, f"mvm_{hashlib.sha1(data).hexdigest()[:12]}.png", "image/png")}}
        enc[f"images.image_{i}"] = L(f"img{i}")
    return comfy.fetch(next(x for x in comfy.run(g) if x["kind"] == "image"))


def drafts(d, name):
    return sorted(d.glob(f"{name}-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))


def path(sp, name, picks, alt=0):
    """The draft a take starts from: the picked one, or with alt the next ones in turn."""
    all_ = drafts(sp["work"] / "stills", name)
    if not all_: raise RuntimeError(f"no still '{name}' yet: the stills have to be made first")
    first = min(max(int(picks.get(name, 1)), 1), len(all_)) - 1; order = [all_[first]] + [p for i, p in enumerate(all_) if i != first]
    return order[alt % len(order)]


def one(f, d, name, prompt, size, refs, n, again, log, token=""):
    """Make sure the still `name` has n drafts of this prompt and these references. Returns True if it drew.
    A name in `again` is drawn anew, once per `token` (the job's): a job taken up again after a restart does not redo it twice."""
    key = hashlib.sha1(json.dumps([prompt, size, [hashlib.sha1(Path(r).read_bytes()).hexdigest() for r in refs], f.get("key", f.get("maker", ""))]).encode()).hexdigest()
    note = d / f"{name}.json"; old = lib.read_json(note)
    redo = name in again and (not token or old.get("redo") != token)
    turn = old.get("turn", 0) + (1 if redo else 0); have = {int(p.stem.rsplit("-", 1)[1]) for p in drafts(d, name)}
    if old.get("key") != key or old.get("turn", 0) != turn:           # other words, another picture, or asked anew: every draft goes
        for p in drafts(d, name): lib.busy(p)
        have = set()
        lib.write_json(note, {"key": key, "turn": turn, "prompt": prompt, "redo": token if redo else old.get("redo", "")})      # said first, so a Stop half way still knows what was asked
    todo = [k for k in range(1, n + 1) if k not in have]
    if not todo: return False
    for k in todo:
        lib.write(d / f"{name}-{k}.png", f["draw"](f, prompt, zlib.crc32(name.encode()) % 100000 * 100 + turn * 10 + k, size, refs))
    log(f"  still {name}: {len(todo)} draft{'s' if len(todo) > 1 else ''}")
    return True


def make(sp, picks, again=(), log=print, token=""):
    """Draw every card and still that is missing or whose words changed. Names in `again` are drawn anew."""
    d = sp["work"] / "stills"; d.mkdir(parents=True, exist_ok=True); f = maker(); film = sp["film"]
    place = next(iter(sp["places"].values()), "a softly lit studio"); drew = False
    slots = f["slots"]; named = {w for s in sp["shots"] for w in s["who"]}
    for name, c in sp["cast"].items():
        if not c["card"] or not slots or name not in named: continue      # a card nobody's shot uses is never drawn                    # no room for a reference: a card would be drawn and never used
        who = f"The {c['noun']} from image 1, exactly the same face: {c['who']}, {c['look']}." if c["ref"] else f"{c['who'][0].upper()}{c['who'][1:]}, {c['look']}."
        drew |= one(f, d, f"cast_{name}_fig", f"{who} A full-body photo, head to toe, standing relaxed and facing the camera, in {place}. {film}.", SIZE["tall"], [c["ref"]] if c["ref"] else [], 2, again, log, token)
        if slots < 2: continue                                     # room for one picture: the figure card is the one
        ref = c["ref"] or path(sp, f"cast_{name}_fig", picks)
        drew |= one(f, d, f"cast_{name}_face", f"The {c['noun']} from image 1, exactly the same face: {c['who']}, {c['look']}. A close-up portrait from the shoulders up, facing the camera, lips softly closed, in {place}. {film}.",
                    SIZE["wide"], [ref], 2, again, log, token)
    for s in sp["shots"]:
        if s["still"]: continue
        seen = [w for w in s["who"] if sp["cast"][w]["card"] and s["refs"] and slots]; refs, table = [], dict(sp["places"])
        for w, c in sp["cast"].items():
            table[w] = f"{c['who']} ({c['look']})"
            if w in seen and len(seen) == 1 and slots >= 2:
                # ONE card per shot. Given both cards of one person, Qwen-Image-2.1 draws two of her side by side, or
                # two panels: measured 2026-11-30, the same shot from both cards 2 of 2 doubled, from either card alone
                # 0 of 4. The figure card carries the outfit head to toe; the face card the face at close range.
                card = "fig" if s["kind"] in ("full", "wide") else "face"
                refs = [path(sp, f"cast_{w}_{card}", picks)]
                table[w] = f"the {c['noun']} from image 1 (exactly the same face: {c['who']}, {c['look']})"
            elif w in seen and len(refs) < slots:
                refs.append(path(sp, f"cast_{w}_fig", picks)); table[w] = f"the {c['noun']} from image {len(refs)} (exactly the same face: {c['who']}, {c['look']})"
        prompt = spec.HOLE.sub(lambda m: table[m.group(1)], s["frame"]).rstrip(". ") + "."
        if len(s["who"]) == 1 and seen:                              # her two cards are two pictures of ONE person: said, or the model may draw one of her per picture
            n = sp["cast"][s["who"][0]]["noun"]; prompt += f" There is exactly one {n} in the picture, no second copy of her and no one else beside her."
        if s["who"] and "lips" not in prompt.lower(): prompt += " Lips softly closed."
        drew |= one(f, d, s["name"], f"{prompt} {film}.", SIZE["wide"], refs, sp["drafts"] or comfy.counts()[1], again, log, token)
    if drew or not (sp["work"] / "sheets" / "stills.jpg").exists(): sheet(sp, picks, log)


def sheet(sp, picks, log=print):
    """Every draft on one sheet, each with its name and number; the one in use is marked."""
    d, th, tiles = sp["work"] / "stills", 360, []
    for note in sorted(d.glob("*.json"), key=lambda p: (not p.stem.startswith("cast_"), p.stat().st_mtime)):
        all_ = drafts(d, note.stem); used = path(sp, note.stem, picks) if all_ else None
        for p in all_:
            im = Image.open(p).convert("RGB"); tiles.append((f"{note.stem} {p.stem.rsplit('-', 1)[1]}" + ("  (in use)" if p == used else ""), im.resize((int(im.width * th / im.height), th))))
    rows, row, w = [], [], 0
    for t in tiles:
        if w + t[1].width > 2700 and row: rows.append(row); row, w = [], 0
        row.append(t); w += t[1].width
    rows.append(row); out = Image.new("RGB", (max(sum(t[1].width for t in r) for r in rows), len(rows) * (th + 24)), "black"); dr = ImageDraw.Draw(out)
    for j, r in enumerate(rows):
        x = 0
        for label, im in r:
            out.paste(im, (x, j * (th + 24) + 24)); dr.text((x + 4, j * (th + 24) + 5), label, fill="white"); x += im.width
    (sp["work"] / "sheets").mkdir(exist_ok=True); out.save(sp["work"] / "sheets" / "stills.jpg", quality=88)
