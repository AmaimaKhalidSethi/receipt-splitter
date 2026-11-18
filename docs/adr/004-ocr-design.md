# ADR 004: OCR design

- Status: Accepted
- Date: 2026-11-16

## Decision
1. `OCREngine` protocol (encoded image bytes in, lines with confidence out). Tesseract is the only adapter.
2. Call the `tesseract` CLI over stdin/stdout instead of pytesseract: no temp files (images never touch disk),
   a real kill-on-timeout, and one fewer dependency.
3. Pillow-only preprocessing; no hand thresholding; OpenCV deferred until evidence justifies it.
4. Orientation handled by retrying rotations when confidence is low, bounded by a single deadline.
5. The parser is pure, never raises on arbitrary text, emits only well-formed amount strings, and reports
   uncertainty as warnings. OCR output is advisory: the user confirms and the server re-validates.
6. Poll-based flow (ADR 001): OCR runs off the request thread with concurrency 1.

## Consequences
- Parsing heuristics are English/Latin-digit oriented; other languages need new patterns and traineddata.
- Quality is verified on synthetic receipts only. A real-receipt corpus is future work.
- Tests are mutation-checked for the riskiest rules (no bare-integer repair, strongest total wins, payment lines ignored).
