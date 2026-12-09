"""
Commits updated docs/ and data/ files and pushes to GitHub origin main.
"""

import json
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
GIT_EXE = r"C:\Program Files\Git\cmd\git.exe" if Path(r"C:\Program Files\Git\cmd\git.exe").exists() else (shutil.which("git") or "git")


def run_git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [GIT_EXE, *args],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def main() -> None:
    raw_path = BASE_DIR / "data" / "latest_raw.json"
    date_str = "latest"
    if raw_path.exists():
        date_str = json.loads(raw_path.read_text(encoding="utf-8")).get("date", "latest")

    r_add = run_git("add", "docs", "data", "scripts", "README.md")
    if r_add.returncode != 0:
        raise RuntimeError(f"git add failed: {r_add.stderr}")

    r_status = run_git("status", "--porcelain")
    if not r_status.stdout.strip():
        print("No changes to commit.")
        return

    msg = f"Update morning market brief ({date_str})"
    r_commit = run_git("commit", "-m", msg)
    if r_commit.returncode != 0:
        raise RuntimeError(f"git commit failed: {r_commit.stderr}\n{r_commit.stdout}")
    print(r_commit.stdout.strip())

    r_push = run_git("push", "origin", "main")
    if r_push.returncode != 0:
        raise RuntimeError(f"git push failed: {r_push.stderr}\n{r_push.stdout}")
    print("Pushed successfully to origin/main.")


if __name__ == "__main__":
    main()
