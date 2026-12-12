---
name: brief-to-pictures
description: Turn a marketing request into a Turkish brief and run it through this repo's BytePlus pipeline to approval, with the gate's results explained. Use when someone asks for product pictures for a campaign, a post or a season, or asks how to word a brief.
---

# From a request to approved pictures

See `docs/PLAYBOOK.md` sections 4, 5, 7 and 9.

## Steps

1. **Write the brief in Turkish** with the five parts the planner understands:
   - a place,
   - a mood (sıcak, samimi, modern, minimal, enerjik, lüks, sakin),
   - a season,
   - a format (hikaye/dikey for 4:5, yatay/banner for 16:9),
   - an optional slogan in quotes.

   Show the brief to the person before running it. Do not include other brands, real people or characters: the
   blocklist stops them anyway.
2. **Run a mock first:** `python scripts/run_brief.py "<brief>" --by "<their name>" --mock --stop-at-approval`. It is
   free and shows the plan.
3. **Run it live** only after the person agrees, because it costs money. Give the reference photo with `--ref`:

   ```bash
   python scripts/run_brief.py "<brief>" --by "<their name>" --ref <photo> --stop-at-approval
   ```

   For many briefs, use the queue (`docs/BYTEPLUS.md`).
4. **Explain the outcome** in plain words:
   - If the picture was accepted, show it and the report.
   - If it was rejected, translate each reason using the table in section 9 of the playbook (`not_our_product`,
     `palette`, `check_error`, ...).
   - If attempts ran out, it is in manual review, and a person decides whether to try once more.
5. **Approval is the person's.** Never approve, reject or export on their behalf. The audit log records who did it.

## Keep in mind

- The slogan is added in design. The model is told not to draw text.
- Seedream gives a new picture each time, because there is no seed. "Same again" means a new attempt.
- `SetLimitExceeded` means the model is paused. Say so; do not keep retrying.
