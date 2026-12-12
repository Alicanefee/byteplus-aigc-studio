---
name: prestudy
description: Plan, run and read a pre-study that finds which reference photos, colour words and prompt wording give the best Seedream pictures for one product. Use when someone asks which photo, colours or prompt work best, wants to test options before a campaign, or asks to compare generation settings in this repo.
---

# Pre-study

Read `docs/PLAYBOOK.md` section 6 first. Code: `src/aigc/prestudy.py`, CLI `scripts/prestudy.py`.

## Steps

1. **Photos.** Run `python scripts/prestudy.py check <folder>` on the reference photos. Report every "LOOK" line in
   plain words. The limits are guidelines, so a warning is a reason to look, not to refuse.
2. **Plan.** Copy `examples/prestudy/` to a new folder, outside `examples/`. Edit `plan.yaml`:
   - `product`: the product in a few plain English words.
   - `judge_reference`: the approved photo.
   - `scenes`: two or more.
   - `factors`: put the current best guess first in each factor, because it is the baseline.
   - Keep `design: one_at_a_time` unless there are only two factors left.
   Ask the person which questions matter. Do not invent factors they did not ask about.
3. **Cost.** Run `python scripts/prestudy.py plan <plan.yaml>` and the dry `run`. Tell the person the number of
   pictures and the maximum cost, then **wait for a clear yes** before `--live`. A live run sends photos to BytePlus
   and spends money.
4. **Run.** `python scripts/prestudy.py run <plan.yaml> --live`. It is resumable, so after a stop run the same command
   again.
   - Do not print or echo `ARK_API_KEY`.
   - If Seed is paused (`SetLimitExceeded` in the reasons), offer `--no-check` together with rating by eye.
5. **Report.** `python scripts/prestudy.py report <plan.yaml>`, then read `REPORT.md` and look at `sheet.jpg`.

## How to report results

- Give the best level per factor and say whether it is **clear**, using the report's 95% ranges. For a winner that is
  not clear, say so plainly and suggest rerunning the top two levels with more `repeats`.
- Treat prompt match as weak evidence: it was near 1.0 for every good picture. Lead with "same product", "passed
  the gate" and the person's ratings.
- Ask the person to fill in `ratings.csv` **before** they look at which combination made each picture, then rerun
  `report`.
- Never call something measured when it was not. Say which product, how many pictures and which models produced
  the result, and that it holds for this product only.
