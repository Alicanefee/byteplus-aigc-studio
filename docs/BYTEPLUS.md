# BytePlus ModelArk: how it is used

Every model in this repo runs on BytePlus ModelArk. The client is `src/aigc/byteplus.py`; the checker is
`src/aigc/ark_inspector.py`. Model IDs, fallbacks and list prices are in
[configs/byteplus.yaml](../configs/byteplus.yaml), with source and date.

| Job | Model | Code |
|---|---|---|
| Picture from a brief | Seedream (5.0 Flash, then 5.5, then 4.5) | `SeedreamGenerator` |
| Keep the product the same | Seedream with the approved product photo as a reference: no training | `references=` |
| Person + products (lookbook) | Seedream (5.0 Pro, then 5.5, then 4.5) with the person and product photos | `lookbook.engine` |
| Plan a brief, check a picture, "same product?" | Seed 2.0 Pro | `ArkInspector` |
| Video from an approved picture | Seedance (2.0 Mini, then 2.0, then 1.5 Pro) | `SeedanceAnimator` (not yet run live) |

## Production behaviour

- **Fallback:** ModelNotOpen, SetLimitExceeded (a paused model) or a closed endpoint moves to the next model in
  `fallbacks`. Any other error is raised: a refused prompt is not retried on another model.
- **Size:** raised to each model's minimum (Seedream 4.5 needs 3,686,400 pixels) and scaled back to the size asked.
- **Spend cap:** a client refuses a call that would take it past `max_usd_per_process` (or `AIGC_BYTEPLUS_MAX_USD`).
  A model without a recorded price counts as `unpriced_usd`.
- **Busy errors are retried; timeouts are not**, because a call that timed out here may still have been billed.
- **Video tasks are saved before waiting**, so a restarted worker picks the same task up instead of paying twice.
- **Result links expire after 24 hours**, so pictures are downloaded at once. The key is never sent to the download
  server, and photos lose their EXIF data (GPS included) before upload.
- **The visible "AI-generated" label** is set explicitly on every picture.

## Use it

```bash
export ARK_API_KEY=...                                                  # never commit it
python scripts/byteplus_demo.py image "Kahvaltı masasında fincan"       # dry run: prints the request
python scripts/run_brief.py "Kahvaltı masasında fincan" --by "Ad Soyad" --ref data/reference/cup.png
python scripts/byteplus_queue_test.py --jobs 4 --workers 2 --out queue.json
```

## Compared with running your own GPU

Measured against the self-hosted version of this pipeline (SDXL + LoRA, the original repository).

| | Self-hosted | BytePlus |
|---|---|---|
| Time to first image | Set up GPU, train LoRA | Minutes |
| Seconds per picture | 26.6 (SDXL 30 steps, T4, 1024 px) | 7.6 (Seedream 4.5, 1920 px) |
| Same product | LoRA: closer in 12/12 pairs (3D renders, CLIP) | Reference photo: same product 7/8 (0/8 without), Seed judge |
| Same request, same picture | Yes: seed is recorded | **No**: Seedream takes no seed |
| Negative prompt, CFG, steps | Yes | No |
| Where the data goes | Your own server | BytePlus, Asia-Pacific endpoint |
| Cost | GPU by the hour | Per image |

## Real people

Seedance 2.0 and 2.5 do not accept uploaded reference images or videos with real human faces.
The documented ways are authorised real-person assets or preset characters, used as `asset://<id>`. The
reference does not say clearly whether this covers first frames, so video is made only from product pictures.

Stills of people are made only with signed consent: [CONSENT.md](CONSENT.md).

Sources: [image API](https://docs.byteplus.com/docs/en/modelark/image-generation-api.md),
[video API](https://docs.byteplus.com/docs/en/modelark/create-video-generation-task-api.md),
[prices](https://docs.byteplus.com/docs/en/modelark/model-pricing.md), read 2026-12-11.
