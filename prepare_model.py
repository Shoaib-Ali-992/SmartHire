"""Verify bundled MiniLM or fetch pinned artifacts for a source-only build."""

import hashlib
from pathlib import Path
import tempfile
import shutil
from urllib.request import urlopen

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
BASE = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}/"
ARTIFACTS = {
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def prepare(folder):
    folder.mkdir(exist_ok=True)
    for path, expected in ARTIFACTS.items():
        target = folder / Path(path).name
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=folder) as scratch:
                dest = Path(scratch) / "download"
                with urlopen(BASE + path, timeout=120) as resp, dest.open("wb") as output:
                    shutil.copyfileobj(resp, output)
                if checksum(dest) != expected:
                    raise SystemExit("Unexpected model artifact. Check the model source.")
                dest.replace(target)
        if checksum(target) != expected:
            raise SystemExit("Model verification failed for " + target.name)
        print("Verified", target.name)


if __name__ == "__main__":
    prepare(Path(__file__).parent / "model")
