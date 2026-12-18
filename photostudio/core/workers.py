"""Background worker system with generation-aware thumbnail cancellation."""
from typing import Callable, Optional
from PySide6.QtCore import (
    QObject, Signal, QRunnable, QThreadPool, QMutex, QMutexLocker,
)


class WorkerSignals(QObject):
    """Signals emitted by background workers."""
    started = Signal(str)
    progress = Signal(str, int, int, str)
    finished = Signal(str, object)
    error = Signal(str, str)
    # media_id, rel_path, thumb_path, target_res, generation_id
    thumbnail_ready = Signal(int, str, str, int, int)


class Worker(QRunnable):
    """General-purpose background worker."""

    def __init__(self, task_id: str, fn: Callable, *args, **kwargs):
        super().__init__()
        self.task_id = task_id
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        self._cancelled = False
        self.setAutoDelete(True)

    def cancel(self):
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled

    def run(self):
        if self._cancelled:
            return
        self.signals.started.emit(self.task_id)
        try:
            result = self.fn(*self.args, **self.kwargs)
            if not self._cancelled:
                self.signals.finished.emit(self.task_id, result)
        except Exception as e:
            if not self._cancelled:
                self.signals.error.emit(self.task_id, str(e))


class ThumbnailWorker(QRunnable):
    """Generation-aware thumbnail worker that discards stale jobs before disk I/O."""

    def __init__(
        self,
        media_id: int,
        rel_path: str,
        kind: str,
        mtime_ns: int,
        file_size: int,
        target_res: int,
        generation_id: int,
        generation_fn: Callable[[], int],
        signals: WorkerSignals,
    ):
        super().__init__()
        self.media_id = media_id
        self.rel_path = rel_path
        self.kind = kind
        self.mtime_ns = mtime_ns
        self.file_size = file_size
        self.target_res = target_res
        self.generation_id = generation_id
        self.generation_fn = generation_fn
        self.signals = signals
        self.setAutoDelete(True)

    def run(self):
        # Skip immediately if view/model moved to a newer generation
        if self.generation_id != self.generation_fn():
            return
        from .thumbnail_service import ThumbnailService
        from PySide6.QtCore import QCoreApplication
        import shiboken6
        try:
            result = ThumbnailService.get_or_create_disk_thumbnail(
                self.media_id,
                self.rel_path,
                self.kind,
                self.mtime_ns,
                self.file_size,
                self.target_res,
            )
            if (
                shiboken6.isValid(self.signals)
                and QCoreApplication.instance() is not None
                and self.generation_id == self.generation_fn()
            ):
                self.signals.thumbnail_ready.emit(
                    self.media_id, self.rel_path, result or "",
                    self.target_res, self.generation_id
                )
        except Exception:
            if (
                shiboken6.isValid(self.signals)
                and QCoreApplication.instance() is not None
                and self.generation_id == self.generation_fn()
            ):
                try:
                    self.signals.thumbnail_ready.emit(
                        self.media_id, self.rel_path, "",
                        self.target_res, self.generation_id
                    )
                except RuntimeError:
                    pass


class WorkerPool:
    """Manages background work with bounded queues and generation cancellation."""

    def __init__(self, thumb_threads: int = 4, task_threads: int = 2):
        self.thumb_pool = QThreadPool()
        self.thumb_pool.setMaxThreadCount(max(1, min(4, thumb_threads)))

        self.task_pool = QThreadPool()
        self.task_pool.setMaxThreadCount(task_threads)

        self.signals = WorkerSignals()
        self._active_workers: dict[str, Worker] = {}
        self._pending_thumbs: set[tuple[int, int, int]] = set()
        self._thumb_mutex = QMutex()
        self._max_pending = 80
        self._active_generation = 0

    def current_generation(self) -> int:
        return self._active_generation

    def bump_generation(self) -> int:
        """Invalidate all queued thumbnail jobs from previous views/filters."""
        with QMutexLocker(self._thumb_mutex):
            self._active_generation += 1
            self._pending_thumbs.clear()
            gen = self._active_generation
        self.thumb_pool.clear()
        return gen

    def request_thumbnail(
        self,
        media_id: int,
        rel_path: str,
        kind: str,
        mtime_ns: int,
        file_size: int = 0,
        target_res: int = 512,
        generation_id: Optional[int] = None,
    ) -> bool:
        """Submit a generation-tagged thumbnail request."""
        gen = self._active_generation if generation_id is None else generation_id
        key = (media_id, target_res, gen)
        with QMutexLocker(self._thumb_mutex):
            if gen != self._active_generation:
                return False
            if key in self._pending_thumbs or len(self._pending_thumbs) >= self._max_pending:
                return False
            self._pending_thumbs.add(key)

        worker = ThumbnailWorker(
            media_id, rel_path, kind, mtime_ns, file_size, target_res,
            gen, self.current_generation, self.signals
        )
        self.thumb_pool.start(worker)
        return True

    def clear_thumb(self, media_id: int, target_res: int = 512, generation_id: int = 0):
        with QMutexLocker(self._thumb_mutex):
            self._pending_thumbs.discard((media_id, target_res, generation_id))

    def run_task(self, task_id: str, fn: Callable, *args, **kwargs) -> Worker:
        worker = Worker(task_id, fn, *args, **kwargs)
        worker.signals.finished.connect(lambda tid, _res: self._active_workers.pop(tid, None))
        worker.signals.error.connect(lambda tid, _err: self._active_workers.pop(tid, None))
        if hasattr(worker.signals, "cancelled"):
            worker.signals.cancelled.connect(lambda tid: self._active_workers.pop(tid, None))
        worker.signals.finished.connect(self.signals.finished)
        worker.signals.error.connect(self.signals.error)
        worker.signals.progress.connect(self.signals.progress)
        self._active_workers[task_id] = worker
        self.task_pool.start(worker)
        return worker

    def cancel_task(self, task_id: str):
        if task_id in self._active_workers:
            self._active_workers[task_id].cancel()

    def shutdown(self):
        self.bump_generation()
        self.task_pool.clear()
        self.thumb_pool.waitForDone(3000)
        self.task_pool.waitForDone(3000)
