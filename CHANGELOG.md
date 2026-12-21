# Changelog

## Unreleased

- **Added** Five static dealer GEX formations, signed strike profiles, key levels, and mirrored contract paths.
- **Added** Optional structural scores (+1 boost, 0 neutral, −1 penalty) and matching factors through `assess_structure(result)` and `--score`. Default analysis output is unchanged.
- **Added** Python and CLI access to local snapshots and the Nightwatch Data API, with an offline comparison across three synthetic contracts.
- **Rollback** The library stores no account or trading state. Remove the package from the virtual environment with `python -m pip uninstall nightwatch-contour`.
