"""Multi-account vault: isolated Chrome profiles + stable fingerprints per identity.

Each identity = its own Chrome user-data-dir (cookies, logins, storage) plus a
fixed fingerprint seed (canvas/WebGL/audio/hardware noise), so every account
looks like a different, consistent device across runs.

CLI:
    python vault.py create work1 [device]
    python vault.py list
    python vault.py use work1          # prints env vars for this identity
    python vault.py delete work1
"""
from __future__ import annotations

import json
import random
import shutil
import sys
import time
from pathlib import Path

VAULT = Path("data/vault")


def _dir(name: str) -> Path:
    safe = "".join(c for c in name if c.isalnum() or c in "-_")[:40]
    if not safe:
        raise ValueError("bad identity name")
    return VAULT / safe


def create(name: str, device: str = "desktop-linux", seed: int | None = None) -> dict:
    d = _dir(name)
    if (d / "fingerprint.json").exists():
        print(f"[vault] identity '{name}' already exists")
        return info(name)
    seed = seed if seed is not None else random.randint(1, 2_000_000_000)
    from core.fingerprint import fingerprint_config
    cfg = fingerprint_config(seed)
    cfg["device"] = device
    cfg["created"] = time.strftime("%Y-%m-%d %H:%M")
    d.mkdir(parents=True, exist_ok=True)
    (d / "profile").mkdir(exist_ok=True)
    (d / "fingerprint.json").write_text(json.dumps(cfg, indent=1))
    print(f"[vault] created identity '{name}' (seed {seed}) -> {d}")
    return cfg


def info(name: str) -> dict:
    cfg_path = _dir(name) / "fingerprint.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"no such identity: {name}")
    return json.loads(cfg_path.read_text())


def list_identities() -> list[dict]:
    out = []
    if VAULT.exists():
        for d in sorted(VAULT.iterdir()):
            cfg = d / "fingerprint.json"
            if cfg.exists():
                c = json.loads(cfg.read_text())
                out.append({"name": d.name, "device": c.get("device"),
                            "seed": c.get("seed"), "created": c.get("created")})
    return out


def delete(name: str) -> bool:
    d = _dir(name)
    if d.exists():
        shutil.rmtree(d)
        print(f"[vault] deleted '{name}'")
        return True
    return False


def use(name: str) -> dict:
    """Everything the runner needs for this identity."""
    d = _dir(name).resolve()
    return {"chrome_profile": str(d / "profile"), "fingerprint": info(name), "vault_dir": str(d)}


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "create" and len(sys.argv) > 2:
        create(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "desktop-linux")
    elif cmd == "list":
        rows = list_identities()
        if not rows:
            print("[vault] no identities yet - create one: python vault.py create <name>")
        for r in rows:
            print(f"  {r['name']:20} device={r['device']:18} seed={r['seed']} created={r['created']}")
    elif cmd == "use" and len(sys.argv) > 2:
        u = use(sys.argv[2])
        print(json.dumps(u, indent=1))
        print(f'export CHROME_PROFILE="{u["chrome_profile"]}"')
    elif cmd == "delete" and len(sys.argv) > 2:
        delete(sys.argv[2])
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
