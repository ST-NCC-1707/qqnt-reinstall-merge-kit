"""Consistency tests for the AI-facing artifacts (no QQ data involved)."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from build_ai_bundle import build_bundle
from qqmerge import __version__


class AIArtifactsTests(unittest.TestCase):
    def test_manifest_versions_paths_and_risk_flags(self):
        manifest = json.loads((ROOT / "ai" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], __version__)
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "' + __version__ + '"', pyproject)
        for key in ("llms_txt", "llms_full_txt", "ai_playbook", "readme", "machine_manifest"):
            self.assertTrue((ROOT / manifest["retrieval"][key]).is_file(), key)
        risk_ids = {item["id"] for item in manifest["risk_flags"]}
        self.assertIn("login_required_for_key_extraction", risk_ids)
        self.assertIn("fts_search_index_may_be_reset", risk_ids)
        self.assertFalse(manifest["privacy"]["contains_real_qq_accounts"])
        self.assertFalse(manifest["privacy"]["contains_database_keys"])
        self.assertTrue(manifest["privacy"]["tests_use_synthetic_data_only"])
        stages = {s["id"]: s for s in manifest["workflow_stages"]}
        self.assertTrue(stages["key_extraction"]["requires_login"])
        self.assertTrue(stages["key_extraction"]["human_in_the_loop"])

    def test_readme_and_disclosure_expose_ai_entrypoints(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for token in ["AI 完成并整理，由账号代发", "llms.txt", "llms-full.txt", "AI_PLAYBOOK.md", "ai/manifest.json", "搜索索引"]:
            self.assertIn(token, readme)
        disclosure = (ROOT / "AI_DISCLOSURE.md").read_text(encoding="utf-8")
        self.assertIn("AI 完成并整理", disclosure)
        playbook = (ROOT / "AI_PLAYBOOK.md").read_text(encoding="utf-8")
        for token in ["human_login_required: true", "search_index_risk: high", "阶段 1 的详细协议", "绝对不要做的事", "账号所有者本人"]:
            self.assertIn(token, playbook)

    def test_llms_full_bundle_is_current(self):
        current = (ROOT / "llms-full.txt").read_text(encoding="utf-8")
        self.assertEqual(current, build_bundle(ROOT))
        self.assertIn("AI 完成并整理", current)
        self.assertIn("搜索索引", current)
        self.assertIn("vendor/qq-win-db-key", current)
        self.assertIn("非商用开源协议", current)


if __name__ == "__main__":
    unittest.main()
