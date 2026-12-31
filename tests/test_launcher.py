"""Offline checks for the installed-app launcher in packaging/launcher.py."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packaging"))
import launcher  # noqa: E402


class TestLauncher(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        patcher = patch.object(launcher, "data_dir", return_value=self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def engine(self, version):
        folder = self.root / "engine" / ("engine-" + version)
        (folder / f"yt_dlp-{version}.dist-info").mkdir(parents=True)
        (self.root / "engine" / "active.txt").write_text(folder.name)
        return folder

    def test_versions(self):
        self.assertGreater(launcher.parse_version("2026.12.12.1"), launcher.parse_version("2026.12.12"))
        self.assertGreater(launcher.parse_version("2027.1.2"), launcher.parse_version("2026.12.31"))
        folder = self.engine("2027.01.05")
        self.assertEqual(launcher.dist_version(folder, "yt-dlp"), "2027.01.05")
        self.assertIsNone(launcher.dist_version(folder, "pytubefix"))

    def test_newer_update_is_used(self):
        folder = self.engine("2099.1.1")
        with patch.object(launcher, "bundled_versions", return_value={"yt-dlp": "2026.12.12"}):
            self.assertEqual(launcher.active_engine(), folder)

    def test_older_update_never_shadows_bundled(self):
        self.engine("2020.1.1")
        with patch.object(launcher, "bundled_versions", return_value={"yt-dlp": "2026.12.12"}):
            self.assertIsNone(launcher.active_engine())

    def test_bad_pointer_ignored(self):
        (self.root / "engine").mkdir()
        for name in ("../escape", "", "missing"):
            (self.root / "engine" / "active.txt").write_text(name)
            self.assertIsNone(launcher.active_engine())

    def test_reset(self):
        self.engine("2099.1.1")
        launcher.reset_engine(quiet=True)
        self.assertFalse((self.root / "engine").exists())

    def test_requirement_specs(self):
        specs = launcher.requirement_specs()
        self.assertTrue(any(s.startswith("yt-dlp") for s in specs))
        self.assertTrue(any(s.startswith("pytubefix") for s in specs))
        self.assertFalse(any("ffmpeg" in s or "nodejs" in s for s in specs))

    def test_requirements_read_from_bundle(self):
        (self.root / "requirements.txt").write_text(
            "yt-dlp[default]>=2026.1.1  # engine\nimageio-ffmpeg>=0.6\npytubefix>=11,<12\n")
        with patch.object(launcher, "HERE", self.root):
            self.assertEqual(launcher.requirement_specs(), ["yt-dlp[default]>=2026.1.1", "pytubefix>=11,<12"])

    def test_no_running_instance(self):
        self.assertIsNone(launcher.running_address())
        launcher.instance_file().write_text(json.dumps({"host": "127.0.0.1:1"}))
        self.assertIsNone(launcher.running_address())
        launcher.instance_file().write_text(json.dumps({"host": "example.com:80"}))
        self.assertIsNone(launcher.running_address())

    def test_desktop_quote(self):
        self.assertEqual(launcher.desktop_quote("/a b/M.AppImage"), '"/a b/M.AppImage"')
        self.assertEqual(launcher.desktop_quote('/x$`"'), '"/x\\\\$\\\\`\\\\""')

    def test_appimage_entry(self):
        appdir = self.root / "appdir"
        appdir.mkdir()
        (appdir / "makofetch.png").write_bytes(b"png")
        env = {"APPIMAGE": "/apps/Mako Fetch.AppImage", "APPDIR": str(appdir),
               "XDG_DATA_HOME": str(self.root / "share")}
        with patch.dict(os.environ, env), patch.object(sys, "platform", "linux"):
            launcher.appimage_desktop_entry()
            entry, update, icon = launcher.appimage_entries()
            self.assertIn('Exec="/apps/Mako Fetch.AppImage"\n', entry.read_text())
            self.assertIn("--update --pause\nTerminal=true", update.read_text())
            self.assertTrue(icon.is_file())
            launcher.remove_appimage_entry()
            self.assertFalse(entry.exists() or update.exists() or icon.exists())


if __name__ == "__main__":
    unittest.main()
