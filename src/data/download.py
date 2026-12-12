"""Download the pinned CardHistory-Fraud release with resumable transfers."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess


REVISION = "71136b34bbb14fc7b6e96de86f3a8dc9c6d9ef2a"
SOURCE = "https://huggingface.co/datasets/toloka/CardHistory-Fraud"
FILES = (
    "README.md", "FINGERPRINT.json", "LICENSE", "NOTICE",
    "episodes.parquet", "reissues.parquet",
    *(f"data/part-{index:02d}.parquet" for index in range(13)),
)


def download(root, name):
    destination = root / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        partial = destination.with_name(destination.name + ".part")
        subprocess.run(
            [
                "curl", "--fail", "--location", "--silent", "--show-error",
                "--retry", "3", "--connect-timeout", "20", "--continue-at", "-",
                "--output", str(partial), f"{SOURCE}/resolve/{REVISION}/{name}",
            ],
            check=True,
        )
        partial.replace(destination)
    digest = hashlib.sha256()
    with destination.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": name, "bytes": destination.stat().st_size, "sha256": digest.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        files = list(pool.map(lambda name: download(args.output, name), FILES))
    manifest = {"source": SOURCE, "revision": REVISION, "files": files}
    temporary = args.output / "download_manifest.json.tmp"
    temporary.write_text(json.dumps(manifest, indent=2) + "\n")
    temporary.replace(args.output / "download_manifest.json")
    print(f"Downloaded and hashed {len(files)} files at {REVISION}", flush=True)


if __name__ == "__main__":
    main()
