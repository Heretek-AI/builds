# AGENTS.md

This repository publishes portable builds of other people's projects. People run the results as downloaded, so a build that looks fine but doesn't work is worse than no build.

- `builds.py` is the whole pipeline. `recipes/<name>/` holds what differs between projects. `docs/recipes.md` explains the fields.
- Keep project-specific logic out of `builds.py`, and shared logic out of recipes.
- Never weaken a check in `check_bundle` or a `test.sh` to make a build pass. Fix the recipe.
- Never remove `preview = true` unless the build has run on the hardware it is for.
- A release is never replaced. To publish a fix for the same upstream version, raise `revision`.
- Write READMEs and release notes in plain English, for someone who doesn't compile software.

Before opening a pull request:

```sh
python3 -m unittest discover tests
uvx ruff@0.17.8 check --line-length 120 .
uvx --from shellcheck-py==0.11.0.1 shellcheck --shell=sh recipes/*/*.sh
uvx zizmor@1.33.1 .
```
