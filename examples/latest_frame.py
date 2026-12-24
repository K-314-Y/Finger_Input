"""Single-reader camera buffer. The producer never queues old images."""
from threading import Condition, Thread
from time import monotonic_ns


class LatestFrame:
    def __init__(self, camera):
        self._camera = camera
        self._condition = Condition()
        self._pending = None
        self._error = None
        self._closed = False
        self.dropped = 0
        self._thread = Thread(target=self._capture, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        self._thread.join(timeout=2)

    def _capture(self):
        try:
            while True:
                with self._condition:
                    if self._closed:
                        break
                ok, image = self._camera.read()
                timestamp = monotonic_ns() // 1_000_000
                if not ok or image is None:
                    raise RuntimeError("Camera disconnected or frame unavailable.")
                with self._condition:
                    if self._pending is not None:
                        self.dropped += 1
                    self._pending = timestamp, image
                    self._condition.notify()
        except Exception as error:
            with self._condition:
                self._error = error
                self._condition.notify_all()
        finally:
            self._camera.release()

    def take(self):
        with self._condition:
            if not self._condition.wait_for(
                lambda: self._pending is not None or self._error or self._closed, timeout=5
            ):
                raise RuntimeError("Camera timed out.")
            if self._error:
                raise RuntimeError(str(self._error)) from self._error
            if self._closed:
                raise RuntimeError("Camera closed.")
            frame, self._pending = self._pending, None
            return frame
