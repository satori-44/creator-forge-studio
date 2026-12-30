from __future__ import annotations

import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable


class Job:
    def __init__(self, kind: str, payload: dict):
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.payload = payload
        self.status = "queued"
        self.stage = "Queued"
        self.progress = 0
        self.logs: list[str] = []
        self.result: Any = None
        self.error: str | None = None
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.started_at: str | None = None
        self.finished_at: str | None = None
        self._lock = threading.Lock()

    def log(self, message: str) -> None:
        with self._lock:
            self.logs.append(message)
            if len(self.logs) > 500:
                self.logs = self.logs[-500:]

    def set(self, *, stage: str | None = None, progress: int | None = None) -> None:
        with self._lock:
            if stage is not None:
                self.stage = stage
            if progress is not None:
                self.progress = max(0, min(100, int(progress)))

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "id": self.id,
                "kind": self.kind,
                "status": self.status,
                "stage": self.stage,
                "progress": self.progress,
                "logs": list(self.logs),
                "result": self.result,
                "error": self.error,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
            }


class JobManager:
    def __init__(self, workers: int = 2):
        self._jobs: dict[str, Job] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="clipjob")

    def create(self, kind: str, payload: dict, fn: Callable[[Job], Any]) -> Job:
        job = Job(kind, payload)
        with self._lock:
            self._jobs[job.id] = job
            self._order.append(job.id)
            if len(self._order) > 100:
                old = self._order.pop(0)
                self._jobs.pop(old, None)
        self._pool.submit(self._run, job, fn)
        return job

    def _run(self, job: Job, fn: Callable[[Job], Any]) -> None:
        job.status = "running"
        job.started_at = datetime.now(timezone.utc).isoformat()
        job.log(f"Job {job.id} started")
        try:
            job.result = fn(job)
            job.status = "done"
            job.set(stage="Complete", progress=100)
            job.log("Job finished successfully")
        except Exception as exc:  # surface full traceback in log, concise error in UI
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            job.set(stage="Failed")
            job.log(job.error)
            job.log(traceback.format_exc()[-2000:])
        finally:
            job.finished_at = datetime.now(timezone.utc).isoformat()
            # small delay so the UI can observe the completed progress value
            time.sleep(0.15)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, limit: int = 20) -> list[dict]:
        with self._lock:
            ids = list(reversed(self._order))[:limit]
            jobs = [self._jobs[j] for j in ids if j in self._jobs]
        return [
            {
                "id": j.id,
                "kind": j.kind,
                "status": j.status,
                "stage": j.stage,
                "progress": j.progress,
                "created_at": j.created_at,
            }
            for j in jobs
        ]


manager = JobManager()
