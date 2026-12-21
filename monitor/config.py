import tomllib
from pathlib import Path
from typing import Any

def load(path: str = "config.toml") -> dict[str, Any]:
    with open(Path(path), "rb") as f:
        return tomllib.load(f)
