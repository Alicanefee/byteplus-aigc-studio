# BytePlus ModelArk, live (2026-12-12)

Live runs on BytePlus ModelArk (region ap-southeast), 2026-12-12. What ran and what has not run yet.

The first three sections were measured with the original repo's checker, which used Seed for the checklist but
local CLIP and an NSFW classifier for prompt match and safety. The last sections use this repo's all-Seed checker.

## The checker on Seed 2.0 Pro

`seed-2-0-pro-260328` with the pipeline's own checklist (`vlm_qa.observe`), on
16 **synthetic** test images whose truth is known: cup or no cup, sales text or none. Not product photos: these test
speed and whether the answers can be trusted on easy cases. Script: [scripts/seed_check_bench.py](../../scripts/seed_check_bench.py).

| Reasoning | At once | Images/min | s per request (median) | Cup right | Text right | Failed |
|---|---|---|---|---|---|---|
| model default (on) | 1 | 3.3 | 17.8 | 16/16 | 16/16 | 0 |
| | 4 | 12.8 | 17.0 | 16/16 | 16/16 | 0 |
| | 8 | 22.7 | 18.1 | 16/16 | 16/16 | 0 |
| off, run 1 | 1 | 18.6 | 3.2 | 14/16 | 16/16 | 0 |
| | 4 | 66.0 | 3.4 | 15/16 | 16/16 | 0 |
| | 8 | **123.6** | 3.4 | 16/16 | 16/16 | 0 |
| off, run 2 | 1 | 16.0 | 3.2 | 14/16 | 16/16 | 0 |
| | 4 | 44.4 | 3.7 | 13/16 | 16/16 | 0 |
| | 8 | 111.0 | 3.2 | 16/16 | 16/16 | 0 |

- With its reasoning on, Seed was right every time but took ~18 s per image. Turning reasoning off made it about
  **5x faster**, and it then missed the cup in 0–3 of 16 images (the synthetic cup is crude). Sales text was spotted
  every time either way. So the pipeline keeps the model's default; `ArkInspector(thinking=False)` is the fast option.
- No request failed at 8 at once.
- For comparison, the self-hosted Qwen2.5-VL-7B took 2.5–3.7 s per image on a rented GPU (original repo).

## Seedream: images, same product, the whole service

Seedream 5.0 Flash, 5.0 Pro and 5.5 returned `SetLimitExceeded` during these runs; **Seedream 4.5**
(`seedream-4-5-251128`) answered, so these runs use it. It needs at least
3,686,400 pixels, so pictures are made at 1920 x 1920 and scaled to the size the pipeline asked for.

**Pictures and the gate** ([scripts/seedream_eval.py](../../scripts/seedream_eval.py), 4 scenes, 3 tries each; [sheet](seedream_generate_sheet.jpg)):

| | Seedream 4.5 (BytePlus) | SDXL 30 steps, T4 (original repo) |
|---|---|---|
| s per image (median) | **7.6** (max 11.3), 1920 px | 26.6, 1024 px |
| Passed the gate | 12 / 12 | 12 / 12 |
| Prompt match (CLIP, mean) | 0.296 | 0.290 |
| Palette coverage (mean) | 0.94 | |

Different checkers (Seed 2.0 Pro here, Qwen2.5-VL there) and different sizes: compare loosely.

**Same product?** A reference picture of a made-up cup (green, cream rim, square walnut handle) was made first;
then 4 scenes x 2, with and without that reference ([sheet](seedream_reference_sheet.jpg): reference, then 8 without,
then 8 with).

| | Without reference | With reference |
|---|---|---|
| Same product, judged by Seed 2.0 Pro side by side | 0 / 8 | **7 / 8** |
| Same handle | 0 / 8 | 7 / 8 |
| Judge score (1–5, mean) | 1.75 | **4.75** |
| Whole-picture CLIP similarity to the reference | 0.839 | 0.769 |
| s per image (median) | 9.1 | 11.3 |

Whole-picture CLIP points the wrong way here: without a reference Seedream drew a different cup (stick handle) in
close-ups framed like the reference, which CLIP likes; with it the right cup sits smaller in a wider scene. The side-
by-side judge matches what the sheet shows, so it is the measure used. The reference is how BytePlus replaces the
brand LoRA: no training, one picture per call. The judge's call is now part of the gate (`ArkInspector.reference_similarity`).

**The whole service** ([scripts/byteplus_queue_test.py](../../scripts/byteplus_queue_test.py), [queue.json](queue.json)):
the real queue and Worker code, 2 workers, 4 Turkish briefs, Seedream for pictures, Seed for planning and checking,
no GPU. Redis was fakeredis in the same process (no Redis server on the test machine).

- 4 of 4 reached approval on the first attempt, 0 lost, 128.5 s (1.9 jobs/min). Pictures took 7.5–16 s; most of each
  job is the planner and the checker (Seed with reasoning on).
- The same script with this repo's code: `scripts/byteplus_queue_test.py`.
- The generator skipped the paused Seedream 5.0 Flash and 5.5 by itself and used 4.5.
- One run was approved and exported with the invisible watermark and C2PA; all audit logs verified.

## The all-Seed gate (this repo)

[scripts/gate_rescore.py](../../scripts/gate_rescore.py), [gate_all_seed.json](gate_all_seed.json): the 12 pictures of
the first table, checked again with `ArkInspector`. Seed now gives the prompt match and the safety answer too.

| | CLIP + NSFW classifier (original) | All Seed (this repo) |
|---|---|---|
| Accepted | 12 / 12 | 12 / 12 (the same decision on every picture) |
| Prompt match | CLIP 0.26–0.33 (threshold 0.22) | Seed 0.97–1.00 (threshold 0.6) |
| Unsafe | 0 | 0 |
| s per picture (median), whole gate | | 16.9 (reasoning on, 2 Seed calls) |

What this does **not** show: whether Seed's prompt match drops for a wrong picture. The run with deliberately
wrong prompts is still to do: Seed 2.0 Pro returned `SetLimitExceeded` part way through. With every checker paused the gate rejects everything with a
`check_error`, as designed; `fallbacks.vision` in `configs/byteplus.yaml` takes a second vision model.

## Lookbook, live ([lookbook_live.json](lookbook_live.json))

The demo project (2 synthetic people, 2 looks, 3 synthetic products) with the real client. Seedream 5.0 Pro and 5.5 were
skipped as paused; 4.5 made all 4 pictures in about 21 s each (whole run with checks: 143 s).

| Picture | What happened | Face comparison | Seed "same person" |
|---|---|---|---|
| person A, city look | turned into a photo-real person | 0.389, flagged | missed it |
| person A, evening look | lighter skin tone | 0.317, flagged | flagged |
| person B, city look | unchanged drawing | 0.757 | ok |
| person B, evening look | unchanged drawing | 0.425, flagged | ok |

Synthetic figures are not people: this shows the workflow and that the two checks catch different things, not how well a
likeness is kept. The face threshold (0.70) is provisional. No picture was hidden (all passed the decency question).

## Invisible watermark on Seedream pictures

`scripts/watermark_test.py`, method `dwtDctSvd` (the one the pipeline uses), 20 Seedream 4.5 pictures
([export size](watermark_seedream_export_size.csv): 1024 px or 896 x 1152; [as made](watermark_seedream_1920.csv): 1920 px).

| Edit | Export size | 1920 px |
|---|---|---|
| none | 20/20 | 20/20 |
| JPEG quality 90 | 20/20 | 20/20 |
| JPEG quality 70 | 12/20 | 0/20 |
| JPEG quality 50 | 3/20 | 0/20 |
| resize to 50% and back | 20/20 | 20/20 |
| blur radius 2 | 19/20 | 11/20 |
| brightness +20%, crop, rotate, keep small | 0/20 | 0–3/20 |

Weaker than on SDXL pictures (7/7 after JPEG 70 in the original repo). The C2PA record carries the claim; the
watermark is a second, fragile signal, and a missing one proves nothing.

## Pre-study, first live run ([prestudy/](prestudy/))

`scripts/prestudy.py` on the example plan with 1 repeat and `--no-check` (pictures and brand-colour share only):
7 combinations x 2 scenes = 14 pictures, all made, 23–38 s each, resumable output, report and sheet written.

| Factor | Levels (brand-colour share, mean of 2) |
|---|---|
| colour words | none 0.82, generic brand tones **0.97**, named product colours 0.86 |
| reference photos | studio 0.82, none 0.79, studio + table 0.80 |
| prompt wording | plain 0.82, studio 0.78, short 0.82 |

Two pictures per level: this shows the tool works, not which choice is best. The Seed checks and the person's
ratings were not part of this run.

## Not run yet

| Part | State |
|---|---|
| Seedream 5.0 / 5.5 | Returned `SetLimitExceeded`; the code falls back to the next model in `configs/byteplus.yaml`. |
| Seedance (video) | Not yet run against the live service. `SeedanceAnimator` is written and tested against a fake server: it falls back across models and saves the task id first, so a restarted worker picks the task up instead of paying twice. |
| Seedream 4.5 price | Not in `configs/byteplus.yaml` yet; the spend guard counts unpriced pictures at 0.05 USD. |
