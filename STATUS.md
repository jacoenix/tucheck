# STATUS

## Done
- created focused paircheck project
- added CSV reader with semicolon detection and pair columns
- added reposiTUm search module
- added pairwise checker skeleton
- added CLI skeleton

## Current step
- section-3 fixed-pool allocation now uses staged/cached conflict evaluation instead of eager full-pool checking
- tests/docs updated for pool selection, conflict repair, bounded conflict checks, and upgraded section-3 UI

## Recent result
- positive check works on a known real pair: Alexander Pechhacker + Georg Schitter -> Ja
- web UI has batch upload, single-check mode, and a stronger section-3 result view with coverage/status metrics plus waiting feedback during calculation
- fixed-pool repair remains strict: same selected active pool, no reserve jurors outside it

## Next
- verify locally with real applicant/juror sheets and compare perceived runtime on a larger round
- only add true async/server-side progress later if Ian explicitly wants background jobs
