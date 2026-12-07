#!/usr/bin/env bash
# Builds the files you attach to a GitHub release.
#   tools/make_release.sh [path/to/app-release.apk]
# Output (in dist/):  btBRIDGE-mac-v<version>.zip, btBRIDGE-<version>.apk (if you pass one), SHA256SUMS.txt
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="$(python3 -c 'import re, pathlib; print(re.search(r"__version__ = \"([^\"]+)\"", pathlib.Path("btbridge/__init__.py").read_text()).group(1))')"
APK="${1:-}"
mkdir -p dist
rm -f dist/btBRIDGE-mac-v"$VERSION".zip dist/SHA256SUMS.txt

python3 - "$VERSION" <<'PY'
import hashlib, os, sys, zipfile
from pathlib import Path

version = sys.argv[1]
SKIP_DIRS = {".git", ".venv", "dist", "build", "__pycache__", ".idea", ".gradle", ".github", ".DS_Store"}
SKIP_SUFFIX = (".apk", ".aab", ".jks", ".keystore", ".pyc", ".iml")
out = Path("dist") / f"btBRIDGE-mac-v{version}.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (root.endswith("sender_android") and d == "build")
                   and not (root.endswith("sender_android/app") and d == "build")]
        for name in files:
            if name in SKIP_DIRS or name.endswith(SKIP_SUFFIX) or name == "local.properties" or name == "SHA256SUMS.txt":
                continue
            path = Path(root) / name
            info = zipfile.ZipInfo.from_file(path, str(Path("btBRIDGE") / path))
            info.external_attr = (os.stat(path).st_mode & 0xFFFF) << 16        # keep the executable bits
            z.writestr(info, path.read_bytes(), zipfile.ZIP_DEFLATED)
print("created", out)
PY

if [[ -n "$APK" ]]; then
  [[ -f "$APK" ]] || { echo "APK not found: $APK" >&2; exit 1; }
  # An APK made by Android Studio's Run button is flagged "test only" and nobody else can install it.
  if unzip -p "$APK" AndroidManifest.xml 2>/dev/null | strings | grep -q testOnly; then
    echo "This APK is marked test-only (it came from the Run button). Build it with Build -> Build APK(s)" >&2
    echo "or Build -> Generate Signed App Bundle / APK instead, then run this again." >&2
    exit 1
  fi
  cp "$APK" "dist/btBRIDGE-$VERSION.apk"
  echo "copied APK -> dist/btBRIDGE-$VERSION.apk"
fi

python3 - <<'PY'
import hashlib
from pathlib import Path
lines = []
for f in sorted(Path("dist").iterdir()):
    if f.suffix in (".zip", ".apk"):
        lines.append(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}")
Path("dist/SHA256SUMS.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
PY
echo
echo "Attach everything in dist/ to the GitHub release."
