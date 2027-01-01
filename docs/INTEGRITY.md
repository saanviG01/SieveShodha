# File integrity

SHA-256 covers the exact uploaded bytes. Legacy files are fingerprinted at backfill time. Raw text, normalized text and chunk hashes cover their UTF-8 encodings. The file baseline is immutable. Checks stream the private file and store initiator, time, baseline, calculated hash and result. Worker-initiated checks have no user actor.

| Status | Meaning |
|---|---|
| Not Checked | No recorded verification |
| Match | Recalculated bytes match the recorded baseline |
| Mismatch | Bytes differ. Preserve both fingerprints and investigate the storage change. |
| File Missing | No file was found at its storage key |
| Check Failed | An I/O error or missing baseline prevents verification |

A failed check sets a persistent block for future ingestion. There is no ingestion or automatic clearance in this phase. Before processing records a check for every attempt. Manual mode still guards parser input against changed bytes. A match proves neither authorship nor safety. A missing legacy file has no invented baseline. Recover from an independent backup or upload a separate revision.

