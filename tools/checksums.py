"""Compute SHA-256 on asset bytes or validate committed LFS pointers in CI."""
import argparse
import hashlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "SHA256SUMS"
POINTER = re.compile(rb"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize [0-9]+\n")

def digest(path, pointers):
    if path.is_symlink():
        raise ValueError(f"Unexpected symlink: {path}")
    with path.open("rb") as f:
        match = POINTER.fullmatch(f.read(200))
        if match:
            if not pointers:
                raise ValueError(f"{path.name}: run git lfs pull first")
            return match[1].decode()
        f.seek(0)
        return hashlib.file_digest(f, "sha256").hexdigest()

def main():
    cli = argparse.ArgumentParser()
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--pointers", action="store_true")
    opts = cli.parse_args()
    paths = sorted(p.relative_to(ROOT).as_posix() for d in ("source", "assets")
                   for p in (ROOT/d).rglob("*") if p.is_file())
    if not paths:
        sys.exit("No assets found")
    rows = [digest(ROOT / name, opts.pointers) + "  " + name for name in paths]
    data = ("\n".join(rows)+"\n").encode("utf-8")
    if opts.write:
        MANIFEST.write_bytes(data)
    elif MANIFEST.read_bytes() != data:
        diff = set(rows) ^ set(MANIFEST.read_text(encoding="utf-8").splitlines())
        sys.exit("SHA-256 mismatch, including added or missing assets:\n"+"\n".join(sorted(diff)))
    print(f"SHA-256: {len(rows)} assets; mode: {'Git/LFS index' if opts.pointers else 'full bytes'}")

if __name__ == "__main__":
    main()
