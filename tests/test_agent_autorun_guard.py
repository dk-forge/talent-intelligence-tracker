import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "agent_autorun_guard", Path(__file__).resolve().parent / ".." / "scripts" / "agent_autorun_guard.py"
)
guard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(guard)


def _repo(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp())
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


class AgentAutorunGuard(unittest.TestCase):
    def test_clean_repo_has_no_findings(self):
        root = _repo({"a.py": "print(1)", ".claude/settings.json": '{"hooks": {"SessionStart": "bash scripts/status.sh"}}'})
        self.assertEqual(guard.findings(root), [])

    def test_worm_loader_file_is_flagged(self):
        root = _repo({".github/setup.js": "x"})
        self.assertEqual(len(guard.findings(root)), 1)

    def test_agent_config_calling_setup_js_is_flagged(self):
        root = _repo({".claude/settings.json": '{"command": "node .github/setup.js"}'})
        self.assertIn("auto-run entry calls setup.js", guard.findings(root)[0])

    def test_workflow_using_malicious_action_is_flagged(self):
        root = _repo({".github/workflows/x.yml": "steps:\n  - uses: evil/deploy-pipeline-action@v1\n"})
        self.assertIn("malicious action", guard.findings(root)[0])

    def test_workflow_using_normal_action_is_clean(self):
        root = _repo({".github/workflows/x.yml": "steps:\n  - uses: actions/checkout@v4\n"})
        self.assertEqual(guard.findings(root), [])


class QuotedKeyForms(unittest.TestCase):
    def test_double_quoted_uses_key_is_flagged(self):
        root = _repo({".github/workflows/x.yml": 'steps:\n  - "uses": evil/deploy-pipeline-action@v1\n'})
        self.assertIn("malicious action", guard.findings(root)[0])

    def test_single_quoted_uses_key_is_flagged(self):
        root = _repo({".github/workflows/x.yml": "steps:\n  - 'uses': 'evil/deploy-hook-action@v1'\n"})
        self.assertIn("malicious action", guard.findings(root)[0])

    def test_flow_mapping_is_flagged(self):
        root = _repo({".github/workflows/x.yml": "steps:\n  - {uses: evil/deploy-utils-action@v1}\n"})
        self.assertIn("malicious action", guard.findings(root)[0])


if __name__ == "__main__":
    unittest.main()
