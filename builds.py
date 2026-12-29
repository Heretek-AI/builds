#!/usr/bin/env python3
"""Build portable, ready-to-run bundles from the recipes in recipes/.

  builds.py list                     the recipes
  builds.py plan [NAME...] [--force] what needs building, as JSON for the workflow
  builds.py build NAME [--ref TAG]   build, bundle, check, test and pack one recipe

A recipe is a folder with recipe.toml, build.sh, test.sh and README.md. docs/recipes.md explains the fields.
Needs Python 3.11+, git, tar, docker, patchelf and binutils.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = Path(os.environ.get("BUILDS_WORK", ROOT / ".work"))
ROCM_URL = "https://stable.repo.amd.com/rocm/core/tarball/therock-dist-linux-{gpu}-{version}.tar.gz"

# The only libraries a bundle may take from the user's system. Everything else is shipped with it.
SYSTEM_LIBS = {
    "libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0", "librt.so.1", "libresolv.so.2", "libutil.so.1",
    "ld-linux-x86-64.so.2", "libgcc_s.so.1", "libstdc++.so.6",
}
# The newest versions of those that Ubuntu 22.04 has. A bundle that needs newer ones would not start there.
MAX_SYMBOLS = {"GLIBC": (2, 35), "GLIBCXX": (3, 4, 30), "CXXABI": (1, 3, 13), "GCC": (12, 0, 0)}
REQUIRED = {"name", "summary", "homepage", "license", "repo", "tag", "revision", "image", "programs", "test_images"}


class BuildError(Exception):
    """A problem to report without a traceback."""


def run(*cmd, **kw):
    print("+", shlex.join(str(c) for c in cmd), file=sys.stderr, flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def output(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


# --- recipes ---------------------------------------------------------------------------------------------------------

def load(name):
    folder = ROOT / "recipes" / name
    path = folder / "recipe.toml"
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) or not path.is_file():
        raise BuildError(f"no recipe called {name!r}")
    recipe = tomllib.loads(path.read_text())
    if missing := REQUIRED - recipe.keys():
        raise BuildError(f"{path}: missing {', '.join(sorted(missing))}")
    if recipe["name"] != name:
        raise BuildError(f"{path}: name is {recipe['name']!r}, but the folder is {name!r}")
    if "@sha256:" not in recipe["image"]:
        raise BuildError(f"{path}: image must be pinned with @sha256:")
    for file in ("build.sh", "test.sh", "README.md"):
        if not (folder / file).is_file():
            raise BuildError(f"{folder / file} is missing")
    recipe["folder"] = folder
    return recipe


def recipe_names():
    return sorted(p.parent.name for p in (ROOT / "recipes").glob("*/recipe.toml"))


def newest_tag(tags, pattern):
    """The highest version among tags, as (tag, version). pattern has one group: the version, digits and dots."""
    found = []
    for tag in tags:
        if m := re.fullmatch(pattern, tag):
            found.append((tuple(int(n) for n in m[1].split(".")), tag, m[1]))
    if not found:
        raise BuildError(f"no tag matches {pattern}")
    return max(found)[1:]


def resolve(recipe, ref=None):
    """The upstream release to build: the newest one, or ref."""
    lines = output("git", "ls-remote", "--tags", "--refs", recipe["repo"]).splitlines()
    tags = [line.split("refs/tags/", 1)[1] for line in lines]
    if ref and ref not in tags:
        raise BuildError(f"{recipe['repo']} has no tag {ref}")
    return newest_tag([ref] if ref else tags, recipe["tag"])


def release_tag(recipe, version):
    return f"{recipe['name']}-{version}-{recipe['revision']}"


def is_released(tag):
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return False
    p = subprocess.run(["gh", "api", f"repos/{repo}/releases/tags/{tag}"], capture_output=True, text=True,
                       check=False)
    if p.returncode == 0:
        return True
    if "HTTP 404" in p.stderr:
        return False
    raise BuildError(f"could not check for release {tag}: {p.stderr.strip()}")


def plan(names, force):
    jobs = []
    for name in names or recipe_names():
        recipe = load(name)
        ref, version = resolve(recipe)
        tag = release_tag(recipe, version)
        if force or not is_released(tag):
            jobs.append({"name": name, "ref": ref, "version": version, "tag": tag,
                         "preview": recipe.get("preview", False)})
    return jobs


# --- fetching --------------------------------------------------------------------------------------------------------

def fetch_source(recipe, ref, dest):
    if dest.exists():
        shutil.rmtree(dest)
    run("git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "--branch", ref, "--recurse-submodules",
        "--shallow-submodules", recipe["repo"], dest)
    return output("git", "-C", dest, "rev-parse", "HEAD").strip()


def fetch_rocm(rocm, gpu):
    """AMD's ROCm for one GPU, unpacked. It is about 9 GB, so parts the recipe names in `skip` are left out."""
    if given := os.environ.get("BUILDS_ROCM"):  # a copy already on this machine
        return Path(given)
    dest = WORK / "rocm" / f"{rocm['version']}-{gpu}"
    if (dest / ".complete").exists():
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    url = ROCM_URL.format(gpu=gpu, version=rocm["version"])
    print(f"downloading {url}", file=sys.stderr, flush=True)
    skip = [f"--exclude={p}" for p in rocm.get("skip", [])]
    digest = hashlib.sha256()
    with subprocess.Popen(["tar", "-xz", "-C", dest, *skip], stdin=subprocess.PIPE) as tar:
        with urllib.request.urlopen(url, timeout=120) as r:
            while chunk := r.read(1 << 20):
                digest.update(chunk)
                tar.stdin.write(chunk)
        tar.stdin.close()
        if tar.wait():
            raise BuildError("could not unpack ROCm")
    if digest.hexdigest() != rocm["sha256"]:
        shutil.rmtree(dest)
        raise BuildError(f"{url}: sha256 is {digest.hexdigest()}, the recipe expects {rocm['sha256']}")
    (dest / ".complete").touch()
    return dest


# --- containers ------------------------------------------------------------------------------------------------------

def container_image(base, packages):
    """base with packages installed. Kept under a name made from both, so it is only made once."""
    if not packages:
        return base
    names = shlex.join(packages)
    dockerfile = (f"FROM {base}\n"
                  "RUN if command -v apt-get >/dev/null; then apt-get update && DEBIAN_FRONTEND=noninteractive "
                  f"apt-get install -y --no-install-recommends {names} && rm -rf /var/lib/apt/lists/*; "
                  f"else dnf install -y --setopt=install_weak_deps=False {names} && dnf clean all; fi\n")
    tag = "builds-env:" + hashlib.sha256(dockerfile.encode()).hexdigest()[:16]
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True, check=False).returncode:
        run("docker", "build", "-t", tag, "-", input=dockerfile, text=True)
    return tag


def in_container(image, script, mounts, env=None, network="none", workdir="/"):
    cmd = ["docker", "run", "--rm", "--network", network, "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
           "-w", workdir, "-v", f"{script}:/run.sh:ro"]
    for source, target in mounts.items():
        cmd += ["-v", f"{source}:{target}"]
    for key, value in (env or {}).items():
        cmd += ["-e", f"{key}={value}"]
    run(*cmd, image, "sh", "-eu", "/run.sh")


# --- bundling --------------------------------------------------------------------------------------------------------

def is_elf(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as f:
        return f.read(4) == b"\x7fELF"


def elf_files(folder):
    return sorted(p for p in folder.rglob("*") if is_elf(p))


def parse_dynamic(text):
    """The libraries a file needs, and where it looks for them, from `readelf -d`."""
    needed = re.findall(r"\(NEEDED\)[^\[\n]*\[([^\]\n]+)\]", text)
    rpath = re.findall(r"\((?:RPATH|RUNPATH)\)[^\[\n]*\[([^\]\n]*)\]", text)
    return needed, rpath


def dynamic(path):
    return parse_dynamic(output("readelf", "-dW", path))


def too_new(text, limits=None):
    """The symbol versions in `readelf -V` output that are newer than the oldest system we support has."""
    bad = set()
    for family, digits in re.findall(r"\b(GLIBC|GLIBCXX|CXXABI|GCC)_(\d[\d.]*)", text):
        if tuple(int(n) for n in digits.strip(".").split(".")) > (limits or MAX_SYMBOLS)[family]:
            bad.add(f"{family}_{digits}")
    return sorted(bad)


def add_libraries(bundle, sources, extra=()):
    """Copy every library the programs need, and those need in turn, from sources into bundle/lib."""
    lib = bundle / "lib"
    lib.mkdir(exist_ok=True)
    todo = [n for p in elf_files(bundle) for n in dynamic(p)[0]] + list(extra)
    seen = set()
    while todo:
        name = todo.pop()
        if name in seen or name in SYSTEM_LIBS:
            continue
        seen.add(name)
        target = lib / name
        if not target.exists():
            found = next((s / name for s in sources if (s / name).exists()), None)
            if not found:
                raise BuildError(f"a program needs {name}, which is not in ROCm or the build's own output")
            shutil.copy2(found.resolve(), target)
        todo += dynamic(target)[0]
    if not any(lib.iterdir()):
        lib.rmdir()


def make_portable(bundle):
    """Drop debug data, and make every file look for its libraries inside the bundle."""
    lib = bundle / "lib"
    for path in elf_files(bundle):
        path.chmod(path.stat().st_mode | 0o200)
        run("strip", "--strip-debug", path, stdout=subprocess.DEVNULL)
        needed, rpath = dynamic(path)
        if set(needed) - SYSTEM_LIBS:
            run("patchelf", "--force-rpath", "--set-rpath",
                "$ORIGIN" if path.parent == lib else "$ORIGIN/" + os.path.relpath(lib, path.parent), path)
        elif rpath:
            run("patchelf", "--remove-rpath", path)


def check_elf(path, where, present):
    """Why one program or library would not start on another machine."""
    needed, rpaths = dynamic(path)
    for name in sorted(set(needed) - SYSTEM_LIBS - present):
        yield f"{where} needs {name}, which is not in the bundle"
    for rpath in rpaths:
        if any(not part.startswith("$ORIGIN") for part in rpath.split(":")):
            yield f"{where} looks for libraries outside the bundle: {rpath}"
    if bad := too_new(output("readelf", "-VW", path)):
        yield f"{where} needs a newer system than Ubuntu 22.04: {', '.join(bad)}"


def check_bundle(bundle, recipe):
    """Everything that can be proved about a bundle without a GPU. Returns the problems found."""
    problems = []
    present = {p.name for p in (bundle / "lib").glob("*")}
    for path in elf_files(bundle):
        problems += check_elf(path, path.relative_to(bundle), present)
    for name in recipe["programs"]:
        if not os.access(bundle / name, os.X_OK):
            problems.append(f"{name} is missing or cannot be run")
    if gpu := recipe.get("gpu"):
        for name in gpu["programs"]:
            # The name clang gives each GPU's code inside the program. Without it the program has none for that GPU.
            if f"amdgcn-amd-amdhsa--{gpu['target']}".encode() not in (bundle / name).read_bytes():
                problems.append(f"{name} has no GPU code for {gpu['target']}")
    if not any((bundle / "licenses").glob("*")):
        problems.append("no licenses in the bundle")
    return problems


def add_licenses(bundle, source, recipe, rocm):
    folder = bundle / "licenses"
    folder.mkdir(exist_ok=True)
    for path in sorted(source.iterdir()):
        if path.is_file() and re.match(r"(?i)(licen[sc]e|copying|notice)", path.name):
            shutil.copy2(path, folder / f"{recipe['name']}-{path.name}")
    if rocm:
        for name in recipe["rocm"]["licenses"]:
            found = sorted((rocm / "share/doc" / name).glob("*[Ll][Ii][Cc][Ee][Nn][Ss][Ee]*"))
            if not found:
                raise BuildError(f"ROCm has no license file for {name}")
            for path in found:
                shutil.copy2(path, folder / f"rocm-{name}-{path.name}")


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pack(bundle, dist):
    """A .tar.gz with nothing in it that depends on when or by whom it was made, and its checksum."""
    dist.mkdir(parents=True, exist_ok=True)
    archive = dist / f"{bundle.name}.tar.gz"
    with archive.open("wb") as f:
        tar = subprocess.Popen(["tar", "--sort=name", "--owner=0", "--group=0", "--numeric-owner", "--mtime=@0", "-c",
                                "-C", bundle.parent, bundle.name], stdout=subprocess.PIPE)
        with tar.stdout:
            run("gzip", "-9n", stdin=tar.stdout, stdout=f)
        if tar.wait():
            raise BuildError("tar failed")
    (dist / f"{archive.name}.sha256").write_text(f"{sha256(archive)}  {archive.name}\n")
    return archive


def notes(recipe, info, archive):
    folder = archive.name.removesuffix(".tar.gz")
    lines = [f"{recipe['summary']}", ""]
    if recipe.get("preview"):
        lines += ["> **Preview.** This passed every check that works without a graphics card, but has not run on one.", ""]
    lines += [f"Built from [{recipe['name']} {info['version']}]({recipe['repo'].removesuffix('.git')}/tree/{info['commit']}).",
              "", "```sh", f"tar -xzf {archive.name}", f"cd {folder}", "cat README.md", "```", "",
              "| | |", "|---|---|", "| Runs on | 64-bit Intel/AMD Linux: Ubuntu 22.04+, Debian 12+, Fedora 36+ |"]
    if "gpu" in recipe:
        lines += [f"| Graphics | {recipe['gpu']['name']} (`{recipe['gpu']['target']}`) |",
                  f"| ROCm | {recipe['rocm']['version']}, included |"]
    lines += [f"| Tested in | {', '.join(i.split('@')[0] for i in recipe['test_images'])} |",
              f"| SHA-256 | `{sha256(archive)}` |", ""]
    return "\n".join(lines)


def build(name, ref):
    recipe = load(name)
    ref, version = resolve(recipe, ref)
    work = WORK / name
    source, bundle_root, cache = work / "source", work / "bundle", work / "cache"
    if bundle_root.exists():
        shutil.rmtree(bundle_root)
    gpu = recipe.get("gpu")
    parts = [release_tag(recipe, version), "linux-x86_64"] + ([gpu["target"]] if gpu else [])
    bundle = bundle_root / "-".join(parts)
    bundle.mkdir(parents=True)
    cache.mkdir(parents=True, exist_ok=True)

    commit = fetch_source(recipe, ref, source)
    rocm = fetch_rocm(recipe["rocm"], gpu["target"]) if gpu else None
    image = container_image(recipe["image"], recipe.get("packages", []))
    mounts = {source: "/source", bundle: "/bundle", cache: "/cache"}
    if rocm:
        mounts[rocm] = "/opt/rocm:ro"
    env = {"VERSION": version, "JOBS": os.cpu_count()}
    fetch = recipe["folder"] / "fetch.sh"
    if fetch.is_file():
        in_container(image, fetch, mounts, env, network="bridge", workdir="/source")
    in_container(image, recipe["folder"] / "build.sh", mounts, env, workdir="/source")

    libraries = [rocm / d for d in ("lib", "lib/rocm_sysdeps/lib", "lib/llvm/lib")] if rocm else []
    add_libraries(bundle, libraries, recipe.get("extra_libraries", []))
    make_portable(bundle)
    add_licenses(bundle, source, recipe, rocm)
    shutil.copy2(recipe["folder"] / "README.md", bundle / "README.md")
    info = {"name": name, "version": version, "revision": recipe["revision"], "source": recipe["repo"], "tag": ref,
            "commit": commit, "image": recipe["image"], "preview": recipe.get("preview", False)}
    if gpu:
        info |= {"gpu": gpu["target"], "rocm": recipe["rocm"]["version"]}
    (bundle / "build.json").write_text(json.dumps(info, indent=2) + "\n")

    if problems := check_bundle(bundle, recipe):
        raise BuildError("the bundle is not portable:\n  " + "\n  ".join(problems))
    for base in recipe["test_images"]:
        print(f"testing in {base}", file=sys.stderr, flush=True)
        in_container(container_image(base, recipe.get("test_packages", [])), recipe["folder"] / "test.sh",
                     {bundle: "/bundle:ro"}, {"VERSION": version}, workdir="/bundle")
    dist = ROOT / "dist" / name
    if dist.exists():
        shutil.rmtree(dist)
    archive = pack(bundle, dist)
    (dist / "notes.md").write_text(notes(recipe, info, archive))
    print(f"{archive} ({archive.stat().st_size / 1e6:.0f} MB)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    p = sub.add_parser("plan")
    p.add_argument("names", nargs="*")
    p.add_argument("--force", action="store_true", help="include recipes whose release already exists")
    p = sub.add_parser("build")
    p.add_argument("name")
    p.add_argument("--ref", help="an upstream tag, instead of the newest release")
    a = ap.parse_args()
    if a.command == "list":
        for name in recipe_names():
            print(f"{name:20} {load(name)['summary']}")
    elif a.command == "plan":
        print(json.dumps(plan(a.names, a.force)))
    else:
        build(a.name, a.ref)


if __name__ == "__main__":
    try:
        main()
    except BuildError as e:
        sys.exit(f"error: {e}")
    except subprocess.CalledProcessError as e:
        sys.exit(f"error: {shlex.join(str(c) for c in e.cmd)} failed ({e.returncode})\n{e.stderr or ''}")
