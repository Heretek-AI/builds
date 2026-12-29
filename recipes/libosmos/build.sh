# Runs in the build container without network access: source in /source, ROCm in /opt/rocm, result into /bundle.

# Newer ROCm compilers warn that libosmos uses old names for some functions. Keep that one warning a warning.
# _GNU_SOURCE: Ubuntu 22.04's C library only offers some functions (memmem) when asked for them.
make -j"$JOBS" serve api HIP_ARCH=gfx1151 CC="gcc-12 -D_GNU_SOURCE=" HIPCC="/opt/rocm/bin/hipcc -Wno-error=hip-deprecated-builtins"

mkdir -p /bundle/bin /bundle/tools
cp bin/osmos-serve bin/osmos-api /bundle/bin/

# libosmos's own installer downloads models and writes their settings. It reads version numbers and data
# types from the C headers.
cp -R include /bundle/
cp -R tools/install tools/convert /bundle/tools/
rm -f /bundle/tools/*/test_*.py

cat > /bundle/osmos <<'SH'
#!/bin/sh
# Download a model and run it. --no-build: the programs are already here.
here=$(CDPATH='' cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)
PATH=$PATH:$here/tools/download
export PATH
exec python3 "$here/tools/install/osmos_install.py" --no-build "$@"
SH
chmod 755 /bundle/osmos

# libosmos fetches big files itself, but wants Hugging Face's own tool for the small ones. This stands in
# for it, so nobody has to install that. libosmos checks the SHA-256 of every file afterwards.
mkdir /bundle/tools/download
cat > /bundle/tools/download/hf <<'PY'
#!/usr/bin/env python3
"""hf download REPO PATH --revision REVISION --local-dir FOLDER, and nothing else."""
import os
import shutil
import sys
import urllib.request

_, _, repo, path, _, revision, _, folder = sys.argv
site = os.environ.get("HF_ENDPOINT", "https://huggingface.co")
target = os.path.join(folder, path)
os.makedirs(os.path.dirname(target), exist_ok=True)
with urllib.request.urlopen(f"{site}/{repo}/resolve/{revision}/{path}", timeout=60) as reply, open(target + ".part", "wb") as out:
    shutil.copyfileobj(reply, out)
os.replace(target + ".part", target)
PY
chmod 755 /bundle/tools/download/hf
