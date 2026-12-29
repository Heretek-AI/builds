# Runs in each test system without network access or a graphics card: the bundle in /bundle.

# Starting osmos-serve loads all of ROCm, so this fails if any library is missing.
for program in osmos-serve osmos-api; do
  test "$(bin/$program --version)" = "osmos $VERSION"
done

# ROCm must come from the bundle, not from the system.
ldd bin/osmos-serve | grep -F libamdhip64.so | grep -F /bundle/

# The model installer finds its files and its list of models.
./osmos --list | grep -F osmos1.7b-q4
