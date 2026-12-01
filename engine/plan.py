"""plan.py: from a shot list anchored to the lyrics, and the finished song's word times, to takes on the clock.

Whoever writes a video says where a shot begins in words ("Chorus", "Ten p.m.") because the song does not exist yet when
they write. Here the written lyrics are matched to what the recogniser heard, every shot gets a time, and the rules that
were learned by hand making the first six videos are applied:
 - every boundary sits on a grid of 8 frames (a third of a second), which is what the video model works in;
 - a take that starts from a still starts in the gap before the words, so her mouth is closed at the cut as in the still;
 - with no gap, the take is begun 2 s early out of sight (a "lead"), so she is already mid-word when the picture cuts to her;
 - a close-up held long creeps in until her face is someone else's, and no wording stops it: it is cut into short takes,
   each from a still, and the takes of one shot use the still's drafts in turn so the restart reads as a small change of angle;
 - a take longer than the model makes in one go is carried on stretch to stretch with no cut (see shoot.py).
What the video maker can do changes the plan (`caps`, from shoot.caps): one that cannot carry a take on gets takes no
longer than its own clip, each from a still; one that is not given the song gets no hidden lead.
All times inside are whole grid units (thirds of a second); the plan it returns is in seconds."""
import difflib, math, re, unicodedata
from . import spec
from .lib import Wrong

FPS, UNIT = 24, 8                                # frames a second; frames in one grid unit
MAXTAKE = {"close": 9.0, "medium": 20.0, "full": 24.0, "wide": 24.0, "scene": 36.0}   # seconds one take from a still may run
STRETCH = 36                                     # units the model makes in one go (12 s)
LEAD = 2.0
ROOM = 15                                        # units (5 s): where a shot with no room of its own begins, after the shot before
CAPS = {"lips": True, "carry": True, "clip": 12.0}      # the built-in video maker: given the song, carries a take on, 12 s in one go
CAMERA = "The camera is locked off and does not move or zoom; the framing stays the same from the first frame to the last. One continuous take with no cuts."
PRON = {"woman": ("She", "she", "Her", "her"), "man": ("He", "he", "His", "his")}
fold = lambda s: "".join(c for c in unicodedata.normalize("NFKD", str(s).lower()) if not unicodedata.combining(c))     # corazón = corazon, niño = nino
tok = lambda s: re.findall(r"[a-z0-9']+", fold(s).replace("\u2019", "'"))
down = lambda t: max(0, math.floor(t * 3 + 1e-6))
near = lambda t: max(0, round(t * 3))


def lines(lyrics):
    """(section names in order, the sung lines as [{'sec': name, 'text'}]). Sections that repeat are numbered: Chorus 1, Chorus 2."""
    marks, ls = [], []
    for raw in lyrics.splitlines():
        s = raw.strip(); m = re.fullmatch(r"\[(.+)\]", s)
        if m: marks.append(re.split(r"\s+[-\u2013\u2014]|\s*[:,(]", m.group(1))[0].strip().title())
        elif s:
            if not marks: marks.append("Song")
            ls.append({"sec": len(marks) - 1, "text": s})
    names, n = [], {}
    for m in marks:
        if marks.count(m) > 1 and not re.search(r"\d$", m): n[m] = n.get(m, 0) + 1; names.append(f"{m} {n[m]}")
        else: names.append(m)
    for l in ls: l["sec"] = names[l["sec"]]
    return names, ls


def heard_lists(heard):
    """What the recogniser heard, as one list of [word, start, end] per language it listened in. A words file is either
    the plain list (English) or {"langs": [...], "<lang>": [...]}."""
    if isinstance(heard, dict): return [heard.get(l) or [] for l in heard.get("langs") or [] if isinstance(heard.get(l), list)]
    return [heard or []]


def align(ls, heard, dur):
    """Give every written word a time from what the recogniser heard ([[word, start, end]]), and every line a start and an end.
    Returns (the words as [{'w', 'line', 't', 'end'}], the share of written words that were heard). A word that was not
    heard is placed from its neighbours in the same line; a whole line that was not heard is spread between the lines around it."""
    want = [(w, i) for i, l in enumerate(ls) for w in tok(l["text"])]
    if not want: raise Wrong("song.lyrics has no words to sing")
    t, e = [None] * len(want), [None] * len(want)
    for n, one in enumerate(heard_lists(heard)):                      # a song in two languages is heard once in each; each fills what the other missed
        got = [(x, a, b) for w, a, b in one for x in tok(w)]; found = []
        for blk in difflib.SequenceMatcher(None, [w for w, _ in want], [g[0] for g in got], autojunk=False).get_matching_blocks():
            found += [(blk.a + k, got[blk.b + k][1], got[blk.b + k][2]) for k in range(blk.size) if t[blk.a + k] is None]
        had = [i for i, v in enumerate(t) if v is not None]
        for i, a, b in found:                                         # a later language may only fill a gap, between the times on either side of it
            lo = max((t[k] for k in had if k < i), default=0.0); hi = min((t[k] for k in had if k > i), default=dur)
            if n == 0 or lo <= a <= hi: t[i], e[i] = a, b
    known = [i for i, v in enumerate(t) if v is not None]
    if len(known) < max(3, len(want) // 5): raise Wrong(f"only {len(known)} of the {len(want)} written words can be heard in the song, too few to time the shots by")
    for i, (_, li) in enumerate(want):
        if t[i] is not None: continue
        same = [k for k in known if want[k][1] == li]
        if same:
            k = min(same, key=lambda k: abs(k - i)); t[i] = t[k] - 0.35 * (k - i) if i < k else e[k] + 0.35 * (i - k - 1)
        else:
            lo = max((k for k in known if k < i), default=None); hi = min((k for k in known if k > i), default=None)
            a, first = (e[lo], lo + 1) if lo is not None else (0.0, 0); b, last = (t[hi], hi - 1) if hi is not None else (dur, len(want) - 1)
            t[i] = a + (b - a) * (i - first + 0.5) / (last - first + 1)
        e[i] = t[i] + 0.3
    for i in range(len(want)):
        t[i] = min(dur, max(t[i], t[i - 1] + 0.05 if i else 0.0)); e[i] = max(e[i], t[i])
    words = [{"w": w, "line": li, "t": t[i], "end": e[i]} for i, (w, li) in enumerate(want)]
    last = 0.0
    for i, l in enumerate(ls):
        mine = [w for w in words if w["line"] == i]
        l["start"], l["end"] = (round(mine[0]["t"], 2), round(mine[-1]["end"], 2)) if mine else (last, last); last = l["end"]
    return words, len(known) / len(want)


def sections(names, ls, dur):
    """{name: (start, end, has words)}. A section with no words runs from the last word before it to the first after it."""
    out, last = {}, 0.0
    for i, n in enumerate(names):
        mine = [l for l in ls if l["sec"] == n]
        if mine: out[n] = (mine[0]["start"], mine[-1]["end"], True); last = mine[-1]["end"]
        else: out[n] = (last, next((l["start"] for l in ls if names.index(l["sec"]) > i), dur), False)
    return out


def when(on, names, secs, words, after, used):
    """Where a shot's 'at:' falls: (seconds, 'time' | 'words' | 'quiet'). A section name without a number means the next
    one of that kind that no earlier shot took."""
    if on is None:                                                   # no 'at:': the next section nobody took, if there is one after the shot before
        n = next((n for n in names if n not in used and secs[n][0] >= after + 2 - 0.01), None)
        if n is None: return None, "next"
        used.add(n); return secs[n][0], "words" if secs[n][2] else "quiet"
    t = spec.seconds(on)
    if t is not None: return t, "time"
    key = " ".join(str(on).lower().split())
    for n in names:
        if key == n.lower() or (key == re.sub(r"\s*\d+$", "", n).lower() and n not in used and secs[n][0] >= after - 0.01):
            used.add(n); return secs[n][0], "words" if secs[n][2] else "quiet"
    want, seq = tok(str(on)), [w["w"] for w in words]
    for i in range(len(seq) - len(want) + 1):
        if want and seq[i:i + len(want)] == want and words[i]["t"] >= after - 0.01: return words[i]["t"], "words"
    raise Wrong(f"at: '{on}' is neither a section ({', '.join(names)}), nor words found in the lyrics after {after:.0f} s, nor a time")


def cut(t, words):
    """Where the picture cuts for words that begin at t: (grid unit, seconds of hidden lead)."""
    prev = max((w["end"] for w in words if w["t"] < t - 0.01), default=0.0); c = down(t - 0.15)
    if prev <= 0.0 or c / 3 >= prev + 0.1: return c, 0.0
    c = near(t - 0.1)
    return c, LEAD if c / 3 >= LEAD else 0.0


def split(a, b, most, lead, words, sings, hidden=True):
    """One shot's span as takes that each start from a still and run `most` seconds at the longest: [(unit, lead)]."""
    n = math.ceil((b - a) / 3 / most - 1e-6); out = [(a, lead)]; least = min(8, max(3, int(most * 3 // 2)))      # no take shorter than 2.7 s, or half of a short maker's clip
    for k in range(1, n):
        ideal, best = a + (b - a) * k / n, None
        for w in words if sings else ():
            if abs(w["t"] * 3 - ideal) <= min(9, least):            # a gap between phrases within 3 s of where the take should end (less for a short maker's clip)
                c, ld = cut(w["t"], words)
                if not ld and c - out[-1][0] <= most * 3 + 1e-6 and (best is None or abs(c - ideal) < abs(best - ideal)): best = c
        c = round(ideal)
        c, ld = (best, 0.0) if best is not None else (c, LEAD if sings and hidden and c / 3 >= LEAD and any(abs(w["t"] - c / 3) < 1.0 for w in words) else 0.0)
        if c - out[-1][0] >= least and b - c >= least: out.append((c, ld))
    return out


def stretches(n, lead, most=STRETCH):
    """A take of n units as stretches the model makes in one go: `most` units at most (12 s, less on a smaller card),
    and the first shorter when it carries a lead."""
    first, m = min(most, (304 - round(lead * FPS)) // UNIT), 1
    while first + (m - 1) * most < n: m += 1
    head = min(first, math.ceil(n / m)); rest = n - head
    return [head] + [rest // (m - 1) + (1 if i < rest % (m - 1) else 0) for i in range(m - 1)]


def say(sp, s, ls, a, b, carried, sings):
    """The words given to the video model for one stretch, a to b seconds of the song."""
    table = {**{k: f"{c['who']} ({c['look']})" for k, c in sp["cast"].items()}, **sp["places"]}
    fill = lambda x: spec.HOLE.sub(lambda m: table[m.group(1)], x)
    view, act, cam = fill(s["frame"]), fill(s["action"]), s["camera"] or CAMERA
    if view[-1] not in ".!?": view += "."
    genre = ", ".join(sp["song"]["style"].split(", ")[:5])
    if not s["who"]: return f"{view} {act} {cam} Audio: {genre}."
    She, she, Her, her = PRON.get(sp["cast"][s["who"][0]]["noun"], PRON["woman"])
    if not sings: return f"{view} {act} Nobody sings or speaks: {her} lips stay closed the whole time. {cam} Audio: {genre}, no singing."
    got = [l for l in ls if a - (2.0 if carried else 0.6) <= l["start"] < b - 0.5]
    if not got: return f"{view} {Her} lips are closed; {she} moves gently with the music. {cam} Audio: {genre}."
    said = " ".join(l["text"] if l["text"][-1] in ".,!?;:" else l["text"] + "." for l in got)
    out = view + (f" At first {her} lips are closed." if not carried and got[0]["start"] - a > 3.0 else "")
    out += f' {s["singer"] or She} {sp["song"]["delivery"]}, the words clear, {her} lips and jaw moving with every syllable: "{said}" {act}'
    if b - got[-1]["end"] > 3.5: out += f" After the last word {she} closes {her} lips and smiles."
    return f"{out} {cam} Audio: a voice singing, {genre}."


def build(sp, heard, dur, caps=None):
    """The whole plan: {'end', 'heard', 'lines', 'takes': [...], 'over': [...]}, every time in seconds."""
    caps = {**CAPS, **(caps or {})}
    names, ls = lines(sp["song"]["lyrics"]); words, share = align(ls, heard, dur); secs = sections(names, ls, dur); end = down(dur)
    base, over, used, after, moved = [], [], set(), -2.0, []
    for s in sp["shots"]:
        pool = set() if s["cutaway"] else used
        try: t, how = when(s["at"], names, secs, words, after, pool)
        except Wrong:                                                # an 'at:' found nowhere: placed as if it had none, and said
            t, how = when(None, names, secs, words, after, pool); moved.append({"shot": s["name"], "lost": str(s["at"])})
        if t is None: t = base[-1][1] / 3 + ROOM / 3 if base else 0.0      # no section left: 5 s after the shot before
        if s["cutaway"]: over.append((s, near(t))); continue
        after = max(after, t)
        c, lead = (0, 0.0) if not base else cut(t, words) if how == "words" else (near(t + (0.3 if how == "quiet" else 0.0)), 0.0)
        if not caps["lips"]: lead = 0.0
        if base and c - base[-1][1] < 6:                             # no room of its own: it begins 5 s after the shot before
            moved.append({"shot": s["name"], "wanted": round(c / 3, 2), "at": round((base[-1][1] + ROOM) / 3, 2), "after": base[-1][0]["name"]})
            c, lead = base[-1][1] + ROOM, 0.0
        if end - c < 6:                                              # past the song's end: left out, and said
            if base: moved.append({"shot": s["name"], "dropped": round(c / 3, 2)}); continue
            raise Wrong(f"shot '{s['name']}' begins at {c / 3:.1f} s, too near the song's end ({dur:.1f} s)")
        base.append((s, c, lead)); after = max(after, c / 3)             # a shot moved later moves where the next one is looked for
    takes = []
    for (s, a, lead), b in zip(base, [x[1] for x in base[1:]] + [end]):
        mute = s["mute"] if s["mute"] is not None else bool(s["who"]) and not [l for l in ls if a / 3 - 0.6 <= l["start"] < b / 3 - 0.5]
        sings = bool(s["who"]) and not mute; most = s.get("hold") or MAXTAKE[s["kind"]]
        if not caps["carry"]: most = min(most, caps["clip"])
        parts = split(a, b, most, lead if sings else 0.0, words, sings, caps["lips"])
        for k, ((x, ld), y) in enumerate(zip(parts, [p[0] for p in parts[1:]] + [b])):
            name, t, st = s["name"] if len(parts) == 1 else f"{s['name']}_{'abcdefghijklmnop'[k]}", x / 3, []
            lens = stretches(y - x, ld, min(STRETCH, int(caps["clip"] * 3 + 1e-6))) if caps["carry"] else [y - x]
            for i, n in enumerate(lens):
                st.append({"name": name if len(lens) == 1 else f"{name}_{i + 1}", "secs": round(n / 3, 6),
                           "prompt": say(sp, s, ls, t - (ld if i == 0 else 0.0), t + n / 3, i > 0, sings)}); t += n / 3
            takes.append({"name": name, "shot": s["name"], "start": round(x / 3, 6), "still": s["still"] or s["name"], "alt": k, "lead": ld,
                          "mute": bool(mute), "reverse": s["reverse"], "stretches": st})
    laid = []
    for s, c in over:
        n = near(min(s["cutaway"], caps["clip"]))                     # a cutaway is filmed in one go
        if c + n > end: moved.append({"shot": s["name"], "dropped": round(c / 3, 2)}); continue      # runs past the song's end: left out, and said
        sings = bool(s["who"]) and s["mute"] is not True and bool([l for l in ls if c / 3 - 0.6 <= l["start"] < (c + n) / 3 - 0.5])
        laid.append({"name": s["name"], "start": round(c / 3, 6), "secs": round(n / 3, 6), "still": s["still"] or s["name"], "alt": 0,
                     "mute": bool(s["who"]) and not sings, "prompt": say(sp, s, ls, c / 3, (c + n) / 3, False, sings)})
    return {"end": round(end / 3, 6), "heard": round(share, 3), "lines": ls, "takes": takes, "over": laid, "moved": moved}


def moved_words(m):
    """One shot the plan had to place by itself, in words."""
    if "lost" in m: return f"{m['shot']}: its at: '{m['lost']}' is no section, words of the lyrics or time, so it takes the next free section (or 5 s after the shot before)"
    if "dropped" in m: return f"{m['shot']}: LEFT OUT, it would begin at {m['dropped']:.0f} s, past the song's end"
    return f"{m['shot']}: MOVED, it would begin at {m['wanted']:.0f} s with no room after '{m['after']}', so it begins at {m['at']:.0f} s"


def table(p):
    """The plan as lines a person can read."""
    out = []
    for t in p["takes"]:
        x = t["start"]
        for i, s in enumerate(t["stretches"]):
            note = "carried on" if i else f"from still {t['still']}" + (f" (draft {t['alt'] + 1} in turn)" if t["alt"] else "") + (f", {t['lead']:.0f} s lead" if t["lead"] else "") + (", mute" if t["mute"] else "")
            out.append(f"{x:7.2f}  {s['secs']:5.2f} s  {s['name']:<18} {note}"); x += s["secs"]
    for o in p["over"]: out.append(f"{o['start']:7.2f}  {o['secs']:5.2f} s  {o['name']:<18} laid over, from still {o['still']}")
    for m in p.get("moved") or []: out.append(moved_words(m))
    n = sum(len(t["stretches"]) for t in p["takes"])
    return "\n".join(out) + f"\n{p['end']:.2f} s of picture: {n} stretches in {len(p['takes'])} takes, {len(p['over'])} laid over; {100 * p['heard']:.0f}% of the written words heard"
