# Runs in each test system without network access or a graphics card: the bundle in /bundle.

# Starting osmos-serve loads all of ROCm, so this fails if any library is missing.
for program in osmos-serve osmos-api; do
  test "$(bin/$program --version)" = "osmos $VERSION"
done

# ROCm must come from the bundle, not from the system.
ldd bin/osmos-serve | grep -F libamdhip64.so | grep -F /bundle/

# The model installer finds its files and its list of models.
./osmos --list | grep -F osmos1.7b-q4

# The stand-in for Hugging Face's tool fetches a file, and fails when there is none.
mkdir -p /tmp/hub/maker/model/resolve/abc/sub
echo weights > /tmp/hub/maker/model/resolve/abc/sub/file
python3 -m http.server 8000 --bind 127.0.0.1 --directory /tmp/hub 2>/dev/null &
until python3 -c 'import socket; socket.create_connection(("127.0.0.1", 8000))' 2>/dev/null; do sleep 0.1; done
export HF_ENDPOINT=http://127.0.0.1:8000
tools/download/hf download maker/model sub/file --revision abc --local-dir /tmp/got
test "$(cat /tmp/got/sub/file)" = weights
if tools/download/hf download maker/model none --revision abc --local-dir /tmp/got 2>/dev/null; then exit 1; fi
kill $!
