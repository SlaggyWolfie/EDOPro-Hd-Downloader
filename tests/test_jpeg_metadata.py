from io import BytesIO
import unittest

from PIL import Image

from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif


class ExifTest(unittest.TestCase):
    def test_strip_keeps_pixels_and_non_exif_segments(self):
        image = Image.new("RGB", (8, 8), "blue")
        exif = Image.Exif()
        exif[0x0131] = "Test EXIF"
        stream = BytesIO()
        image.save(stream, format="JPEG", exif=exif, xmp=b"<xmp>Retain this</xmp>")
        original = stream.getvalue()
        cleaned = strip_exif(original)
        self.assertLess(len(cleaned), len(original))
        self.assertIn(b"<xmp>Retain this</xmp>", cleaned)
        self.assertEqual(strip_exif(cleaned), cleaned)
        with Image.open(BytesIO(cleaned)) as result, Image.open(BytesIO(original)) as source:
            self.assertFalse(result.getexif())
            self.assertEqual(result.tobytes(), source.tobytes())
