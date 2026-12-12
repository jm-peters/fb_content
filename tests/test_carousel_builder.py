import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from carousel_builder import build_carousel_slides


class CarouselBuilderTests(unittest.TestCase):
    def test_builds_standalone_photo_bundle_cards(self):
        carousel = {
            "tag": "AI UPDATES",
            "cover_title": "A useful new AI feature",
            "cover_subtitle": "It can save time on one everyday task.",
            "slides": [
                {
                    "heading": "What changed",
                    "body": "The feature now works in the app.",
                    "callout": "Look for the setting in your account.",
                },
                {
                    "heading": "Why it matters",
                    "body": "People can finish this task faster.",
                    "callout": "Check availability in your region.",
                },
                {
                    "heading": "What to remember",
                    "body": "The feature is still rolling out.",
                    "callout": "",
                },
            ],
            "closing_takeaway": "Try it only if it fits your workflow.",
            "discussion_question": "Would you use this feature?",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            paths = build_carousel_slides(carousel, Path(temp_dir) / "post")

            self.assertEqual(len(paths), 5)
            images = [Image.open(path) for path in paths]
            try:
                self.assertTrue(all(image.size == (1080, 1350) for image in images))
                self.assertIsNotNone(ImageChops.difference(images[0], images[1]).getbbox())
            finally:
                for image in images:
                    image.close()


if __name__ == "__main__":
    unittest.main()
