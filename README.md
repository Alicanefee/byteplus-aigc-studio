# BytePlus AIGC studio

[![test](https://github.com/Alicanefee/byteplus-aigc-studio/actions/workflows/test.yml/badge.svg)](https://github.com/Alicanefee/byteplus-aigc-studio/actions/workflows/test.yml)

Two tools that run entirely on ByteDance models through **BytePlus ModelArk**, with no GPU of your own:

1. **Brand images** (`src/aigc`): a Turkish marketing brief goes in; on-brand product pictures come out, checked by
   a vision model, approved by a person, watermarked and signed. A queue and workers carry the load.
2. **Pre-shoot lookbook** (`src/lookbook`): keep the person, change the products, and let an art director agree a
   shortlist before the talent arrives on set. Only with signed consent.

This is the BytePlus-only version of two earlier projects:
[brand-consistent-aigc-pipeline](https://github.com/Alicanefee/brand-consistent-aigc-pipeline) (self-hosted SDXL,
LoRA, Qwen2.5-VL on GPUs) and pre-shoot-lookbook. GPU code, LoRA training and local checking models are gone; the
state machine, approval, audit log, watermark, C2PA, queue and Kubernetes set-up are the same code.

> **Status:** early-stage. Everything below was run live on 2026-12-12 on one account, except **Seedance video,
> which has not run** (BytePlus asks for a prepaid plan of at least 30 USD). The examples use a fictional brand,
> Kumrel Kahve, and drawn people.

**Türkçe özet:** Kendi GPU'muz olmadan, tamamen BytePlus ModelArk üzerinde çalışan iki araç: Türkçe brief'ten
markaya uygun ürün görseli üreten, Seed ile denetleyen ve insan onayı olmadan hiçbir şeyi dışa aktarmayan bir hat;
ve oyuncuyu koruyup ürünleri değiştiren, çekimden önce kısa liste çıkaran bir lookbook aracı.

```mermaid
flowchart LR
  B[Turkish brief] --> K{Blocklist}
  K -- blocked --> X[Stop]
  K --> P[Seed plans<br/>spec and prompt]
  P --> G[Seedream<br/>+ product photo]
  G --> Q{Seed checks<br/>checklist, prompt,<br/>safety, same product}
  Q -- fail, under 3 tries --> P
  Q -- pass --> H{Person approves?}
  H -- changes --> P
  H -- yes --> E[Watermark + C2PA<br/>export]
  E -.-> V[Seedance video<br/>not yet run]
```

## Measured (live, 2026-12-12)

Seedream 5.0 and 5.5 were activated but paused by the account's free-credits mode, so every picture came from
**Seedream 4.5**: the code moved to it by itself. Details and raw files: [results/byteplus](results/byteplus/README.md).

| What | Result |
|---|---|
| Pictures through the gate (4 scenes x 3) | 12 / 12 accepted, 7.6 s per 1920 px picture (median) |
| Same product: one approved photo as reference | **7 / 8** the same product, 0 / 8 without it (Seed side-by-side judge) |
| Whole service: queue + 2 workers, 4 Turkish briefs | 4 / 4 to approval on the first try, 0 lost; one exported with watermark + C2PA |
| Seed as checker, 16 drawn images with known truth | 16 / 16 right with reasoning on (~18 s); ~3 s with it off, 13–16 / 16 |
| Lookbook: 2 drawn people x 2 looks | 4 / 4 pictures, ~21 s each; the face check flagged both pictures where the person changed |
| Invisible watermark on 20 Seedream pictures, export size | read 20/20 unedited and after JPEG 90; 12/20 after JPEG 70 |
| Spend | 0 USD (free allowance, until Seed 2.0 Pro's ran out after ~150 checks). The guard counted 0.05 USD per unpriced picture |

The all-Seed gate (prompt match, safety, same product) is new in this repo; its thresholds are provisional. See
[what is not proven](#what-is-not-proven).

## Start here: the playbook

[docs/PLAYBOOK.md](docs/PLAYBOOK.md) is for the people who use the studio: how to choose reference photos, colours
and wording, what each was measured to do, and how to run a **pre-study** that finds out what works for your own
product before a campaign:

```bash
python scripts/prestudy.py check data/reference              # are these photos good references? (free, local)
python scripts/prestudy.py plan  examples/prestudy/plan.yaml # what will run and the most it can cost (free)
python scripts/prestudy.py run   examples/prestudy/plan.yaml --live && python scripts/prestudy.py report examples/prestudy/plan.yaml
```

Claude Code skills in `.claude/skills/` walk through the same work: `prestudy`, `reference-photos`,
`brief-to-pictures`.

## Try it without a key

Needs Python 3.11 or newer.

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # the watermark package imports it
pip install -e ".[api,queue,governance,dev]"
pytest                                                               # BytePlus is faked in every test
python scripts/run_brief.py "Sonbahar için sıcak bir kahvaltı masasında fincan" --by "Ad Soyad" --mock
lookbook demo demo && lookbook run demo --mock
```

## Run it on BytePlus

```bash
export ARK_API_KEY=...            # never commit it; AIGC_BYTEPLUS_MAX_USD caps spend per process (default 5)
python scripts/run_brief.py "Kahvaltı masasında fincan" --by "Ad Soyad" --ref data/reference/cup.png
cp .env.example .env && AIGC_BACKEND=byteplus docker compose up --build --scale worker=3
lookbook plan myproject && lookbook run myproject      # read docs/CONSENT.md first
```

Kubernetes: `deploy/k8s/base` runs the API, Redis and BytePlus workers that KEDA scales from 0 to 8 with the queue.
CI deploys it to a kind cluster with mock workers on every push.

## What is not proven

- **Seedance video** is written (`SeedanceAnimator`: fallback, resumable task) and tested against a fake server only.
- **Seedream 5.0 / 5.5** were never reached (paused); prices for 4.5 are not in the config yet.
- **The all-Seed gate** was run on 12 good pictures only (same decisions as the CLIP gate); a test with wrong
  prompts stopped when the free Seed allowance ran out. Its prompt-match threshold (0.6) and same-product threshold
  (0.8) are not calibrated against a person's labels.
- **The lookbook** ran on drawings, not photos of people; the face threshold is untuned.
- **Redis** in the live queue run was in-process fakeredis; CI runs the queue tests on a real Redis.
- No customer has used this.

## Layout

| Path | What |
|---|---|
| `src/aigc/byteplus.py` | ModelArk client: Seedream, Seedance, Seed; fallback, sizes, spend cap |
| `src/aigc/ark_inspector.py` | the checker, all Seed |
| `src/aigc/orchestrator.py`, `statemachine.py`, `audit.py` | runs, approval, hash-chained log |
| `src/aigc/jobs.py`, `worker.py`, `api.py` | Redis queue, workers, HTTP API with role keys |
| `src/aigc/governance.py` | watermark, C2PA |
| `src/aigc/prestudy.py`, `refcheck.py` | the pre-study and the reference photo check |
| `src/lookbook/` | the lookbook: consent, engine, review page, PDF |
| `configs/byteplus.yaml` | model IDs, fallbacks, list prices with date |
| `docs/` | [BYTEPLUS](docs/BYTEPLUS.md), [GOVERNANCE](docs/GOVERNANCE.md), [CONSENT](docs/CONSENT.md), [LOOKBOOK](docs/LOOKBOOK.md), [PLAYBOOK](docs/PLAYBOOK.md) |

MIT licence.
