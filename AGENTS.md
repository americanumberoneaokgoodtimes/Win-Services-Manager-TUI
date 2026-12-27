<!-- gortex:communities:start -->
## Community Skills

| Area | Description | Explore |
|------|-------------|---------|
| Fetch Metrics | 20 symbols | `analyze(operation:"communities", id:"community-2")` |
| Load All Profiles | 19 symbols | `analyze(operation:"communities", id:"community-5")` |
| Show Service Detail | 16 symbols | `analyze(operation:"communities", id:"community-7")` |
| Get | 15 symbols | `analyze(operation:"communities", id:"community-4")` |
| Apply Sort | 12 symbols | `analyze(operation:"communities", id:"community-9")` |
| Cycle Mode | 11 symbols | `analyze(operation:"communities", id:"community-3")` |
| Toggle Run State | 5 symbols | `analyze(operation:"communities", id:"community-8")` |
| Append | 5 symbols | `analyze(operation:"communities", id:"community-6")` |
| Isuseranadmin | 4 symbols | `analyze(operation:"communities", id:"community-10")` |
| Psutil | 3 symbols | `analyze(operation:"communities", id:"community-1")` |
| Msvcrt | 3 symbols | `analyze(operation:"communities", id:"community-0")` |

<!-- gortex:communities:end -->

## Engineering & Review Practices

- **Reconcile before deduplicating**: When consolidating inline code into an existing module, diff both copies first so bug fixes in either copy (e.g., prorated `threads`/`conns` in `service_load.py`) are preserved.
- **Truncate plain text, never ANSI-wrapped strings**: Compute visible widths and slice user/status text *before* adding ANSI escape sequences so `\033[0m` is never clipped and status bars never wrap.
- **Keep the UI loop non-blocking**: Run multi-service `sc`/PowerShell operations in a background thread guarded by `_pending_op` with live status-bar feedback.
- **Verify with graph + tests**: After edits, run `gortex` `change`/`sast`/`cycles` and `python -m unittest discover -s tests -v`.
