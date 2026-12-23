"""Print the ChirpDeck version from backend/chirpdeck/__init__.py."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INIT = ROOT / "backend" / "chirpdeck" / "__init__.py"


def read_version() -> str:
    tree = ast.parse(INIT.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__version__":
                    value = ast.literal_eval(node.value)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
    raise SystemExit(f"Could not read __version__ from {INIT}")


if __name__ == "__main__":
    print(read_version())
