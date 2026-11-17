"""The repositories that are to be checked: GitHub (organisation langsci) and Overleaf.

Only two kinds of repository are accepted, with strictly parsed identifiers. A repository that was checked stays on the server
(`checkout` in its cache directory), so that checking it again only fetches what changed. The checker never reads the checkout
itself: it works on a copy (`export_tree`) from which `.git` and every symbolic link are removed (`prepare`).

git runs with hooks and every protocol but https switched off, shallow, without submodules, and as a partial clone that checks out only the
files the checker reads (`SANITY_PATTERNS`): the other blobs (pdfs, data, big binaries) are never downloaded. The Overleaf token is not part of
any command line, URL or log: git asks a helper (`GIT_ASKPASS`) which prints the contents of the token file.
"""

import fcntl
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/(?P<org>[A-Za-z0-9_.-]+)/(?P<id>[0-9]{2,}a?)(?:\.git)?(?:/.*)?")
OVERLEAF = re.compile(r"(?:https?://)?(?:www\.)?(?:git\.)?overleaf\.com/(?:project/)?(?P<id>[0-9a-f]{24})(?:/.*)?")
GITHUB_ORGANISATION = "langsci"

ASKPASS_SCRIPT = '#!/bin/sh\nexec cat -- "$LANGSCI_OVERLEAF_TOKEN_FILE"\n'

# The files `langsci.latex.sanity.SanityDir` looks at: main.tex, local*.tex|bib, chapters/*.tex, figures/*.png|jpg (it reads nothing else).
# gitignore-style patterns for the non-cone sparse checkout: they match at any depth.
SANITY_PATTERNS = ("*.tex", "*.bib", "*.png", "*.jpg")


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

    @property
    def key(self) -> str:
        """The name of the cache directory (safe: kind and id are validated)"""
        return f"{self.kind}-{self.id}"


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


# --- git ---------------------------------------------------------------------------------------------------------------------


def _git(arguments: list[str], *, home: Path, ref: RepoRef, token_file: str | None, askpass: str | None, timeout: int,
         protocols: tuple[str, ...] = ("https",), cwd: Path | None = None) -> None:  # fmt: skip
    """One git command with everything dangerous switched off; RepoError if it fails"""
    env = {name: os.environ[name] for name in ("PATH", "LANG") if name in os.environ}
    env.update(HOME=str(home), GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")
    if ref.kind == "overleaf":
        if not token_file or not askpass:
            raise RepoError("Overleaf projects cannot be checked on this server.")
        env.update(GIT_ASKPASS=askpass, LANGSCI_OVERLEAF_TOKEN_FILE=token_file)
    config = ["-c", "core.hooksPath=/dev/null", "-c", "protocol.allow=never", "-c", "credential.helper=", "-c", "core.fsmonitor=false"]
    for protocol in protocols:
        config += ["-c", f"protocol.{protocol}.allow=always"]
    try:
        subprocess.run(["git", *config, *arguments], env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=True)
    except subprocess.TimeoutExpired:
        raise RepoError("Fetching the repository took too long.") from None
    except subprocess.CalledProcessError as error:
        detail = error.stderr.lower()
        if "authentication" in detail or "not found" in detail or "could not read" in detail:
            raise RepoError("The repository was not found, or the LangSci office has no access to it.") from None
        raise RepoError("The repository could not be fetched.") from None
    except FileNotFoundError:
        raise RepoError("git is not installed on this server.") from None


def clone_command(ref: RepoRef, target: Path, url: str | None = None) -> list[str]:
    """The arguments of the shallow, blobless clone without a checkout (without the `git -c ...` that `_git` puts in front)"""
    return [
        "clone", "--depth", "1", "--single-branch", "--no-tags", "--no-recurse-submodules", "--filter=blob:none", "--no-checkout",
        "--", url or ref.url, str(target),
    ]  # fmt: skip


def sparse_command() -> list[str]:
    """Which files are checked out (and so downloaded): only those of `SANITY_PATTERNS`, in every directory"""
    return ["sparse-checkout", "set", "--no-cone", *SANITY_PATTERNS]


@contextmanager
def locked(cache: Path):
    """Exclusive lock on a repository's cache directory: two requests for the same repository do not fetch at the same time"""
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(cache / "lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def update(ref: RepoRef, checkout: Path, home: Path, token_file: str | None = None, askpass: str | None = None,
           timeout: int = 600, url: str | None = None, protocols: tuple[str, ...] = ("https",)) -> None:  # fmt: skip
    """Make `checkout` the current state of the repository, as far as the checker needs it: fetch and reset if it exists, else clone.

    Shallow and sparse (`SANITY_PATTERNS`); a repository whose history was rewritten is handled by the fetch of the head. If updating
    fails, or the checkout was made before the sparse checkout existed, it is thrown away and cloned again once. `url` and `protocols`
    are for the tests only (a local repository)."""
    common = dict(home=home, ref=ref, token_file=token_file, askpass=askpass, timeout=timeout, protocols=protocols)
    if (checkout / ".git" / "info" / "sparse-checkout").is_file():
        try:
            _git(["fetch", "--depth", "1", "--no-tags", "origin", "HEAD"], cwd=checkout, **common)
            _git(["reset", "--hard", "--quiet", "FETCH_HEAD"], cwd=checkout, **common)
            _git(["clean", "-fdxq"], cwd=checkout, **common)
            return
        except RepoError:
            pass
    shutil.rmtree(checkout, ignore_errors=True)
    try:
        _git(clone_command(ref, checkout, url), **common)
        _git(sparse_command(), cwd=checkout, **common)
        _git(["checkout", "--quiet", "HEAD"], cwd=checkout, **common)  # downloads the blobs of the files that match
    except RepoError:
        shutil.rmtree(checkout, ignore_errors=True)  # no half-made checkout
        raise


def tree_size(directory: Path) -> int:
    """Bytes of the regular files below `directory`, without .git"""
    total = 0
    for path in directory.rglob("*"):
        if ".git" not in path.relative_to(directory).parts and path.is_file() and not path.is_symlink():
            total += path.stat().st_size
    return total


def export_tree(checkout: Path, target: Path) -> None:
    """A copy of the checkout without `.git`; symbolic links are copied as links (and removed by `prepare`, never followed)"""
    shutil.copytree(checkout, target, symlinks=True, ignore=shutil.ignore_patterns(".git"))


def prepare(directory: Path, limit: int) -> None:
    """Make a copy safe to read: delete the .git directory, every symbolic link and every special file (a link to /etc/passwd named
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
