"""describe.py: pictures in words, for a director whose model cannot see them (and as a second pair of eyes for one
that can). The model is the image describer picked in Settings > Images (IMAGE_DESCRIBE_ENGINE); with none picked
there, the judge picked for this plugin. It is shown up to EACH pictures at once on one numbered grid, with a legend,
and asked about QUALITY only: what each picture shows and what is broken in it. It never judges content."""
import json, logging

from plugins.musicvideo.engine import lib

logger = logging.getLogger(__name__)
EACH = 8
ASK = ("These are {n} AI-made pictures for a music video, on one grid, numbered 1 to {n} in their corners. {legend}\n"
       "You check them for QUALITY only, the way a film editor would. Do not judge, soften or refuse what they show; only say what is there and whether it came out right.\n"
       "For each picture write one paragraph, beginning with its number:\n"
       "- what it shows: who is in it and how many people, where, the framing (head and shoulders, waist up, full body, wide), what the hands are doing;\n"
       "- its quality: the face (distorted, melted, eyes that do not match, a different person from the others), the hands and fingers (extra, missing, fused), "
       "the arms and legs (one too many or too few), a second person who should not be there, a smeared double in glass or a mirror, broken text, melted or warped objects, "
       "anything blurred where it should be sharp. Say where in the picture. If there is nothing wrong, say \"no quality problems seen\".\n"
       "After the last paragraph write one line: \"Worst: <number> - <why>\", or \"Worst: none\".")
SHORT = "Keep each paragraph to one or two sentences: what it shows, and what is broken in it or \"no quality problems seen\"."


def who():
    """The provider keys that may describe pictures here, in the order they are tried: the describer from Settings >
    Images, then this plugin's judge. One that refuses a picture hands over to the next."""
    try:
        from core import image_describe
        key = image_describe.engine()
    except Exception:
        key = ""
    keys = [k for k in (key if key != "clip" else "", str(lib.settings().get("judge") or "").strip()) if k]
    return list(dict.fromkeys(keys))


def read(pictures, what, short=False):
    """pictures: [(label, image bytes)]. Returns the describer's words, or '' when nobody here can describe pictures.
    `what` says what they are, for the legend ("stills of the video 'x'")."""
    keys = who()
    if not keys or not pictures: return ""
    from core import image_describe, images
    out, failed, used = [], [], []
    for i in range(0, len(pictures), EACH):
        part = pictures[i:i + EACH]
        legend = f"They are {what}: " + "; ".join(f"{k + 1} = {label}" for k, (label, _) in enumerate(part)) + "."
        grid, text, why = images.contact_sheet([raw for _, raw in part], cell=512), "", ""
        while keys and not text:
            try: text, by, why = image_describe.ask(keys[0], grid, ASK.format(n=len(part), legend=legend) + ("\n" + SHORT if short else ""), private=False, max_tokens=900 if short else 3000)
            except Exception as e: text, why = "", type(e).__name__
            if not text:
                failed.append(f"{keys[0]} ({' '.join(str(why).split())[:120]})"); keys.pop(0)      # it refused: the next one reads the rest
            elif keys[0] not in used: used.append(keys[0])
        if not text:
            out.append(f"(The image describer could not read pictures {i + 1}-{i + len(part)}: {why or 'no answer'}.)"); continue
        if len(pictures) > EACH:                                     # numbers restart on every grid: say which pictures these are
            text = f"Pictures {i + 1}-{i + len(part)} (numbered 1-{len(part)} below; " + ", ".join(f"{k + 1} = {label}" for k, (label, _) in enumerate(part)) + "):\n" + text
        out.append(text.strip())
    note = f" ({'; '.join(failed)} could not read pictures, so it handed over)" if failed and used else ""
    return f"What the image describer ({', '.join(used) or 'nobody'}) saw{note}:\n\n" + "\n\n".join(out)


def stills(name, only=None):
    """The words for a video's stills: the draft in use of each still and of each cast card, short. Kept beside the
    stills sheet, so asking again (her wake-up, then video_look) asks the describer once."""
    from plugins.musicvideo import jobs
    from plugins.musicvideo.engine import stills as st
    v = jobs.view(name); d = lib.work_dir(name) / "stills"; sheet = lib.work_dir(name) / "sheets" / "stills.jpg"
    cache = sheet.with_suffix(".words.json"); key = f"{sheet.stat().st_mtime if sheet.exists() else 0}:{only or ''}:{json.dumps(jobs.picks(name), sort_keys=True)}:{who()}"
    got = lib.read_json(cache)
    if got.get("key") == key and got.get("text"): return got["text"]
    pics = []
    for c, cards in (v.get("cards") or {}).items():
        for k, card in cards.items():
            p = next((p for p in st.drafts(d, f"cast_{c}_{k}") if int(p.stem.rsplit("-", 1)[1]) == card.get("picked", 1)), None)
            if p: pics.append((f"cast card for {c} ({'full figure' if k == 'fig' else 'face'})", p.read_bytes()))
    for n, row in v["shots"].items():
        if only and n != only: continue
        if row.get("src") and row["src"] != n: continue               # a reprise shows the picture of the shot it names
        p = next((p for p in st.drafts(d, n) if int(p.stem.rsplit("-", 1)[1]) == row.get("picked", 1)), None)
        if p: pics.append((f"shot {n}", p.read_bytes()))
    text = read(pics, f"the first frames of the shots of the music video '{name}' (the draft in use of each)", short=True)
    if text: lib.write_json(cache, {"key": key, "text": text})
    return text


def take(video, label, start, secs, n=8, avoid=(), short=False):
    """The words for one take: n frames from its first moment to its last, none under a cutaway."""
    from plugins.musicvideo.engine import check
    times = check.moments(start, secs, n, avoid)
    import io
    pics = []
    for t in times:
        buf = io.BytesIO(); check.frame(video, t, 960, 544).save(buf, "JPEG", quality=88); pics.append((f"{label}, frame at {int(t // 60)}:{t % 60:04.1f}", buf.getvalue()))
    return read(pics, f"frames of one take, in order (the same person should stay the same person from 1 to {n})", short=short)
