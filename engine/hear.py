"""hear.py <job.json>: the words of each song file with their times, written beside it as <file>.words.json.
It runs as a program of its own, with Sapphire's python (faster-whisper is there): the speech model's CUDA code can
end a process outright, and that process must not be Sapphire. It imports nothing of the plugin.
The job: {"model": folder of the faster-whisper model, "files": [paths], "langs": ["en", "es"]}. One language: the
plain list of words is written. Several: {"langs": [...], "<lang>": [words heard listening in it]}. A card that is busy or has no room is not a
failure: the same words come from the CPU, slower."""
import json, os, sys
from pathlib import Path
from faster_whisper import WhisperModel



def words(model, f, lang="en"):
    segs, _ = model.transcribe(f, language=lang, word_timestamps=True, vad_filter=False, condition_on_previous_text=False)
    return [(w.word.strip(), round(w.start, 2), round(w.end, 2)) for s in segs for w in s.words]      # the work happens here, as the segments are read


def main():
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    model, langs = None, job.get("langs") or ["en"]
    for f in job["files"]:
        got = {"langs": langs}
        for lang in langs:
            try:
                if model is None: model = WhisperModel(job["model"], device="cuda", compute_type="float16")
                got[lang] = words(model, f, lang)
            except Exception:
                model = WhisperModel(job["model"], device="cpu", compute_type="int8"); got[lang] = words(model, f, lang)
        out = got["en"] if langs == ["en"] else got
        dest = Path(f).with_suffix(".words.json"); tmp = dest.with_name(f".{dest.name}.tmp")      # cut off half way, it is not taken as heard
        tmp.write_text(json.dumps(out), encoding="utf-8"); os.replace(tmp, dest)
        print(f"  heard {Path(f).name}", flush=True)


if __name__ == "__main__":                       # Windows starts any worker of this program by running this file again
    main()
