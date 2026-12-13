import subprocess
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from tc_platform.ocr import recognize_number


class LocalOcrTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (40, 20), "white")

    @patch("tc_platform.ocr.shutil.which", return_value="/usr/bin/tesseract")
    @patch("tc_platform.ocr.subprocess.run")
    def test_recognizes_decimal_output_and_uses_local_digit_only_config(
        self, run, _which
    ):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=b" 128\n", stderr=b""
        )
        self.assertEqual(recognize_number(self.image), 128)
        args, kwargs = run.call_args
        self.assertEqual(args[0][:3], ["tesseract", "stdin", "stdout"])
        self.assertIn("tessedit_char_whitelist=0123456789", args[0])
        self.assertTrue(kwargs["input"].startswith(b"\x89PNG"))
        self.assertEqual(kwargs["timeout"], 15)

    @patch("tc_platform.ocr.shutil.which", return_value=None)
    def test_reports_missing_tesseract(self, _which):
        with self.assertRaisesRegex(RuntimeError, "Install it with"):
            recognize_number(self.image)

    @patch("tc_platform.ocr.shutil.which", return_value="/usr/bin/tesseract")
    @patch("tc_platform.ocr.subprocess.run")
    def test_rejects_empty_or_non_numeric_output(self, run, _which):
        for output in (b"", b"12x\n"):
            run.return_value = subprocess.CompletedProcess(
                args=[], returncode=0, stdout=output, stderr=b""
            )
            with self.subTest(output=output), self.assertRaises(ValueError):
                recognize_number(self.image)

    @patch("tc_platform.ocr.shutil.which", return_value="/usr/bin/tesseract")
    @patch("tc_platform.ocr.subprocess.run")
    def test_rejects_values_outside_eight_bit_range(self, run, _which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=b"256", stderr=b""
        )
        with self.assertRaisesRegex(ValueError, "outside the 8-bit range"):
            recognize_number(self.image)

    @patch("tc_platform.ocr.shutil.which", return_value="/usr/bin/tesseract")
    @patch("tc_platform.ocr.subprocess.run")
    def test_surfaces_tesseract_errors_and_timeouts(self, run, _which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout=b"", stderr=b"bad image"
        )
        with self.assertRaisesRegex(RuntimeError, "bad image"):
            recognize_number(self.image)
        run.side_effect = subprocess.TimeoutExpired("tesseract", 15)
        with self.assertRaises(TimeoutError):
            recognize_number(self.image)

    def test_rejects_non_pil_inputs(self):
        with self.assertRaises(TypeError):
            recognize_number(b"not an image")


if __name__ == "__main__":
    unittest.main()
