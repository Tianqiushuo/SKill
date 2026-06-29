import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "create_cover.py"
SPEC = importlib.util.spec_from_file_location("create_cover", MODULE_PATH)
create_cover = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = create_cover
SPEC.loader.exec_module(create_cover)


class CreateCoverTests(unittest.TestCase):
    def test_parse_args_defaults_logo_to_bundled_asset(self) -> None:
        args = create_cover.parse_args([])
        self.assertEqual(args.logo, create_cover.SKILL_DIR / "assets" / "company-logo-white-text.png")

    def _generate_cover(
        self, aspect_ratio: str | None = None
    ) -> tuple[tuple[int, int], tuple[int, int, int, int]]:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            title_path = temp_path / "title.txt"
            logo_path = temp_path / "logo.png"
            output_path = temp_path / "cover.png"

            title_path.write_text("ABCDEFGH", encoding="utf-8")
            Image.new("RGBA", (400, 100), (220, 20, 20, 255)).save(logo_path)

            command = [
                sys.executable,
                str(MODULE_PATH),
                "--title-file",
                str(title_path),
                "--background",
                str(Path(__file__).resolve().parents[1] / "assets" / "background.png"),
                "--logo",
                str(logo_path),
                "--output",
                str(output_path),
            ]
            if aspect_ratio is not None:
                command.extend(["--aspect-ratio", aspect_ratio])

            subprocess.run(command, check=True, capture_output=True, text=True)

            image = Image.open(output_path).convert("RGB")
            red_pixels = []
            for y in range(image.height):
                for x in range(image.width):
                    red, green, blue = image.getpixel((x, y))
                    if red > 180 and green < 80 and blue < 80:
                        red_pixels.append((x, y))

            xs = [point[0] for point in red_pixels]
            ys = [point[1] for point in red_pixels]
            bbox = (min(xs), min(ys), max(xs), max(ys))
            return image.size, bbox

    def test_parse_aspect_ratio_supports_colon_format(self) -> None:
        self.assertAlmostEqual(create_cover.parse_aspect_ratio("4:3"), 4 / 3, places=4)
        self.assertAlmostEqual(create_cover.parse_aspect_ratio("1.33:1"), 1.33, places=4)

    def test_output_path_rejects_svg(self) -> None:
        with self.assertRaises(ValueError) as context:
            create_cover.output_path_for_title("ABCDEFGH", Path("cover.svg"), None)
        self.assertIn("SVG output is not supported", str(context.exception))

    def test_ratio_to_pool_name_formats_ratio_key(self) -> None:
        self.assertEqual(create_cover.ratio_to_pool_name("16:9"), "bg16-9.png")
        self.assertEqual(create_cover.ratio_to_pool_name("1.33:1"), "bg1.33-1.png")

    def test_pool_key_for_request_prefers_exact_size_when_both_dimensions_given(self) -> None:
        self.assertEqual(create_cover.pool_key_for_request("16:9", 300, 350), "bg300x350.png")
        self.assertEqual(create_cover.pool_key_for_request("16:9", 300, None), "bg16-9.png")

    def test_shared_reuse_pool_only_applies_to_bundled_assets(self) -> None:
        self.assertTrue(
            create_cover.should_use_shared_reuse_pool(
                create_cover.DEFAULT_BACKGROUND, create_cover.DEFAULT_LOGO
            )
        )
        self.assertFalse(
            create_cover.should_use_shared_reuse_pool(
                create_cover.DEFAULT_BACKGROUND, create_cover.SKILL_DIR / "assets" / "company-logo.ai"
            )
        )

    def test_cached_base_cover_is_created_and_then_reused_for_ratio_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            background_path = temp_path / "background.png"
            logo_path = temp_path / "logo.png"
            pool_dir = temp_path / "reuse-pool"

            Image.new("RGB", (1600, 900), (180, 0, 0)).save(background_path)
            Image.new("RGBA", (400, 100), (0, 255, 0, 255)).save(logo_path)

            first_image, _reserved_top, cache_path, cache_hit = create_cover.get_or_create_base_cover(
                background_path=background_path,
                logo_path=logo_path,
                aspect_ratio_text="16:9",
                requested_width=None,
                requested_height=None,
                output_width=320,
                output_height=180,
                pool_dir=pool_dir,
                logo_margin_ratio=create_cover.DEFAULT_LOGO_MARGIN_RATIO,
                logo_max_width_ratio=create_cover.DEFAULT_LOGO_MAX_WIDTH_RATIO,
                logo_max_height_ratio=create_cover.DEFAULT_LOGO_MAX_HEIGHT_RATIO,
            )

            self.assertFalse(cache_hit)
            self.assertEqual(cache_path.name, "bg16-9.png")
            self.assertTrue(cache_path.exists())
            self.assertEqual(first_image.getpixel((200, 120))[:3], (180, 0, 0))

            Image.new("RGB", (1600, 900), (0, 0, 180)).save(background_path)

            second_image, _reserved_top, cache_path, cache_hit = create_cover.get_or_create_base_cover(
                background_path=background_path,
                logo_path=logo_path,
                aspect_ratio_text="16:9",
                requested_width=None,
                requested_height=None,
                output_width=320,
                output_height=180,
                pool_dir=pool_dir,
                logo_margin_ratio=create_cover.DEFAULT_LOGO_MARGIN_RATIO,
                logo_max_width_ratio=create_cover.DEFAULT_LOGO_MAX_WIDTH_RATIO,
                logo_max_height_ratio=create_cover.DEFAULT_LOGO_MAX_HEIGHT_RATIO,
            )

            self.assertTrue(cache_hit)
            self.assertEqual(cache_path.name, "bg16-9.png")
            self.assertEqual(second_image.getpixel((200, 120))[:3], (180, 0, 0))

    def test_cached_base_cover_uses_exact_size_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            background_path = temp_path / "background.png"
            logo_path = temp_path / "logo.png"
            pool_dir = temp_path / "reuse-pool"

            Image.new("RGB", (1200, 1200), (20, 40, 60)).save(background_path)
            Image.new("RGBA", (400, 100), (255, 255, 255, 255)).save(logo_path)

            _image, _reserved_top, cache_path, cache_hit = create_cover.get_or_create_base_cover(
                background_path=background_path,
                logo_path=logo_path,
                aspect_ratio_text="4:3",
                requested_width=300,
                requested_height=350,
                output_width=300,
                output_height=350,
                pool_dir=pool_dir,
                logo_margin_ratio=create_cover.DEFAULT_LOGO_MARGIN_RATIO,
                logo_max_width_ratio=create_cover.DEFAULT_LOGO_MAX_WIDTH_RATIO,
                logo_max_height_ratio=create_cover.DEFAULT_LOGO_MAX_HEIGHT_RATIO,
            )

            self.assertFalse(cache_hit)
            self.assertEqual(cache_path.name, "bg300x350.png")
            self.assertTrue(cache_path.exists())

    def test_compute_output_dimensions_varies_both_edges_for_custom_ratio(self) -> None:
        width, height = create_cover.compute_output_dimensions(16 / 9)

        self.assertNotEqual(width, create_cover.LEGACY_COVER_WIDTH)
        self.assertNotEqual(height, create_cover.LEGACY_COVER_HEIGHT)
        self.assertAlmostEqual(width / height, 16 / 9, delta=0.02)
        self.assertAlmostEqual(width * height, create_cover.DEFAULT_OUTPUT_AREA, delta=5000)

    def test_fit_size_within_box_preserves_logo_aspect_ratio(self) -> None:
        self.assertEqual(create_cover.fit_size_within_box((400, 100), 60, 40), (60, 15))
        self.assertEqual(create_cover.fit_size_within_box((100, 200), 60, 40), (20, 40))

    def test_clamp_title_position_respects_reserved_top(self) -> None:
        left, top = create_cover.clamp_title_position(
            image_size=(300, 200),
            text_size=(120, 40),
            x_ratio=0.5,
            y_ratio=0.1,
            margin=12,
            reserved_top=76,
        )

        self.assertGreaterEqual(left, 12)
        self.assertGreaterEqual(top, 76)

    def test_ai_logo_without_converter_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            logo_path = Path(temp_dir) / "logo.ai"
            logo_path.write_text("not-a-real-ai-file", encoding="utf-8")

            with self.assertRaises(RuntimeError) as context:
                create_cover.load_logo_image(logo_path)

        message = str(context.exception)
        self.assertIn(".ai", message)
        self.assertIn("PNG", message)

    def test_pdf_compatible_ai_logo_can_be_rendered(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "logo.pdf"
            ai_path = temp_path / "logo.ai"

            Image.new("RGB", (120, 40), (220, 20, 20)).save(pdf_path, "PDF")
            ai_path.write_bytes(pdf_path.read_bytes())

            image = create_cover.load_logo_image(ai_path)

        self.assertGreater(image.width, 0)
        self.assertGreater(image.height, 0)

    def test_default_ratio_cover_generation_keeps_logo_undistorted(self) -> None:
        image_size, bbox = self._generate_cover()

        self.assertAlmostEqual(image_size[0] / image_size[1], 1.33, delta=0.02)
        logo_width = bbox[2] - bbox[0] + 1
        logo_height = bbox[3] - bbox[1] + 1
        self.assertAlmostEqual(logo_width / logo_height, 4.0, delta=0.1)

    def test_custom_ratio_cover_generation_updates_canvas_and_keeps_logo_ratio(self) -> None:
        image_size, bbox = self._generate_cover("16:9")

        self.assertAlmostEqual(image_size[0] / image_size[1], 16 / 9, delta=0.02)
        self.assertNotEqual(image_size, (create_cover.LEGACY_COVER_WIDTH, create_cover.LEGACY_COVER_HEIGHT))
        logo_width = bbox[2] - bbox[0] + 1
        logo_height = bbox[3] - bbox[1] + 1
        self.assertAlmostEqual(logo_width / logo_height, 4.0, delta=0.1)

    def test_trim_transparent_logo_bounds_removes_empty_margin(self) -> None:
        image = Image.new("RGBA", (120, 80), (0, 0, 0, 0))
        for y in range(20, 50):
            for x in range(30, 90):
                image.putpixel((x, y), (255, 0, 0, 255))

        trimmed = create_cover.trim_transparent_logo_bounds(image)

        self.assertEqual(trimmed.size, (60, 30))

    def test_validate_title_rejects_competitor_brand(self) -> None:
        with self.assertRaises(ValueError) as context:
            create_cover.validate_title("华为方案升级中台")
        self.assertIn("blocked competitor brand term", str(context.exception))

    def test_load_brand_blocklist_reads_assets_file(self) -> None:
        terms = create_cover.load_brand_blocklist()
        self.assertIn("新华三", terms)
        self.assertIn("华为", terms)

    def test_find_all_blocked_brand_terms_reports_multiple_hits(self) -> None:
        hits = create_cover.find_all_blocked_brand_terms("华为与新华三方案对比")
        self.assertIn("华为", hits)
        self.assertIn("新华三", hits)

    def test_fallback_title_skips_competitor_brand_candidate(self) -> None:
        title = create_cover.fallback_title_from_article(
            "多品牌优势对比\n华为方案升级中台\n信锐架构落地实践"
        )
        self.assertEqual(title, "信锐架构落地实践")

    def test_verify_generated_cover_accepts_script_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            background_path = create_cover.DEFAULT_BACKGROUND
            logo_path = temp_path / "logo.png"
            output_path = temp_path / "cover.png"
            title_path = temp_path / "title.txt"

            Image.new("RGBA", (400, 100), (220, 20, 20, 255)).save(logo_path)
            title_path.write_text("ABCDEFGH", encoding="utf-8")

            command = [
                sys.executable,
                str(MODULE_PATH),
                "--title-file",
                str(title_path),
                "--background",
                str(background_path),
                "--logo",
                str(logo_path),
                "--output",
                str(output_path),
            ]
            result = subprocess.run(command, check=True, capture_output=True, text=True)
            self.assertIn("Verified: script-generated PNG", result.stdout)
            self.assertTrue(create_cover.cover_meta_path_for(output_path).exists())

            base_image, _reserved_top = create_cover.build_base_cover_without_title(
                background_path=background_path,
                logo_path=logo_path,
                output_width=254,
                output_height=191,
                logo_margin_ratio=create_cover.DEFAULT_LOGO_MARGIN_RATIO,
                logo_max_width_ratio=create_cover.DEFAULT_LOGO_MAX_WIDTH_RATIO,
                logo_max_height_ratio=create_cover.DEFAULT_LOGO_MAX_HEIGHT_RATIO,
            )
            errors = create_cover.verify_generated_cover(
                output_path,
                "ABCDEFGH",
                (254, 191),
                base_image,
                require_title_filename=False,
            )
            self.assertEqual(errors, [])

    def test_audit_rejects_ai_poster_without_metadata(self) -> None:
        audit_path = Path(__file__).resolve().parents[1] / "scripts" / "audit_cover.py"
        poster_path = Path(
            r"C:\Users\User\.cursor\projects\d-SKills-Cover-Skill-article-cover-generator\assets"
            r"\c__Users_User_AppData_Roaming_Cursor_User_workspaceStorage_b54e8c7dc512f9f25c0e8ebac5bd1835_images"
            r"________17800211602063-0179653b-9ac5-4e8a-97b5-84f9cf8cfd4c.png"
        )
        if not poster_path.exists():
            self.skipTest("User poster fixture not available")

        result = subprocess.run(
            [sys.executable, str(audit_path), str(poster_path), "--title", "物联融合方案评测"],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing sidecar metadata", result.stderr)

    def test_estimate_text_row_bands_flags_poster_layout(self) -> None:
        image = Image.new("RGB", (800, 600), (235, 240, 250))
        draw = ImageDraw.Draw(image)
        for y in (120, 180, 240, 300, 360, 420):
            draw.rectangle((80, y, 720, y + 28), fill=(20, 40, 120))

        self.assertGreater(create_cover.estimate_text_row_bands(image), 4)


if __name__ == "__main__":
    unittest.main()
