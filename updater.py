"""Auto-update: compares this clone with the newest commits on GitHub and fast-forwards to them."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # no console flash when run from pythonw


def _git(*args, timeout=60):
    try:
        r = subprocess.run(["git", "-C", HERE, *args], capture_output=True, text=True, timeout=timeout,
                           creationflags=_NO_WINDOW)
    except FileNotFoundError:
        raise RuntimeError("Git isn't installed, so updates can't be checked") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Git took too long (no internet?)") from None
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300] or f"git {args[0]} failed")
    return r.stdout.strip()


def current():
    """-> short id of the commit this copy is on."""
    return _git("rev-parse", "--short", "HEAD")


def check():
    """Fetch from GitHub -> (commits behind, subject of the newest commit). Raises RuntimeError."""
    if not os.path.isdir(os.path.join(HERE, ".git")):
        raise RuntimeError("This copy isn't a GitHub clone, so it can't update itself")
    _git("fetch", "--quiet")
    behind = int(_git("rev-list", "--count", "HEAD..@{u}") or 0)
    return behind, (_git("log", "-1", "--format=%s", "@{u}") if behind else "")


def apply():
    """Fast-forward to GitHub's newest commit. Refuses (raises) rather than overwrite local edits."""
    _git("pull", "--ff-only")
