# Pre-shoot lookbook (`src/lookbook`)

**The person stays, the products change.** An art director sees each look on the talent, and agrees a shortlist,
before the talent arrives on set. Pictures are made with ByteDance models (Seedream, on BytePlus ModelArk).

> **Status:** run live on 2026-12-12 with the demo project's drawn people
> ([results](../results/byteplus/lookbook_live.json)): 4 of 4 pictures, Seedream 4.5 after 5.0 Pro and 5.5 were
> skipped as paused. **Not yet used with photos of real people or on a real shoot.**

```mermaid
flowchart LR
  A[Talent photo<br/>+ signed consent] --> C{Consent valid?}
  P[Product photos] --> C
  C -- no --> X[Nothing is made]
  C -- yes --> S[Seedream<br/>person + products]
  S --> K[Seed check<br/>+ face comparison]
  K --> R[Review page<br/>yes / maybe / no]
  R --> D[Art director signs<br/>the shortlist]
  D --> E[PDF + CSV<br/>signed images]
```

## Türkçe: sanat yönetmeni için akış

1. **Hazırla.** Oyuncunun fotoğrafını, imzalı izin belgesini ve ürün fotoğraflarını proje klasörüne koy.
2. **Maliyeti gör.** `lookbook plan` kaç görsel üretileceğini ve tahmini tutarı gösterir; ücretsizdir.
3. **Üret.** `lookbook run` oyuncuyu koruyup ürünleri değiştirir. Bütçe dolunca durur.
4. **Seç.** `lookbook serve` inceleme sayfasını açar. Ekip oy verir, sanat yönetmeni kısa listeyi imzalar.
5. **Sete götür.** Kısa liste PDF, CSV ve imzalı görseller olarak iner.

İzni olmayan kişi için hiçbir görsel üretilmez. İzin geri çekilirse `lookbook revoke` o kişiye ait her şeyi siler.

## Use it

```bash
lookbook demo demo && lookbook run demo --mock      # free, no key; drawn figures, placeholder pictures
lookbook user demo ali --role director             # prints a token
lookbook serve demo                                # http://127.0.0.1:8080, sign in as ali with the token
```

Real use: read [CONSENT.md](CONSENT.md), write `project.yaml` (`lookbook demo` makes a complete example), set
`ARK_API_KEY`, then `lookbook plan` and `lookbook run`. The model in `project.yaml` is tried first; if the account
cannot use it, the next one in `configs/byteplus.yaml` (`fallbacks.edit`) is used, at that model's minimum size.

At list price (read 2026-12-11) a look with one or two products costs about 0.05 USD per picture on Seedream 5.0 Pro.

## How the person is protected

| Risk | What the code does |
|---|---|
| No permission | Valid, dated, adult consent covering AI and BytePlus, or the project does not run |
| Consent ends | Checked again on every view and export |
| Consent withdrawn | `revoke` deletes the photo, the pictures and any export showing the person |
| Face changed by the model | A flag, plus an "Orijinal" button to compare |
| Indecent result | Hidden, and cannot be shortlisted |
| Draft mistaken for a real photo | Visible AI label, invisible watermark, C2PA record, red note on the PDF |
| Who chose what | Named users and a hash-chained log |

**It does not rank people.** No score compares one talent with another. People choose the looks.

## Limits

- The model redraws the whole picture, so the face can shift a little. The comparison is a hint, not proof.
- The face threshold has not been tuned on real pictures.
- Seedance does not accept uploaded reference media with real faces, so this makes stills only.
- In the live demo one drawing came back as a photo-real person. The face comparison flagged it; Seed's
  "same person" answer did not. Both checks are hints for the art director, not a guarantee.
- The review page has no HTTPS. Keep it on localhost or behind a proxy that adds it.
