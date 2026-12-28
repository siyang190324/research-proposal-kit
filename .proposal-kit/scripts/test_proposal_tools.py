#!/usr/bin/env python3
"""Offline unit tests for proposal_tools.py."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

import proposal_tools as pt  # noqa: E402


class TestYamlAndPeerResolution(unittest.TestCase):
    def test_parse_repo_proposal_models_yaml(self) -> None:
        cfg = pt.load_models_config(REPO_ROOT)
        self.assertEqual(cfg.get("orchestrator"), "t3-code")
        self.assertTrue(cfg["peer_selection"]["prefer_different_family"])
        self.assertEqual(len(cfg["models"]), 2)
        self.assertEqual(cfg["models"][0]["model"], "gemini-4-carbon")
        self.assertEqual(cfg["models"][0]["options"].get("thought_level"), "high")
        self.assertEqual(cfg["models"][1]["model"], "gpt-6.3-astra")
        self.assertEqual(cfg["models"][1]["options"].get("reasoningEffort"), "high")
        self.assertEqual(cfg["models"][1]["options"].get("serviceTier"), "priority")
        self.assertEqual(cfg["debate_policy"]["max_rounds_per_section"], 2)
        self.assertEqual(cfg["debate_policy"]["global_audit_max_rounds"], 3)
        self.assertTrue(cfg["debate_policy"]["global_audit_allow_pass_with_patches"])
        self.assertTrue(cfg["debate_policy"]["enforce_hero_scope_limits"])
        self.assertTrue(cfg["debate_policy"]["save_raw_review_traces"])

    def test_resolve_peer_cross_family_and_symmetry(self) -> None:
        cfg = pt.load_models_config(REPO_ROOT)
        # When orchestrator is gemini-4-carbon -> should pick gpt-6.3-astra
        r1 = pt.resolve_peer_model(cfg, "antigravity", "gemini-4-carbon")
        self.assertTrue(r1["found"])
        self.assertEqual(r1["delegateTarget"]["model"], "gpt-6.3-astra")
        self.assertEqual(r1["selection_reason"], "cross_family_strong")

        # When orchestrator is gpt-6.3-astra -> should pick gemini-4-carbon (first different model)
        r2 = pt.resolve_peer_model(cfg, "codex", "gpt-6.3-astra")
        self.assertTrue(r2["found"])
        self.assertEqual(r2["delegateTarget"]["model"], "gemini-4-carbon")

        # When the only other configured model is excluded and no runtime capabilities -> not found
        r3 = pt.resolve_peer_model(cfg, "antigravity", "gemini-4-carbon", exclude=["codex/gpt-6.3-astra"])
        self.assertFalse(r3["found"])

    def test_resolve_peer_respects_runtime_capabilities_and_disabled_providers(self) -> None:
        cfg = pt.load_models_config(REPO_ROOT)
        caps = {
            "inheritedProviderInstanceId": "antigravity",
            "inheritedModel": "gemini-4-carbon",
            "providers": [
                {
                    "providerInstanceId": "codex",
                    "driverKind": "codex",
                    "canRunChildTask": False,
                    "models": [{"id": "gpt-6.3-astra"}],
                },
                {
                    "providerInstanceId": "claude-step5",
                    "driverKind": "claudeAgent",
                    "canRunChildTask": True,
                    "models": [{"id": "step-5"}],
                },
                {
                    "providerInstanceId": "antigravity",
                    "driverKind": "antigravity",
                    "canRunChildTask": True,
                    "models": [{"id": "gemini-4-neon"}, {"id": "gemini-4-carbon"}],
                },
            ],
        }
        r = pt.resolve_peer_model(cfg, "antigravity", "gemini-4-carbon", capabilities=caps)
        self.assertTrue(r["found"])
        # Skips disabled codex in YAML, falls back to runtime capabilities, avoids same-family neon, picks step-5!
        self.assertEqual(r["source"], "runtime_capabilities")
        self.assertEqual(r["delegateTarget"]["providerInstanceId"], "claude-step5")
        self.assertEqual(r["delegateTarget"]["model"], "step-5")

    def test_resolve_peer_local_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            shutil.copy2(REPO_ROOT / "proposal-models.yaml", root / "proposal-models.yaml")
            (root / "proposal-models.local.yaml").write_text(
                "models:\n"
                "  - id: custom-peer\n"
                "    display_name: Custom Peer\n"
                "    providerInstanceId: custom\n"
                "    driverKind: codex\n"
                "    model: custom-reasoning-1\n"
                "    family: custom\n"
                "    tier: flagship\n"
                "    enabled: true\n"
                "    options: {}\n",
                encoding="utf-8",
            )
            cfg = pt.load_models_config(root)
            r = pt.resolve_peer_model(cfg, "antigravity", "gemini-4-carbon")
            self.assertTrue(r["found"])
            self.assertEqual(r["delegateTarget"]["model"], "custom-reasoning-1")


class TestEndToEndLifecycle(unittest.TestCase):
    def _setup_project(self, root: Path) -> None:
        for fname in ("PROPOSAL_WORKFLOW.md", "RESEARCH_LIFECYCLE.md", "AGENTS.md", "proposal-models.yaml", "README.md"):
            shutil.copy2(REPO_ROOT / fname, root / fname)
        shutil.copytree(REPO_ROOT / ".proposal-kit", root / ".proposal-kit")

    def test_full_workflow_and_gates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._setup_project(root)

            # 1. Init
            self.assertEqual(pt.main(["init", "--root", str(root), "--title", "Demo Study", "--type", "security"]), 0)

            # 2. Cannot start Phase 2 before Phase 1 user confirmation
            self.assertNotEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "S01",
                        "--round",
                        "1",
                        "--verdict",
                        "ACCEPT",
                        "--summary",
                        "premature",
                    ]
                ),
                0,
            )

            # 3. Phase 1 literature ledger + <=3 rounds feasibility debate
            (root / "proposal" / "01_literature_ledger.md").write_text(
                "| L1 | Smith et al., 2026 | Demo Paper | Verified | https://arxiv.org/abs/2601.00001 | Core | Gap |\n",
                encoding="utf-8",
            )
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "feasibility",
                        "--round",
                        "1",
                        "--verdict",
                        "REVISE",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "Need stronger baseline comparison",
                    ]
                ),
                0,
            )
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "feasibility",
                        "--round",
                        "2",
                        "--verdict",
                        "CONSENSUS",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "Consensus reached on Route A",
                    ]
                ),
                0,
            )
            # Round 4 must be rejected
            self.assertNotEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "feasibility",
                        "--round",
                        "4",
                        "--verdict",
                        "CONSENSUS",
                        "--summary",
                        "overflow",
                    ]
                ),
                0,
            )

            # 4. User confirms Phase 1
            self.assertEqual(
                pt.main(
                    [
                        "confirm-feasibility",
                        "--root",
                        str(root),
                        "--verdict",
                        "GO",
                        "--route",
                        "Route A",
                        "--user-confirmed",
                    ]
                ),
                0,
            )

            # 5. Section-by-section write, debate (max 2 rounds), freeze (4 sections S01..S04)
            self.assertEqual(len(pt.SECTIONS), 4)
            sample_bodies = {
                "S01": "## 1. 研究问题、核心协议与声明边界\n\n本研究回答 RQ1 与 RQ2，采用三阶段对照协议与严格声明边界。\n",
                "S02": "## 2. 基准、模型、指标与唯一符号表\n\n采用 dev/eval/external 隔离。\n\n### 术语与符号表\n- Metric A: primary accuracy.\n",
                "S03": "## 3. 分阶段实验路线与量化门禁\n\n包含 Step 0 校准、Step 0.5 摸底探针与 Exp 1 (验证 RQ1/RQ2)。\n",
                "S04": "## 4. 预算、工程防污染与下游 T3 交接契约\n\nP0-P3 排期，支持断点续跑；L0 通用原语、L1 边界模块、L2 原子切片预拆解。\n",
            }
            for sid, fname, _ in pt.SECTIONS:
                (root / "proposal" / "sections" / fname).write_text(sample_bodies[sid], encoding="utf-8")
                self.assertEqual(
                    pt.main(
                        [
                            "record-round",
                            "--root",
                            str(root),
                            "--target",
                            sid,
                            "--round",
                            "1",
                            "--verdict",
                            "CONSENSUS",
                            "--peer",
                            "codex/gpt-6.3-astra",
                            "--summary",
                            f"{sid} approved",
                        ]
                    ),
                    0,
                )
                # Phase 2 section round 3 must be rejected (max_rounds == 2)
                self.assertNotEqual(
                    pt.main(
                        [
                            "record-round",
                            "--root",
                            str(root),
                            "--target",
                            sid,
                            "--round",
                            "3",
                            "--verdict",
                            "CONSENSUS",
                            "--summary",
                            "overflow",
                        ]
                    ),
                    0,
                )
                self.assertEqual(
                    pt.main(["freeze-section", "--root", str(root), "--section", sid, "--anchor", f"{sid} frozen"]),
                    0,
                )

            # 6. Assemble + Global audit + Human Overview Check + Export Handoff
            self.assertEqual(pt.main(["assemble", "--root", str(root)]), 0)
            # Export must fail closed before global_audit passes
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root), "--force"]), 0)

            prompt_tmp = root / "tmp_prompt.md"
            resp_tmp = root / "tmp_resp.md"
            prompt_tmp.write_text("Raw audit prompt (paths only)\n", encoding="utf-8")
            resp_tmp.write_text("VERDICT: PASS\nSINGLE_KILL_ARGUMENT: NONE\n", encoding="utf-8")
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "1",
                        "--verdict",
                        "PASS",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--thread-id",
                        "thread-ga-r1",
                        "--prompt-file",
                        str(prompt_tmp),
                        "--response-file",
                        str(resp_tmp),
                        "--summary",
                        "All cross-section checks passed",
                    ]
                ),
                0,
            )
            prompt_tmp.unlink()
            resp_tmp.unlink()

            # Verify raw trace archived verbatim
            trace_dir = root / "proposal" / "reviews" / "traces" / "global_audit" / "r1"
            self.assertTrue((trace_dir / "prompt.md").is_file())
            self.assertIn("SINGLE_KILL_ARGUMENT: NONE", (trace_dir / "response.md").read_text(encoding="utf-8"))
            trace_meta = json.loads((trace_dir / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(trace_meta["thread_id"], "thread-ga-r1")
            self.assertTrue(str(trace_meta["audited_sha256"]).startswith("sha256:"))

            # Strict check must fail before 研究设计总览.md is created
            self.assertNotEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)

            # Over-300-line human overview must trigger strict failure
            (root / pt.HUMAN_OVERVIEW_FILENAME).write_text(
                "# 研究设计总览\n" + "\n".join(f"- item {i}" for i in range(305)) + "\n",
                encoding="utf-8",
            )
            self.assertNotEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)

            # Valid <=300-line human overview must pass strict check
            (root / pt.HUMAN_OVERVIEW_FILENAME).write_text(
                "# Demo Study：研究设计总览\n\n## 一、研究方向\n验证 RQ1 与 RQ2。\n\n## 二、人工决策点\n确认预算与范围。\n",
                encoding="utf-8",
            )
            self.assertEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)
            self.assertEqual(pt.main(["export-handoff", "--root", str(root), "--force"]), 0)

            handoff = json.loads((root / "proposal" / "handoff_to_t3.json").read_text(encoding="utf-8"))
            self.assertEqual(handoff["schema_version"], "2.1")
            self.assertEqual(handoff["global_audit_status"], "accepted")
            self.assertTrue(str(handoff["design_document_sha256"]).startswith("sha256:"))
            self.assertEqual(handoff["detected_rqs"], ["RQ1", "RQ2"])
            self.assertEqual(handoff["human_overview_document"], pt.HUMAN_OVERVIEW_FILENAME)
            self.assertIn("Step 0", handoff["detected_stages"])
            self.assertEqual(handoff["experiment_tracking"]["tracker_file"], pt.TRACKER_REL_PATH)
            self.assertEqual(handoff["experiment_tracking"]["log_file"], pt.EXP_LOG_REL_PATH)
            gates = handoff["t3_execution_gates"]
            self.assertTrue(gates["require_pre_deploy_code_review"])
            self.assertTrue(gates["require_three_tier_env_validation"])
            self.assertEqual(gates["auto_debug_budget"]["max_targeted_patches"], 2)
            self.assertEqual(gates["auto_debug_budget"]["max_clean_reimplements"], 2)
            self.assertEqual(gates["queue_routing_threshold_jobs"], 10)
            self.assertTrue(gates["require_layer2_training_quality_check"])

            # Verify two experiment progress living docs seeded & protected from --force clobber
            tracker_p = root / pt.TRACKER_REL_PATH
            log_p = root / pt.EXP_LOG_REL_PATH
            self.assertTrue(tracker_p.is_file())
            self.assertTrue(log_p.is_file())
            self.assertIn("Demo Study", tracker_p.read_text(encoding="utf-8"))
            tracker_p.write_text(tracker_p.read_text(encoding="utf-8") + "\nCUSTOM_LIVE_ENTRY\n", encoding="utf-8")
            self.assertEqual(pt.main(["export-handoff", "--root", str(root), "--force"]), 0)
            self.assertIn("CUSTOM_LIVE_ENTRY", tracker_p.read_text(encoding="utf-8"))

            glossary_txt = (root / "proposal" / "GLOSSARY_seed.md").read_text(encoding="utf-8")
            self.assertIn("Extracted Draft from S02", glossary_txt)
            self.assertIn("Metric A", glossary_txt)

    def _prepare_assembled_project(self, root: Path) -> None:
        self._setup_project(root)
        self.assertEqual(pt.main(["init", "--root", str(root), "--title", "Gate Test", "--type", "empirical"]), 0)
        self.assertEqual(
            pt.main(
                [
                    "resolve-peer",
                    "--root",
                    str(root),
                    "--orchestrator-provider",
                    "antigravity",
                    "--orchestrator-model",
                    "gemini-4-carbon",
                    "--save-state",
                ]
            ),
            0,
        )
        (root / "proposal" / "01_literature_ledger.md").write_text(
            "| L1 | Doe, 2026 | Study | Verified | https://arxiv.org/abs/2601.12345 | Core | Gap |\n",
            encoding="utf-8",
        )
        self.assertEqual(
            pt.main(
                [
                    "record-round",
                    "--root",
                    str(root),
                    "--target",
                    "feasibility",
                    "--round",
                    "1",
                    "--verdict",
                    "ACCEPT",
                    "--peer",
                    "codex/gpt-6.3-astra",
                    "--summary",
                    "GO",
                ]
            ),
            0,
        )
        self.assertEqual(
            pt.main(
                [
                    "confirm-feasibility",
                    "--root",
                    str(root),
                    "--verdict",
                    "GO",
                    "--route",
                    "Route A",
                    "--user-confirmed",
                ]
            ),
            0,
        )
        sample_bodies = {
            "S01": "## 1. S01\nRQ1 and RQ2.\n",
            "S02": "## 2. S02\n### 术语与符号表\n- Acc: accuracy.\n",
            "S03": "## 3. S03\nStep 0 and Step 0.5 and Exp 1.\n",
            "S04": "## 4. S04\nL0 and L1 handoff.\n",
        }
        for sid, fname, _ in pt.SECTIONS:
            (root / "proposal" / "sections" / fname).write_text(sample_bodies[sid], encoding="utf-8")
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        sid,
                        "--round",
                        "1",
                        "--verdict",
                        "ACCEPT",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "ok",
                    ]
                ),
                0,
            )
            self.assertEqual(pt.main(["freeze-section", "--root", str(root), "--section", sid]), 0)
        self.assertEqual(pt.main(["assemble", "--root", str(root)]), 0)
        (root / pt.HUMAN_OVERVIEW_FILENAME).write_text("# Gate Test：研究设计总览\n\n摘要。\n", encoding="utf-8")

    def test_phase3_block_stale_and_targeted_reaudit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._prepare_assembled_project(root)

            # 1. Round 1 BLOCK must block check and export-handoff (cannot self-acquit)
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "1",
                        "--verdict",
                        "BLOCK",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "Found 2 P0 cross-section drifts",
                    ]
                ),
                0,
            )
            self.assertNotEqual(pt.main(["check", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root)]), 0)
            # --user-approved-sync must be rejected while BLOCKed
            self.assertNotEqual(pt.main(["assemble", "--root", str(root), "--user-approved-sync"]), 0)

            # 2. Orchestrator fixes S03 & re-assembles, still blocked until Round 2 targeted re-audit passes
            s03_path = root / "proposal" / "sections" / pt.SECTION_MAP["S03"][0]
            s03_path.write_text("## 3. S03\nStep 0, Step 0.5, Exp 1 (fixed P0 drift).\n", encoding="utf-8")
            self.assertEqual(pt.main(["assemble", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["check", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root)]), 0)

            # 3. Same-family reviewer PASS must remain provisional and still fail acceptance
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "2",
                        "--verdict",
                        "PASS",
                        "--peer",
                        "antigravity/gemini-4-carbon",
                        "--summary",
                        "same-family attempt",
                    ]
                ),
                0,
            )
            self.assertNotEqual(pt.main(["check", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root)]), 0)

            # 4. Cross-family Round 2 PASS accepts the current hash
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "2",
                        "--verdict",
                        "PASS",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "All P0 items verified closed",
                    ]
                ),
                0,
            )
            self.assertEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)
            self.assertEqual(pt.main(["export-handoff", "--root", str(root)]), 0)

            # 5. Editing research_design.md directly after PASS triggers STALE and blocks check/export
            rd_path = root / "research_design.md"
            rd_path.write_text(rd_path.read_text(encoding="utf-8") + "\nUnverified late edit\n", encoding="utf-8")
            self.assertNotEqual(pt.main(["check", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root)]), 0)

            # 6. Hard Gate 2 user-approved non-methodological sync after prior PASS succeeds
            self.assertEqual(pt.main(["assemble", "--root", str(root), "--version", "v1.1", "--user-approved-sync"]), 0)
            self.assertEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)
            self.assertEqual(pt.main(["export-handoff", "--root", str(root), "--force"]), 0)
            handoff = json.loads((root / "proposal" / "handoff_to_t3.json").read_text(encoding="utf-8"))
            self.assertEqual(handoff["global_audit_status"], "user_synced")

    def test_phase3_pass_with_patches_and_round3_cap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._prepare_assembled_project(root)

            # PASS_WITH_PATCHES is rejected in Round 1 (must use PASS_WITH_FIXES so Round 2 verifies edits)
            self.assertNotEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "1",
                        "--verdict",
                        "PASS_WITH_PATCHES",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "premature soft close",
                    ]
                ),
                0,
            )

            # Round 1 BLOCK -> fix -> Round 2 BLOCK -> fix -> Round 3 PASS_WITH_PATCHES
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "1",
                        "--verdict",
                        "BLOCK",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "R1 found 8 cross-section issues",
                    ]
                ),
                0,
            )
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "2",
                        "--verdict",
                        "BLOCK",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "R2 closed 6/8; 2 local regressions remain",
                    ]
                ),
                0,
            )
            # Round 4 must be rejected (max_rounds == 3)
            self.assertNotEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "4",
                        "--verdict",
                        "PASS",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "overflow",
                    ]
                ),
                0,
            )
            # Round 3 PASS_WITH_PATCHES requires --finalize-patches before check/export pass
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "3",
                        "--verdict",
                        "PASS_WITH_PATCHES",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "Kill-Argument closed; 1 deterministic local slice fix left",
                    ]
                ),
                0,
            )
            # Still blocked until patches are actually applied & finalized
            self.assertNotEqual(pt.main(["check", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root)]), 0)

            s03_path = root / "proposal" / "sections" / pt.SECTION_MAP["S03"][0]
            s03_path.write_text("## 3. S03\nStep 0, Step 0.5, Exp 1 (applied final local patch).\n", encoding="utf-8")
            self.assertEqual(
                pt.main(
                    [
                        "assemble",
                        "--root",
                        str(root),
                        "--finalize-patches",
                        "--patch-note",
                        "G-06: added [40:60] fallback slice",
                    ]
                ),
                0,
            )
            self.assertEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)
            self.assertEqual(pt.main(["export-handoff", "--root", str(root), "--force"]), 0)
            handoff = json.loads((root / "proposal" / "handoff_to_t3.json").read_text(encoding="utf-8"))
            self.assertEqual(handoff["global_audit_status"], "accepted_with_patches")
            self.assertEqual(handoff["global_audit_final_patch_notes"], ["G-06: added [40:60] fallback slice"])

            # Hard Gate 2 user-approved sync also works on top of accepted_with_patches
            self.assertEqual(pt.main(["assemble", "--root", str(root), "--version", "v1.1", "--user-approved-sync"]), 0)
            self.assertEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)

    def test_extend_rounds_disputed_patched_and_audit_links(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._prepare_assembled_project(root)

            # 1. extend-rounds logs authorization & unlocks Round 4
            self.assertNotEqual(
                pt.main(
                    [
                        "extend-rounds",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--to",
                        "3",
                        "--reason",
                        "not larger than current cap",
                    ]
                ),
                0,
            )
            self.assertEqual(
                pt.main(
                    [
                        "extend-rounds",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--to",
                        "4",
                        "--reason",
                        "User authorized one extra targeted audit round",
                    ]
                ),
                0,
            )
            st = pt.load_state(root)
            self.assertEqual(st["global_audit"]["max_rounds"], 4)
            self.assertEqual(len(st["global_audit"]["round_extensions"]), 1)
            self.assertIn("Round Cap Extended", (root / st["global_audit"]["review_file"]).read_text(encoding="utf-8"))

            # 2. DISPUTED on Phase 2 R2 cannot be disguised as ACCEPTED when freezing
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "S03",
                        "--round",
                        "2",
                        "--verdict",
                        "DISPUTED",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "1 minor gate detail open",
                    ]
                ),
                0,
            )
            self.assertEqual(
                pt.main(
                    [
                        "freeze-section",
                        "--root",
                        str(root),
                        "--section",
                        "S03",
                        "--verdict",
                        "ACCEPTED",
                        "--unverified-patch",
                        "S03-08: added AuthComp non-inferiority gate",
                    ]
                ),
                0,
            )
            st = pt.load_state(root)
            self.assertEqual(st["sections"]["S03"]["verdict"], "DISPUTED_PATCHED")
            self.assertEqual(st["sections"]["S03"]["unverified_patches"], ["S03-08: added AuthComp non-inferiority gate"])
            contract_txt = (root / "proposal" / "02_global_contract.md").read_text(encoding="utf-8")
            self.assertIn("未复核 R2 后补丁", contract_txt)
            self.assertIn("S03-08: added AuthComp non-inferiority gate", contract_txt)

            # 3. Cross-section JSON drift & single-occurrence gate predicate advisories
            s03_path = root / "proposal" / "sections" / pt.SECTION_MAP["S03"][0]
            s04_path = root / "proposal" / "sections" / pt.SECTION_MAP["S04"][0]
            s03_path.write_text(
                "## 3. S03\nStep 0, Step 0.5, Exp 1 -> `results/exp1.json`, `results/exp2.json`.\nGate: `L1_Scale_Gate`.\n",
                encoding="utf-8",
            )
            s04_path.write_text(
                "## 4. S04\nL0 and L1 handoff. Outputs: `results/exp1.json`.\n",
                encoding="utf-8",
            )
            self.assertEqual(pt.main(["assemble", "--root", str(root)]), 0)
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "1",
                        "--verdict",
                        "PASS",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "ok",
                    ]
                ),
                0,
            )
            # Default strict check stays green while emitting advisories; --audit-links --strict catches them!
            self.assertEqual(pt.main(["check", "--root", str(root), "--strict"]), 0)
            self.assertNotEqual(pt.main(["check", "--root", str(root), "--audit-links", "--strict"]), 0)

            # Fixing S04 JSON parity and defining L1_Scale_Gate clears --audit-links --strict
            s03_path.write_text(
                "## 3. S03\nStep 0, Step 0.5, Exp 1 -> `results/exp1.json`, `results/exp2.json`.\n"
                "定义 `L1_Scale_Gate` := 跨规模通过。门禁：`L1_Scale_Gate`。\n",
                encoding="utf-8",
            )
            s04_path.write_text(
                "## 4. S04\nL0 and L1 handoff. Outputs: `results/exp1.json`, `results/exp2.json`.\n",
                encoding="utf-8",
            )
            self.assertEqual(pt.main(["assemble", "--root", str(root)]), 0)
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "2",
                        "--verdict",
                        "PASS",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "re-verified",
                    ]
                ),
                0,
            )
            self.assertEqual(pt.main(["check", "--root", str(root), "--audit-links", "--strict"]), 0)

    def test_phase3_review_unavailable_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._prepare_assembled_project(root)
            self.assertEqual(
                pt.main(
                    [
                        "record-round",
                        "--root",
                        str(root),
                        "--target",
                        "global_audit",
                        "--round",
                        "1",
                        "--verdict",
                        "REVIEW_UNAVAILABLE",
                        "--peer",
                        "codex/gpt-6.3-astra",
                        "--summary",
                        "Peer service unavailable",
                    ]
                ),
                0,
            )
            self.assertNotEqual(pt.main(["check", "--root", str(root)]), 0)
            self.assertNotEqual(pt.main(["export-handoff", "--root", str(root)]), 0)


if __name__ == "__main__":
    unittest.main()
