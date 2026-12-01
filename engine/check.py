"""check.py: look over a finished video with numbers, since frames are slow to read by eye.

 - the frame-to-frame step at every carried-on join against the take's own motion (a join should be invisible);
 - large steps that are not at a planned boundary (the model cut inside a shot, or something moved fast);
 - how large her face is at the start of a take and later in it (faces.py, in the plugin's env): a take that only
   stands and sings creeps in until her face is someone else's, and the join checks never see that;
 - contact sheets with the time on every frame, of the whole video and of one take, for whoever directs to look at.

None of this sees a third leg between two sampled frames. A person watches the video before it is posted."""
import io, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

from . import lib

CREEP = 2.0                    # her face this many times taller than at the take's start: the camera moved in (measured on "Stuck in Love": the takes a person let pass reach 1.8)


def frame(video, sec, w, h):
    png = subprocess.run([lib.tool("ffmpeg"), "-v", "error", "-ss", f"{max(sec, 0):.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "image2pipe", "-vcodec", "png", "-"],
                         capture_output=True, **lib.QUIET).stdout
    return Image.open(io.BytesIO(png)) if png else Image.new("RGB", (w, h), "black")


def grid(video, times, cols, tw=480):
    """Frames at `times` on one sheet, the time written on each. Returns the picture."""
    th = int(tw * 1088 / 1920); rows = -(-len(times) // cols); sheet = Image.new("RGB", (cols * tw, rows * (th + 22)), "black"); d = ImageDraw.Draw(sheet)
    for j, sec in enumerate(times):
        x, y = (j % cols) * tw, (j // cols) * (th + 22); sheet.paste(frame(video, sec, tw, th), (x, y + 22)); d.text((x + 4, y + 4), f"{int(sec // 60)}:{sec % 60:04.1f}", fill="white")
    return sheet


def moments(start, secs, n=8, avoid=()):
    """n moments of a take from its first to its last, none under a cutaway laid over it ([(from, to)]): a judge shown
    the cutaway's gulls says the woman vanished."""
    clear = lambda t: not any(a - 0.1 <= t <= b + 0.1 for a, b in avoid)
    grid_ = [start + 0.15 + (secs - 0.3) * k / (4 * n - 1) for k in range(4 * n)]
    ok = [t for t in grid_ if clear(t)] or grid_
    return [ok[round(k * (len(ok) - 1) / (n - 1))] for k in range(n)] if len(ok) >= n else ok


def covers(p):
    """The stretches of the song a cutaway lies over: [(from, to)]."""
    return [(o["start"], o["start"] + o["secs"]) for o in (p or {}).get("over") or []]


def take_sheet(video, start, secs, n=8, avoid=()):
    """One take as n frames from its first moment to its last, JPEG bytes: what a judge or a director looks at."""
    times = moments(start, secs, n, avoid); buf = io.BytesIO()
    grid(video, times, 4).save(buf, "JPEG", quality=85); return buf.getvalue()


def spans(sp, p):
    """Every take and cutaway on the clock: [{'name', 'shot', 'start', 'secs', 'who'}]."""
    who = {s["name"]: bool(s["who"]) for s in sp["shots"]}
    out = [{"name": t["name"], "shot": t["shot"], "start": t["start"], "secs": round(sum(s["secs"] for s in t["stretches"]), 3), "who": who.get(t["shot"], False)} for t in p["takes"]]
    return out + [{"name": o["name"], "shot": o["name"], "start": o["start"], "secs": o["secs"], "who": who.get(o["name"], False), "over": True} for o in p["over"]]


def faces(video, takes):
    """{take: [her face's height as a share of the frame at five moments, None where no face is found]} from the
    plugin's env (OpenCV lives there). None when it cannot be measured, with the reason as the second value."""
    py = lib.env_python()
    if not py: return None, "the plugin's environment is not built"
    ask = [[t["name"], t["start"], t["secs"]] for t in takes]
    r = subprocess.run([str(py), str(Path(__file__).with_name("faces.py")), str(video), json.dumps(ask)], capture_output=True, text=True, encoding="utf-8", errors="replace", **lib.QUIET)
    try: return json.loads(r.stdout), ""
    except ValueError: return None, " ".join((r.stderr or "no answer").split())[-200:]


def look(sp, p, video, log=print):
    """Returns {'lines': the findings as text, 'flags': {shot: [what to look at]}} and writes sheets/video_<n>.jpg."""
    w, h = 160, 90
    raw = subprocess.run([lib.tool("ffmpeg"), "-v", "error", "-i", str(video), "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, **lib.QUIET).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32); step = np.abs(f[1:] - f[:-1]).mean(axis=(1, 2)); dur = len(f) / 24
    at = lambda sec: int(round(sec * 24)); joins, cuts, flags = [], [], {}
    all_ = spans(sp, p); base = [t for t in all_ if not t.get("over")]
    shot_at = lambda sec: next((t["shot"] for t in reversed(base) if t["start"] <= sec + 0.01), base[0]["shot"])
    flag = lambda shot, text: (flags.setdefault(shot, []).append(text), out.append(f"LOOK: {shot}: {text}"))
    for t in p["takes"]:
        x = t["start"]
        for i, s in enumerate(t["stretches"]):
            (joins if i else cuts).append((s["name"], x, t["shot"])); x += s["secs"]
    overs = [(o["name"], o["start"], o["start"] + o["secs"]) for o in p["over"]]
    out = [f"{len(f)} frames, {dur:.2f} s"]
    for n, sec, shot in joins:
        k = at(sec); loc = step[max(0, k - 49):k - 1]
        if len(loc) and step[k - 1] > 3 * max(np.percentile(loc, 90), 1.0) and not any(a <= sec <= b for _, a, b in overs):
            flag(shot, f"the join at {sec:.2f} s shows (step {step[k - 1]:.1f}, the take's own motion {np.percentile(loc, 90):.1f})")
    edges = [s for _, s, _ in joins + cuts] + [a for _, a, _ in overs] + [b for _, _, b in overs]
    known = {at(s) - 1 + d for s in edges for d in (-1, 0, 1)}                # a boundary may land a frame either side of where it was planned
    for i in range(len(step)):
        if i not in known and step[i] > 14 and 24 < i < len(step) - 72:
            sec = (i + 1) / 24; flag(shot_at(sec), f"a large step at {sec:.2f} s that is no planned boundary (a cut inside the shot, or fast motion)")
    people = [t for t in all_ if t["who"] and t["secs"] >= 4]; kinds = {x["name"]: x["kind"] for x in sp["shots"]}
    sizes, why = faces(video, people) if people else ({}, "")
    if sizes is None: out.append(f"the camera's creep was not measured: {why}")
    for t in people if sizes else ():
        got = sizes.get(t["name"]) or []
        first = next((v for v in got[:2] if v), None); most = max((v for v in got[2:] if v), default=None)
        if first and most and most / first >= CREEP:
            fix = "Cover its middle with a cutaway, or give her hands a job" if kinds.get(t["shot"]) == "close" else "Make the shot `close`, split it, or give her hands a job"
            flag(t["shot"], f"the camera moved in during the take at {t['start']:.1f} s: her face is {most / first:.1f} times larger by its end. {fix}")
    if not flags: out.append("no join shows, no stray cut, and the camera held where it was measured")
    times = list(np.arange(1.5, dur - 0.5, 3.0)); d = sp["work"] / "sheets"; d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("video_*.jpg"): lib.busy(old)                     # one a page is showing is written over below
    for s in range(0, len(times), 16): grid(video, times[s:s + 16], 4).save(d / f"video_{s // 16 + 1}.jpg", quality=88)      # 16 to a sheet: a model is handed it at 1536 px, and a face must still be a face
    for line in out: log("  " + line)
    return {"lines": out, "flags": flags}
