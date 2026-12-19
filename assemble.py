"""Rebuild and verify the Android package from the adjacent parts."""
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / "fog-station-0.2.8-r14-debug.apk"
data = b"".join((root / f"parts/{i:03d}").read_bytes() for i in range(1, 21))
if hashlib.sha256(data).hexdigest() != "8f7030f99736a5a1fdfafcbd05ac0d1fc5c8420ac8b2ce5a9b53edee24dca8c2":
    raise SystemExit("SHA-256 mismatch. Please download the archive again.")
if target.exists():
    if target.read_bytes() != data:
        raise SystemExit("An unrelated file already exists at the destination.")
else:
    with target.open("xb") as out:
        out.write(data)
print("Verified APK:", target)
