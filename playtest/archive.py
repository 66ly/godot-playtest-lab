"""Optional private, local snapshot of only the reviewed headless input files."""

import shutil
import tempfile
from pathlib import Path

from . import ROOT
from .bridge import adapter_for, probe, source_files
from .common import files_hash


def snapshot(project, exe=None, adapter=None):
    meta = probe(project, exe, adapter)
    if not meta["adapter"] or meta["blockers"]:
        raise ValueError("snapshot requires a reviewed offline adapter")
    folder = Path(meta["project"])
    spec = adapter_for(folder, meta["adapter"])[1]
    digest = meta["source_hash"]
    target = ROOT / "archives" / digest
    if target.is_relative_to(folder):
        raise ValueError("lab must be outside the game")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            staged = Path(tmp) / "source"
            for f in source_files(folder, spec):
                d = staged / f.relative_to(folder)
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, d)
            if files_hash(staged, source_files(staged, spec)) != digest:
                raise ValueError("source changed while copying")
            (staged / ".gdignore").touch()
            staged.rename(target)
    if files_hash(target, source_files(target, spec)) != digest:
        raise ValueError("archived project changed")
    return dict(
        source_hash=digest,
        folder=str(target),
        files=len(source_files(target, spec)),
        scope="本地无头规则副本，无个人存档与美术资源",
    )
