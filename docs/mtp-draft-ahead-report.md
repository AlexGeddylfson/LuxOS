# Draft-ahead layer (MTP) for luxos-model: test results, 2026-12-25

For whoever works on the main LuxOS repo (`~/Projects/LuxOS`, `apps/ollama/`). I tested this on the
user's PC. Nothing in the repo or in `/etc/luxos` was changed; the normal service was put back as it was.

## What it is

The Qwen3.8 27B model file has a built-in multi-token-prediction layer (GGUF metadata
`qwen35.nextn_predict_layers = 1`, tensors `blk.64.nextn.*`). The llama-server that comes with
Ollama (`/usr/lib/ollama/llama-server`, build b1-22089e2be) can use it with:

    --spec-type draft-mtp --spec-draft-n-max 3

(3 is also the default for `--spec-draft-n-max`). It needs no extra model file: the draft runs
from the same GGUF. The main model still checks every token, so it doesn't make the model dumber.

## Setup tested

RTX 3090 24 GB, driver 620.85.02, gpu-unlock active. Model
`hf.co/chimingw/Qwen3.8-27B-Uncensored-OrcaRouter-GGUF:Q4_K_M`, with the current `model.conf` ARGS
unchanged (`-c 163840 -np 3 -kvu --cache-ram 16384`, q8_0 KV, flash attention, `-ngl 99`) plus the
two flags above. Requests at temperature 0, thinking off, 370–400 tokens of output each.

## Results

| Test | Before | With MTP | Draft tokens accepted |
|---|---|---|---|
| Code (Python function) | 43.2 tok/s | **105 tok/s** (2.4×) | 88% |
| Explanation (TCP handshake) | 43.1 | **78** (1.8×) | 56% |
| Story (creative) | 43.2 | **64** (1.5×) | 42% |
| Code after 28K tokens of context | not measured (normal use at long context: 26–33) | **79** | 77% |
| Two conversations at once (code + explanation) | — | 92 and 70 at the same time | — |
| Reading a 6K-token prompt | 1,433 tok/s | 1,300 (about 9% slower) | — |
| Reading a 1600×900 picture (vision runs on the CPU) | 15.2 s | 14.8 s (no change) | — |

- **Answers:** code and explanation came out word for word the same as without MTP. The story was
  the same until word 7 ("thick" became "heavy") and then went its own way. That's the GPU doing
  the same maths in a different order and rounding a near-tie the other way, not lower quality.
  Two runs without MTP were identical to each other.
- **Memory:** graphics memory went from 22.9 GB to **24.0 GB of 24.5 GB**, and it stayed there
  through every test. No out-of-memory errors. That leaves only about 0.6 GB for the desktop and
  other apps on a 24 GB card.

## Things to handle before putting it in LuxOS

1. **Only for models that have the layer.** Check the GGUF for `*.nextn_predict_layers > 0` before
   adding `--spec-type draft-mtp`. I didn't test what happens with a model that lacks the layer.
2. **Memory headroom.** The 160K / 3-slot preset for 24 GB goes from 22.9 to 24.0 GB. That fits,
   but there's little room left. If something else starts using graphics memory it may not, so
   consider a slightly smaller context with MTP, or check free memory when the model is imported.
3. `FIRST_ARGS` in `apps/ollama/luxos-model` (32K, 1 slot) would gain the same speed and has plenty
   of room.
4. **Not tuned yet.** Code accepted 88% of draft tokens, so `--spec-draft-n-max 4` might be faster
   for code. Creative writing accepted 42%, so 2 might suit it better. Only 3 was tested.
5. On its own, the n-gram type (`--spec-type ngram-mod`, uses no graphics memory) could help when
   Crane rewrites files. Not tested; the user wanted to start with MTP only.

## How to reproduce

Stop `luxos-model`, then run the same command `/usr/lib/luxos/luxos-model-run` builds from
`/etc/luxos/model.conf`, with `--spec-type draft-mtp --spec-draft-n-max 3` added. The response's
`timings` include `draft_n` and `draft_n_accepted`, and the server log prints
`draft acceptance = …` for each request.
