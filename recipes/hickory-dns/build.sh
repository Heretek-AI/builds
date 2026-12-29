# Runs in the build container without network access: source in /source, result into /bundle.
export CARGO_HOME=/cache/cargo
cargo build --release --locked --offline -p hickory-dns --bin hickory-dns -j "$JOBS"

mkdir -p /bundle/bin
cp target/release/hickory-dns /bundle/bin/

cat > /bundle/named.toml <<'TOML'
# Answers on this machine only, on port 5300, and asks Quad9 for names it doesn't know.
listen_addrs_ipv4 = ["127.0.0.1"]
listen_port = 5300

[[zones]]
zone = "."
zone_type = "External"

[zones.stores]
type = "forward"

[[zones.stores.name_servers]]
ip = "9.9.9.9"
connections = [{ protocol = { type = "udp" } }, { protocol = { type = "tcp" } }]
TOML
