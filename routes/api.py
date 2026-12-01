"""The page's doors (jobs.py, setup.py and director.py do the work): the videos, one video's file and what was
made of it, Make and Stop, the picks and notes, pictures and songs a person brings, the setup checklist and its
downloads, and the files a player plays."""
import asyncio
import logging

from plugins.musicvideo import director, jobs, setup
from plugins.musicvideo.engine import lib

logger = logging.getLogger(__name__)
PIC_MAX, SONG_MAX = 32 * 2 ** 20, 200 * 2 ** 20


async def _do(fn, *args, **kw):
    """A call off the event loop, its refusals as words."""
    try:
        out = await asyncio.to_thread(fn, *args, **kw)
        return out if isinstance(out, dict) else {"ok": True, "result": out}
    except lib.Wrong as e:
        return {"error": str(e)}, 400
    except Exception as e:
        logger.error(f"[musicvideo] {getattr(fn, '__name__', 'call')}: {type(e).__name__}: {e}", exc_info=True)
        words = str(e) if type(e).__name__ == "ComfyError" else f"Something went wrong ({type(e).__name__}). The log has the detail."
        return {"error": words}, 500


async def status(**_):
    return await _do(lambda: {"videos": jobs.listing(), "pictures": jobs.picture_names()})


async def setup_get(**_):
    return await _do(setup.check)


def setup_progress(**_):
    return dict(setup._dl)


async def setup_download(body=None, **_):
    return await _do(setup.download, str((body or {}).get("what") or ""))


async def free_card(**_):
    return await _do(jobs.free_card)


def setup_stop(**_):
    setup.stop_download(); return {"ok": True}


async def videos_post(body=None, **_):
    """A new video: empty with a title, from text, written by the model from an idea, or the shipped test video (made at once)."""
    b = body or {}

    def make():
        if b.get("test"): return {"name": jobs.test_video()}
        if b.get("idea"):
            given = " ".join(str(b.get("title") or "").split())
            try: text = director.write(b["idea"] + (f" The title is \"{given}\"." if given else ""))
            except director.Unfinished as e:
                title = given or " ".join(str(b["idea"]).split()[:5])
                try: name = jobs.create(title, e.text)
                except lib.Wrong:                                       # not even a file: kept as notes under an empty one, so the words are not lost
                    name = jobs.create(title); text0, _ = jobs.read(name)
                    jobs.save(name, text0 + "\n# What the model wrote, which is not a file yet:\n" + "".join(f"# {line}\n" for line in e.text.splitlines()[:400]))
                return {"name": name, "error": str(e), "who": director.WHO[0]}
            import yaml
            title = given or (yaml.safe_load(text) or {}).get("title") or b["idea"]
            return {"name": jobs.create(title, text), "who": director.WHO[0]}
        return {"name": jobs.create(b.get("title"), b.get("text"))}
    return await _do(make)


async def video_get(name, **_):
    return await _do(jobs.view, name)


async def video_put(name, body=None, **_):
    b = body or {}
    return await _do(jobs.save, name, b.get("text") if isinstance(b.get("text"), str) else None, b.get("data"), b.get("rev"))


async def video_delete(name, **_):
    return await _do(jobs.delete, name)


async def video_make(name, body=None, **_):
    b = body or {}
    return await _do(jobs.queue, name, str(b.get("upto") or "video"), [str(x) for x in b.get("stills") or []][:40], [str(x) for x in b.get("shots") or []][:40])


async def video_stop(name, **_):
    return await _do(jobs.stop, name)


async def video_pick(name, body=None, **_):
    b = body or {}
    return await _do(jobs.pick, name, str(b.get("what") or ""), b.get("value"))


async def video_verdict(name, body=None, **_):
    b = body or {}
    return await _do(jobs.verdict, name, str(b.get("shot") or ""), b.get("ok"), str(b.get("why") or ""))


async def video_watched(name, body=None, **_):
    return await _do(jobs.watched, name, bool((body or {}).get("watched")))


async def _upload(request, most):
    try: size = int(request.headers.get("content-length") or 0)
    except ValueError: size = 0
    if size > most + (1 << 20): return None, None, {}                 # refused before any of it is taken in
    form = await request.form(); file = form.get("file")
    if file is None or not hasattr(file, "read"): return None, None, form
    raw = await file.read(most + 1)
    return (None if len(raw) > most else raw), getattr(file, "filename", "") or "", form


def video_export(name, request=None, **_):
    from fastapi.responses import JSONResponse, Response
    whole = str((request.query_params.get("whole") if request is not None else "") or "") in ("1", "true")
    try: fname, data, mime = jobs.export(name, whole)
    except lib.Wrong as e: return JSONResponse({"error": str(e)}, 400)
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{fname}"', "X-Content-Type-Options": "nosniff"})


async def videos_import(request=None, **_):
    raw, fname, _form = await _upload(request, SONG_MAX + 40 * PIC_MAX)
    if raw is None: return {"error": "A .yaml or .zip exported from here, 1.5 GB at most."}, 400
    return await _do(lambda: {"name": jobs.import_file(fname, raw)})


async def song_post(name, request=None, **_):
    raw, fname, _form = await _upload(request, SONG_MAX)
    if raw is None: return {"error": "A song file, 200 MB at most."}, 400
    return await _do(jobs.song_put, name, fname, raw)


async def song_delete(name, **_):
    return await _do(jobs.song_drop, name)


async def picture_post(request=None, **_):
    raw, fname, form = await _upload(request, PIC_MAX)
    if raw is None: return {"error": "A picture, 32 MB at most."}, 400
    return await _do(jobs.picture_put, str(form.get("name") or fname.rsplit(".", 1)[0]), raw)


async def picture_delete(name, **_):
    return await _do(jobs.picture_drop, name)


def picture_get(name, **_):
    from fastapi.responses import FileResponse, JSONResponse
    p = lib.picture(name)
    return FileResponse(p, headers={"Cache-Control": "no-cache"}) if p else JSONResponse({"error": "No such picture"}, 404)


def file(name, kind, fname, **_):
    from fastapi.responses import FileResponse, JSONResponse
    p = jobs.file(name, kind, fname)
    if not p: return JSONResponse({"error": "No such file"}, 404)
    return FileResponse(p, headers={"X-Content-Type-Options": "nosniff"})
