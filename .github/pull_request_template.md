## What this changes

<!-- One or two sentences. What is different after this merges? -->

## Why

<!-- The problem it solves. Link an issue if there is one. -->

## Notes for the reviewer

<!-- Anything they would otherwise have to discover: a behaviour change, a
     new default, a trade-off you considered and rejected. -->

## Checklist

- [ ] `python -m pytest` passes
- [ ] `ruff check .` is clean
- [ ] Tests added or updated for the change
- [ ] `CHANGELOG.md` updated under `## [Unreleased]` (if behaviour changed)
- [ ] New config options are registered in `env.py`'s `VARIABLES` table and documented in `docs/CONFIGURATION.md`
- [ ] No new runtime dependency (or the PR explains why one is unavoidable)
