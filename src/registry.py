"""Load and describe independent model bundles."""

import json
from pathlib import Path


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


class ModelRegistry:
    def __init__(self, root):
        self.root = Path(root)

    def entries(self):
        return [json.loads(path.read_text()) for path in sorted(self.root.glob("*/bundle.json"))]

    def best(self):
        entries = [entry for entry in self.entries()
                   if not entry["experiment"].get("validation_only")]
        if not entries:
            raise LookupError("No completed model bundles")
        return max(entries, key=lambda item: (item["validation_ap"], item["id"]))

    def get(self, bundle_id):
        if not bundle_id or Path(bundle_id).name != bundle_id or bundle_id in (".", ".."):
            raise ValueError("Invalid bundle ID")
        root = self.root / bundle_id
        return root, json.loads((root / "bundle.json").read_text())
