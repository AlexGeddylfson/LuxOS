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
