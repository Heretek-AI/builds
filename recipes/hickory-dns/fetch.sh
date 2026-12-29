# Runs in the build container with network access, before build.sh: download the dependencies Cargo.lock names.
export CARGO_HOME=/cache/cargo
cargo fetch --locked --target x86_64-unknown-linux-gnu
