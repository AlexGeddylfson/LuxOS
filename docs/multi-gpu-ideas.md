# LuxOS on computers with more than one graphics card: ideas (draft, nothing built)

Today LuxOS assumes one card that everybody shares: the AI model, the desktop, Blender, games.
Everything we built around it (gaming mode, lending the card, render_on_gpu, the Blender guard)
exists because that one card is full. A second card changes what is worth doing.

## The kinds of computer we'll see

| Setup | Example | What it's good for |
|---|---|---|
| One big card (today) | this PC: RTX 3090, Ryzen 3950X (no built-in graphics) | the model, and lending the card out |
| Big card + small card | 3090 + Intel Arc A310 / AMD RX 6400 | model on the big card; desktop, Blender previews, video on the small one |
| Built-in graphics + big card | most Intel CPUs, AMD "G" chips, laptops | same as above, for free: plug the screen into the motherboard |
| Two big cards | 2 × 3090, 3090 + 4090 | a bigger model split over both, or two models (main + consultant), or model + renders |
| Laptop with a switchable card | Optimus, AMD hybrid | battery vs speed; the model may not fit at all |

## The idea: give each card a job

LuxOS keeps a small map of cards to jobs, worked out at install and when cards change, editable in
Settings:

- **model**: the card(s) the AI model loads on. Today, the only card.
- **display**: the card COSMIC draws the desktop on. Blender's viewport and EEVEE, browsers, video
  decoding all follow it, since programs draw on the card the desktop uses.
- **compute**: where Cycles renders and other GPU jobs go (Blender, ComfyUI, Whisper).
- **games**: usually the biggest card. Gaming mode then only has to unload the model if games and
  the model share a card.

The rest follows from the map:
- **Lending** (render_on_gpu, look_on_gpu, pictures) is needed only when a job's card is the model's
  card. On a big + small computer, look_on_gpu could just render on the small card, with no unload.
- **The Blender guard** keys off "is Blender's card also the model's card" instead of "is the
  model loaded". With the display on a separate card, material previews and EEVEE are fine again.
- **The bar** shows memory per card, with its job, instead of one number.
- **Crane** is told the map in a sentence, so it knows what it can do without unloading itself.

## Gaming mode: AI that keeps working while playing

Today gaming mode is all or nothing: the model unloads, and Crane waits until the game ends. With a
second card, or a big card with room to spare, Crane could stay useful during a game, more slowly or
with a smaller model. This should be easy to set, in Settings and in the installer.

**What the person chooses** ("While gaming, the AI…"):

| Choice | What happens | Fits |
|---|---|---|
| **Stops** (today) | The model unloads; Crane says it's paused for the game. | One card, or games that need all of it |
| **Moves to the other card** | The same model reloads on the second card. | Two cards where the second holds the model (2 × 24 GB, 3090 + 3060 12 GB with a smaller quant) |
| **Switches to a smaller model** | A small model (a 3–9B, say) loads on the second card, or in what's left of the game's card. | Big + small, or one big card and light games |
| **Moves to the processor** | A small model runs on the CPU and memory. Slow, but the graphics card stays all the game's. | Any computer with enough RAM |

Each choice also says **which card** (by name, picked from a list). Never the game's card.

**How it decides by itself** (the default, "Let LuxOS choose"):
- Two cards, the second with room for the usual model → move it there.
- Second card too small for it, room for a small one → switch to the small model there.
- One card → stop, as today. Offer "smaller model on the processor" in Settings.
- Never load anything on the game's card.

**What has to change:**
- `luxos-mode gaming` gets a plan instead of "unload": which model, which card (CUDA_VISIBLE_DEVICES
  or the Vulkan/HIP equivalent), or the CPU (`-ngl 0`, fewer threads so the game keeps its cores).
  Leaving gaming mode puts the usual model back on its usual card.
- The small model has to be on disk already: Extras offers it ("a small model for while you play",
  2–6 GB) when the person picks a choice that needs it, never downloaded in the middle of a game.
- Crane is told the model changed and why ("playing: a smaller model on the second card"), so it
  scales down what it attempts: no big agent jobs, no GPU renders, no Blender on the game's card.
  Long jobs running when the game starts are paused or finished on the smaller model, the person
  decides which.
- The bar and the Crane card show it: "AI: small model, card 2" while gaming.
- Lending (render_on_gpu, pictures) is off while gaming, whatever the cards: the game comes first.
- Safety, as everywhere: check free memory on the target card before loading, and fall back to
  "stops" with a message instead of risking a crash on a card the game is using.

**Decided (2026-12-25):**
1. **The installer finds the cards** and recommends a model **for each card**, from the table
   below, before anything downloads. If both cards are the same, it recommends once (one model,
   either card, or one bigger model split over both). The person can pick any model they have.
2. **How much Crane does while gaming depends on the card it has.** If the second card runs a model
   with the horsepower, Crane is fully functional. On a smaller card it still makes tool calls, as
   long as the model's context window has room for them: Crane measures its prompt plus the tools'
   definitions against the context the loaded model actually has, and drops to chat only (saying
   so) when they don't fit.
3. **Never the game's card.** No memory limit for the AI on the card a game uses: it would hurt
   the game. The "memory limit" idea above is dropped.

**Built already (Beta 2), and what it gives this:**
- The strip's model menu lists the models on the computer and, with more than one card, which card
  to load on (`luxos-model card N|N,M|all`, counted by slot: `CUDA_DEVICE_ORDER=PCI_BUS_ID`).
- Each model keeps its own settings (`/etc/luxos/models.d/`), so a "gaming model" on card 1 with its
  own context size comes back as it was.
- General mode (no model, normal power) next to AI and Gaming, and presets (mode, model, card) saved
  from the strip. A "Gaming, small model on card 1" preset is the manual form of the plan above;
  gaming mode doing it by itself is still to build.

## Research: which model for which card (for the installer's recommendation)

What people running local models agree on in 2026 (sources at the end):

- **Memory needed ≈ weights + context (KV cache) + 1–2 GB overhead.** At Q4_K_M, weights are about
  0.6 GB per billion parameters. A 27B at Q4_K_M with 32K context is about 18 GB; a 9B is under 7 GB.
- **Context is the part that grows.** The KV cache isn't shrunk by the model's quantization; q8_0
  KV cache halves it (we use it already) with little loss. LuxOS should size context to what's left
  after the weights, not use a fixed number.
- **Splitting one model over two cards:** llama.cpp's `--split-mode layer` (the default) is the
  right choice for consumer cards without NVLink; it splits by layers in proportion to each card's
  memory, and `--tensor-split 3,1` sets the proportion by hand. `row` is deprecated; `tensor` needs
  NCCL and a fast link and has open bugs with quantized KV cache. Splitting adds memory, not speed:
  benchmark against one card. On Vulkan, splitting was measured slower than one card.

Starting table for the recommendation (a dense model at Q4_K_M with q8_0 KV cache; to be checked
on real cards before it ships):

| Card memory | Recommend | Context it leaves | While gaming on this card |
|---|---|---|---|
| 6 GB | 3–4B | 16K | chat; tools if they fit |
| 8 GB | 7–9B | 16–32K | chat and tools |
| 12 GB | 12–14B | 32K | fully functional, lighter work |
| 16 GB | 14–20B, or a 30B-class MoE | 32–64K | fully functional |
| 24 GB | 27–32B (today's tuned Orca 27B) | 64–160K | fully functional |
| 2 × 24 GB, same cards | one 70B split by layer, or a 27–32B on each | 32K+ | the second card keeps a 27–32B |

**For two different cards** (a 3090 and a 3060 12 GB, say), recommend per card: the big model on
the big card, and for the small card the "while gaming" model from its row. Splitting one model
over a big and a small card is offered only as an advanced choice, because the small card slows the
big one and gives little memory.

**How it decides tool calls on a small model:** Crane knows its system prompt and tool definitions
in tokens. When the loaded model's context (from llama-server's `/props`, `n_ctx`) minus those
leaves less than a working minimum (8K, say), it switches that chat to no tools and says why. The
slimmer system prompt work for Crane helps here directly.

Sources: [llama.cpp multi-GPU guide](https://raw.githubusercontent.com/ggml-org/llama.cpp/HEAD/docs/multi-gpu.md),
[tensor-split write-up](https://dev.to/pat9000/llamacpp-multi-gpu-splitting-a-model-across-cards-with-tensor-split-5767),
[Vulkan split report](https://github.com/ggml-org/llama.cpp/issues/16517),
[llama.cpp VRAM guide](https://localllm.in/blog/llamacpp-vram-requirements-for-local-llms),
[VRAM per model tier](https://dev.to/kunal_d6a8fea2309e1571ee7/local-llm-hardware-requirements-in-2026-what-you-actually-need-for-every-model-tier-guide-3l64),
[how much VRAM](https://flaviocopes.com/llm-vram-requirements/).

## What each piece needs (rough)

- **Detecting cards**: `lspci` plus each driver's own tool (nvidia-smi, amdgpu sysfs, intel_gpu_top),
  memory per card, which card has the screens plugged in. Card order isn't the same everywhere:
  CUDA numbers cards by speed by default, PCI order differs, and Vulkan has its own order. Name cards
  by PCI address, and set CUDA_DEVICE_ORDER=PCI_BUS_ID wherever we start CUDA programs.
- **The model** (llama-server / Ollama): pin it with CUDA_VISIBLE_DEVICES (NVIDIA) or
  HIP_VISIBLE_DEVICES (AMD). For two big cards, llama-server splits a model with --tensor-split /
  --split-mode; mixed vendors can't share one model (CUDA and ROCm don't mix in one process), but
  Vulkan builds can, slower.
- **The desktop on the small card**: plug the screens into it. COSMIC picks the card that drives the
  screens; the big card is left headless for compute. Worth testing how cosmic-comp picks its
  render card when both have screens, and whether we need to point it at one.
- **Blender**: Cycles can be told exactly which devices to use (we already set them in the guard
  and in render_on_gpu's script). The viewport and EEVEE can't: they use the desktop's card.
- **Mixed vendors** (NVIDIA + Intel/AMD): the easy pairing on Linux. Both drivers coexist; each
  vendor's tools only see their own cards. Two NVIDIA cards of different generations can be a
  problem: the current driver has dropped the cheap old ones (GT 710 / 1030 class).
- **Power and heat**: a second card that's always on costs watts. The small card can idle low.

## Questions to settle first

1. Do we support two NVIDIA cards splitting one model in the first version, or only big + small?
2. Is the map automatic only, or something the person can edit in Settings (and the installer)?
3. What does gaming mode mean on two big cards: the game takes one, the model keeps the other?
   (Drafted above: "Gaming mode: AI that keeps working while playing".)
4. Does the installer ask "which card is for the AI?" when it finds more than one, or decide by memory?
5. Laptops: is the model allowed at all on battery?

## A first step that's cheap and useful now

Teach the existing pieces one fact, "is this job on the model's card?", with the answer always
"yes" on one-card computers. Lending, the Blender guard and the bar then keep working as today,
and the second card becomes a configuration change instead of a rewrite.

## For this PC

No built-in graphics on the Ryzen 3950X, so a second card means a real card. A small Intel Arc
(A310/A380, 4–6 GB) or AMD RX 6400 in a free slot, with the screens plugged into it, would move the
desktop and Blender's previews off the 3090. 1 GB is too little for EEVEE on scenes like the neon
city. Check the board has a free slot with enough room next to the 3090.
