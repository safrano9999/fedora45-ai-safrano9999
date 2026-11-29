"""Build cleanup preserves code and cannot delete projected instance data."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

script = Path(__file__).resolve().parents[1] / "image/runtime/usr/local/libexec/openclaw-clean-build-state.py"
spec = importlib.util.spec_from_file_location("clean_build_state", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class BuildStateTests(unittest.TestCase):
    def test_removes_instance_data_and_keeps_plugins_and_workspace_templates(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            for name in ("state", "client", "agents", "npm", "extensions", "workspace-worker"):
                (root / name).mkdir()
                (root / name / "fixture").write_text(name)
            (root / "openclaw.json").write_text("{}")
            module.clean_build_state(root)
            self.assertEqual({p.name for p in root.iterdir()}, {"npm", "extensions", "workspace-worker", "client"})
            self.assertEqual(list((root / "client").iterdir()), [])
            self.assertEqual((root / "client").stat().st_mode & 0o777, 0o700)

    def test_refuses_projected_runtime_before_removing_any_files(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            root = base / "openclaw"
            root.mkdir()
            (base / "persistent").mkdir()
            (root / "state").symlink_to(base / "persistent", target_is_directory=True)
            config = root / "openclaw.json"
            config.write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "projected"):
                module.clean_build_state(root)
            self.assertTrue(config.is_file())
            self.assertTrue((root / "state").is_symlink())
