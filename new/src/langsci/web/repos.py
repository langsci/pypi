"""Cloning the repositories that are to be checked: GitHub (organisation langsci) and Overleaf.

Only two kinds of repository are accepted, with strictly parsed identifiers; the clone is shallow, goes into a per-job directory
and runs git with hooks, submodules and every protocol but https switched off. The Overleaf token is not part of any command line,
URL or log: git asks a helper (`GIT_ASKPASS`) which prints the contents of the token file.
"""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/(?P<org>[A-Za-z0-9_.-]+)/(?P<id>[0-9]{2,}a?)(?:\.git)?(?:/.*)?")
OVERLEAF = re.compile(r"(?:https?://)?(?:www\.)?(?:git\.)?overleaf\.com/(?:project/)?(?P<id>[0-9a-f]{24})(?:/.*)?")
GITHUB_ORGANISATION = "langsci"

ASKPASS_SCRIPT = '#!/bin/sh\nexec cat -- "$LANGSCI_OVERLEAF_TOKEN_FILE"\n'


class RepoError(Exception):
    """Something is wrong with the repository or the URL; the message is for the user"""


@dataclass(frozen=True)
class RepoRef:
    kind: str  # "github" or "overleaf"
    id: str

    @property
    def url(self) -> str:
        if self.kind == "github":
            return f"https://github.com/{GITHUB_ORGANISATION}/{self.id}.git"
        return f"https://git@git.overleaf.com/{self.id}"


def parse_url(text: str, kind: str, organisation: str = GITHUB_ORGANISATION) -> RepoRef:
    """The repository named by a URL typed in by the user; RepoError if it is not one we check.

    GitHub: `github.com/<organisation>/<number>`, e.g. https://github.com/langsci/123 (also with .git or a path after it).
    Overleaf: `overleaf.com/project/<24 hex digits>`."""
    text = (text or "").strip()
    if kind == "github":
        match = GITHUB.fullmatch(text)
        if not match or match["org"] != organisation:
            raise RepoError(f"Not a valid LangSci project on GitHub: {text[:100]!r}. Expected github.com/{organisation}/<number>.")
        return RepoRef("github", match["id"])
    if kind == "overleaf":
        match = OVERLEAF.fullmatch(text)
        if not match:
            raise RepoError(f"Not a valid Overleaf project URL: {text[:100]!r}. Expected overleaf.com/project/<24 hex digits>.")
        return RepoRef("overleaf", match["id"])
    raise RepoError("Unknown kind of repository.")


def write_askpass(directory: Path) -> Path:
    """The helper script for GIT_ASKPASS (it contains no secret); created once"""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    script = directory / "askpass.sh"
    if not script.exists() or script.read_text() != ASKPASS_SCRIPT:
        script.write_text(ASKPASS_SCRIPT)
        script.chmod(0o700)
    return script


def clone_command(ref: RepoRef, target: Path) -> list[str]:
    return [
        "git",
        "-c", "core.hooksPath=/dev/null",
        "-c", "protocol.allow=never",
        "-c", "protocol.https.allow=always",
        "-c", "credential.helper=",
        "clone", "--depth", "1", "--single-branch", "--no-tags", "--no-recurse-submodules",
        "--filter=blob:limit=20m",
        "--", ref.url, str(target),
    ]  # fmt: skip


def clone(ref: RepoRef, target: Path, home: Path, token_file: str | None = None, askpass: str | None = None, timeout: int = 200) -> None:
    """Shallow clone of the repository into `target`; RepoError if git fails"""
    env = {name: os.environ[name] for name in ("PATH", "LANG") if name in os.environ}
    env.update(HOME=str(home), GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")
    if ref.kind == "overleaf":
        if not token_file or not askpass:
            raise RepoError("Overleaf projects cannot be checked on this server.")
        env.update(GIT_ASKPASS=askpass, LANGSCI_OVERLEAF_TOKEN_FILE=token_file)
    try:
        subprocess.run(clone_command(ref, target), env=env, capture_output=True, text=True, timeout=timeout, check=True)
    except subprocess.TimeoutExpired:
        raise RepoError("Fetching the repository took too long.") from None
    except subprocess.CalledProcessError as error:
        detail = error.stderr.lower()
        if "authentication" in detail or "not found" in detail or "could not read" in detail:
            raise RepoError("The repository was not found, or the LangSci office has no access to it.") from None
        raise RepoError("The repository could not be fetched.") from None
    except FileNotFoundError:
        raise RepoError("git is not installed on this server.") from None


def prepare(directory: Path, limit: int) -> None:
    """Make a clone safe to read: delete the .git directory and every symbolic link or special file (a link to /etc/passwd named
    main.tex would otherwise show its contents in the error excerpts); RepoError if the files add up to more than `limit` bytes"""
    total = 0
    for path in sorted(directory.rglob("*"), key=lambda p: len(p.parts)):
        if ".git" in path.relative_to(directory).parts:
            continue
        if path.is_symlink() or (path.exists() and not path.is_file() and not path.is_dir()):
            path.unlink()
        elif path.is_file():
            total += path.stat().st_size
            if total > limit:
                raise RepoError("The repository is too large to be checked here.")
    git_dir = directory / ".git"
    if git_dir.is_dir() and not git_dir.is_symlink():
        shutil.rmtree(git_dir, ignore_errors=True)
    elif git_dir.exists() or git_dir.is_symlink():
        git_dir.unlink()
