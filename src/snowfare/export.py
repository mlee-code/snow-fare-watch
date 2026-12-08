"""Exporta docs/data/*.json (alimenta a página). Escrita atômica: nunca deixa JSON pela metade."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        json.loads(Path(tmp).read_text(encoding="utf-8"))  # valida antes de trocar
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def export(summary: dict, history: dict, out_dir: Path) -> list[Path]:
    paths = [out_dir / "summary.json", out_dir / "history.json"]
    write_json_atomic(paths[0], summary)
    write_json_atomic(paths[1], history)
    return paths
