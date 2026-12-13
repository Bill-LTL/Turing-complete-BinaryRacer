import io
import shutil
import subprocess

from PIL import Image, ImageOps


def recognize_number(image, timeout=15):
    if not isinstance(image, Image.Image):
        raise TypeError("OCR input must be a PIL image.")
    if shutil.which("tesseract") is None:
        raise RuntimeError(
            "Tesseract is required for local number recognition. "
            "Install it with: sudo pacman -S tesseract tesseract-data-eng"
        )

    prepared = ImageOps.autocontrast(image.convert("L"))
    prepared = prepared.resize(
        (prepared.width * 5, prepared.height * 5),
        Image.Resampling.LANCZOS,
    )
    buffer = io.BytesIO()
    prepared.save(buffer, format="PNG")

    try:
        result = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "--psm",
                "8",
                "-c",
                "tessedit_char_whitelist=0123456789",
            ],
            input=buffer.getvalue(),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Local Tesseract OCR timed out.") from exc

    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Local Tesseract OCR failed: {detail}")

    text = result.stdout.decode("utf-8", errors="replace").strip()
    if not text or not text.isascii() or not text.isdigit():
        raise ValueError(f"Tesseract did not return a valid decimal number: {text!r}")

    value = int(text)
    if value > 255:
        raise ValueError(f"OCR result {value} is outside the 8-bit range (0-255).")
    return value
