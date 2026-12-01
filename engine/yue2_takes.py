"""yue2_takes.py <job.json>: takes of one song from YuE2-3B, with one load of the model. It runs in YuE2's own conda env
(song.py starts it), so it imports nothing of this project. The job: {"style", "lyrics", "takes": [[seed, out.flac], ...]}.
Beside each take it keeps YuE2's own notes (a folder of the same name), among them score.abc, the melody it planned."""
import json, os, sys, time
from pathlib import Path
from yue2 import YuE2Pipeline



def attention():
    """Torch's Windows wheels are built without FlashAttention, yet its op is still listed, so YuE2's "auto" picks it and
    the first step dies ("USE_FLASH_ATTENTION was not enabled for build"). Where it isn't built, hand YuE2 public SDPA."""
    import torch
    from yue2.cuda_graph import GraphAR
    if not torch.backends.cuda.is_flash_attention_available():
        GraphAR.__init__.__kwdefaults__["attention_backend"] = "sdpa"


def main():
    attention()
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    pipe = YuE2Pipeline.from_pretrained("m-a-p/YuE2-3B", device="cuda")
    for seed, out in job["takes"]:
        t = time.time(); song = pipe(style=job["style"], lyrics=job["lyrics"], cot="full", seed=seed)
        tmp = Path(out).with_name(f".{Path(out).stem}.making{Path(out).suffix}")      # a take cut off half way never looks whole
        song.save(str(tmp)); song.save_artifacts(str(Path(out).with_suffix(""))); os.replace(tmp, out)
        print(f"  {Path(out).name} made in {time.time() - t:.0f} s", flush=True)
    pipe.close()


if __name__ == "__main__":                       # Windows starts any worker of this program by running this file again
    main()
