"""director.py: the words a director works from, and the page's "write it from an idea" (the AI's own chat tools
write the same file through jobs.py, with this same guide).

The guide is the plugin's GUIDE.md, plus what holds on this computer: the person's own rules for every video, the
pictures a cast may name, and what the makers picked here cannot do."""
import logging
from pathlib import Path

from plugins.musicvideo.engine import lib, shoot, spec, stills

logger = logging.getLogger(__name__)
ROUNDS = 3                 # how often the model may be shown what its file still needs


def guide(pictures=None):
    text = (Path(__file__).parent / "GUIDE.md").read_text(encoding="utf-8")
    rules = str(lib.settings().get("house_rules") or "").strip()
    if rules: text += "\n## This person's own rules for every video\n\n" + rules + "\n"
    if pictures is None:
        pictures = sorted(p.stem for p in lib.pictures().glob("*.png")) if lib.pictures().is_dir() else []
    text += "\n## Pictures a cast member's `ref:` may name\n\n" + (", ".join(pictures) if pictures else "None yet. Without one the person is invented; a person adds pictures on the page.") + "\n"
    notes = []
    for maker in (stills.maker, shoot.maker):
        try: notes.append(maker()["note"])
        except Exception as e: notes.append(str(e) if isinstance(e, lib.Wrong) else "")
    if any(notes): text += "\n## On this computer\n\n" + "\n".join(f"- {n}" for n in notes if n) + "\n"
    return text


def fenced(text):
    """The file out of a model's answer: what is inside its first code fence, or all of it."""
    import re
    m = re.search(r"```(?:yaml|yml)?\s*\n(.*?)(?:```|\Z)", text or "", re.S)          # an answer cut off before its closing fence still counts
    return (m.group(1) if m else text or "").strip() + "\n"


def write(idea, name="draft", ask=None):
    """A video's file written by the default model from one line of idea. Returns the text, checked: the model is
    shown what needs fixing up to ROUNDS times. `ask(messages) -> text` is for tests."""
    idea = " ".join(str(idea or "").split())[:2000]
    if not idea: raise lib.Wrong("Say what the video is about")
    ask = ask or _ask
    messages = [{"role": "system", "content": guide() + "\nYou write one video's file. Answer with the whole file in one ```yaml fence and nothing else. "
                 "Write lyrics of your own unless they are given: a simple core that circles, about three minutes of song at most. Twelve to twenty-five shots."},
                {"role": "user", "content": f"The video: {idea}"}]
    text, why = "", ""
    for _ in range(ROUNDS):
        answer = ask(messages); text = fenced(answer)
        if not text.strip(): raise lib.Wrong("The model wrote nothing.")
        try: spec.parse(text, name); return text
        except lib.Wrong as e: why = str(e)
        messages += [{"role": "assistant", "content": answer}, {"role": "user", "content": f"{why}\nSend the whole corrected file again in one ```yaml fence."}]
    raise Unfinished(text, why)


class Unfinished(lib.Wrong):
    """A file that still needs fixing after every round. `text` is what there is, kept for a person to finish."""
    def __init__(self, text, why):
        super().__init__(why); self.text = text


WHO = [""]                 # the model that answered last, for the page to name


def _ask(messages):
    from core import think
    from core.chat.llm_providers import get_generation_params
    from core.chat.llm_providers.resolve import ProviderRefused, providers_config, resolve
    try: sel = resolve("auto", "", private=False)
    except ProviderRefused as e: raise lib.Wrong(f"No model could be asked ({e})") from None
    if sel is None or sel.provider is None: raise lib.Wrong("No model is set up to write with. Check Settings > LLM.")
    params = {**get_generation_params(sel.key, sel.effective_model, providers_config()), "disable_thinking": True}
    params["max_tokens"] = max(int(params.get("max_tokens") or 0), 4000)       # a whole file is about that long
    WHO[0] = getattr(sel, "display_name", "") or str(getattr(sel, "key", ""))
    try: r = sel.provider.chat_completion(messages, None, params)
    except Exception as e:
        logger.warning(f"[musicvideo] the model could not be asked: {type(e).__name__}: {e}")
        raise lib.Wrong(f"The model could not be asked ({type(e).__name__}).") from None
    return think.strip(getattr(r, "content", "") or "")
