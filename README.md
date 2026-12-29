# builds

Ready-to-run downloads of projects that are hard to compile. Each one is a single file: unpack it and run it. Everything it needs is inside, including AMD's ROCm for the ones that use a graphics card.

| Project | What it is | Runs on |
| --- | --- | --- |
| [libosmos](recipes/libosmos/README.md) (preview) | Runs large AI models at home, with an OpenAI-compatible API | AMD Strix Halo (Ryzen AI Max) |
| [Hickory DNS](recipes/hickory-dns/README.md) | A DNS server written in Rust | Any 64-bit Intel or AMD machine |

Get them from [Releases](../../releases). They work on Ubuntu 22.04 and newer, Debian 12 and newer, and current Fedora.

**Preview** means the download passed every check that works without a graphics card, but nobody has run it on a real one yet.

## How it works

Every morning, a job looks for new versions of each project. When there is one, it compiles it on an old version of Ubuntu so it also runs on newer systems, adds the libraries it needs, checks that nothing is missing, starts it in clean copies of Ubuntu, Debian and Fedora, and publishes it here. If any step fails, the last good download stays and an issue is opened.

## What we take on

A project gets in when compiling it is a real obstacle and nobody, its own authors included, already offers a good download. It's dropped after 30 days without a working build, or 6 months without activity from its authors.

To add one, see [docs/recipes.md](docs/recipes.md).
