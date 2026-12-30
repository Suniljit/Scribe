import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release.sh"


def git(folder: Path, *args: str) -> str:
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args]
    return subprocess.run(
        command, cwd=folder, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.mark.parametrize(
    "setting", ["fetch.prune=false", "fetch.prune=true", "fetch.pruneTags=true"]
)
def test_release_tags_latest_main(tmp_path: Path, setting: str) -> None:
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", "--quiet", str(remote), str(work))
    git(work, "commit", "--quiet", "--allow-empty", "-m", "first")
    git(work, "push", "--quiet", "origin", "HEAD:main")
    git(work, "config", *setting.split("="))

    subprocess.run(["sh", str(SCRIPT), "0.1.0"], cwd=work, check=True)

    assert git(remote, "rev-parse", "v0.1.0") == git(remote, "rev-parse", "main")
