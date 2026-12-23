"""运行 python -m unittest -v 检查实现和异常处理。"""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import batch_rng as rng


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "output.txt"
        self.a = Path(tmp.name) / "a.bin"
        self.b = Path(tmp.name) / "b.bin"
        self.a.write_bytes(bytes(range(32)))
        self.b.write_bytes(b"b" * 32)

    def test_all_modes(self):
        for mode in rng.MODES:
            for low, high in [(-9, -9), (-5, 123), (0, 256), (1, 2**64)]:
                vals = list(rng.random_integers(low, high, 2000, mode=mode))
                self.assertEqual(len(vals), 2000)
                self.assertTrue(all(low <= v <= high for v in vals))

    def test_rejection(self):
        for span in range(1, 257):
            tail = 256 % span
            with patch("secrets.token_bytes", side_effect=[bytes(range(256)), bytes(range(tail))]):
                result = list(rng.random_integers(0, span-1, 256))
            self.assertEqual(result, list(range(span))*(256//span)+list(range(tail)))

    @patch("batch_rng.openssl_bytes", return_value=b"\x00\x02")
    @patch("secrets.token_bytes", return_value=b"\xff\xff")
    def test_exact_combination(self, *_):
        for mode, expected in [("xor", 65535 ^ 2 ^ 1 ^ 0x6262),
                               ("add", (65535 + 2 + 1 + 0x6262) % 65536)]:
            values = rng.random_integers(0, 65535, 1, mode=mode, sources=[self.a, self.b])
            self.assertEqual(list(values), [expected])

    @patch("batch_rng.openssl_bytes", return_value=b"y"*32)
    @patch("secrets.token_bytes", return_value=b"x"*32)
    def test_shake_inputs(self, *_):
        files = [self.a, self.b]
        material = b"batch_rng/shake256/v1\x00"
        for file in files:
            material += hashlib.sha3_256(file.read_bytes()).digest()
        expected = hashlib.shake_256(material + b"x"*32 + b"y"*32).digest(100)
        self.assertEqual(bytes(rng.random_integers(0, 255, 100, mode="shake256",
                                                   sources=files)), expected)

    def test_source_exhaustion(self):
        self.a.write_bytes(bytes(65536))
        for mode in ("xor", "add"):
            with self.assertRaises(ValueError):
                rng.save_numbers(self.out, 0, 255, 65537, mode=mode, sources=[self.a])
            self.assertFalse(self.out.exists())

    def test_invalid_inputs(self):
        self.b.write_bytes(bytes(31))
        for mode, files in [("system", [self.a]), ("shake256", [self.b]),
                            ("xor", [self.a, self.a]), ("bad", [])]:
            with self.assertRaises(ValueError):
                rng.save_numbers(self.out, 0, 1, 1, mode=mode, sources=files)
            self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.write_text("keep")
        with self.assertRaises(FileExistsError):
            rng.save_numbers(self.out, 1, 100, 10)
        self.assertEqual(self.out.read_text(), "keep")

    @patch("batch_rng.openssl_bytes", side_effect=RuntimeError("unavailable"))
    def test_no_fallback(self, _):
        for mode in ("xor", "add", "shake256"):
            with self.assertRaises(RuntimeError):
                rng.save_numbers(self.out, 1, 100, 10, mode=mode)
            self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
