# 04 Conventions

> Preserve observable timing, bounded lifecycle and accurate quality reporting.

## Code and contracts

- Keep HTTP controls in the server and media ownership in the session; place provider behavior in its adapter.
- Feed A2C from the committed translated-audio ledger. Never substitute source audio. Explicit visual recovery holds can retain an old mouth pose beneath ongoing translated speech, but must be labelled and excluded from fresh replacement counts.
- Keep queues and diagnostic windows bounded. Preserve cancellation and cleanup when adding async work.
- Describe failures with named components and safe allowlisted metadata. Raw provider exception strings may contain secrets.
- Keep page load passive; source capture/provider calls begin only after explicit Start.

## Verification

- Add meaningful checks for changed timing, lifecycle, authentication or geometry behavior.
- Distinguish delivered FPS from generated replacement coverage; neither proves phoneme alignment or realistic appearance.
- Use short, opt-in live tests under the existing shared resource slice.
- Report provider, input, GPU and resource conditions with measured results.

## Documentation and Git

- Update the owning project document with substantive code changes, then its relevant L1 summary and L0 Last Reviewed date.
- Keep `docs/ai` an index over current how-tos and design decisions. Do not append session diaries, incident timelines or commit histories here.
- Link to one owner for a fact instead of copying detailed specifications into every layer.
- Keep private runtime assets out of Git. No AI attribution in commit messages.

## Related Deep Dives

- [Repository rules](../../../AGENTS.md)
- [Runtime design](../../design.md)
- [Validation scope](../../validation.md)
