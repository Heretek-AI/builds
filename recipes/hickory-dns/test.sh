# Runs in each test system without network access: the bundle in /bundle.

bin/hickory-dns --version | grep -F "$VERSION"

# The settings file we ship is one this version accepts.
bin/hickory-dns --validate -c named.toml -z /tmp

# Serve one name, and ask for it.
cat > /tmp/test.toml <<'TOML'
listen_addrs_ipv4 = ["127.0.0.1"]
listen_port = 5300

[[zones]]
zone = "example.test"
zone_type = "Primary"
file = "example.zone"
TOML
cat > /tmp/example.zone <<'ZONE'
@   3600 IN SOA ns admin 1 3600 600 86400 3600
@   3600 IN NS  ns
ns  3600 IN A   192.0.2.1
www 3600 IN A   192.0.2.7
ZONE
bin/hickory-dns -c /tmp/test.toml -z /tmp > /tmp/log 2>&1 &
python3 - <<'PY' || { cat /tmp/log; exit 1; }
import socket
import time

query = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x03www\x07example\x04test\x00\x00\x01\x00\x01"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(1)
s.connect(("127.0.0.1", 5300))
for _ in range(20):
    try:
        s.send(query)
        answer = s.recv(512)
        break
    except OSError:  # not listening yet
        time.sleep(0.5)
else:
    raise SystemExit("no answer")
assert answer[:2] == query[:2] and socket.inet_aton("192.0.2.7") in answer, answer
print("answered www.example.test")
PY
