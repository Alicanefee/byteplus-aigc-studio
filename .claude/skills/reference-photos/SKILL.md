---
name: reference-photos
description: Check and choose product reference photos for Seedream in this repo, explain what makes a good one, and say how to reshoot a bad one. Use when someone shares product photos, asks why generated products look different from theirs, or asks which photo to use as a reference.
---

# Reference photos

The reference photo is the biggest lever. Measured: 7 of 8 pictures showed the same product with a reference and
0 of 8 without one. See `docs/PLAYBOOK.md` section 2.

## Steps

1. Put the photos in one folder and run `python scripts/prestudy.py check <folder>`. The check is local and free.
2. For each photo, explain the warnings in plain words and say what to change:
   - **small**: reshoot or use the original file. A web copy is not enough.
   - **blurred**: reshoot on a tripod or in more light.
   - **busy background**: use a plain, light background, or cut the product out.
   - **dark or bright, clipped**: use even, soft light, and do not shoot into a window.
   - **GPS**: the position is removed before upload, but do not share the original file.
3. Look at the photos yourself as well. The check cannot see:
   - a product that is cropped,
   - two products in one frame,
   - a wrong colour variant,
   - a reflection showing people.
4. Recommend one main photo, which becomes `judge_reference` and the first reference. Add a second angle only for
   unusual shapes. Whether two photos beat one is **not yet measured**, so suggest a pre-study (skill `prestudy`)
   to find out.
5. The dominant colours and the brand-colour share are reported. If they are far from `configs/brand_rules.yaml`,
   ask whether the photo or the palette file is wrong. Do not change either without asking.

Photos of people belong to the lookbook only, and only with signed consent (`docs/CONSENT.md`). Never use a person's
photo as a product reference.
