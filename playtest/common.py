"""Stable IDs, provenance, and atomic files. No project or engine imports."""

import contextlib
import datetime as dt
import gzip
import hashlib
import json
import math
import os
import random
import re
import tempfile
from pathlib import Path

from . import ROOT


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def digest(obj):
    return hashlib.sha256(compact(obj).encode()).hexdigest()


def seed(*parts):
    return int(digest(list(parts))[:13], 16)


def stream(*parts):
    return random.Random(seed(*parts))


def clean_id(s):
    if not isinstance(s, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,118}", s):
        raise ValueError(f"unsafe identifier {s!r}")
    return s


def load(p):
    p = Path(p)
    with gzip.open(p, "rt", encoding="utf-8") if p.suffix == ".gz" else p.open(encoding="utf-8") as f:
        return json.load(f)


def atomic(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent, prefix="." + p.name[:35], delete=False) as tmp:
        if isinstance(data, str):
            data = data.encode()
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, p)


def dump(p, val):
    p = Path(p)
    raw = compact(val).encode()
    if p.suffix == ".gz":
        raw = gzip.compress(raw, compresslevel=3, mtime=0)
    atomic(p, raw)


def files_hash(root, files):
    root = Path(root)
    return digest(
        [
            (f.relative_to(root).as_posix(), hashlib.sha256(f.read_bytes()).hexdigest())
            for f in sorted(files)
            if f.is_file() and not f.is_symlink()
        ]
    )


def code_hash(adapter):
    paths = [
        ROOT / "playtest" / f
        for f in ("driver.gd", "bridge.py", "policy.py", "engine.py", "common.py", "profiles.py")
    ]
    paths += list((ROOT / "adapters" / clean_id(adapter)).glob("*.gd"))
    paths += [ROOT / "adapters" / adapter / "adapter.json"]
    return files_hash(ROOT, paths)


def merge(a, b):
    data = dict(a)
    for k, v in b.items():
        data[k] = merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return data


def as_path(s):
    return Path(s).expanduser().resolve()


def exp_path(s):
    if not s:
        raise ValueError("Specify --experiment ID or folder")
    p = as_path(s)
    if not (p / "manifest.json").is_file():
        p = ROOT / "experiments" / clean_id(str(s))
    if not (p / "manifest.json").is_file():
        raise ValueError(f"Unknown experiment {s}")
    return p


def clamp(x, lower=0.0, upper=1.0):
    return max(lower, min(upper, x))


def finite(x):
    return x is not None and math.isfinite(x)


@contextlib.contextmanager
def writer(path):
    import fcntl

    with (Path(path) / ".writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another process is running this experiment")
        yield
