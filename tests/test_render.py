"""Renderer checks independent of a running Home Assistant instance."""
import importlib.util
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("art_renderer", ROOT / "custom_components/frame_energy/render.py")
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)

class RendererTests(unittest.TestCase):
    def test_power_units_and_invalid_values(self):
        for value, unit, expected in [(1500, "W", 1.5), (1.5, "kW", 1.5), (1, "MW", None), ("NaN", "W", None)]:
            state = {"solar": {"state": str(value), "attributes": {"unit_of_measurement": unit}}}
            self.assertEqual(renderer.numeric(state, "solar", True), expected)
        self.assertIsNone(renderer.numeric({"battery": {"state": "101"}}, "battery"))
        self.assertIsNone(renderer.numeric({}, "solar", True))

    def test_render_with_missing_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "art.jpg"
            renderer.render(renderer.BUILTIN_BACKGROUND, output, {}, [], datetime(2026, 1, 1, tzinfo=timezone.utc))
            with Image.open(output) as result:
                self.assertEqual(result.size, (1920, 1080))
                self.assertEqual(result.format, "JPEG")
            self.assertEqual(list(Path(tmp).glob(".frame_energy_*")), [])

    def test_column_width_stays_inside_frame(self):
        self.assertEqual(renderer.column_width(710), 245)
        self.assertLessEqual(1800 + renderer.column_width(1800) / 2, renderer.RIGHT_EDGE)

    def test_custom_labels_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "art.jpg"
            renderer.render(renderer.BUILTIN_BACKGROUND, output, {}, [], datetime(2026, 1, 1, tzinfo=timezone.utc),
                            {"vehicle1_name": "Volkswagen ID.Buzz Long Range", "vehicle1_letter": "V", "location_name": ""})
            self.assertTrue(output.is_file())

    def test_two_cars_keep_original_layout(self):
        self.assertEqual(renderer.column_positions(5), [710, 990, 1270, 1540, 1800])

    def test_fewer_columns_are_centred_and_inside_frame(self):
        for count in (3, 4):
            xs = renderer.column_positions(count)
            self.assertAlmostEqual((xs[0] + xs[-1]) / 2, renderer.COLUMN_CENTRE, delta=1)
            self.assertLessEqual(xs[-1] + renderer.column_width(xs[-1]) / 2, renderer.RIGHT_EDGE)

    def test_one_car_and_no_car_render(self):
        snapshot = {"tesla": {"state": "64"}, "hyundai": {"state": "81"}}
        with tempfile.TemporaryDirectory() as tmp:
            for cars in (["tesla"], ["hyundai"], []):
                output = Path(tmp) / f"art_{len(cars)}.jpg"
                renderer.render(renderer.BUILTIN_BACKGROUND, output, snapshot, [],
                                datetime(2026, 1, 1, tzinfo=timezone.utc), cars=cars)
                self.assertTrue(output.is_file())

    def test_empty_background_uses_builtin_painting(self):
        self.assertTrue(renderer.BUILTIN_BACKGROUND.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "art.jpg"
            renderer.render("", output, {}, [], datetime(2026, 1, 1, tzinfo=timezone.utc))
            self.assertTrue(output.is_file())

    def test_update_time_is_optional(self):
        now = datetime(2026, 1, 1, 21, 15, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            plain, timed = Path(tmp) / "plain.jpg", Path(tmp) / "timed.jpg"
            renderer.render("", plain, {}, [], now)
            renderer.render("", timed, {}, [], now, show_update_time=True)
            with Image.open(plain) as a, Image.open(timed) as b:
                # Only the area under the date may change.
                box = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox()
            self.assertIsNotNone(box)
            self.assertLess(box[2], 600)
            self.assertLess(box[3], 204)  # stays above the date line


if __name__ == "__main__":
    unittest.main()


class StyleTests(unittest.TestCase):
    """The "fit to your picture" settings."""

    NOW = datetime(2026, 1, 1, 21, 15, tzinfo=timezone.utc)

    def _render(self, tmp, name, style=None, background=""):
        output = Path(tmp) / f"{name}.jpg"
        renderer.render(background, output, {}, [], self.NOW, style=style)
        with Image.open(output) as picture:
            return picture.convert("RGB")

    def test_defaults_are_the_designed_look(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = self._render(tmp, "plain")
            defaults = self._render(tmp, "defaults", dict(renderer.STYLE_DEFAULTS))
        self.assertIsNone(ImageChops.difference(plain, defaults).getbbox())

    def test_hidden_date_changes_only_the_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            shown = self._render(tmp, "shown")
            hidden = self._render(tmp, "hidden", {"show_date": False})
        box = ImageChops.difference(shown, hidden).getbbox()
        self.assertIsNotNone(box)
        self.assertLess(box[2], 600)  # only the top-left corner, where the date was
        self.assertLess(box[3], 280)

    def test_blocks_moved_to_the_far_corner_stay_in_the_picture(self):
        corner = {"date_x": 100, "date_y": 100, "row_y": 100, "weather_x": 100, "weather_y": 100}
        with tempfile.TemporaryDirectory() as tmp:
            plain = self._render(tmp, "plain")
            moved = self._render(tmp, "moved", corner)
        self.assertEqual(moved.size, (1920, 1080))
        # The top of the picture is clean now: everything went down and right.
        top = ImageChops.difference(plain.crop((0, 0, 1920, 60)), moved.crop((0, 0, 1920, 60))).getbbox()
        self.assertIsNone(top)

    def test_bad_values_fall_back_to_the_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = self._render(tmp, "plain")
            odd = self._render(tmp, "odd", {"date_x": "abc", "tone": "purple", "glow": None, "icon_size": "huge"})
        self.assertIsNone(ImageChops.difference(plain, odd).getbbox())

    def test_missing_own_font_falls_back_to_the_bundled_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = self._render(tmp, "plain")
            missing = self._render(tmp, "missing", {"font": "/nowhere/font.ttf"})
        self.assertIsNone(ImageChops.difference(plain, missing).getbbox())

    def test_light_text_is_lighter_than_a_dark_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            dark = Path(tmp) / "dark.jpg"
            Image.new("RGB", (1920, 1080), (30, 32, 40)).save(dark)
            picture = self._render(tmp, "light", {"tone": "light", "glow": "none"}, str(dark))
        # The brightest pixel in the date area is far brighter than the picture.
        self.assertGreater(picture.crop((75, 204, 560, 240)).convert("L").getextrema()[1], 120)
