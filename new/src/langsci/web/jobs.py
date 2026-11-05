"""Jobs: a directory per request, a worker subprocess that does the work, limits, and cleanup.

    jobs = Jobs(config)
    job = jobs.new("doc2tex")                     # DATA_DIR/jobs/<128-bit id>/
    ... save the upload to job.input / "upload.odt" ...
    result = jobs.run(job, "doc2tex", params)     # the worker's result dict, or a UserError

The worker (`langsci.web.worker`) is started with a wall-clock timeout in its own process group (the whole group is killed
on timeout), a minimal environment, and the resource limits of the configuration. At most MAX_JOBS workers run at the same time
(file locks, so this holds across the processes of the web server); further requests get "busy" (503).
"""

import contextlib
import fcntl
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from langsci.web.config import default_worker_python
from langsci.web.uploads import UserError

JOB_ID = re.compile(r"[A-Za-z0-9_-]{22}")
_CLEANUP_INTERVAL = 600  # seconds between sweeps


@dataclass(frozen=True)
class Job:
    id: str
    path: Path

    @property
    def input(self) -> Path:
        return self.path / "input"

    @property
    def work(self) -> Path:
        return self.path / "work"

    @property
    def result_file(self) -> Path:
        return self.path / "result.json"

    @property
    def zip_file(self) -> Path:
        return self.path / "project.zip"


class Jobs:
    def __init__(self, config):
        self.config = config
        self.root = Path(config["DATA_DIR"]) / "jobs"
        self.locks = Path(config["DATA_DIR"]) / "locks"
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.locks.mkdir(parents=True, exist_ok=True, mode=0o700)

    # --- directories ---------------------------------------------------------------------------------------------

    def new(self, kind: str) -> Job:
        """A fresh job directory (mode 0700) with `input/` and `work/`"""
        self.maybe_cleanup()
        job_id = secrets.token_urlsafe(16)  # 22 characters, 128 bits
        path = self.root / job_id
        path.mkdir(mode=0o700)
        (path / "input").mkdir(mode=0o700)
        (path / "work").mkdir(mode=0o700)
        (path / "kind").write_text(kind, encoding="ascii")
        return Job(job_id, path)

    def get(self, job_id: str) -> Job | None:
        """The job with this id if it exists; ids that cannot be ours are refused before the file system is touched"""
        if not JOB_ID.fullmatch(job_id or ""):
            return None
        path = self.root / job_id
        return Job(job_id, path) if path.is_dir() else None

    def discard(self, job: Job) -> None:
        shutil.rmtree(job.path, ignore_errors=True)

    def maybe_cleanup(self, now: float | None = None) -> int:
        """Delete expired jobs, at most every ten minutes; returns the number deleted"""
        marker = self.root.parent / ".cleanup"
        now = time.time() if now is None else now
        if marker.exists() and now - marker.stat().st_mtime < _CLEANUP_INTERVAL:
            return 0
        marker.touch()
        return self.cleanup(now)

    def cleanup(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        deleted = 0
        for path in self.root.iterdir():
            if path.is_dir() and now - path.stat().st_mtime > self.config["JOB_TTL_SECONDS"]:
                shutil.rmtree(path, ignore_errors=True)
                deleted += 1
        return deleted

    # --- running -------------------------------------------------------------------------------------------------

    @contextlib.contextmanager
    def slot(self):
        """Hold one of MAX_JOBS slots, or raise UserError 503"""
        handles = []
        try:
            for number in range(int(self.config["MAX_JOBS"])):
                handle = open(self.locks / f"slot{number}", "a")
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    handle.close()
                    continue
                handles.append(handle)
                break
            else:
                raise UserError("The server is busy with other jobs. Please try again in a minute.", 503)
            yield
        finally:
            for handle in handles:
                fcntl.flock(handle, fcntl.LOCK_UN)
                handle.close()

    def _environment(self, job: Job) -> dict:
        home = job.path / "home"
        home.mkdir(mode=0o700, exist_ok=True)
        tmp = job.path / "tmp"
        tmp.mkdir(mode=0o700, exist_ok=True)
        env = {name: os.environ[name] for name in ("PATH", "JAVA_HOME", "LANG") if name in os.environ}
        env.update(HOME=str(home), TMPDIR=str(tmp), PYTHONUTF8="1", LC_ALL="C.UTF-8", PYTHONDONTWRITEBYTECODE="1")
        return env

    def run(self, job: Job, task: str, params: dict, network: bool = False) -> dict:
        """Run the worker for `task` and return the `data` of its result; raises UserError for problems of the input,
        timeouts and busy servers, RuntimeError for failures of the worker itself (details are in `worker.log` of the job)"""
        config = self.config
        timeout = config["TIMEOUTS"][task if task in config["TIMEOUTS"] else "repo"]
        request = {
            "task": task,
            "params": params,
            "limits": {"cpu": config["CPU_SECONDS"], "fsize": config["MAX_FILE_BYTES"]},
            "config": {key: config[key] for key in ("SKELETON_DIR", "MAX_REPO_BYTES", "MAX_TEXT_BYTES")},
        }
        (job.path / "request.json").write_text(json.dumps(request), encoding="utf-8")
        prefix = list(config["WORKER_PREFIX_NET" if network else "WORKER_PREFIX"])
        python = config["WORKER_PYTHON"] or default_worker_python()
        command = [*prefix, python, "-m", "langsci.web.worker", str(job.path)]
        with self.slot(), open(job.path / "worker.log", "wb") as log:
            process = subprocess.Popen(  # noqa: S603 (a fixed command; nothing from the client is part of it)
                command,
                cwd=job.path,
                env=self._environment(job),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise UserError(f"The job took longer than {timeout} seconds and was stopped.", 504) from None
            finally:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(process.pid, signal.SIGKILL)  # stray children of the converter
        try:
            result = json.loads(job.result_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            if process.returncode in (-signal.SIGXCPU, -signal.SIGXFSZ, -signal.SIGKILL):
                raise UserError("The job used more computing time or disk space than allowed and was stopped.", 422) from None
            raise RuntimeError(f"worker produced no result (exit status {process.returncode}), see {job.path / 'worker.log'}") from None
        if not result.get("ok"):
            raise UserError(result.get("message") or "The job failed.", int(result.get("status", 422)))
        return result["data"]
