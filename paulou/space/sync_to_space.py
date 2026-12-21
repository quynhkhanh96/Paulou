"""Copy the app into a local clone of the Hugging Face Space repo (D75).

The Space repo needs `Dockerfile` and `README.md` (with the Space metadata)
at its root, next to the code. This script, run from the package directory,
replaces the app files in the clone and leaves everything else (.git,
.gitattributes) alone. It does not commit or push. Keep the clone outside
the GitHub repository, so it is never committed there.

    git clone https://huggingface.co/spaces/<user>/<space> ../../paulou-space
    python space/sync_to_space.py ../../paulou-space
    cd ../../paulou-space && git add -A && git commit -m "Update app" && git push

Standard library only.
"""

import argparse
import shutil
import sys
from pathlib import Path

# What the Space image needs (space/Dockerfile copies exactly these).
APP_PATHS = ("core", "stages", "backend", "pipeline.py", "frontend")
# Never copied: build output, dependencies, caches, local-only tests.
EXCLUDED_NAMES = frozenset({"node_modules", "dist", "e2e", "__pycache__", ".pytest_cache", ".vite"})
EXCLUDED_SUFFIXES = (".pyc",)
SPACE_FILES = {"space/Dockerfile": "Dockerfile", "space/README.md": "README.md"}


def is_excluded(rel_path: Path) -> bool:
    return any(part in EXCLUDED_NAMES for part in rel_path.parts) or rel_path.name.endswith(
        EXCLUDED_SUFFIXES
    )


def plan_copy(src_root: Path) -> list[tuple[Path, Path]]:
    """(source file, destination path relative to the Space repo), sorted."""
    plan: list[tuple[Path, Path]] = []
    for top in APP_PATHS:
        path = src_root / top
        if not path.exists():
            raise FileNotFoundError(f"{path} not found: run from the package directory")
        files = [path] if path.is_file() else [f for f in path.rglob("*") if f.is_file()]
        for f in files:
            rel = f.relative_to(src_root)
            if not is_excluded(rel):
                plan.append((f, rel))
    for src, dest in SPACE_FILES.items():
        plan.append((src_root / src, Path(dest)))
    return sorted(plan, key=lambda item: item[1].as_posix())


def sync(src_root: Path, space_repo: Path) -> int:
    if not (space_repo / ".git").exists():
        raise FileNotFoundError(f"{space_repo} is not a git clone of the Space")
    plan = plan_copy(src_root)
    for top in APP_PATHS:  # remove the old copy, so deleted files disappear too
        old = space_repo / top
        if old.is_dir():
            shutil.rmtree(old)
        elif old.exists():
            old.unlink()
    for src, rel in plan:
        dest = space_repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    return len(plan)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("space_repo", type=Path, help="local clone of the Space repo")
    parser.add_argument("--src", type=Path, default=Path("."), help="package directory (default: .)")
    args = parser.parse_args(argv)
    count = sync(args.src.resolve(), args.space_repo.resolve())
    print(f"copied {count} files into {args.space_repo}; review with `git status`, then commit and push")
    return 0


if __name__ == "__main__":
    sys.exit(main())
