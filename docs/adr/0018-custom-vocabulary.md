# ADR 0018: Custom vocabulary through Parakeet phrase boosting

## Status
Accepted. Amends [ADR 0009](0009-parakeet-default-model.md).

## Context
Parakeet misspells uncommon names, acronyms and product terms. The user can list them
in Settings (kept in `vocabulary.json` in the data folder). `parakeet-mlx` can favour
phrases during beam search, but not during its default greedy decoding.

## Decision
- With an empty list, nothing changes.
- Otherwise, Parakeet uses beam search (beam 3, patience 3.5) and boosts the terms by
  4.0 in log-probability. Whisper models get the terms as `hotwords`.
- Afterwards, each term heard is given the user's capitals, since boosting ignores
  case. Terms that are also everyday words ("IT", "US") are left as heard.

## Measurements
On an M3 Pro, `parakeet-tdt-0.6b-v2`, on 48 sentences read by three macOS `say` voices
with 17 terms. These are synthetic voices, not real calls.

| Decoding | Terms right, of 54 | Terms wrongly inserted |
|---|---|---|
| Greedy | 32 | 0 |
| Beam 3, no boost | 29 | 0 |
| Beam 3, boost 4, patience 3.5 | 47 | 2 |

A 120 s file took about 5 s to decode instead of 2 s, with the same 3.2 GB memory
peak. A list of 100 terms cost no more than 17. Boost 2 or less missed more terms,
and 6 inserted more wrong ones. A wider beam was slower and did not help.

## Consequences
- Transcribing takes about twice as long when the list is not empty.
- A term can replace words that sound the same ("data bricks" became "Databricks").
- Beam search sometimes joins sentences with commas where greedy ends them.
- Some terms are still missed ("Qdrant" in every voice).
- Changes apply to new transcripts, not saved ones.
