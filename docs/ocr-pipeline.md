# OCR pipeline specification

```
upload (validated, Phase 5) -> decode -> preprocess -> OCR -> [rotate+retry if poor] -> parse -> DraftReceipt
                                                                                        |
                                              user reviews/edits <----------------------+
                                              user confirms -> server parses with strict money parser -> DB
```

| Stage | Module | Notes |
|---|---|---|
| Preprocess | `services/ocr/preprocess.py` | grayscale, autocontrast (1% clip), resize to 1000-2000 px width; measures sharpness and contrast |
| OCR | `services/ocr/tesseract.py` | `tesseract stdin stdout --psm 6 tsv`; no temp files; `OMP_THREAD_LIMIT=1`; hard subprocess timeout |
| Orientation | `services/ocr/pipeline.py` | if confidence < 60, retry 180/90/270 and keep the best, all inside one deadline (default 45 s) |
| Parse | `services/receipt_parser/` | regex/keyword heuristics -> `DraftReceipt` (amount strings + warnings + per-field confidence) |
| Confirm | API (Phase 5) | the *user's* values are re-parsed with the strict integer money parser; OCR text is never trusted |

## Techniques used / not used
Used: grayscale, autocontrast, resizing. Not used: manual thresholding (Tesseract binarises with Otsu; hand
thresholds destroy faint text), denoise and deskew (need OpenCV, not justified until real-world tests show a
need; a 180/90/270 retry covers gross rotation). The `OCREngine` interface lets EasyOCR or a vision API replace
Tesseract later; both are impractical on the free tier (see ADR 001).

## How failure modes are handled
| Case | Behaviour |
|---|---|
| Blurry | `low_ocr_confidence` (+ `possibly_blurry` hint); user must verify every field |
| Faded | autocontrast rescues it; `low_contrast` warning |
| Rotated / upside-down | automatic retry; `rotated` warning |
| Cropped, no total | `no_total` warning plus a *suggested* total (never auto-set) |
| Multiple totals | strongest label wins (grand/due/payable/net), `multiple_totals` warning |
| Tax-inclusive | tax kept as informational `tax_included`; not added again |
| Duplicate lines | kept as separate items, `possible_duplicate_items` warning |
| Wrong digits (`1,OO4.OO`) | letters fixed only inside decimal-looking tokens, `digit_corrected` warning; bare integers never repaired |
| Unknown/ambiguous currency | `currency_unknown` / `currency_ambiguous`; user chooses |
| Integer-style prices (common for PKR) | supported when the receipt has no decimal prices at all |
| Totals do not add up | `totals_mismatch` / `subtotal_mismatch` warning |

## Measured (this sandbox, 1 vCPU, Tesseract 5.3.4, synthetic receipts)
| Case | Time | Confidence | Result |
|---|---|---|---|
| clean / faded | 0.43 s | 95 | all fields correct |
| upside-down | 0.67 s | 95 | corrected |
| sideways | 2.12 s | 94 | corrected |
| heavy blur (radius 5) | ~1.4 s | 22-30 | flagged, no silent wrong total |

**Caveats (assumptions requiring testing):** these are *synthetic* receipts rendered with a clean monospace font;
real thermal-paper photos will be worse. Render Free has 0.1 CPU, so expect very roughly 10x slower
(estimate only): run `python scripts/benchmark_ocr.py` on the deployed instance. Sharpness thresholds are not
calibrated on real photos.
