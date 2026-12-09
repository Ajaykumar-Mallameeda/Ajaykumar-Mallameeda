from pathlib import Path
import shutil
import json
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_profile import PORTRAITS, WORKFLOW, validate, validate_workflow


class PortraitGeneratorTests(unittest.TestCase):
    def test_image_mode_draws_actual_glyphs_and_keeps_source(self):
        from PIL import Image, ImageDraw, ImageFont
        from generate_ascii_portrait import generate

        for font in ("DejaVuSansMono.ttf", "consola.ttf"):
            try:
                ImageFont.truetype(font, 11)
                break
            except OSError:
                continue
        else:
            self.skipTest("A local monospaced FreeType font is unavailable")
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "input.png"
            image = Image.new("RGB", (48, 48), "red")
            draw = ImageDraw.Draw(image)
            draw.ellipse((8, 6, 38, 41), fill="#AFAFAF")
            draw.rectangle((17, 17, 27, 24), fill="#202020")
            image.save(source)
            original = source.read_bytes()
            generate(source, work / "output", "image-to-ascii", font, 12)
            lines = (work / "output/ascii-portrait.txt").read_text(encoding="ascii").splitlines()
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual({len(line) for line in lines}, {12})
            self.assertFalse(lines[0].strip())
            self.assertGreater(len(set("".join(lines))), 2)
            with Image.open(work / "output/ascii-portrait.png") as still:
                self.assertEqual(still.getpixel((0, 0)), 0)

    def test_default_still_preserves_existing_ascii_mode(self):
        from PIL import Image, ImageDraw
        from generate_ascii_portrait import generate

        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "input.png"
            image = Image.new("RGB", (64, 64), "#102050")
            ImageDraw.Draw(image).text((8, 20), "ASCII", fill="#EEEEEE")
            image.save(source)
            generate(source, work / "output", still_only=True)
            self.assertFalse((work / "output/ascii-portrait.txt").exists())
            with Image.open(work / "output/ascii-portrait.png") as still:
                self.assertEqual(still.size, image.size)
                self.assertEqual(still.getpixel((0, 0)), 8)


class WorkflowTests(unittest.TestCase):
    def test_checked_in_workflow(self):
        self.assertEqual(validate_workflow(ROOT), [])

    def test_workflow_rejects_unapproved_configuration(self):
        source = (ROOT / WORKFLOW).read_text(encoding="utf-8")
        for old, new, expected in [
            ("contents: read", "contents: write", "permissions"),
            ("  workflow_dispatch:", "  push:", "triggers"),
            ("contents: write", "contents: write\n      issues: write", "permissions"),
            ("@3d3c42e5aac5ba805825da76410c181273ba90b1", "@main", "pins"),
            ("git add -- assets/telemetry/github-events.json", "git add -- README.md", "publication paths"),
            ("vars.PROFILE_TELEMETRY_PUBLISH == 'true'", "true", "opt-in"),
        ]:
            with self.subTest(expected=expected), TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / WORKFLOW
                path.parent.mkdir(parents=True)
                path.write_text(source.replace(old, new), encoding="utf-8")
                self.assertTrue(any(expected in error for error in validate_workflow(root)))


class ProfileTests(unittest.TestCase):
    def test_portrait_is_an_explicit_release_gate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("assets", "scripts", ".github"):
                shutil.copytree(ROOT / directory, root / directory)
            shutil.copyfile(ROOT / "README.md", root / "README.md")
            for path in PORTRAITS:
                (root / path).unlink(missing_ok=True)
            errors = validate(root, True)[0]
            self.assertTrue(any("Missing approved portrait pair" in error or "Missing path" in error
                                for error in errors))

    def test_rejects_bad_asset_references_and_content(self):
        source = (ROOT / "README.md").read_text(encoding="utf-8")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("assets", "scripts", ".github"):
                shutil.copytree(ROOT / name, root / name)
            readme = root / "README.md"
            for old, new, expected in [
                ("hero-banner.svg", "Hero-banner.svg", "capitalization"),
                ("identity-card.svg", "missing-portrait.png", "Missing path"),
                ("clean architecture", r"clean architecture C:\Users\example\portrait", "private path"),
                ("?tab=repositories)", "?tab=repositories&access_token=fixture)", "credential-like data"),
                ("08 — System Telemetry", "08 — Performance & Benchmarks", "Forbidden benchmark"),
            ]:
                with self.subTest(expected=expected):
                    readme.write_text(source.replace(old, new), encoding="utf-8")
                    self.assertTrue(any(expected in error for error in validate(root)[0]))
            readme.write_text(source, encoding="utf-8")
            manifest = root / "assets/ASSET_MANIFEST.json"
            original = manifest.read_text(encoding="utf-8")
            manifest.write_text(original.replace('"publicDisplayEligible": true', '"publicDisplayEligible": false', 1),
                                encoding="utf-8")
            self.assertTrue(any("uncleared asset" in error for error in validate(root)[0]))

    def test_rejects_uncleared_and_invalid_portrait_files(self):
        from PIL import Image

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("assets", "scripts", ".github"):
                shutil.copytree(ROOT / directory, root / directory)
            png = root / "assets/profile/ascii-portrait.png"
            gif = root / "assets/profile/ascii-portrait.gif"
            first = Image.new("RGB", (4, 4), "#080808")
            second = Image.new("RGB", (4, 4), "#171717")
            first.save(png)
            first.save(gif, save_all=True, append_images=[second], duration=50, loop=0)
            readme = (ROOT / "README.md").read_text(encoding="utf-8")
            links = "\n![Portrait](assets/profile/ascii-portrait.png)\n\n[Play the animation](assets/profile/ascii-portrait.gif)\n"
            readme = "\n".join(line for line in readme.splitlines() if "assets/profile/ascii-portrait." not in line)
            heading = "## 01 — Engineer Profile"
            (root / "README.md").write_text(readme.replace(heading, heading + "\n" + links), encoding="utf-8")
            manifest = root / "assets/ASSET_MANIFEST.json"
            rows = json.loads(manifest.read_text(encoding="utf-8"))
            rows["assets"] = [entry for entry in rows["assets"] if entry["path"] not in PORTRAITS]
            for asset in (png, gif):
                rows["assets"].append({
                    "path": asset.relative_to(root).as_posix(), "section": "01",
                    "type": f"image/{asset.suffix[1:]}", "classification": "derivative", "source": ["Test fixture"],
                    "sourceRevision": None, "rights": "Pending", "transformation": "Fixture",
                    "generationScript": "scripts/generate_ascii_portrait.py", "publicDisplayEligible": False,
                    "dimensions": {"width": 4, "height": 4}, "bytes": asset.stat().st_size,
                })
            manifest.write_text(json.dumps(rows), encoding="utf-8")
            errors = validate(root)[0]
            self.assertTrue(any("publication eligibility" in error for error in errors))
            self.assertTrue(any("loop duration" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
