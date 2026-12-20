"""Process boundary: only reviewed adapters are executable. Inspect never launches a game."""

import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import ROOT
from .common import as_path, clean_id, compact, files_hash, load

OMIT = {
    ".godot",
    ".git",
    "node_modules",
    "build",
    "dist",
    ".venv",
    "__pycache__",
    ".cache",
    "addons_disabled",
}
EXTERNAL = re.compile(
    r"\b(?:HTTPRequest|HTTPClient|WebSocketPeer|PacketPeerUDP|StreamPeerTCP|TCPServer|ENetMultiplayerPeer|(?-i:Steam)(?=\s*[.(])|Firebase|InAppStore|JavaScriptBridge|OS\.execute|OS\.create_process|OS\.shell_open|WebRTCPeerConnection|HttpClient|Socket|DllImport)\b|https?://",
    re.I,
)


class AdapterError(Exception):
    pass


class EngineCrash(AdapterError):
    pass


class BudgetTimeout(AdapterError):
    pass


def godot(path=None):
    exe = (
        path
        or os.environ.get("GODOT")
        or shutil.which("godot4")
        or shutil.which("godot")
        or "/Applications/Godot.app/Contents/MacOS/Godot"
    )
    if not Path(exe).is_file():
        raise ValueError("Godot executable missing. Set GODOT or --godot")
    return str(Path(exe).resolve())


def inventory(root):
    for base, folders, names in os.walk(root, followlinks=False):
        base = Path(base)
        folders[:] = sorted(
            d
            for d in folders
            if d not in OMIT and not d.startswith(".") and not (base / d).is_symlink()
        )
        for f in sorted(names):
            p = base / f
            if not p.is_symlink() and f.endswith(
                (".gd", ".cs", ".gdextension", ".tscn", ".tres", ".gdshader")
            ):
                yield p


def adapter_for(root, want=None):
    found = []
    for f in sorted((ROOT / "adapters").glob("*/adapter.json")):
        if want and f.parent.name != want:
            continue
        a = load(f)
        if all(
            (root / n).is_file() and t in (root / n).read_text(errors="replace")
            for n, t in a["match"].items()
        ):
            found.append((f.parent.name, a))
    if len(found) > 1:
        raise ValueError("Ambiguous adapters, choose --adapter")
    if want and not found:
        raise ValueError(f"Adapter {want} does not match this project")
    return found[0] if found else (None, None)


def source_files(root, cfg):
    paths = [root / "project.godot"]
    for name in cfg["copy"]:
        d = root / name
        if d.is_symlink() or not d.resolve().is_relative_to(root):
            raise AdapterError(f"Refused path {d}")
        if d.is_dir():
            for leaf in sorted(d.rglob("*")):
                if leaf.is_symlink():
                    raise AdapterError(f"Refused symlink {leaf}")
                if (
                    leaf.is_file()
                    and not any(n.startswith(".") or n in OMIT for n in leaf.relative_to(root).parts)
                    and leaf.suffix in cfg["suffixes"]
                ):
                    paths.append(leaf)
        elif d.is_file():
            paths.append(d)
    if any(p.is_symlink() or not p.resolve().is_relative_to(root) for p in paths):
        raise AdapterError("Cannot isolate project files")
    return sorted(set(paths))


def probe(project, exe=None, want=None):
    root = as_path(project)
    pg = root / "project.godot"
    if not pg.is_file() or pg.is_symlink():
        raise ValueError(f"Missing project.godot under {root}")
    settings = pg.read_text(errors="replace")

    def prop(key):
        m = re.search(r"^" + re.escape(key) + r"\s*=\s*(.*)$", settings, re.M)
        return m[1].strip().strip('"') if m else None

    name, cfg = adapter_for(root, want)
    allfiles = list(inventory(root))
    tracked = source_files(root, cfg) if cfg else allfiles + [pg]
    effect = []
    random = []
    tests = []
    signals = []
    loops = []
    for f in allfiles:
        rel = f.relative_to(root).as_posix()
        if f.suffix == ".gdextension":
            effect.append(rel)
        if f.suffix not in (".gd", ".cs", ".tscn", ".tres"):
            continue
        src = f.read_text(errors="replace")
        if EXTERNAL.search(src):
            effect.append(rel)
        if "seed" in src or "rand" in src.lower():
            random.append(rel)
        if re.search(
            r"(_physics_process|_PhysicsProcess|_process\(|func (act|step|commit|command|apply_action)\()",
            src,
        ):
            loops.append(rel)
        if re.search(r"(telemetry|ledger|analytics|回放|play_log)", src, re.I):
            signals.append(rel)
        if rel.startswith(("tests/", "test/", "tools/")):
            tests.append(rel)

    def git(*args):
        try:
            cp = subprocess.run(
                ["git", "--no-optional-locks", "-C", str(root), *args],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=12,
            )
            return cp.stdout.strip() if cp.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    conf = re.search(r"(?ms)^\[autoload\]\s*(.*?)(?=^\[|\Z)", settings)
    autoload = conf[1].strip().splitlines() if conf else []
    path = godot(exe)
    build = subprocess.check_output([path, "--version"], text=True, timeout=12).strip()
    selected = set(str(f.relative_to(root)) for f in tracked)
    reviewed = cfg.get("audited", {}) if cfg else {}
    blockers = [
        x
        for x in effect
        if x in selected and reviewed.get(x) != hashlib.sha256((root / x).read_bytes()).hexdigest()
    ]
    if autoload:
        blockers.append("autoload requires separate reviewed copy")
    if cfg and not build.startswith("4."):
        blockers.append("check Godot 4 runtime")
    if cfg and any(x.suffix in (".cs", ".gdextension") for x in tracked):
        blockers.append("native code not reviewed")
    return dict(
        project=str(root),
        name=prop("config/name"),
        main=prop("run/main_scene"),
        autoload=autoload,
        features=prop("config/features"),
        language=sorted({p.suffix for p in allfiles if p.suffix in [".cs", ".gd"]}),
        data=["user:// in private HOME"]
        + [str(p.relative_to(root)) for p in tracked if p.suffix == ".json"],
        git=git("rev-parse", "HEAD"),
        dirty=git("status", "--porcelain=v1", "--untracked-files=normal"),
        adapter=name,
        source_hash=files_hash(root, tracked),
        engine=path,
        engine_version=build,
        loops=loops,
        rng=random,
        telemetry_candidates=signals,
        tests=tests,
        external_candidates=effect,
        blockers=blockers,
        supported=cfg["supported"] if cfg else [],
        unsupported=cfg["unsupported"]
        if cfg
        else ["New local source adapter required. No game was launched."],
        scenarios=cfg.get("scenarios", {}) if cfg else {},
    )


def home_env(path):
    path = Path(path)
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "PATH",
            "LANG",
            "LC_ALL",
            "DISPLAY",
            "WAYLAND_DISPLAY",
            "XDG_RUNTIME_DIR",
            "SYSTEMROOT",
            "WINDIR",
            "USER",
            "LOGNAME",
            "SHELL",
        }
    }
    for k in (
        "HOME",
        "APPDATA",
        "LOCALAPPDATA",
        "TMPDIR",
        "XDG_DATA_HOME",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
    ):
        sub = path / k
        sub.mkdir(parents=True, exist_ok=True)
        env[k] = str(sub)
    return env


def stage_fragments(dst, cfg, allowed):
    """Append selected top-level source members to a trusted, art-free adapter host.

    Used only for views with heavyweight UI inheritance. Fail on API drift.
    Never patch, import or side-load code in the original project.
    """
    for spec in cfg.get("fragments", []):
        src = (dst / spec["source"]).resolve()
        target = dst / clean_id(spec["target"])
        if (
            src not in allowed
            or not target.name.startswith("pt_")
            or not target.is_file()
            or target in allowed
        ):
            raise AdapterError("unreviewed source fragment")
        members = {}
        pat = r"(?m)^(?:func|const|var|static func)\s+([A-Za-z_]\w*)\b[^\n]*(?:\n(?:[ \t]+[^\n]*|(?=\n)))*"
        for match in re.finditer(pat, src.read_text()):
            members[match.group(1)] = match.group(0)
        with target.open("a") as sink:
            for member in spec["members"]:
                if member not in members:
                    raise AdapterError(f"view member missing: {member}")
                sink.write("\n" + members[member] + "\n")


class Godot:
    """Each worker has isolated HOME, project copy and stdio. One episode at a time."""

    def __init__(self, meta, timeout=22):
        root = Path(meta["project"])
        if meta["blockers"] or not meta["adapter"]:
            raise AdapterError(f"Unreviewed or unavailable bridge {meta['blockers']}")
        name, cfg = adapter_for(root, meta["adapter"])
        self.temp = tempfile.TemporaryDirectory(prefix="pt-isolate-")
        self.path = Path(self.temp.name).resolve()
        dst = self.path / "game"
        dst.mkdir()
        paths = source_files(root, cfg)
        for f in paths:
            target = dst / f.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, target)
        if files_hash(dst, [dst / f.relative_to(root) for f in paths]) != meta["source_hash"]:
            raise AdapterError("source changed while copying")
        folder = ROOT / "adapters" / name
        for f in folder.glob("*.gd"):
            if not f.name.startswith("pt_"):
                continue
            if (dst / f.name).exists():
                raise AdapterError("reserved file name collision")
            shutil.copyfile(f, dst / f.name)
        stage_fragments(dst, cfg, {dst / f.relative_to(root) for f in paths})
        if (dst / "pt_driver.gd").exists():
            raise AdapterError("reserved driver collision")
        shutil.copyfile(ROOT / "playtest" / "driver.gd", dst / "pt_driver.gd")
        self.deadline = time.monotonic() + timeout
        self.messages = queue.Queue()
        self.log = []
        self.proc = subprocess.Popen(
            [
                meta["engine"],
                "--headless",
                "--path",
                str(dst),
                "--audio-driver",
                "Dummy",
                "--log-file",
                str(self.path / "engine.log"),
                "--disable-crash-handler",
                "--fixed-fps",
                str(cfg.get("fps", 60)),
                "--script",
                "res://pt_driver.gd",
            ],
            cwd=dst,
            env=home_env(self.path),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=-1,
        )
        self.pump = threading.Thread(target=self._pump, daemon=True)
        self.pump.start()
        try:
            self.hello = self._receive()
            if self.hello.get("v") != 1 or not as_path(self.hello["user"]).is_relative_to(self.path):
                raise AdapterError("user:// is not isolated")
        except BaseException:
            self.close()
            raise

    def _pump(self):
        try:
            for data in self.proc.stdout:
                line = data.decode("utf8", "replace").rstrip()
                if line.startswith("@@PT1 "):
                    self.messages.put(line[6:])
                else:
                    self.log = (self.log + [line[:700]])[-24:]
                    if (
                        "SCRIPT ERROR:" in line
                        or "Failed to load script" in line
                        or "Assertion failed" in line
                    ):
                        self.messages.put(AdapterError(line[:450]))
        finally:
            self.messages.put(None)

    def _receive(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise BudgetTimeout("wall budget expired")
        try:
            m = self.messages.get(timeout=left)
        except queue.Empty:
            raise BudgetTimeout("no reply from game")
        if m is None:
            raise EngineCrash("Godot stopped: " + "\n".join(self.log[-8:]))
        if isinstance(m, Exception):
            raise m
        try:
            q = json.loads(m)
        except ValueError as e:
            raise AdapterError("invalid protocol response") from e
        if isinstance(q, dict) and q.get("error"):
            raise AdapterError(str(q["error"]))
        return q

    def rpc(self, op, **kw):
        data = (compact(dict(op=op, **kw)) + "\n").encode()
        if len(data) > 1000000:
            raise AdapterError("message exceeds protocol limit")
        try:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        except (OSError, ValueError) as e:
            raise EngineCrash("worker closed pipe") from e
        return self._receive()

    def reset(self, scenario, seed, profile):
        return self.rpc("reset", scenario=scenario, seed=seed, profile=profile)

    def observe(self, pid):
        return self.rpc("observe", player_id=pid)

    def actions(self, observation):
        return self.rpc("actions", observation=observation)

    def plan(self, ids, budget):
        return self.rpc("plan", ids=ids, budget=budget)

    def step(self, key, budget):
        return self.rpc("step", id=key, budget=budget)

    def diagnostics(self):
        return self.rpc("diagnostics")

    def snapshot(self):
        return self.rpc("snapshot")

    def restore(self, key):
        return self.rpc("restore", key=key)

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write(b'{"op":"close"}\n')
                self.proc.stdin.flush()
                self.proc.wait(timeout=1)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                if self.proc.poll() is None:
                    self.proc.kill()
                self.proc.wait(timeout=5)
        self.pump.join(2)
        self.proc.stdout.close()
        self.proc.stdin.close()
        self.temp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
