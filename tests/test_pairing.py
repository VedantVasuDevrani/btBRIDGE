import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from btbridge import pairing as pairing_mod  # noqa: E402
from btbridge.config import Settings  # noqa: E402

pairing_mod.ITERATIONS = 2000            # fast for tests; the real value is 150 000
Settings.save = lambda self: None        # never touch the real settings file


def make(required=False) -> pairing_mod.Pairing:
    s = Settings()
    s.pairing_required = required
    return pairing_mod.Pairing(s)


class PairingTests(unittest.TestCase):
    def test_code_and_salt_created_once(self):
        p = make()
        self.assertEqual(len(p.settings.pairing_code), 8)
        self.assertEqual(len(p.salt), 16)
        self.assertRegex(p.code_text(), r"^\d{4} \d{4}$")

    def test_seal_open_roundtrip_and_tamper(self):
        p = make()
        env = p.seal(b"\x01\x01hello audio")
        self.assertEqual(env[0], pairing_mod.ENVELOPE)
        self.assertEqual(p.open(env), b"\x01\x01hello audio")
        bad = bytearray(env)
        bad[-1] ^= 1
        self.assertIsNone(p.open(bytes(bad)))

    def test_other_code_cannot_open(self):
        a, b = make(), make()
        self.assertIsNone(b.open(a.seal(b"secret")))

    def test_nonces_never_repeat(self):
        p = make()
        self.assertNotEqual(p.seal(b"x")[1:13], p.seal(b"x")[1:13])

    def test_regenerate_invalidates_old_key(self):
        p = make()
        old = p.seal(b"x")
        p.regenerate()
        self.assertIsNone(p.open(old))

    def test_wrong_guesses_get_blocked(self):
        p = make()
        for _ in range(pairing_mod.MAX_FAILS):
            self.assertIsNone(p.check_code("00000000", "10.0.0.9"))
        self.assertTrue(p.blocked("10.0.0.9"))
        self.assertIsNone(p.check_code(p.settings.pairing_code, "10.0.0.9"))   # even the right code, while blocked
        self.assertIsNotNone(p.check_code(p.settings.pairing_code, "10.0.0.10"))   # other addresses unaffected

    def test_web_token_flow(self):
        p = make()
        token = p.check_code(p.code_text(), "10.0.0.5")                  # spaces are fine
        self.assertTrue(p.verify_token(token))
        self.assertFalse(p.verify_token("nope"))
        p.regenerate()
        self.assertFalse(p.verify_token(token))


if __name__ == "__main__":
    unittest.main()
