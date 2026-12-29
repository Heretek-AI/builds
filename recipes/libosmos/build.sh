# Runs in the build container without network access: source in /source, ROCm in /opt/rocm, result into /bundle.

# Newer ROCm compilers warn that libosmos uses old names for some functions. Keep that one warning a warning.
# _GNU_SOURCE: Ubuntu 22.04's C library only offers some functions (memmem) when asked for them.
make -j"$JOBS" serve api HIP_ARCH=gfx1151 CC="gcc-12 -D_GNU_SOURCE=" HIPCC="/opt/rocm/bin/hipcc -Wno-error=hip-deprecated-builtins"

mkdir -p /bundle/bin /bundle/include/osmos /bundle/tools
cp bin/osmos-serve bin/osmos-api /bundle/bin/

# libosmos's own installer downloads models and writes their settings. It reads its version from version.h.
cp include/osmos/version.h /bundle/include/osmos/
cp -R tools/install tools/convert /bundle/tools/
rm -f /bundle/tools/*/test_*.py

cat > /bundle/osmos <<'SH'
#!/bin/sh
# Download a model and run it. --no-build: the programs are already here.
here=$(CDPATH='' cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)
exec python3 "$here/tools/install/osmos_install.py" --no-build "$@"
SH
chmod 755 /bundle/osmos
