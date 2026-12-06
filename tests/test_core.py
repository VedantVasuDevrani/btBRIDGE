import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from btbridge import protocol  # noqa: E402
from btbridge.jitter import JitterBuffer  # noqa: E402


def frame(v: float) -> np.ndarray:
    return np.full((480, 2), v, np.float32)


def drain(jb: JitterBuffer, blocks: int) -> np.ndarray:
    out = np.zeros((240, 2), np.float32)
    got = []
    for _ in range(blocks):
        jb.pull(out)
        got.append(out[:, 0].copy())
    return np.concatenate(got)


class ProtocolTests(unittest.TestCase):
    def test_roundtrip_mono_48k(self):
        pcm = (np.arange(480, dtype=np.int16) * 10).astype("<i2").tobytes()
        seq, out = protocol.parse(protocol.pack(77, 1, 48000, pcm))
        self.assertEqual(seq, 77)
        self.assertEqual(out.shape, (480, 2))
        np.testing.assert_allclose(out[:, 0], out[:, 1])
        self.assertAlmostEqual(float(out[100, 0]), 1000 / 32768, places=5)

    def test_resamples_44k1_to_48k(self):
        pcm = np.zeros(441, "<i2").tobytes()
        _, out = protocol.parse(protocol.pack(1, 1, 44100, pcm))
        self.assertEqual(out.shape[0], 480)

    def test_rejects_garbage(self):
        for bad in (b"", b"\x01\x01", b"\x09" * 20, protocol.pack(1, 1, 48000, b"")):
            with self.assertRaises(ValueError):
                protocol.parse(bad)


class JitterTests(unittest.TestCase):
    def test_plays_in_order_after_priming(self):
        jb = JitterBuffer(floor_ms=20)
        jb.push(0, frame(0.1), now=0.00)
        self.assertEqual(drain(jb, 1).max(), 0.0)           # not primed yet: silence
        jb.push(1, frame(0.2), now=0.01)
        audio = drain(jb, 4)
        self.assertAlmostEqual(float(audio[0]), 0.1, places=5)
        self.assertAlmostEqual(float(audio[-1]), 0.2, places=5)

    def test_reordering_is_repaired(self):
        jb = JitterBuffer(floor_ms=20)
        for i, s in enumerate((1, 0, 2, 3)):
            jb.push(s, frame(0.1 * (s + 1)), now=0.01 * i)
        audio = drain(jb, 8)
        self.assertAlmostEqual(float(audio[0]), 0.1, places=5)
        self.assertAlmostEqual(float(audio[240]), 0.1, places=5)
        self.assertAlmostEqual(float(audio[480]), 0.2, places=5)
        self.assertEqual(jb.lost, 0)

    def test_lost_packet_is_concealed(self):
        jb = JitterBuffer(floor_ms=20)
        for i, s in enumerate((0, 1, 3, 4)):
            jb.push(s, frame(1.0), now=0.01 * i)
        audio = drain(jb, 10)
        self.assertEqual(jb.lost, 1)
        self.assertAlmostEqual(float(audio[960]), 0.6, places=5)   # faded repeat of frame 1

    def test_burst_is_trimmed_to_bound_latency(self):
        jb = JitterBuffer(floor_ms=20)
        for s in range(100):                                       # 1 s of audio arrives at once
            jb.push(s, frame(0.5), now=0.0)
        self.assertLessEqual(jb.depth_ms(), 20 + 30 + 10)
        self.assertGreater(jb.skipped, 0)

    def test_sender_restart_resets(self):
        jb = JitterBuffer(floor_ms=20)
        jb.push(50000, frame(0.5), now=0.0)
        jb.push(0, frame(0.5), now=1.0)
        self.assertEqual(jb.resets, 1)


class ControlTests(unittest.TestCase):
    def make_engine(self):
        from btbridge.config import Settings
        from btbridge.engine import Engine
        Settings.save = lambda self: None            # don't touch the real settings file
        return Engine(Settings(), null_audio=True, mdns=False)

    def wait(self, cond, timeout=2.0):
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end and not cond():
            time.sleep(0.01)

    def test_phone_volume_step_changes_gain_when_no_mac_volume(self):
        e = self.make_engine()
        e.settings.volume = 0.5
        e.ingest(bytes([2, 1, 1, 7]), "phone")                  # volume up, id 7
        self.wait(lambda: e.settings.volume > 0.5)
        self.assertAlmostEqual(e.settings.volume, 0.56, places=2)
        e.ingest(bytes([2, 1, 255, 8]), "phone")                # -1 as signed byte
        self.wait(lambda: e.settings.volume < 0.56)
        self.assertAlmostEqual(e.settings.volume, 0.5, places=2)

    def test_duplicate_control_packet_applies_once(self):
        e = self.make_engine()
        e.settings.volume = 0.5
        for _ in range(2):                                      # the phone sends every press twice
            e.ingest(bytes([2, 1, 1, 9]), "phone")
        self.wait(lambda: e.settings.volume > 0.5)
        import time; time.sleep(0.2)
        self.assertAlmostEqual(e.settings.volume, 0.56, places=2)

    def test_mute_toggle(self):
        e = self.make_engine()
        e.ingest(bytes([2, 2, 0, 3]), "phone")
        self.wait(lambda: e.settings.muted)
        self.assertTrue(e.settings.muted)

    def test_control_packets_do_not_count_as_audio_or_switch_sender(self):
        e = self.make_engine()
        e.ingest(bytes([2, 1, 1, 1]), "stranger")
        self.assertEqual(e.packets, 0)
        self.assertIsNone(e._src)


class PresenceTests(unittest.TestCase):
    def test_presence_marks_phone_ready_then_expires(self):
        from btbridge.config import Settings
        from btbridge.engine import Engine
        e = Engine(Settings(), null_audio=True, mdns=False)
        self.assertFalse(e.stats()["phone_ready"])
        e.presence("Pixel 8", "192.168.1.9")
        st = e.stats()
        self.assertTrue(st["phone_ready"])
        self.assertEqual(st["phone_name"], "Pixel 8")
        self.assertFalse(st["active"])                       # connected, but no audio yet
        e._phone = ("Pixel 8", "192.168.1.9", e._phone[2] - 10)
        self.assertFalse(e.stats()["phone_ready"])


if __name__ == "__main__":
    unittest.main()
