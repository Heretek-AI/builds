# Adding a project

Make a folder `recipes/<name>/` with these files. The two that exist are good to copy from.

| File | What it does |
| --- | --- |
| `recipe.toml` | Where the source is and what the result must contain |
| `build.sh` | Compiles the source in `/source` and puts the result in `/bundle`. No network access. |
| `test.sh` | Proves the result in `/bundle` works, in each test system. No network access. |
| `README.md` | Goes into the download: what someone needs, and how to run it |
| `fetch.sh` | Optional. Runs before `build.sh`, with network access, to download dependencies into `/cache`. |

The scripts run with `sh -eu`, so they stop at the first command that fails. They get `VERSION` (the upstream version), and `build.sh` and `fetch.sh` also get `JOBS` (how many processors there are).

## recipe.toml

| Field | Meaning |
| --- | --- |
| `name` | The folder's name |
| `summary`, `homepage`, `license` | Shown to people |
| `repo` | The upstream git repository |
| `tag` | A pattern for upstream's release tags. The part in brackets is the version, digits and dots only. |
| `revision` | Starts at 1. Raise it to publish the same upstream version again. |
| `preview` | `true` until someone has run the result on real hardware |
| `image` | The container to compile in, pinned with `@sha256:`. Use Ubuntu 22.04 or something as old. |
| `packages` | System packages to install in it |
| `programs` | Files that must be there and be runnable |
| `test_images`, `test_packages` | The systems to test in, and what `test.sh` needs there |
| `extra_libraries` | Libraries the program loads by itself while running, which can't be found automatically |
| `[gpu]` | `name` for people, AMD's `target` such as `gfx1151`, and the `programs` that must contain code for it |
| `[rocm]` | The `version` and `sha256` of AMD's download, parts to `skip`, and whose `licenses` to include |

Libraries from ROCm are found and copied into the download automatically.

## Trying it

You need Linux, Docker, `patchelf`, `binutils` and Python 3.11 or newer.

```sh
python3 builds.py build <name>
```

The result is in `dist/<name>/`. A pull request builds the recipes it changes in the same way, without publishing them.
