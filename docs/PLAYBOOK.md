# Playbook: getting good pictures out of this studio

For the people who use the studio day to day: the person who writes briefs, the art director who approves, and
the operator who runs it. It says what to prepare, how to word things, and how to find out what works for **your**
product before spending a real budget.

Every recommendation is marked:

- **Measured**: we ran it and the numbers are in [results/byteplus](../results/byteplus/README.md).
- **Guideline**: sensible practice we have not measured. Test it with a [pre-study](#6-the-pre-study) before relying on it.

Measurements so far come from one fictional product (a green ceramic cup), one account, and a few dozen pictures.
Treat them as a starting point, not a law.

---

## 1. Before you start

| You need | Why | Where |
|---|---|---|
| 1–3 approved product photos | Seedream copies the product from them; there is no training step | `data/reference/` (not committed) |
| The brand rules | colours, style words, banned names | `configs/brand_rules.yaml`, or your own file via `AIGC_BRAND_RULES` |
| A BytePlus key with Seedream and Seed activated | the models | `ARK_API_KEY`, never committed |
| A budget | the spend cap stops every process at it | `AIGC_BYTEPLUS_MAX_USD` (default 5 USD) |
| For people (lookbook): signed consent | nothing runs without it | [CONSENT.md](CONSENT.md) |

Run everything once with `--mock` first. It costs nothing and shows the whole flow.

## 2. Reference photos: the biggest lever

**Measured:** with one reference photo, Seedream kept the same product in **7 of 8** pictures; without it, **0 of 8**
(Seed judged each picture side by side with the photo). Wording alone does not reproduce a specific product.

**Guidelines for the photo** (the checker below tests most of them):

| Do | Avoid |
|---|---|
| Plain, light background | Props, other products, busy rooms: they come back in the pictures |
| The whole product in frame, filling about half of it | Crops that cut off a handle, lid or logo area |
| Even, soft light; true colours | Strong colour casts, deep shadows, blown-out highlights |
| Shortest side at least 1024 px, sharp | Phone screenshots, compressed web images, motion blur |
| One product per photo | Two variants in one photo: Seedream may merge them |
| A three-quarter view, plus a second angle if the shape is unusual | Only a top-down shot of a 3D object |

Check your photos before you pay for anything:

```bash
python scripts/prestudy.py check data/reference
```

It reports size, sharpness (in the sharpest area, so a plain background is fine), exposure, clipped pixels,
how busy the background edge is, the dominant colours, and how much of the photo is in the brand palette. Its limits
are **guidelines**: a "LOOK" line means "look at this", not "unusable".

**Not yet measured:** whether two reference photos beat one. The example pre-study plan tests exactly that.

## 3. Colours

The brand palette lives in `configs/brand_rules.yaml` as hex codes. The gate measures how much of each picture lies
close to those colours (CIELAB distance 25), and rejects a picture under the minimum share (0.45, **provisional**).

- **Measured:** Seedream pictures of the cup scored 0.94 on average against the stand-in brand palette, and all
  12 passed.
- **Guideline:** let the **reference photo** carry the product's own colours. Use colour words for the **scene**
  ("warm brown and cream tones", "soft morning light"), not to repaint the product.
- **Guideline:** name colours in plain words ("deep forest green"). The model does not read hex codes reliably.
- **Guideline:** a palette with only very dark or very light colours makes the coverage check easy to pass with an
  empty background. Include the mid-tones that real scenes have.

Which colour words help is product-specific. The example pre-study compares no colour words, generic brand tones,
and named product colours.

## 4. Briefs and prompts

### Briefs (Turkish, for the pipeline)

A planner (Seed, with a keyword fallback) turns the brief into a scene, a mood, a season, a format and an optional
slogan. A brief that names all five is understood best:

> *Sonbahar için, yağmurlu bir pencere kenarında, sakin ve sıcak bir atmosferde fincan. Dikey (hikaye) format.*

| Say | It becomes |
|---|---|
| a place: *kahvaltı masası, ofis masası, pencere kenarı, mutfak tezgahı* | the scene |
| a mood: *sıcak, samimi, modern, minimal, enerjik, lüks, sakin* | the mood |
| a season: *ilkbahar, yaz, sonbahar, kış* | the season |
| *hikaye / dikey* → 4:5, *yatay / banner* → 16:9 | the format (default square) |
| a slogan in quotes: *"Güne güzel başla"* | overlay text, **added in design afterwards**, never drawn by the model |

Do **not** name other brands, real people or characters: the blocklist stops the brief, and it is checked again on
the finished prompt.

### Prompts (what Seedream receives)

- **Measured:** the wording *"Show the same cup as in image 1, keeping its shape, colour and handle."* in front of
  the scene, with the reference attached, gave 7/8. The generator adds it for you.
- **Measured:** Seedream has no seed, negative prompt, steps or CFG. The same request gives a different picture
  each time; a retry is a new picture, not a repeat. Ask for "no text, no logo" in words (the generator adds it).
- **Guideline:** subject first, then place, then light, then mood. Keep it under about 50 words.
- **Guideline:** describe what you want to see, not what to avoid. "plain unmarked surface" works better than
  "no logo" alone.
- **Guideline:** photography words (lens, depth of field, light direction) usually raise the polish; the example
  pre-study tests a plain against a "studio" wording to check this for your product.

## 5. Models, sizes, time and cost

| | Value | |
|---|---|---|
| Order tried | Seedream 5.0 Flash → 5.5 → 4.5 (with references: 5.0 Pro → 5.5 → 4.5) | `configs/byteplus.yaml` |
| A model that is paused or not open | skipped automatically, once per process | measured |
| Seedream 4.5 minimum size | 1920 x 1920 (3.7 megapixels); the studio scales up and back | measured |
| Seconds per picture | 7.6 median (4.5, no reference), 11.3 with a reference; ~21 for a lookbook picture | measured |
| Seed check per picture | ~17 s with reasoning on, ~3 s off (a little less exact) | measured |
| List prices | in `configs/byteplus.yaml` with the date read; 4.5 has none recorded yet | |

The free allowance runs out: on our account Seed 2.0 Pro paused after about 150 checks in a day. When every
checker is paused the gate **rejects** every picture (it never lets one through unchecked). Add a second activated
vision model to `fallbacks.vision`.

## 6. The pre-study

Before a campaign, spend a small budget finding out what works for this product. The pre-study compares choices
(**factors**) such as reference photos, colour words and prompt wording, and reports which **level** of each did best.

```bash
python scripts/prestudy.py check examples/prestudy                 # 1. are the reference photos usable? (free)
python scripts/prestudy.py plan  examples/prestudy/plan.yaml       # 2. what will run, and the most it can cost (free)
python scripts/prestudy.py run   examples/prestudy/plan.yaml       # 3. dry run: shows the first request (free)
python scripts/prestudy.py run   examples/prestudy/plan.yaml --live   # 4. make and score the pictures
python scripts/prestudy.py report examples/prestudy/plan.yaml      # 5. REPORT.md, sheet.jpg, ratings.csv (free)
```

**Design.** Copy `examples/prestudy/` and edit `plan.yaml`.

- Put your current best guess **first** in each factor: it is the baseline.
- `one_at_a_time` (default) changes one factor at a time from the baseline: 1 + (levels − 1) per factor
  combinations. Cheap; misses cases where two choices only work together.
- `grid` tries every combination. Use it for two factors once the others are settled.
- Use at least 2 scenes, so a winner is not a fluke of one setting.

**How many pictures.** With few pictures, chance decides. The report shows a 95% range for each rate and calls a
winner **clear** only if the ranges do not overlap. 3 of 4 against 1 of 4 is **not** clear (0.30–0.95 against
0.05–0.70); even 6 of 8 against 2 of 8 is not. Only an all-or-nothing split of 4 against 4 (or 7 of 8 against 0 of 8,
our reference-photo result) is. Use `repeats: 2` to sketch, then rerun the two best levels with more. The run is resumable: pictures
already made are kept and not paid for again.

**Scores.** Each picture gets:

| Score | From | Use it for |
|---|---|---|
| same product (yes/no), judge score 1–5 | Seed, side by side with `judge_reference` | the main measure when a product must look exact |
| passed the gate | the pipeline's own checks | "would this have reached a person?" |
| on brand colours | local, free | colour choices |
| prompt match | Seed, 0–1 | **weak**: it gave 0.97–1.00 to every good picture; whether it drops for bad ones is not yet measured |
| person's rating 1–5 | you, in `ratings.csv` | the final word; rate before you look at which combination made it |
| seconds, cost | the run | the trade-off |

`--no-check` makes pictures only (when Seed is paused, or to save time); then the person's ratings are the measure.

**Reading the report.** Change one thing at a time in production, starting with the factor that showed a clear
winner. If nothing is clear, the choices do not matter much at this size, or you need more pictures: both are useful
to know.

## 7. Approval and export

- A person approves every picture; a picture that failed the gate cannot be approved.
- Export adds an invisible watermark and a signed C2PA record. **Measured** on 20 Seedream pictures at export size:
  the watermark survives JPEG 90 and resizing back (20/20) but only 12/20 after JPEG 70 and none after cropping or
  brightening. The C2PA record is the claim; the watermark is a fragile second signal.
- Keep the exported file; a re-saved copy loses the C2PA record.

## 8. Lookbook (people)

- Signed, dated consent that covers AI and BytePlus, or nothing runs. Withdrawn consent deletes the person's
  pictures.
- **Measured (drawings, not people):** in 2 of 4 pictures the person changed (once into a photo-real person, once a
  different skin tone). The face comparison flagged both; Seed's "same person" answer caught one. Read every flag.
- **Guideline:** use a front-facing, evenly lit photo with the whole face visible, and plain clothes, so the products
  replace something simple.

## 9. When something goes wrong

| You see | It means | Do |
|---|---|---|
| `SetLimitExceeded` | the model is paused (free allowance used, or the account's spending limit) | wait, raise the limit in the BytePlus console, or add a fallback model |
| `ModelNotOpen` | the model is not activated on the account | activate it in the console |
| `BudgetExceeded` | this process reached its spend cap | raise `AIGC_BYTEPLUS_MAX_USD` on purpose, or stop |
| `check_error` in the reasons | the checker gave no valid answer; the picture was rejected | rerun; if it repeats, look at the checker model |
| `not_our_product` | Seed said the picture does not match the approved photo | better reference photo (section 2); try the pre-study |
| `palette` | too little of the picture is in brand colours | colour words for the scene (section 3), or check the palette file |
| `face_changed` (lookbook) | the face differs from the original | compare with "Orijinal" before shortlisting |
| a different product shape | no reference, or a poor one | section 2 |

## 10. What is measured, and what is not

| Measured | Not yet measured |
|---|---|
| reference photo vs none (7/8 vs 0/8) | one vs two reference photos |
| Seedream 4.5 speed and gate pass rate | Seedream 5.0 / 5.5 (paused on our account) |
| Seed checker on known-truth drawings (16/16) | Seed checker against a person's labels on real pictures |
| watermark survival on Seedream pictures | the gate's thresholds (all provisional) |
| lookbook flow on drawings | lookbook on photos of real people |
| | Seedance video |
| | which colour words and prompt wording work best (run the pre-study) |
