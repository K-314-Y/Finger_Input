from threading import Event
import unittest
from unittest.mock import Mock

from examples.latest_frame import LatestFrame


class LatestFrameTests(unittest.TestCase):
    def test_only_newest_survives(self):
        blocked, finish = Event(), Event()
        frames = iter([1, 2, 3])

        def read():
            image = next(frames, None)
            if image is None:
                blocked.set()
                finish.wait(2)
            return image is not None, image

        camera = Mock(read=read)
        with LatestFrame(camera) as stream:
            self.assertTrue(blocked.wait(2))
            self.assertEqual(stream.take()[1], 3)
            self.assertEqual(stream.dropped, 2)
            finish.set()
            with self.assertRaises(RuntimeError):
                stream.take()
        camera.release.assert_called_once()

    def test_error_supersedes_pending_image(self):
        camera = Mock()
        camera.read.side_effect = [(True, 1), OSError("disconnected")]
        released = Event()
        camera.release.side_effect = released.set
        with LatestFrame(camera) as stream:
            self.assertTrue(released.wait(2))
            with self.assertRaisesRegex(RuntimeError, "disconnected"):
                stream.take()
