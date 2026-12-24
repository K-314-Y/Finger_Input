"""Time-based cursor interpolation independent of camera and rendering speed."""
from threading import Event, RLock, Thread
from time import perf_counter, sleep


class Cursor:
    HZ = 60

    def __init__(self, io, *, clock=perf_counter):
        self.io = io
        self.clock = clock
        self.lock = RLock()
        self.stop = Event()
        self.worker = Thread(target=self._run, name="mouse-60Hz", daemon=True)
        self.error = None
        self.cancel()

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.worker.join()
        if self.error and exc[0] is None:
            raise self.error

    def _run(self):
        deadline = self.clock() + 1 / self.HZ
        try:
            while not self.stop.is_set():
                # Python 3.13 uses a high-resolution sleep timer on Windows.
                sleep(max(0, deadline - self.clock()))
                self.tick()
                # Skip missed deadlines instead of sending a burst after a stall.
                missed = max(0, int((self.clock() - deadline) * self.HZ))
                deadline += (1 + missed) / self.HZ
        except Exception as error:
            self.error = error
            self.io.emergency_stop()

    def cancel(self):
        with self.lock:
            self.start = self.target = self.sent = (0, 0)
            self.begin = self.end = 0.0

    def _position(self, now):
        if now >= self.end:
            return self.target
        fraction = (now - self.begin) / (self.end - self.begin)
        return tuple(a + (b - a) * fraction for a, b in zip(self.start, self.target))

    def move(self, dx, dy, interval_ms):
        with self.lock:
            now = self.clock()
            # Retarget from the continuous position, retaining subpixel remainders.
            self.start = self._position(now)
            self.target = self.target[0] + dx, self.target[1] + dy
            self.begin = now
            self.end = now + min(interval_ms, 500) / 1000

    def tick(self, *, finish=False):
        with self.lock:
            if self.stop.is_set() or not self.end:
                return
            now = self.clock()
            if now > self.end + 0.1:
                self.cancel()
                return
            position = self.target if finish else self._position(now)
            x, y = map(round, position)
            dx, dy = x - self.sent[0], y - self.sent[1]
            if dx or dy:
                if not self.io.mouse_move(dx, dy):
                    self.cancel()
                    return
                self.sent = x, y
            if finish:
                self.cancel()
