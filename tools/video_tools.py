"""Her tools for making music videos: the same videos, files and jobs the Apps page works on (jobs.py), so she and a
person can direct one together.

A job takes minutes to an hour, and a turn does not wait for it: video_make and video_redo start the job and return,
and the chat is told when it ends, with the sheets to look at."""
import logging

logger = logging.getLogger(__name__)

ENABLED = True
EMOJI = "🎬"
TOOL_CATEGORY = "media"
AVAILABLE_FUNCTIONS = ["video_guide", "video_read", "video_write", "video_shot", "video_make", "video_look", "video_pick", "video_redo", "video_note"]

_name = {"type": "string", "description": "The video's name, as video_read lists it."}
TOOLS = [
    {"type": "function", "is_local": True, "function": {
        "name": "video_guide",
        "description": "How to make a music video here: the format of a video's file, how to write good shots, and the rules. Read it before writing or changing a file.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "is_local": True, "function": {
        "name": "video_read",
        "description": "With no name: the list of music videos and where each stands. With a name: that video's file, what has been made of it, and what the checks and the judge flagged.",
        "parameters": {"type": "object", "properties": {"name": _name}, "required": []}}},
    {"type": "function", "is_local": True, "writes": True, "function": {
        "name": "video_write",
        "description": "Create a music video (give a title) or replace the file of one (give its name). The file is checked: what needs fixing is said back. Nothing is made until video_make.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "description": "An existing video to replace the file of. Leave out for a new one."},
            "title": {"type": "string", "description": "The title, for a new video."},
            "file": {"type": "string", "description": "The whole file, in the format video_guide gives."},
            "rev": {"type": "string", "description": "When replacing: the rev video_read gave. A file the person changed since is then not overwritten."}}, "required": ["file"]}}},
    {"type": "function", "is_local": True, "writes": True, "function": {
        "name": "video_shot",
        "description": "Change, add or remove ONE shot of a video without rewriting the whole file. Give only the fields to change; an empty value removes that field. A new shot name adds a shot (after the shot named in 'after', else at the end).",
        "parameters": {"type": "object", "properties": {
            "name": _name,
            "shot": {"type": "string", "description": "The shot's name."},
            "fields": {"type": "object", "description": "Fields to set, as in the guide: at, shot, frame, action, cutaway, still, hold, mute, singer, refs, reverse, camera. Comments in the file are not kept."},
            "after": {"type": "string", "description": "For a new shot: the shot it comes after."},
            "remove": {"type": "boolean", "description": "true: take the shot out."}}, "required": ["name", "shot"]}}},
    {"type": "function", "is_local": True, "writes": True, "function": {
        "name": "video_make",
        "description": "Start making a video. It runs in the background (stills a few minutes, a whole video up to an hour) and this chat is told when it ends. Only what changed since last time is made again.",
        "parameters": {"type": "object", "properties": {
            "name": _name,
            "upto": {"type": "string", "enum": ["song", "stills", "video"], "description": "How far to go. 'stills' stops for a look at the pictures before the slow part. Default 'video'."}},
            "required": ["name"]}}},
    {"type": "function", "is_local": True, "function": {
        "name": "video_look",
        "description": "Look at what was made, as pictures: 'stills' (every still and its drafts), 'video' (the whole video, a frame every 3 seconds), or a shot's name (8 frames of each of its takes; a take's name like chorus_a works too).",
        "parameters": {"type": "object", "properties": {"name": _name, "what": {"type": "string", "description": "'stills', 'video', or the name of a shot."}}, "required": ["name", "what"]}}},
    {"type": "function", "is_local": True, "writes": True, "function": {
        "name": "video_pick",
        "description": "Use another draft of a still (every still has drafts 1, 2 ...). The takes that start from it are filmed again at the next video_make.",
        "parameters": {"type": "object", "properties": {"name": _name, "still": {"type": "string", "description": "The shot whose still it is."},
                                                       "draft": {"type": "integer", "description": "Which draft to use."}}, "required": ["name", "still", "draft"]}}},
    {"type": "function", "is_local": True, "writes": True, "loop_warn_after": 4,
     "loop_warn_message": "Filming a shot again with the same words changes almost nothing. Change the shot in the file instead (make it close, split it, add a cutaway), or leave it for a person.",
     "function": {
        "name": "video_redo",
        "description": "Have shots made anew, in the background, even when nothing about them changed. 'still' draws their pictures again and stops at the stills, so you can look before filming. 'clip' films them again from the same pictures and puts the whole video together. Every job also makes whatever you changed in the file before starting it, so change the file first, then start ONE job (this, or video_make when nothing needs redoing).",
        "parameters": {"type": "object", "properties": {"name": _name, "shots": {"type": "array", "items": {"type": "string"}, "description": "The shots' names."},
                                                       "what": {"type": "string", "enum": ["still", "clip"], "description": "Default 'clip'."}}, "required": ["name", "shots"]}}},
    {"type": "function", "is_local": True, "writes": True, "function": {
        "name": "video_note",
        "description": "Leave your verdict on a shot for the person, shown on its row on the page: fine, or not and why in a few words. Only for a shot whose frames you have looked at and could see.",
        "parameters": {"type": "object", "properties": {"name": _name, "shot": {"type": "string"}, "ok": {"type": "boolean"},
                                                       "why": {"type": "string", "description": "A few words, when it is not fine."}}, "required": ["name", "shot", "ok"]}}},
]


def _private():
    try:
        from core.chat.function_manager import scope_private
        return bool(scope_private.get())
    except Exception:
        return True                                   # cannot tell: treat as private


def _chat():
    try:
        from core.chat.function_manager import tool_context
        return (tool_context.get() or {}).get("chat") or ""
    except Exception:
        return ""


def _later(chat):
    """What she is told about the end of a job she just started."""
    if chat: return "This chat is told when it ends, with pictures to look at. Do not wait for it and do not call again; say what you started and end your turn."
    return "Nobody is told when it ends (this turn has no chat to come back to): video_read shows where it stands. Do not wait for it; end your turn."


def _where(st, waiting):
    s = st.get("status") or "new"
    if s == "running": return f"being made now ({st.get('stage') or 'starting'}" + (f", {st.get('done')} of {st.get('total')}" if st.get("total") else "") + ")"
    if s == "queued": return f"waiting its turn ({waiting} ahead)" if waiting else "waiting its turn"
    if s == "failed": return f"failed: {st.get('error')}"
    if s == "done" and st.get("made"): return "made" + (", watched by a person" if st.get("watched") else ", not yet watched by a person")
    return {"new": "nothing made yet", "stopped": "stopped", "done": "partly made"}.get(s, s)


def execute(function_name, arguments, config=None, plugin_settings=None, credentials=None):
    from plugins.musicvideo import director, jobs, setup
    from plugins.musicvideo.engine import check, lib
    a = arguments or {}
    if _private():
        return "Music videos are not made or read from a private chat: their files live outside the chat.", False
    try:
        if function_name == "video_guide":
            return director.guide() + "\nYou may open the page beside this chat for the person with open_stage (app 'musicvideo').", True

        if function_name == "video_read":
            if not str(a.get("name") or "").strip():
                rows = jobs.listing(); miss = setup.missing_words("video")
                return ("\n".join(f"- {r['name']}: \"{r['title']}\", {_where(jobs.state(r['name']), None)}" for r in rows) or "There are no videos yet.") + (f"\n{miss}" if miss else ""), True
            v = jobs.view(a["name"]); st = v["state"]; out = [f"Video '{v['name']}': {_where(st, v['waiting'])}. rev {v['rev']}", "", "The file:", "```yaml", v["text"].rstrip(), "```"]
            if v["error"]: out += ["", v["error"]]
            if st.get("rev") and st["rev"] != v["rev"]: out.append("\nThe file has changed since the video was last made.")
            if v["song"]["takes"]: out.append("\nSong takes (share of the written words heard): " + ", ".join(f"{t['name']} {100 * t['heard']:.0f}%" + (" (in use)" if t["used"] else "") for t in v["song"]["takes"]))
            where = ""
            try:                                                     # where the shots sit on the song, once it is made
                from plugins.musicvideo.engine import spec as S
                pl = lib.read_json(lib.work_dir(v["name"]) / "plan.json")
                if pl and not v["error"]: where = jobs._where(S.load(v["name"]), pl)
            except Exception: pass
            rows = []
            for n, row in v["shots"].items():                        # one line a shot: its times only when the placing below does not give them
                bits = [] if where else [f"{t['start']:.1f}-{t['start'] + t['secs']:.1f} s" for t in row["takes"]]
                line = f"- {n}: " + ", ".join(bits + ([f"draft {row.get('picked', 1)} of {len(row.get('drafts') or [])}"] if row.get("drafts") else []) or ["not drawn yet"])
                if row.get("flags"): line += f". CHECK: {'; '.join(row['flags'])}"
                for note in row.get("notes") or []:
                    line += f". {'Fine' if note.get('ok') else 'Not fine'} says {'a person' if note.get('by') == 'person' else 'the judge' if note.get('by') == 'ai' else 'your own note'}" + (f": {note.get('why')}" if note.get("why") else "")
                rows.append(line)
            if rows: out += ["", "The shots:"] + rows
            for line in st.get("makers") or []: out.append(f"Note: {line}")
            if where: out += ["", "Where each shot sits on the song as it was last planned:", where]
            text = "\n".join(out)
            if v["video"]:
                from core import attachments
                text += "\n" + attachments.marker(v["data"].get("title") if v["data"] else v["name"], [{"url": v["video"]["url"].split("?")[0], "name": f"{v['name']}.mp4"}])
            return text, True

        if function_name == "video_write":
            text = str(a.get("file") or "")
            if str(a.get("name") or "").strip():
                name = jobs.must(a["name"]); r = jobs.save(name, text, was=str(a.get("rev") or "").strip() or None)
            else:
                import yaml
                try: title = a.get("title") or (yaml.safe_load(text) or {}).get("title")
                except Exception: title = a.get("title")
                taken = lib.slug(title or "")
                if taken and taken in jobs.names():
                    return (f"A video named '{taken}' already exists. To replace its file call video_write again with name='{taken}'; "
                            "for a new video give it another title."), False
                name = jobs.create(title, text); r = {"error": jobs.problems(name, text)}
            warn = "".join(f"\nWarning: {w}" for w in jobs.warnings(text, name))
            if r["error"]: return f"Saved as '{name}', but it cannot be made yet. {r['error']}{warn}", True
            where = jobs.where_now(name)
            if where: return f"Saved as '{name}'. The file is good.{warn}\nOn the song already made, the shots land like this:\n{where}", True
            return f"Saved as '{name}'. The file is good.{warn}\nvideo_make('{name}', upto='song') makes the song first and tells you where each shot lands.", True

        if function_name == "video_shot":
            name = jobs.must(a.get("name")); rm = a.get("remove") in (True, "true", "True", 1)
            r = jobs.shot(name, str(a.get("shot") or ""), a.get("fields"), rm, a.get("after"))
            warn = "".join(f"\nWarning: {w}" for w in r["warnings"])
            import yaml
            now = "" if rm or not r.get("shot") else "\nIt now reads:\n" + yaml.safe_dump(r["shot"], allow_unicode=True, sort_keys=False, width=10 ** 6).rstrip()
            if r["error"]: return f"{'Removed' if rm else 'Changed'}, but the file cannot be made yet. {r['error']}{warn}{now}", True
            where = jobs.where_now(name)
            return f"{'Removed' if rm else 'Changed'}. The file is good.{warn}{now}" + (f"\nThe shots now land like this:\n{where}" if where else ""), True

        if function_name == "video_make":
            upto = str(a.get("upto") or "video"); name = jobs.must(a.get("name")); miss = setup.missing_words(upto, name)
            if miss: return miss, False
            if (jobs.state(name).get("status") or "") in ("running", "queued"): return "It is already being made. " + _later(_chat()), False
            chat = _chat(); where = jobs.queue(name, upto, chat=chat)
            return (f"Started ({upto})" + (f", behind {where} other job(s)" if where else "") + ". It runs in the background. " + _later(chat)), True

        if function_name == "video_look":
            name = jobs.must(a.get("name")); what = str(a.get("what") or "").strip()
            from core import images
            from plugins.musicvideo import describe
            if what in ("stills", "video"):
                pics = [images.for_chat(p) for p in jobs._sheets(name, what)[:6]]
                if not pics: return f"There is nothing to look at yet: the {what} have not been made.", False
                words = describe.stills(name) if what == "stills" else ""
                return images.result(f"{len(pics)} sheet(s) of the {what}. " + ("Each still is named, with its draft number; the one in use is marked." if what == "stills" else
                                     "One frame every 3 seconds, the time on each. Something between two frames is not on it. For a written reading of a shot, look at that shot by name.")
                                     + (f"\n\n{words}" if words else ""), pics), True
            v = jobs.view(name); key = lib.slug(what)
            if key not in v["shots"]:                                # a take's name (chorus_a, chorus_a_2) stands for its shot
                key = next((n for n, r in v["shots"].items() if any(key == t["name"] or key.startswith(t["name"] + "_") for t in r["takes"])), key)
            row = v["shots"].get(key)
            if not row: return f"There is no shot '{what}'. Its shots: {', '.join(v['shots'])}", False
            if not v["video"] or not row["takes"]: return f"The shot '{key}' has not been filmed yet: video_make films it. Until then video_look(what='stills') shows its picture.", False
            what = key
            video = lib.final(name)
            over = [] if lib.slug(what) in {o["name"] for o in lib.read_json(lib.work_dir(name) / "plan.json").get("over") or []} else check.covers(lib.read_json(lib.work_dir(name) / "plan.json"))
            pics = [images.for_chat(check.take_sheet(video, t["start"], t["secs"], avoid=over)) for t in row["takes"][:6]]
            worst = sorted(row["takes"], key=lambda t: not any(t["name"] in f for f in row.get("flags") or []))[:2]      # the flagged ones first, two at most
            words = "\n\n".join(w for w in (describe.take(video, t["name"], t["start"], t["secs"], avoid=over, short=True) for t in worst) if w)
            return images.result(f"Shot '{what}': {len(pics)} take(s), 8 frames each from first to last, the time on each: " + ", ".join(f"{t['name']} at {t['start']:.1f} s" for t in row["takes"][:6])
                                 + (f".\n\n{words}" if words else ". Nobody here can describe pictures in words (no image describer is set in Settings > Images): if you cannot see the frames yourself, say so and leave the verdict to someone who can."), pics), True

        if function_name == "video_pick":
            name = jobs.must(a.get("name")); what = str(a.get("still") or ""); src = jobs._source(name, what)
            jobs.pick(name, what, a.get("draft"))
            also = (f" It is the still of '{src}' (this shot reuses it), so that shot changes too." if src != lib.slug(what) and not src.startswith("cast_") else
                    " It is a cast card: every still drawn from it is drawn again at the next video_make." if src.startswith("cast_") else "")
            return f"Draft {a.get('draft')} of '{what}' is in use.{also} The takes that start from it are filmed again at the next video_make.", True

        if function_name == "video_redo":
            name = jobs.must(a.get("name")); miss = setup.missing_words("video", name)
            if miss: return miss, False
            shots = [str(s) for s in a.get("shots") or []]
            if not shots: return "Say which shots.", False
            if (jobs.state(name).get("status") or "") in ("running", "queued"): return "It is already being made; redo after it ends. " + _later(_chat()), False
            still = str(a.get("what") or "clip") == "still"; chat = _chat()
            jobs.queue(name, "stills" if still else "video", shots if still else (), () if still else shots, chat=chat)
            return (f"Started: {', '.join(shots)} drawn anew. It stops at the stills, for you to look; then video_make films the video. " if still else
                    f"Started: {', '.join(shots)} filmed anew, together with everything changed in the file, and the video put together again. ") + _later(chat), True

        if function_name == "video_note":
            name = jobs.must(a.get("name")); v = jobs.view(name)
            if lib.slug(a.get("shot")) not in v["shots"]: return f"'{a.get('shot')}' is not a shot of this video. Its shots: {', '.join(v['shots'])}", False
            jobs.verdict(name, a.get("shot"), bool(a.get("ok")), str(a.get("why") or ""), by="her")
            return "Noted on the shot's row.", True

        return f"Unknown function: {function_name}", False
    except lib.Wrong as e:
        return str(e), False
    except Exception as e:
        logger.error(f"[musicvideo] {function_name}: {type(e).__name__}: {e}", exc_info=True)
        return (str(e) if type(e).__name__ == "ComfyError" else f"That did not work ({type(e).__name__}). video_read shows where the video stands; try once more, and if it fails again tell the person and end your turn."), False
