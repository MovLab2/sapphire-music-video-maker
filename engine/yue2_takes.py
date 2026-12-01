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


def blocks():
    """Without flash (Windows), PyTorch has no fused kernel for grouped-query attention and falls to its plain math path,
    and on CUDA YuE2 gives the sound stage the whole song as one block: one song-by-song matrix of 3 to 5 GB, past the
    end of a 16 GB card. With the keys copied out per head the memory-efficient kernel takes it, in blocks of 1024 rows
    so even a math fallback stays small. 2026-12-01, a 5090 capped to 16 GB with flash off: whole, out of memory;
    this way 8.3 GB and the time of a flash run. Where flash is built nothing changes."""
    import torch
    from yue2 import nar
    if torch.backends.cuda.is_flash_attention_available(): return
    whole = nar.attention

    def attend(q, k, v, *, query_chunk_size=None, **kw):
        if q.shape[1] != k.shape[1]:
            g = q.shape[1] // k.shape[1]; k, v = k.repeat_interleave(g, 1), v.repeat_interleave(g, 1)
        return whole(q, k, v, query_chunk_size=query_chunk_size or 1024, **kw)
    nar.attention = attend


def sized(precision):
    """YuE2's settings for this card. It assumes a 24 GB card unless told; under 24 GB the weights that write the song
    leave the card while it is turned into sound. FP8 only where the card has it (RTX 40 and newer)."""
    import torch
    gb = torch.cuda.get_device_properties(0).total_memory / 2 ** 30
    kw = {"memory_budget_gib": round(gb, 1), "offload_ar": gb < 23, "quantization": "none"}      # all said out loud: a patch in the env never decides
    if precision == "fp8":
        if torch.cuda.get_device_capability(0) >= (8, 9): kw["quantization"] = "fp8"
        else: print("  note: FP8 needs an RTX 40 card or newer; these takes are made at full precision", flush=True)
    return kw


def main():
    attention(); blocks()
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    pipe = YuE2Pipeline.from_pretrained("m-a-p/YuE2-3B", device="cuda", **sized(job.get("precision")))
    for seed, out in job["takes"]:
        t = time.time(); song = pipe(style=job["style"], lyrics=job["lyrics"], cot="full", seed=seed)
        tmp = Path(out).with_name(f".{Path(out).stem}.making{Path(out).suffix}")      # a take cut off half way never looks whole
        song.save(str(tmp)); song.save_artifacts(str(Path(out).with_suffix(""))); os.replace(tmp, out)
        print(f"  {Path(out).name} made in {time.time() - t:.0f} s", flush=True)
    pipe.close()


if __name__ == "__main__":                       # Windows starts any worker of this program by running this file again
    main()
