#!/usr/bin/env python3
"""Deterministic CLI toolkit for the Research Proposal Generation Workflow.

Pure Python standard library (zero third-party runtime dependencies).
Lives under `.proposal-kit/scripts/` so it has 0 namespace collision with
`t3-agent-workflow-template`'s `.agents/scripts/check_workflow_consistency.py`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

KIT_DIR_NAME = ".proposal-kit"
PROPOSAL_DIR_NAME = "proposal"
EXPERIMENT_DIR_NAME = "experiment"
TRACKER_REL_PATH = f"{EXPERIMENT_DIR_NAME}/EXPERIMENT_TRACKER.md"
EXP_LOG_REL_PATH = f"{EXPERIMENT_DIR_NAME}/EXPERIMENT_LOG.md"
TRACES_DIR_REL = f"{PROPOSAL_DIR_NAME}/reviews/traces"
HUMAN_OVERVIEW_FILENAME = "研究设计总览.md"
HUMAN_OVERVIEW_MAX_LINES = 300
T3_TEMPLATE_REPO = "https://github.com/siyang190324/t3-agent-workflow-template"
PAPER_KIT_REPO = "https://github.com/siyang190324/paper-writing-kit"

SECTIONS: list[tuple[str, str, str]] = [
    ("S01", "S01_problem_protocol_and_boundaries.md", "1. 研究问题、核心协议与声明边界"),
    ("S02", "S02_benchmarks_models_metrics_glossary.md", "2. 基准、模型、指标与唯一符号表"),
    ("S03", "S03_phased_experiments_and_gates.md", "3. 分阶段实验路线与量化门禁"),
    ("S04", "S04_budget_engineering_and_t3_handoff.md", "4. 预算、工程防污染与下游 T3 交接契约"),
]
SECTION_MAP = {sid: (fname, title) for sid, fname, title in SECTIONS}

VALID_RESEARCH_TYPES = ("security", "empirical", "method", "benchmark")
VALID_CONFIRM_MODES = ("milestone", "per_section")
VALID_FEASIBILITY_VERDICTS = ("GO", "CONDITIONAL_GO", "NO_GO")
VALID_ROUND_VERDICTS = {
    "ACCEPT",
    "REVISE",
    "REJECT",
    "CONSENSUS",
    "DISPUTED",
    "DISPUTED_PATCHED",
    "PASS",
    "PASS_WITH_PATCHES",
    "PASS_WITH_FIXES",
    "BLOCK",
    "REVIEW_UNAVAILABLE",
}

ADVISORY_IGNORE_PREDICATES = {
    "PASS_WITH_FIXES",
    "PASS_WITH_PATCHES",
    "CONDITIONAL_GO",
    "NO_GO",
    "REVIEW_UNAVAILABLE",
    "DISPUTED_PATCHED",
    "FATAL_UNRESOLVED",
    "PARTIALLY_MITIGATED",
    "COVERED_BY_DESIGN",
    "READY_FOR_T3_HANDOFF",
    "SINGLE_KILL_ARGUMENT",
    "KILL_ARGUMENT_STATUS",
    "CROSS_SECTION_ISSUES",
    "NEW_CRITICAL_ISSUES",
    "FINAL_REQUIRED_PATCHES",
    "OVERALL_SUMMARY",
    "DRIFT_WARNING",
    "SIMPLIFICATION_OPPORTUNITIES",
    "ANCHOR_CONFLICTS",
    "ITEM_STATUS",
    "FINAL_NOTE",
    "REMAINING_DISAGREEMENTS_FOR_USER",
    "SUGGESTED_FEASIBILITY",
    "YES_AFTER_PATCHES",
    "SHA_256",
    "CUDA_OOM",
    "NO_FEASIBLE_CANDIDATE",
}

INFRA_JSON_BASENAMES = {
    "handoff_to_t3.json",
    "workflow_state.json",
    "queue_state.json",
    "master_ledger.json",
    "meta.json",
    "config.json",
    "workflow-meta.json",
}

SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"SMTP_PASSWORD\s*=\s*[\"'][^\"']{6,}[\"']"),
    re.compile(r"ak-[a-zA-Z0-9]{16,}"),
]

UNRESOLVED_PLACEHOLDER_PATTERNS = [
    re.compile(r"\bTBD\b"),
    re.compile(r"\bTODO\b"),
    re.compile(r"<(?:原文记录|关键词|例如|路线简称|一句话|作者与年份|Title|Venue|具体)[^>]*>"),
]


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return f"sha256:{h.hexdigest()}"


def _classify_review_independence(orchestrator: dict[str, Any] | None, peer: str) -> str:
    if not isinstance(orchestrator, dict) or not peer.strip():
        return "unknown"
    orch_model = str(orchestrator.get("model") or "").strip()
    orch_prov = str(orchestrator.get("providerInstanceId") or "").strip()
    orch_fam = str(orchestrator.get("family") or (infer_model_family(orch_model, orch_prov) if orch_model else "")).lower()
    if not orch_fam:
        return "unknown"
    raw_peer = peer.strip()
    if "/" in raw_peer:
        peer_prov, peer_model = raw_peer.split("/", 1)
    else:
        peer_prov, peer_model = "", raw_peer
    peer_fam = infer_model_family(peer_model.strip(), peer_prov.strip()).lower()
    if not peer_fam:
        return "unknown"
    return "same-family" if peer_fam == orch_fam else "cross-family"


def _evaluate_global_audit(root: Path, st: dict[str, Any]) -> tuple[str, list[str], list[str]]:
    """Compute effective Phase 3 acceptance status (done != accepted, fail-closed on BLOCK/STALE)."""
    errors: list[str] = []
    warnings: list[str] = []

    ga = st.get("global_audit") or {}
    ga_rounds = int(ga.get("rounds_used", 0))
    ga_max = int(ga.get("max_rounds", 3))
    ga_verdict = str(ga.get("verdict") or "").upper()
    assembled_rel = st.get("assembled_file")
    assembled_path = (root / assembled_rel) if assembled_rel else None

    if ga_rounds > ga_max:
        errors.append(f"Phase 3 global_audit exceeded max rounds: {ga_rounds}/{ga_max}")

    if ga_verdict in ("BLOCK", "REVIEW_UNAVAILABLE"):
        errors.append(
            f"Phase 3 global_audit verdict is '{ga_verdict}' (unaccepted); "
            f"resolve all blocking issues and pass targeted re-audit (up to {ga_max} rounds) before handoff"
        )
        return "blocked", errors, warnings

    if ga_verdict == "PASS_WITH_FIXES":
        errors.append(
            "Phase 3 global_audit verdict is 'PASS_WITH_FIXES' (unaccepted); "
            f"apply fixes, re-run assemble, and pass targeted re-audit (up to {ga_max} rounds) to obtain PASS or PASS_WITH_PATCHES"
        )
        return "needs_fix", errors, warnings

    if ga_rounds == 0:
        if assembled_path is not None and assembled_path.is_file():
            warnings.append(
                "Phase 3 global_audit has not been run yet (run Round 1 audit + Kill-Argument before handoff)"
            )
        return "pending", errors, warnings

    if ga_verdict == "PASS":
        if ga.get("status") == "provisional":
            errors.append(
                "Phase 3 global_audit PASS was recorded by a same-family reviewer (provisional); "
                "cross-family reviewer acceptance is required"
            )
            return "provisional", errors, warnings

        if assembled_path is not None and assembled_path.is_file():
            current_sha = _sha256_file(assembled_path)
            audited_sha = ga.get("audited_sha256")
            user_sync_sha = st.get("user_sync_sha256")
            if audited_sha and current_sha != audited_sha:
                if user_sync_sha and user_sync_sha == current_sha:
                    return "user_synced", errors, warnings
                errors.append(
                    f"Phase 3 global_audit is STALE: {assembled_rel} changed after last PASS audit "
                    f"(audited={audited_sha[:19]}..., current={current_sha[:19]}...); "
                    "re-run targeted re-audit (or 'assemble --user-approved-sync' for user-authorized scope/budget trim)"
                )
                return "stale", errors, warnings
        return "accepted", errors, warnings

    if ga_verdict == "PASS_WITH_PATCHES":
        if ga.get("status") == "provisional":
            errors.append(
                "Phase 3 global_audit PASS_WITH_PATCHES was recorded by a same-family reviewer (provisional); "
                "cross-family reviewer acceptance is required"
            )
            return "provisional", errors, warnings

        patched_sha = ga.get("patched_sha256")
        if not patched_sha:
            errors.append(
                "Phase 3 global_audit verdict is 'PASS_WITH_PATCHES' (awaiting final patches); "
                "apply the reviewer's exact local patches and run 'assemble --finalize-patches' before handoff"
            )
            return "awaiting_final_patches", errors, warnings

        if assembled_path is not None and assembled_path.is_file():
            current_sha = _sha256_file(assembled_path)
            user_sync_sha = st.get("user_sync_sha256")
            if current_sha != patched_sha:
                if user_sync_sha and user_sync_sha == current_sha:
                    return "user_synced", errors, warnings
                errors.append(
                    f"Phase 3 global_audit is STALE: {assembled_rel} changed after '--finalize-patches' "
                    f"(patched={patched_sha[:19]}..., current={current_sha[:19]}...); "
                    "re-run targeted re-audit (or 'assemble --user-approved-sync' for user-authorized scope/budget trim)"
                )
                return "stale", errors, warnings
        return "accepted_with_patches", errors, warnings

    errors.append(f"Phase 3 global_audit has unrecognized verdict '{ga_verdict}'")
    return "blocked", errors, warnings


# ---------------------------------------------------------------------------
# Minimal, dependency-free YAML parser (uses PyYAML if available, else stdlib)
# ---------------------------------------------------------------------------


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if not val:
        return ""
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if val == "{}":
        return {}
    if val == "[]":
        return []
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    if re.fullmatch(r"-?\d+\.\d+", val):
        return float(val)
    return val


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line.rstrip()


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """Parse structured YAML configs (nested maps + lists of maps/scalars)."""
    raw_lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        cleaned = _strip_yaml_comment(raw)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        raw_lines.append((indent, cleaned.strip()))

    def parse_block(index: int, base_indent: int) -> tuple[Any, int]:
        if index >= len(raw_lines):
            return {}, index
        is_list = raw_lines[index][1].startswith("- ")
        if is_list:
            items: list[Any] = []
            while index < len(raw_lines):
                ind, content = raw_lines[index]
                if ind < base_indent or not content.startswith("- "):
                    break
                if ind > base_indent:
                    break
                rest = content[2:].strip()
                index += 1
                if ":" in rest and not (rest.startswith('"') or rest.startswith("'")):
                    k, v = rest.split(":", 1)
                    item: dict[str, Any] = {}
                    k = k.strip()
                    v = v.strip()
                    if v:
                        item[k] = _parse_scalar(v)
                    else:
                        if index < len(raw_lines) and raw_lines[index][0] > ind:
                            child, index = parse_block(index, raw_lines[index][0])
                            item[k] = child
                        else:
                            item[k] = {}
                    while index < len(raw_lines) and raw_lines[index][0] > ind:
                        sub_ind, sub_content = raw_lines[index]
                        if sub_content.startswith("- "):
                            break
                        sk, sv = sub_content.split(":", 1)
                        sk = sk.strip()
                        sv = sv.strip()
                        index += 1
                        if sv:
                            item[sk] = _parse_scalar(sv)
                        else:
                            if index < len(raw_lines) and raw_lines[index][0] > sub_ind:
                                child, index = parse_block(index, raw_lines[index][0])
                                item[sk] = child
                            else:
                                item[sk] = {}
                    items.append(item)
                else:
                    items.append(_parse_scalar(rest))
            return items, index

        mapping: dict[str, Any] = {}
        while index < len(raw_lines):
            ind, content = raw_lines[index]
            if ind < base_indent:
                break
            if ind > base_indent:
                break
            if content.startswith("- "):
                break
            if ":" not in content:
                index += 1
                continue
            k, v = content.split(":", 1)
            k = k.strip()
            v = v.strip()
            index += 1
            if v:
                mapping[k] = _parse_scalar(v)
            else:
                if index < len(raw_lines) and raw_lines[index][0] > ind:
                    child, index = parse_block(index, raw_lines[index][0])
                    mapping[k] = child
                else:
                    mapping[k] = {}
        return mapping, index

    parsed, _ = parse_block(0, 0)
    return parsed if isinstance(parsed, dict) else {}


def load_yaml_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(text)
        return loaded if isinstance(loaded, dict) else {}
    except ImportError:
        return _parse_simple_yaml(text)


def load_models_config(root: Path) -> dict[str, Any]:
    base_path = root / "proposal-models.yaml"
    local_path = root / "proposal-models.local.yaml"
    cfg: dict[str, Any] = {}
    if base_path.is_file():
        cfg = load_yaml_file(base_path)
    if local_path.is_file():
        local_cfg = load_yaml_file(local_path)
        for key, val in local_cfg.items():
            if isinstance(val, dict) and isinstance(cfg.get(key), dict):
                merged = dict(cfg[key])
                merged.update(val)
                cfg[key] = merged
            else:
                cfg[key] = val
    return cfg


# ---------------------------------------------------------------------------
# Peer reviewer model resolution ("first model different from orchestrator")
# ---------------------------------------------------------------------------


def infer_model_family(model_id: str, provider_id: str = "") -> str:
    low = model_id.lower()
    for fam in ("gemini", "gpt", "o1", "o3", "o4", "claude", "step", "deepseek", "qwen", "llama", "grok"):
        if fam in low:
            return "gpt" if fam in ("o1", "o3", "o4") else fam
    return provider_id.lower() or low.split("-")[0]


def infer_model_tier(model_id: str, explicit_tier: str | None = None) -> str:
    if explicit_tier:
        return explicit_tier.lower()
    low = model_id.lower()
    if any(tok in low for tok in ("flash", "mini", "nano", "lite", "haiku", "auto", "small")):
        return "lightweight"
    return "flagship"


def _capabilities_availability(capabilities: dict[str, Any] | None) -> tuple[dict[str, set[str]], list[dict[str, Any]]]:
    """Return (provider -> available model ids, runtime ordered model list)."""
    if not isinstance(capabilities, dict):
        return {}, []
    avail: dict[str, set[str]] = {}
    runtime_list: list[dict[str, Any]] = []
    for prov in capabilities.get("providers", []):
        if not isinstance(prov, dict):
            continue
        if not prov.get("canRunChildTask", False):
            continue
        pid = str(prov.get("providerInstanceId") or "").strip()
        dk = str(prov.get("driverKind") or pid).strip()
        models = prov.get("models") or []
        if not pid or not isinstance(models, list):
            continue
        mset: set[str] = set()
        for m in models:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            mid = str(m["id"]).strip()
            mset.add(mid)
            opts: dict[str, Any] = {}
            for opt in m.get("options") or []:
                if isinstance(opt, dict) and opt.get("id") and "default" in opt:
                    opts[str(opt["id"])] = opt["default"]
            runtime_list.append(
                {
                    "id": f"{pid}/{mid}",
                    "display_name": str(m.get("label") or mid),
                    "providerInstanceId": pid,
                    "driverKind": dk,
                    "model": mid,
                    "family": infer_model_family(mid, pid),
                    "tier": infer_model_tier(mid),
                    "enabled": True,
                    "options": opts,
                    "source": "runtime_capabilities",
                }
            )
        if mset:
            avail[pid] = mset
    return avail, runtime_list


def resolve_peer_model(
    config: dict[str, Any],
    orchestrator_provider: str,
    orchestrator_model: str,
    capabilities: dict[str, Any] | None = None,
    exclude: list[str] | None = None,
    strict_order: bool = False,
) -> dict[str, Any]:
    policy = config.get("peer_selection") if isinstance(config.get("peer_selection"), dict) else {}
    prefer_diff_family = bool(policy.get("prefer_different_family", True)) and not strict_order
    skip_lightweight = bool(policy.get("skip_lightweight_by_default", True)) and not strict_order
    fallback_runtime = bool(policy.get("fallback_to_runtime_capabilities", True))

    orch_provider = orchestrator_provider.strip()
    orch_model = orchestrator_model.strip()
    orch_family = infer_model_family(orch_model, orch_provider)
    excluded = {e.strip().lower() for e in (exclude or []) if e.strip()}

    avail_map, runtime_candidates = _capabilities_availability(capabilities)

    yaml_candidates: list[dict[str, Any]] = []
    for entry in config.get("models") or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("enabled") is False:
            continue
        pid = str(entry.get("providerInstanceId") or "").strip()
        mid = str(entry.get("model") or "").strip()
        if not pid or not mid:
            continue
        if avail_map:
            if pid not in avail_map or mid not in avail_map[pid]:
                continue
        yaml_candidates.append(
            {
                "id": str(entry.get("id") or f"{pid}/{mid}"),
                "display_name": str(entry.get("display_name") or mid),
                "providerInstanceId": pid,
                "driverKind": str(entry.get("driverKind") or pid),
                "model": mid,
                "family": str(entry.get("family") or infer_model_family(mid, pid)).lower(),
                "tier": infer_model_tier(mid, entry.get("tier")),
                "enabled": True,
                "options": entry.get("options") if isinstance(entry.get("options"), dict) else {},
                "source": "proposal-models.yaml",
            }
        )

    def is_different(cand: dict[str, Any]) -> bool:
        pid = cand["providerInstanceId"]
        mid = cand["model"]
        pair_key = f"{pid}/{mid}".lower()
        if pair_key in excluded or mid.lower() in excluded or cand["id"].lower() in excluded:
            return False
        if mid.lower() == orch_model.lower():
            return False
        if pid.lower() == orch_provider.lower() and mid.lower() == orch_model.lower():
            return False
        return True

    def pick_from(cands: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str]:
        eligible = [c for c in cands if is_different(c)]
        if not eligible:
            return None, "no_eligible_candidate"
        if prefer_diff_family and skip_lightweight:
            for c in eligible:
                if c["family"] != orch_family and c["tier"] != "lightweight":
                    return c, "cross_family_strong"
        if prefer_diff_family:
            for c in eligible:
                if c["family"] != orch_family:
                    return c, "cross_family"
        if skip_lightweight:
            for c in eligible:
                if c["tier"] != "lightweight":
                    return c, "first_different_strong"
        return eligible[0], "first_different"

    chosen, reason = pick_from(yaml_candidates)
    if chosen is None and fallback_runtime and runtime_candidates:
        chosen, reason = pick_from(runtime_candidates)

    if chosen is None:
        return {
            "found": False,
            "orchestrator": {"providerInstanceId": orch_provider, "model": orch_model, "family": orch_family},
            "reason": "no_available_different_model",
            "peer": None,
            "delegateTarget": None,
        }

    return {
        "found": True,
        "orchestrator": {"providerInstanceId": orch_provider, "model": orch_model, "family": orch_family},
        "selection_reason": reason,
        "source": chosen["source"],
        "peer": chosen,
        "delegateTarget": {
            "providerInstanceId": chosen["providerInstanceId"],
            "driverKind": chosen["driverKind"],
            "model": chosen["model"],
            "options": chosen.get("options", {}),
        },
    }


# ---------------------------------------------------------------------------
# Workspace state management
# ---------------------------------------------------------------------------


def state_path(root: Path) -> Path:
    return root / PROPOSAL_DIR_NAME / "workflow_state.json"


def load_state(root: Path) -> dict[str, Any]:
    sp = state_path(root)
    if not sp.is_file():
        raise FileNotFoundError(
            f"Missing {sp.as_posix()}. Run 'python .proposal-kit/scripts/proposal_tools.py init' first."
        )
    return json.loads(sp.read_text(encoding="utf-8"))


def save_state(root: Path, state: dict[str, Any]) -> None:
    sp = state_path(root)
    sp.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _utc_now()
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _template_text(root: Path, name: str) -> str:
    tpl = root / KIT_DIR_NAME / "templates" / name
    if tpl.is_file():
        return tpl.read_text(encoding="utf-8")
    fallback = Path(__file__).resolve().parent.parent / "templates" / name
    if fallback.is_file():
        return fallback.read_text(encoding="utf-8")
    raise FileNotFoundError(f"Template not found: {name}")


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    prop_dir = root / PROPOSAL_DIR_NAME
    sections_dir = prop_dir / "sections"
    reviews_dir = prop_dir / "reviews"
    sections_dir.mkdir(parents=True, exist_ok=True)
    reviews_dir.mkdir(parents=True, exist_ok=True)

    sp = state_path(root)
    if sp.exists() and not args.force:
        print(f"[ERROR] {sp.relative_to(root).as_posix()} already exists. Pass --force to reinitialize.", file=sys.stderr)
        return 1

    now = _utc_now()
    sections_state: dict[str, Any] = {}
    for sid, fname, title in SECTIONS:
        sections_state[sid] = {
            "id": sid,
            "title": title,
            "file": f"{PROPOSAL_DIR_NAME}/sections/{fname}",
            "review_file": f"{PROPOSAL_DIR_NAME}/reviews/{sid}.md",
            "status": "pending",
            "rounds_used": 0,
            "max_rounds": 2,
            "verdict": None,
            "rounds": [],
            "round_extensions": [],
            "unverified_patches": [],
            "frozen_at": None,
        }

    state: dict[str, Any] = {
        "schema_version": "2.1",
        "project_title": args.title,
        "research_type": args.type,
        "confirm_mode": args.mode,
        "phase": "phase0_intake",
        "created_at": now,
        "updated_at": now,
        "orchestrator": None,
        "selected_peer": None,
        "feasibility": {
            "status": "pending",
            "verdict": None,
            "selected_route": None,
            "user_confirmed": False,
            "confirmed_at": None,
            "rounds_used": 0,
            "max_rounds": 3,
            "rounds": [],
            "round_extensions": [],
            "review_file": f"{PROPOSAL_DIR_NAME}/reviews/phase1_feasibility.md",
        },
        "sections": sections_state,
        "global_audit": {
            "status": "pending",
            "rounds_used": 0,
            "max_rounds": 3,
            "verdict": None,
            "audited_sha256": None,
            "patched_sha256": None,
            "final_patch_notes": [],
            "rounds": [],
            "round_extensions": [],
            "review_file": f"{PROPOSAL_DIR_NAME}/reviews/phase3_global_audit.md",
        },
        "assembled_file": None,
        "assembled_sha256": None,
        "user_sync_sha256": None,
        "human_overview_file": HUMAN_OVERVIEW_FILENAME,
        "handoff_exported_at": None,
    }
    save_state(root, state)

    files_to_seed = [
        (prop_dir / "00_intake.md", _template_text(root, "00_intake.md")),
        (prop_dir / "01_feasibility_report.md", _template_text(root, "01_feasibility_report.md")),
        (
            prop_dir / "01_literature_ledger.md",
            "# Phase 1：核验文献账本（01_literature_ledger.md）\n\n"
            "> 仅记录通过外部检索核验的真实文献；禁止将 `Unverified` 记忆文献作为可行性判定核心依据。\n\n"
            "| 编号 | 作者与年份 | 题目与来源（顶会/arXiv） | 核验状态 | 核验链接 | 核心结论 | 与本方向差异/撞车风险 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n",
        ),
        (
            prop_dir / "02_global_contract.md",
            f"# Phase 2：跨节冻结锚点账本（02_global_contract.md）\n\n"
            f"- **暂定标题**：{args.title}\n"
            f"- **研究类型适配器**：`{args.type}`\n"
            f"- **确认节奏**：`{args.mode}`\n\n"
            "## 已冻结锚点（逐节追加，后续章节只读遵守）\n",
        ),
    ]
    for path, content in files_to_seed:
        if not path.exists() or args.force:
            path.write_text(content, encoding="utf-8")

    print(f"INITIALIZED: {prop_dir.relative_to(root).as_posix()} (title='{args.title}', type='{args.type}')")
    return 0


def cmd_resolve_peer(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    cfg = load_models_config(root)
    caps: dict[str, Any] | None = None
    if args.capabilities_json:
        if args.capabilities_json == "-":
            raw = sys.stdin.read()
        else:
            raw = Path(args.capabilities_json).read_text(encoding="utf-8")
        caps = json.loads(raw)

    orch_provider = args.orchestrator_provider or (caps.get("inheritedProviderInstanceId", "") if caps else "")
    orch_model = args.orchestrator_model or (caps.get("inheritedModel", "") if caps else "")
    if not orch_model:
        print("[ERROR] Must provide --orchestrator-model or --capabilities-json with inheritedModel.", file=sys.stderr)
        return 1

    result = resolve_peer_model(
        cfg,
        orchestrator_provider=orch_provider,
        orchestrator_model=orch_model,
        capabilities=caps,
        exclude=args.exclude or [],
        strict_order=args.strict_order,
    )

    if args.save_state and state_path(root).is_file() and result["found"]:
        st = load_state(root)
        st["orchestrator"] = result["orchestrator"]
        st["selected_peer"] = result["delegateTarget"]
        save_state(root, st)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if not result["found"]:
            print(f"[ERROR] No available different peer model found (orchestrator={orch_provider}/{orch_model}).", file=sys.stderr)
            return 2
        dtgt = result["delegateTarget"]
        print(f"ORCHESTRATOR: {orch_provider}/{orch_model}")
        print(
            f"PEER_MODEL:   {dtgt['providerInstanceId']}/{dtgt['model']} "
            f"(driver={dtgt['driverKind']}, reason={result['selection_reason']}, source={result['source']})"
        )
        print(f"DELEGATE_TARGET: {json.dumps(dtgt, ensure_ascii=False)}")
    return 0 if result["found"] else 2


def cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)
    feas = st["feasibility"]
    ga = st["global_audit"]

    print(f"Project: {st['project_title']} | Type: {st['research_type']} | Phase: {st['phase']}")
    if st.get("selected_peer"):
        sp = st["selected_peer"]
        print(f"Peer Reviewer: {sp.get('providerInstanceId')}/{sp.get('model')}")
    print(
        f"Phase 1 Feasibility: status={feas['status']} verdict={feas['verdict']} "
        f"rounds={feas['rounds_used']}/{feas['max_rounds']} user_confirmed={feas['user_confirmed']}"
    )
    print("Phase 2 Sections:")
    for sid, _, title in SECTIONS:
        sec = st["sections"][sid]
        exists = (root / sec["file"]).is_file()
        mark = "FILE" if exists else "----"
        print(
            f"  {sid} [{sec['status']:11s}] rounds={sec['rounds_used']}/{sec['max_rounds']} "
            f"verdict={str(sec['verdict']):9s} ({mark}) {title}"
        )
    eff_ga_status, _, _ = _evaluate_global_audit(root, st)
    print(
        f"Phase 3 Global Audit: status={eff_ga_status} rounds={ga['rounds_used']}/{ga['max_rounds']} "
        f"verdict={ga['verdict']} assembled={st.get('assembled_file')}"
    )
    ov_rel = st.get("human_overview_file") or HUMAN_OVERVIEW_FILENAME
    ov_path = root / ov_rel
    if ov_path.is_file():
        ov_lines = len(ov_path.read_text(encoding="utf-8").splitlines())
        print(f"Human Overview: {ov_rel} (PRESENT, {ov_lines}/{HUMAN_OVERVIEW_MAX_LINES} lines)")
    else:
        print(f"Human Overview: {ov_rel} (MISSING)")
    return 0


def cmd_record_round(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)
    target = args.target
    rnd = args.round
    verdict = args.verdict.upper()

    if verdict not in VALID_ROUND_VERDICTS:
        print(f"[ERROR] Invalid verdict '{verdict}'. Valid: {sorted(VALID_ROUND_VERDICTS)}", file=sys.stderr)
        return 1

    if target == "feasibility":
        bucket = st["feasibility"]
        if st["phase"] == "phase0_intake":
            st["phase"] = "phase1_feasibility"
    elif target == "global_audit":
        bucket = st["global_audit"]
        st["phase"] = "phase3_global_audit"
    elif target in st["sections"]:
        if not st["feasibility"].get("user_confirmed"):
            print(
                "[ERROR] Hard Gate 1 blocked: Phase 1 feasibility must be confirmed by the user "
                "('confirm-feasibility --user-confirmed') before Phase 2 section debates.",
                file=sys.stderr,
            )
            return 1
        bucket = st["sections"][target]
        st["phase"] = "phase2_sections"
    else:
        print(f"[ERROR] Unknown target '{target}'. Use 'feasibility', 'global_audit', or S01..S04.", file=sys.stderr)
        return 1

    max_rounds = int(bucket["max_rounds"])
    if rnd < 1 or rnd > max_rounds:
        print(f"[ERROR] Round {rnd} out of allowed bounds [1, {max_rounds}] for '{target}'.", file=sys.stderr)
        return 1
    if target == "global_audit" and rnd > 1 and int(bucket.get("rounds_used", 0)) < rnd - 1:
        print(
            f"[ERROR] Phase 3 global_audit Round {rnd - 1} must be recorded before Round {rnd} targeted re-audit.",
            file=sys.stderr,
        )
        return 1
    if target == "global_audit" and verdict == "PASS_WITH_PATCHES" and rnd < 2:
        print(
            "[ERROR] 'PASS_WITH_PATCHES' is reserved for Round 2/3 targeted re-audit closing; "
            "use 'PASS_WITH_FIXES' in Round 1 so Round 2 verifies edits.",
            file=sys.stderr,
        )
        return 1

    independence = _classify_review_independence(st.get("orchestrator"), args.peer or "")
    if independence == "same-family":
        print(
            f"[WARN] Same-family peer review detected for '{target}' round {rnd} (peer='{args.peer}'). "
            "Cross-family reviewer is required for independent acceptance.",
            file=sys.stderr,
        )

    audited_sha: str | None = None
    if target == "global_audit":
        assembled_rel = st.get("assembled_file")
        if assembled_rel and (root / assembled_rel).is_file():
            audited_sha = _sha256_file(root / assembled_rel)

    recorded_at = _utc_now()
    trace_dir_rel: str | None = None
    prompt_file = getattr(args, "prompt_file", "") or ""
    response_file = getattr(args, "response_file", "") or ""
    thread_id = getattr(args, "thread_id", "") or ""
    if prompt_file or response_file or thread_id:
        trace_dir = root / TRACES_DIR_REL / target / f"r{rnd}"
        trace_dir.mkdir(parents=True, exist_ok=True)
        has_prompt = False
        has_response = False
        if prompt_file:
            p_src = Path(prompt_file)
            if not p_src.is_file():
                print(f"[ERROR] --prompt-file not found: {prompt_file}", file=sys.stderr)
                return 1
            (trace_dir / "prompt.md").write_text(p_src.read_text(encoding="utf-8"), encoding="utf-8")
            has_prompt = True
        if response_file:
            r_src = Path(response_file)
            if not r_src.is_file():
                print(f"[ERROR] --response-file not found: {response_file}", file=sys.stderr)
                return 1
            (trace_dir / "response.md").write_text(r_src.read_text(encoding="utf-8"), encoding="utf-8")
            has_response = True
        trace_meta = {
            "target": target,
            "round": rnd,
            "max_rounds": max_rounds,
            "verdict": verdict,
            "peer": args.peer or "",
            "orchestrator": st.get("orchestrator"),
            "review_independence": independence,
            "thread_id": thread_id or None,
            "audited_sha256": audited_sha,
            "prompt_file": "prompt.md" if has_prompt else None,
            "response_file": "response.md" if has_response else None,
            "recorded_at": recorded_at,
        }
        (trace_dir / "meta.json").write_text(json.dumps(trace_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        trace_dir_rel = trace_dir.relative_to(root).as_posix()

    entry: dict[str, Any] = {
        "round": rnd,
        "verdict": verdict,
        "peer": args.peer or "",
        "review_independence": independence,
        "thread_id": thread_id or None,
        "trace_dir": trace_dir_rel,
        "summary": args.summary,
        "recorded_at": recorded_at,
    }
    if audited_sha is not None:
        entry["audited_sha256"] = audited_sha

    rounds = [r for r in bucket.get("rounds", []) if r.get("round") != rnd]
    rounds.append(entry)
    rounds.sort(key=lambda r: r["round"])
    bucket["rounds"] = rounds
    bucket["rounds_used"] = len(rounds)
    bucket["verdict"] = verdict if target != "feasibility" else bucket.get("verdict")
    if bucket.get("status") == "pending":
        bucket["status"] = "in_review"
    if target == "global_audit":
        bucket["audited_sha256"] = audited_sha
        bucket["patched_sha256"] = None
        bucket["final_patch_notes"] = []
        st["user_sync_sha256"] = None
        if verdict == "PASS":
            bucket["status"] = "provisional" if independence == "same-family" else "accepted"
        elif verdict == "PASS_WITH_PATCHES":
            bucket["status"] = "provisional" if independence == "same-family" else "awaiting_final_patches"
        elif verdict == "PASS_WITH_FIXES":
            bucket["status"] = "needs_fix"
        elif verdict in ("BLOCK", "REVIEW_UNAVAILABLE"):
            bucket["status"] = "blocked"
        else:
            bucket["status"] = "in_review"

    save_state(root, st)

    review_path = root / bucket["review_file"]
    review_path.parent.mkdir(parents=True, exist_ok=True)
    header = f"# 跨模型辩论摘要：{target}\n\n" if not review_path.exists() else ""
    extra_lines = ""
    if thread_id:
        extra_lines += f"- **审稿线程**：`{thread_id}`\n"
    if trace_dir_rel:
        extra_lines += f"- **原始 Trace 目录**：`{trace_dir_rel}`\n"
    if audited_sha:
        extra_lines += f"- **被审文件哈希**：`{audited_sha}`\n"
    block = (
        f"## Round {rnd}/{max_rounds}（{entry['recorded_at']}）\n"
        f"- **对手模型**：`{entry['peer'] or 'unspecified'}`（`{independence}`）\n"
        f"- **立场结论**：`{verdict}`\n"
        f"{extra_lines}"
        f"- **核心摘要**：{args.summary}\n\n"
    )
    with review_path.open("a", encoding="utf-8") as fh:
        fh.write(header + block)

    print(f"RECORDED: {target} round {rnd}/{max_rounds} verdict={verdict}")
    return 0


def cmd_extend_rounds(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)
    target = args.target
    reason = str(args.reason or "").strip()
    if not reason:
        print("[ERROR] --reason must be a non-empty explanation of user authorization.", file=sys.stderr)
        return 1

    if target == "feasibility":
        bucket = st["feasibility"]
    elif target == "global_audit":
        bucket = st["global_audit"]
    elif target in st["sections"]:
        bucket = st["sections"][target]
    else:
        print(f"[ERROR] Unknown target '{target}'. Use 'feasibility', 'global_audit', or S01..S04.", file=sys.stderr)
        return 1

    old_max = int(bucket.get("max_rounds", 2))
    new_max = int(args.to)
    if new_max <= old_max:
        print(
            f"[ERROR] --to ({new_max}) must be strictly greater than current max_rounds ({old_max}) for '{target}'.",
            file=sys.stderr,
        )
        return 1
    if new_max > 6:
        print(f"[ERROR] --to ({new_max}) exceeds safety upper bound (6) for '{target}'.", file=sys.stderr)
        return 1

    ext_at = _utc_now()
    bucket["max_rounds"] = new_max
    exts = list(bucket.get("round_extensions") or [])
    exts.append({"from": old_max, "to": new_max, "reason": reason, "extended_at": ext_at})
    bucket["round_extensions"] = exts
    save_state(root, st)

    review_path = root / bucket["review_file"]
    review_path.parent.mkdir(parents=True, exist_ok=True)
    header = f"# 跨模型辩论摘要：{target}\n\n" if not review_path.exists() else ""
    with review_path.open("a", encoding="utf-8") as fh:
        fh.write(
            header
            + f"## Round Cap Extended（{ext_at}）\n"
            + f"- **轮次上限变更**：`{old_max}` → `{new_max}`\n"
            + f"- **人工授权理由**：{reason}\n\n"
        )

    print(f"EXTENDED: {target} max_rounds {old_max} -> {new_max} (reason='{reason}')")
    return 0


def cmd_confirm_feasibility(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)
    verdict = args.verdict.upper()
    if verdict not in VALID_FEASIBILITY_VERDICTS:
        print(f"[ERROR] Invalid feasibility verdict '{verdict}'.", file=sys.stderr)
        return 1

    feas = st["feasibility"]
    if feas["rounds_used"] < 1 and not args.allow_zero_rounds:
        print(
            "[ERROR] Phase 1 requires at least 1 cross-model debate round before confirmation "
            "(record via 'record-round --target feasibility ...').",
            file=sys.stderr,
        )
        return 1

    feas["verdict"] = verdict
    feas["selected_route"] = args.route
    if verdict == "NO_GO":
        feas["status"] = "closed_no_go"
        feas["user_confirmed"] = bool(args.user_confirmed)
        feas["confirmed_at"] = _utc_now() if args.user_confirmed else None
        st["phase"] = "closed_no_go"
    else:
        feas["user_confirmed"] = bool(args.user_confirmed)
        if args.user_confirmed:
            feas["status"] = "confirmed"
            feas["confirmed_at"] = _utc_now()
            st["phase"] = "phase2_sections"
        else:
            feas["status"] = "awaiting_user_confirmation"
            st["phase"] = "phase1_feasibility"

    save_state(root, st)
    print(f"FEASIBILITY_UPDATED: verdict={verdict}, user_confirmed={feas['user_confirmed']}, phase={st['phase']}")
    return 0


def cmd_freeze_section(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)
    sid = args.section.upper()
    if sid not in st["sections"]:
        print(f"[ERROR] Unknown section '{sid}'. Valid: {list(SECTION_MAP)}", file=sys.stderr)
        return 1
    if not st["feasibility"].get("user_confirmed") or st["feasibility"].get("verdict") == "NO_GO":
        print("[ERROR] Cannot freeze Phase 2 section before Phase 1 GO/CONDITIONAL_GO user confirmation.", file=sys.stderr)
        return 1

    sec = st["sections"][sid]
    sec_file = root / sec["file"]
    if not sec_file.is_file() or not sec_file.read_text(encoding="utf-8").strip():
        print(f"[ERROR] Section file missing or empty: {sec['file']}", file=sys.stderr)
        return 1
    if sec["rounds_used"] < 1 and not args.allow_zero_rounds:
        print(
            f"[ERROR] Section {sid} has 0 recorded cross-model debate rounds. "
            f"Run 'record-round --target {sid} ...' first.",
            file=sys.stderr,
        )
        return 1

    last_round_verdict = ""
    if sec.get("rounds"):
        last_round_verdict = str(sec["rounds"][-1].get("verdict") or "").upper()

    requested_verdict = args.verdict.upper()
    unverified_patches: list[str] = [p.strip() for p in (getattr(args, "unverified_patch", None) or []) if p.strip()]
    if last_round_verdict == "DISPUTED" and requested_verdict not in ("DISPUTED", "DISPUTED_PATCHED"):
        final_verdict = "DISPUTED_PATCHED"
        print(
            f"[INFO] Section {sid} last debate round was DISPUTED; recording frozen verdict as "
            "DISPUTED_PATCHED (cannot disguise unverified post-R2 patches as CONSENSUS/ACCEPTED).",
            file=sys.stderr,
        )
    else:
        final_verdict = requested_verdict

    sec["status"] = "frozen"
    sec["verdict"] = final_verdict
    sec["unverified_patches"] = unverified_patches
    sec["frozen_at"] = _utc_now()

    all_frozen = all(st["sections"][k]["status"] == "frozen" for k in SECTION_MAP)
    if all_frozen:
        st["phase"] = "phase3_global_audit"
    save_state(root, st)

    if args.anchor or final_verdict in ("DISPUTED", "DISPUTED_PATCHED") or unverified_patches:
        contract_path = root / PROPOSAL_DIR_NAME / "02_global_contract.md"
        with contract_path.open("a", encoding="utf-8") as fh:
            fh.write(f"\n### {sid}（冻结于 {sec['frozen_at']}｜verdict=`{final_verdict}`）\n")
            for a in args.anchor:
                fh.write(f"- {a}\n")
            if unverified_patches:
                for p in unverified_patches:
                    fh.write(f"- **[未复核 R2 后补丁 — Phase 3 C1 优先首查]**：{p}\n")
            elif final_verdict in ("DISPUTED", "DISPUTED_PATCHED"):
                fh.write("- **[未复核 R2 后补丁 — Phase 3 C1 优先首查]**：本节 Round 2 为 `DISPUTED` 后主控修订冻结，Phase 3 终审须优先核查本节最终改动。\n")

    print(f"SECTION_FROZEN: {sid} (rounds={sec['rounds_used']}/{sec['max_rounds']}, verdict={final_verdict}, all_frozen={all_frozen})")
    return 0


def cmd_assemble(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)

    missing_or_unfrozen: list[str] = []
    parts: list[str] = []
    for sid, fname, title in SECTIONS:
        sec = st["sections"][sid]
        sec_path = root / sec["file"]
        if not sec_path.is_file() or not sec_path.read_text(encoding="utf-8").strip():
            missing_or_unfrozen.append(f"{sid} (missing file {sec['file']})")
            continue
        if not args.allow_partial and sec["status"] != "frozen":
            missing_or_unfrozen.append(f"{sid} (status={sec['status']})")
            continue
        body = sec_path.read_text(encoding="utf-8").strip()
        if not re.match(r"^#{1,2}\s+", body):
            body = f"## {title}\n\n{body}"
        parts.append(body)

    if missing_or_unfrozen and not args.allow_partial:
        print("[ERROR] Cannot assemble final research_design.md; incomplete sections:", file=sys.stderr)
        for item in missing_or_unfrozen:
            print(f"  - {item}", file=sys.stderr)
        return 1

    out_path = root / args.output
    peer = st.get("selected_peer") or {}
    peer_label = f"{peer.get('providerInstanceId', '?')}/{peer.get('model', '?')}" if peer else "N/A"
    feas = st["feasibility"]
    header = (
        f"# {st['project_title']}\n\n"
        f"> **版本状态**：`{args.version}` ｜ **生成时间**：`{_utc_now()}` ｜ **研究类型**：`{st['research_type']}`  \n"
        f"> **文档定位**：仅供下游实验 Agent 对照执行的精简 4 节规范（人工检阅与决策总览见同目录 `{HUMAN_OVERVIEW_FILENAME}`）  \n"
        f"> **方案生成流程**：`research-proposal-kit`（Phase 1 可行性判定 `{feas.get('verdict')}` / 选定路线 `{feas.get('selected_route') or 'N/A'}`；"
        f"对手审稿模型 `{peer_label}`；逐节独立协商 ≤2 轮）  \n"
        f"> **下游衔接**：实验阶段交由 `t3-agent-workflow-template` 按本文件与 `proposal/handoff_to_t3.json` 执行；"
        f"论文写作交由 `paper-writing-kit` 按 `proposal/GLOSSARY_seed.md` 与实验统计账本执行。\n\n"
        "---\n\n"
    )
    user_approved_sync = bool(getattr(args, "user_approved_sync", False))
    finalize_patches = bool(getattr(args, "finalize_patches", False))
    patch_notes: list[str] = list(getattr(args, "patch_note", None) or [])
    if user_approved_sync and finalize_patches:
        print("[ERROR] Cannot combine --user-approved-sync and --finalize-patches in the same assemble call.", file=sys.stderr)
        return 1

    ga = st.get("global_audit") or {}
    ga_verdict = str(ga.get("verdict") or "").upper()
    if finalize_patches:
        if ga_verdict != "PASS_WITH_PATCHES" or ga.get("status") == "provisional":
            print(
                "[ERROR] --finalize-patches is only allowed after a cross-family Phase 3 Round 2/3 "
                "verdict of PASS_WITH_PATCHES; it cannot bypass BLOCK, PASS_WITH_FIXES, or provisional reviews.",
                file=sys.stderr,
            )
            return 1
    if user_approved_sync:
        prior_accepted = (
            (ga_verdict == "PASS" and ga.get("status") in ("accepted", "stale"))
            or (
                ga_verdict == "PASS_WITH_PATCHES"
                and bool(ga.get("patched_sha256"))
                and ga.get("status") in ("accepted_with_patches", "stale")
            )
        )
        if not prior_accepted:
            print(
                "[ERROR] --user-approved-sync is only allowed after Phase 3 global_audit has reached "
                "accepted or accepted_with_patches; it cannot bypass BLOCK, PASS_WITH_FIXES, or un-audited drafts.",
                file=sys.stderr,
            )
            return 1

    out_path.write_text(header + "\n\n---\n\n".join(parts) + "\n", encoding="utf-8")
    new_sha = _sha256_file(out_path)

    st["assembled_file"] = out_path.relative_to(root).as_posix()
    st["assembled_sha256"] = new_sha
    if finalize_patches:
        ga["patched_sha256"] = new_sha
        ga["status"] = "accepted_with_patches"
        if patch_notes:
            ga["final_patch_notes"] = patch_notes
        st["user_sync_sha256"] = None
        review_path = root / ga.get("review_file", f"{PROPOSAL_DIR_NAME}/reviews/phase3_global_audit.md")
        review_path.parent.mkdir(parents=True, exist_ok=True)
        note_lines = "".join(f"  - {n}\n" for n in patch_notes) if patch_notes else "  - （按审稿人终局微修意见完成同步修订）\n"
        with review_path.open("a", encoding="utf-8") as fh:
            fh.write(
                f"## Final Patches Applied（{_utc_now()}）\n"
                f"- **收口状态**：`accepted_with_patches`\n"
                f"- **定稿文件哈希**：`{new_sha}`\n"
                f"- **终局微修清单（须同步呈报《研究设计总览.md》供人工检阅）**：\n"
                f"{note_lines}\n"
            )
    elif user_approved_sync:
        st["user_sync_sha256"] = new_sha
    else:
        st["user_sync_sha256"] = None
        if ga.get("status") == "accepted" and ga.get("audited_sha256") and ga.get("audited_sha256") != new_sha:
            ga["status"] = "stale"
        elif ga.get("status") == "accepted_with_patches" and ga.get("patched_sha256") and ga.get("patched_sha256") != new_sha:
            ga["status"] = "stale"
    save_state(root, st)
    suffix = " [finalized_patches]" if finalize_patches else (" [user_synced]" if user_approved_sync else "")
    print(f"ASSEMBLED: {st['assembled_file']} ({len(parts)}/{len(SECTIONS)} sections, sha256={new_sha[:19]}...){suffix}")
    return 0


def _check_markdown_fences(text: str, rel: str) -> list[str]:
    errs: list[str] = []
    open_len: int | None = None
    open_line = 0
    for idx, line in enumerate(text.splitlines(), start=1):
        m = re.match(r"^\s*(`{3,})(.*)$", line)
        if not m:
            continue
        ticks, rest = m.group(1), m.group(2).strip()
        if open_len is None:
            open_len = len(ticks)
            open_line = idx
        elif len(ticks) >= open_len and not rest:
            open_len = None
    if open_len is not None:
        errs.append(f"{rel}: unclosed Markdown code fence opened at line {open_line}")
    return errs


def _audit_cross_section_links(root: Path, st: dict[str, Any]) -> list[str]:
    """Lightweight deterministic static audit for cross-section JSON ledger & gate-predicate links."""
    advisories: list[str] = []

    # 1. Compare explicit experiment artifact/result *.json lists between S03 and S04
    sec_map = st.get("sections") or {}
    s03_rel = (sec_map.get("S03") or {}).get("file")
    s04_rel = (sec_map.get("S04") or {}).get("file")
    if s03_rel and s04_rel:
        s03_p, s04_p = root / s03_rel, root / s04_rel
        if s03_p.is_file() and s04_p.is_file():
            json_pat = re.compile(r"(?:results|artifacts)/[A-Za-z0-9_./-]+\.json\b")
            s03_jsons = {
                m.group(0)
                for m in json_pat.finditer(s03_p.read_text(encoding="utf-8"))
                if Path(m.group(0)).name not in INFRA_JSON_BASENAMES
            }
            s04_jsons = {
                m.group(0)
                for m in json_pat.finditer(s04_p.read_text(encoding="utf-8"))
                if Path(m.group(0)).name not in INFRA_JSON_BASENAMES
            }
            if s03_jsons and s04_jsons:
                only_s03 = sorted(s03_jsons - s04_jsons)
                only_s04 = sorted(s04_jsons - s03_jsons)
                if only_s03:
                    advisories.append(
                        f"Cross-section JSON drift: present in S03 but missing in S04: {', '.join(only_s03)}"
                    )
                if only_s04:
                    advisories.append(
                        f"Cross-section JSON drift: present in S04 but missing in S03: {', '.join(only_s04)}"
                    )

    # 2. Detect single-occurrence gate/predicate identifiers in assembled research_design.md
    assembled_rel = st.get("assembled_file")
    if assembled_rel and (root / assembled_rel).is_file():
        dtxt = (root / assembled_rel).read_text(encoding="utf-8")
        # Gate predicates in backticks like `L1_Scale_Gate`, `VALID_MECH`, `REP_F5A`
        pred_pat = re.compile(r"`([A-Z][A-Z0-9]*_[A-Z0-9_]+|[A-Z]\d+_[A-Za-z0-9_]*Gate)`")
        found_preds = {m.group(1) for m in pred_pat.finditer(dtxt) if m.group(1) not in ADVISORY_IGNORE_PREDICATES}
        orphan_preds: list[str] = []
        for pred in sorted(found_preds):
            occ = len(re.findall(rf"\b{re.escape(pred)}\b", dtxt))
            if occ == 1:
                orphan_preds.append(pred)
        if orphan_preds:
            advisories.append(
                f"{assembled_rel}: single-occurrence gate/predicate identifier(s) (verify defined & cross-referenced): "
                + ", ".join(orphan_preds)
            )

    return advisories


def check_workspace(
    root: Path,
    strict: bool = False,
    audit_links: bool = False,
) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    advisories: list[str] = []

    # 1. Kit integrity checks (when kit files are present in workspace)
    required_kit_files = [
        "PROPOSAL_WORKFLOW.md",
        "RESEARCH_LIFECYCLE.md",
        "proposal-models.yaml",
        f"{KIT_DIR_NAME}/templates/00_intake.md",
        f"{KIT_DIR_NAME}/templates/01_feasibility_report.md",
        f"{KIT_DIR_NAME}/templates/02_section_blueprint.md",
        f"{KIT_DIR_NAME}/templates/03_debate_prompts.md",
        f"{KIT_DIR_NAME}/templates/04_handoff_to_t3.md",
        f"{KIT_DIR_NAME}/templates/05_glossary_seed.md",
        f"{KIT_DIR_NAME}/templates/06_human_overview.md",
        f"{KIT_DIR_NAME}/templates/07_experiment_tracker.md",
        f"{KIT_DIR_NAME}/templates/08_experiment_log.md",
        f"{KIT_DIR_NAME}/scripts/proposal_tools.py",
    ]
    for rel in required_kit_files:
        p = root / rel
        if not p.is_file():
            errors.append(f"Missing required kit file: {rel}")

    # Validate proposal-models.yaml schema
    cfg = load_models_config(root)
    models = cfg.get("models")
    if not isinstance(models, list) or not models:
        errors.append("proposal-models.yaml: 'models' must be a non-empty ordered list")
    else:
        for idx, item in enumerate(models):
            if not isinstance(item, dict):
                errors.append(f"proposal-models.yaml: models[{idx}] must be a mapping")
                continue
            for f in ("providerInstanceId", "driverKind", "model"):
                if not item.get(f):
                    errors.append(f"proposal-models.yaml: models[{idx}] missing required field '{f}'")

    # Check Markdown fences and secret hygiene across kit files
    for md_path in [root / "README.md", root / "PROPOSAL_WORKFLOW.md", root / "RESEARCH_LIFECYCLE.md", root / "AGENTS.md"]:
        if md_path.is_file():
            txt = md_path.read_text(encoding="utf-8")
            rel = md_path.relative_to(root).as_posix()
            errors.extend(_check_markdown_fences(txt, rel))
            for pat in SECRET_PATTERNS:
                if pat.search(txt):
                    errors.append(f"Potential plaintext secret in {rel}")

    tpl_dir = root / KIT_DIR_NAME / "templates"
    if tpl_dir.is_dir():
        for tpl in sorted(tpl_dir.glob("*.md")):
            txt = tpl.read_text(encoding="utf-8")
            rel = tpl.relative_to(root).as_posix()
            errors.extend(_check_markdown_fences(txt, rel))
            for pat in SECRET_PATTERNS:
                if pat.search(txt):
                    errors.append(f"Potential plaintext secret in {rel}")

    # Ensure zero leak into t3-agent-workflow-template's .agents/ namespace
    for forbidden in (
        root / ".agents" / "scripts" / "proposal_tools.py",
        root / ".agents" / "skills" / "research-proposal-workflow",
    ):
        if forbidden.exists():
            errors.append(
                f"Namespace collision risk: {forbidden.relative_to(root).as_posix()} should stay under '{KIT_DIR_NAME}/'"
            )

    # 2. Project proposal state checks (only when proposal/workflow_state.json exists)
    sp = state_path(root)
    if sp.is_file():
        try:
            st = json.loads(sp.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Invalid JSON in proposal/workflow_state.json: {exc}")
            return errors, warnings, advisories

        feas = st.get("feasibility", {})
        if int(feas.get("rounds_used", 0)) > int(feas.get("max_rounds", 3)):
            errors.append(f"Phase 1 feasibility exceeded max rounds: {feas.get('rounds_used')}/{feas.get('max_rounds')}")

        # Literature ledger check once feasibility has started
        ledger = root / PROPOSAL_DIR_NAME / "01_literature_ledger.md"
        if feas.get("rounds_used", 0) > 0 or feas.get("user_confirmed"):
            if not ledger.is_file():
                errors.append("Missing proposal/01_literature_ledger.md")
            else:
                ltxt = ledger.read_text(encoding="utf-8")
                has_verified = bool(re.search(r"\bVerified\b", ltxt)) and bool(
                    re.search(r"https?://|arXiv:|10\.\d{4,9}/", ltxt, re.IGNORECASE)
                )
                if not has_verified:
                    warnings.append(
                        "proposal/01_literature_ledger.md has no Verified literature entry with URL/arXiv/DOI"
                    )

        # Check section round limits & gate ordering
        any_phase2_activity = False
        for sid, _, _ in SECTIONS:
            sec = st.get("sections", {}).get(sid, {})
            r_used = int(sec.get("rounds_used", 0))
            r_max = int(sec.get("max_rounds", 2))
            if r_used > r_max:
                errors.append(f"Section {sid} exceeded max debate rounds: {r_used}/{r_max}")
            if r_used > 0 or sec.get("status") != "pending":
                any_phase2_activity = True
        if any_phase2_activity and not feas.get("user_confirmed"):
            errors.append("Phase 2 section activity recorded without Phase 1 user_confirmed=true")

        _, ga_errors, ga_warnings = _evaluate_global_audit(root, st)
        errors.extend(ga_errors)
        warnings.extend(ga_warnings)

        # Assembled research_design.md & human overview checks
        assembled_rel = st.get("assembled_file")
        if assembled_rel:
            assembled_path = root / assembled_rel
            if not assembled_path.is_file():
                errors.append(f"Assembled file declared in state but missing on disk: {assembled_rel}")
            else:
                dtxt = assembled_path.read_text(encoding="utf-8")
                errors.extend(_check_markdown_fences(dtxt, assembled_rel))
                for pat in SECRET_PATTERNS:
                    if pat.search(dtxt):
                        errors.append(f"Potential plaintext secret in {assembled_rel}")
                for pat in UNRESOLVED_PLACEHOLDER_PATTERNS:
                    m = pat.search(dtxt)
                    if m:
                        warnings.append(f"{assembled_rel}: unresolved placeholder '{m.group(0)}' detected")
                rqs = sorted(set(re.findall(r"\bRQ\d+\b", dtxt)))
                if not rqs:
                    warnings.append(f"{assembled_rel}: no RQ identifiers (RQ1, RQ2, ...) found")
                if "Step 0" not in dtxt and "Exp 0" not in dtxt:
                    warnings.append(f"{assembled_rel}: missing calibration baseline stage (Step 0 / Exp 0)")
                if "L0" not in dtxt or "L1" not in dtxt:
                    warnings.append(f"{assembled_rel}: missing downstream T3 L0/L1/L2 handoff stratification")

            ov_rel = st.get("human_overview_file") or HUMAN_OVERVIEW_FILENAME
            ov_path = root / ov_rel
            if not ov_path.is_file():
                warnings.append(f"Missing human review overview document: {ov_rel} (generate from 06_human_overview.md)")
            else:
                ov_txt = ov_path.read_text(encoding="utf-8")
                errors.extend(_check_markdown_fences(ov_txt, ov_rel))
                for pat in SECRET_PATTERNS:
                    if pat.search(ov_txt):
                        errors.append(f"Potential plaintext secret in {ov_rel}")
                for pat in UNRESOLVED_PLACEHOLDER_PATTERNS:
                    m = pat.search(ov_txt)
                    if m:
                        warnings.append(f"{ov_rel}: unresolved placeholder '{m.group(0)}' detected")
                ov_lines = len(ov_txt.splitlines())
                if ov_lines > HUMAN_OVERVIEW_MAX_LINES:
                    warnings.append(
                        f"{ov_rel}: {ov_lines} lines exceeds recommended max {HUMAN_OVERVIEW_MAX_LINES} lines"
                    )

        link_advisories = _audit_cross_section_links(root, st)
        if audit_links:
            warnings.extend(link_advisories)
        else:
            advisories.extend(link_advisories)

    if strict and warnings:
        errors.extend(warnings)
        warnings = []

    return errors, warnings, advisories


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    errors, warnings, advisories = check_workspace(
        root,
        strict=args.strict,
        audit_links=bool(getattr(args, "audit_links", False)),
    )
    for a in advisories:
        print(f"[ADVISORY] {a}")
    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)
    if errors:
        print(f"PROPOSAL_CHECK_FAILED: {len(errors)} error(s), {len(warnings)} warning(s)", file=sys.stderr)
        return 1
    extra = f", {len(advisories)} advisory(s)" if advisories else ""
    print(f"PROPOSAL_CHECK_PASSED: 0 errors, {len(warnings)} warning(s){extra}")
    return 0


def cmd_export_handoff(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    st = load_state(root)
    assembled_rel = st.get("assembled_file") or "research_design.md"
    assembled_path = root / assembled_rel

    eff_ga_status, ga_errors, ga_warnings = _evaluate_global_audit(root, st)
    if eff_ga_status not in ("accepted", "accepted_with_patches", "user_synced") and not getattr(args, "allow_unaccepted", False):
        print(
            f"[ERROR] Refusing to export handoff: Phase 3 global_audit status is '{eff_ga_status}' "
            f"(verdict={st.get('global_audit', {}).get('verdict')}).",
            file=sys.stderr,
        )
        for msg in ga_errors + ga_warnings:
            print(f"  - {msg}", file=sys.stderr)
        print("  Fix blocking issues and pass cross-family re-audit (or pass --allow-unaccepted only for debug).", file=sys.stderr)
        return 1

    design_text = assembled_path.read_text(encoding="utf-8") if assembled_path.is_file() else ""
    design_sha = _sha256_file(assembled_path) if assembled_path.is_file() else None

    rqs = sorted(set(re.findall(r"\bRQ\d+\b", design_text)), key=lambda x: int(x[2:]))
    exps = sorted(
        set(re.findall(r"\b(?:Step\s*0\.5|Step\s*\d+|Exp\s*\d+[a-z]?)\b", design_text)),
    )

    handoff = {
        "schema_version": "2.1",
        "generated_at": _utc_now(),
        "source_workflow": "research-proposal-kit",
        "target_experiment_workflow": T3_TEMPLATE_REPO,
        "target_paper_workflow": PAPER_KIT_REPO,
        "project_title": st["project_title"],
        "research_type": st["research_type"],
        "design_document": assembled_rel,
        "design_document_sha256": design_sha,
        "human_overview_document": st.get("human_overview_file") or HUMAN_OVERVIEW_FILENAME,
        "feasibility_verdict": st["feasibility"].get("verdict"),
        "selected_route": st["feasibility"].get("selected_route"),
        "peer_reviewer_used": st.get("selected_peer"),
        "global_audit_verdict": st["global_audit"].get("verdict"),
        "global_audit_status": eff_ga_status,
        "global_audit_final_patch_notes": st["global_audit"].get("final_patch_notes") or [],
        "detected_rqs": rqs,
        "detected_stages": exps,
        "experiment_tracking": {
            "tracker_file": TRACKER_REL_PATH,
            "log_file": EXP_LOG_REL_PATH,
        },
        "t3_execution_gates": {
            "require_pre_deploy_code_review": True,
            "require_step0_calibration": True,
            "require_step0_5_sanity_probe_human_gate": True,
            "require_preflight_benchmark": True,
            "require_three_tier_env_validation": True,
            "auto_debug_budget": {
                "max_targeted_patches": 2,
                "max_clean_reimplements": 2,
                "max_env_repairs_before_escalate": 2,
            },
            "queue_routing_threshold_jobs": 10,
            "require_layer2_training_quality_check": True,
            "require_resume_idempotency": True,
            "forbid_executor_design_doc_edits": True,
            "forbid_llm_polling_for_long_runs": True,
            "offline_scripts_no_top_level_torch": True,
            "shell_scripts_lf_only": True,
        },
        "recommended_first_actions": [
            "安装 t3-agent-workflow-template 至项目根目录（AGENTS.md, GEMINI.md, .agents/）并运行 python .agents/scripts/check_workflow_consistency.py --strict-crlf",
            "按 research_design.md 第 4 节 L0/L1/L2 预拆解表创建物理独立的 L0 纯通用原语与 L1 编排骨架，并通过离线夹具单测",
            "正式烧卡前执行上卡前跨模型代码逻辑审查（核查方法忠实度、防泄漏与真实 Ground Truth 评测），CRITICAL 清零再上卡",
            "在计算端完成三阶环境验收（Import -> Kernel Witness -> Agent-follows-doc），先跑 Step 0 与 Step 0.5 并实时维护 experiment/EXPERIMENT_TRACKER.md 与 experiment/EXPERIMENT_LOG.md；>=10 任务或含阶段依赖时走声明式队列 + 双层监控",
        ],
        "paper_handoff": {
            "glossary_seed": f"{PROPOSAL_DIR_NAME}/GLOSSARY_seed.md",
            "expected_master_ledger_dir": "analysis/",
        },
    }

    handoff_path = root / PROPOSAL_DIR_NAME / "handoff_to_t3.json"
    handoff_path.write_text(json.dumps(handoff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    glossary_seed_path = root / PROPOSAL_DIR_NAME / "GLOSSARY_seed.md"
    s02_sec = st["sections"].get("S02") or {}
    s02_path = root / s02_sec["file"] if s02_sec.get("file") else None
    if not glossary_seed_path.exists() or args.force:
        base_glossary = _template_text(root, "05_glossary_seed.md")
        if s02_path is not None and s02_path.is_file():
            s02_text = s02_path.read_text(encoding="utf-8")
            m = re.search(r"(^###?.*(?:术语|符号).*$[\s\S]*)", s02_text, re.MULTILINE)
            if m:
                base_glossary = (
                    base_glossary.rstrip()
                    + "\n\n---\n\n## Extracted Draft from S02\n\n"
                    + m.group(1).strip()
                    + "\n"
                )
        glossary_seed_path.write_text(base_glossary, encoding="utf-8")

    # Seed the two lightweight experiment progress living documents (never overwrite live logs unless --overwrite-tracking)
    seeded_tracking: list[str] = []
    overwrite_tracking = bool(getattr(args, "overwrite_tracking", False))
    for rel_dst, tpl_name in (
        (TRACKER_REL_PATH, "07_experiment_tracker.md"),
        (EXP_LOG_REL_PATH, "08_experiment_log.md"),
    ):
        dst_path = root / rel_dst
        if not dst_path.exists() or overwrite_tracking:
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            content = _template_text(root, tpl_name).replace("<PROJECT_TITLE>", st["project_title"])
            dst_path.write_text(content, encoding="utf-8")
            seeded_tracking.append(rel_dst)

    st["handoff_exported_at"] = _utc_now()
    save_state(root, st)
    extra = f" & {', '.join(seeded_tracking)}" if seeded_tracking else ""
    print(f"EXPORTED: {handoff_path.relative_to(root).as_posix()} & {glossary_seed_path.relative_to(root).as_posix()}{extra}")
    return 0


def cmd_bootstrap_downstream(args: argparse.Namespace) -> int:
    if args.stage == "experiment":
        print(
            "=== Stage 2: 接入 t3-agent-workflow-template（与 .proposal-kit/ 零冲突）===\n"
            "Windows (PowerShell):\n"
            '  $tmp = Join-Path $env:TEMP "t3-workflow-tmp"\n'
            "  if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }\n"
            f"  git -c core.longpaths=true clone --depth 1 {T3_TEMPLATE_REPO}.git $tmp\n"
            '  Copy-Item "$tmp\\AGENTS.md", "$tmp\\GEMINI.md" -Destination . -Force\n'
            '  Copy-Item "$tmp\\.agents" -Destination . -Recurse -Force\n'
            "  Remove-Item -Recurse -Force $tmp\n"
            "  python .agents\\scripts\\check_workflow_consistency.py --strict-crlf\n"
        )
    else:
        print(
            "=== Stage 3: 接入 paper-writing-kit（推荐在独立论文仓库双仓隔离接入）===\n"
            "Bash / PowerShell:\n"
            f"  git remote add kit {PAPER_KIT_REPO}.git\n"
            "  git remote set-url --push kit DISABLED\n"
            "  git fetch kit\n"
            "  git checkout kit/main -- AGENTS.md paper-agents.yaml GLOSSARY.md README.md\n"
            "  # 将 proposal/GLOSSARY_seed.md 合并至论文仓库 GLOSSARY.md，并将上述 kit 文件写入 .git/info/exclude\n"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Research Proposal Generation Workflow CLI toolkit.")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize proposal/ workspace and state machine.")
    p_init.add_argument("--root", default=".", help="Project root directory")
    p_init.add_argument("--title", default="Untitled Research Proposal", help="Tentative research title")
    p_init.add_argument("--type", choices=VALID_RESEARCH_TYPES, default="empirical", help="Research type adapter")
    p_init.add_argument("--mode", choices=VALID_CONFIRM_MODES, default="milestone", help="User confirmation cadence")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing state/templates")
    p_init.set_defaults(func=cmd_init)

    p_peer = sub.add_parser("resolve-peer", help="Resolve the first available model different from orchestrator.")
    p_peer.add_argument("--root", default=".", help="Project root directory")
    p_peer.add_argument("--orchestrator-provider", default="", help="Current orchestrator providerInstanceId")
    p_peer.add_argument("--orchestrator-model", default="", help="Current orchestrator model id")
    p_peer.add_argument("--capabilities-json", default="", help="Optional orchestrator_capabilities JSON path or '-'")
    p_peer.add_argument("--exclude", action="append", default=[], help="Model or provider/model to skip (repeatable)")
    p_peer.add_argument("--strict-order", action="store_true", help="Pick literally first different enabled model")
    p_peer.add_argument("--save-state", action="store_true", help="Persist selected peer into workflow_state.json")
    p_peer.add_argument("--json", action="store_true", help="Emit JSON output")
    p_peer.set_defaults(func=cmd_resolve_peer)

    p_status = sub.add_parser("status", help="Show workflow progress dashboard.")
    p_status.add_argument("--root", default=".", help="Project root directory")
    p_status.set_defaults(func=cmd_status)

    p_rec = sub.add_parser("record-round", help="Record one cross-model debate round (Phase 1 <=3, Phase 2 <=2, Phase 3 <=3).")
    p_rec.add_argument("--root", default=".", help="Project root directory")
    p_rec.add_argument("--target", required=True, help="feasibility | global_audit | S01..S04")
    p_rec.add_argument("--round", type=int, required=True, help="Round number (1..3 for feasibility/global_audit, 1..2 for sections)")
    p_rec.add_argument("--verdict", required=True, help="ACCEPT|REVISE|REJECT|CONSENSUS|DISPUTED|DISPUTED_PATCHED|PASS|PASS_WITH_PATCHES|PASS_WITH_FIXES|BLOCK|REVIEW_UNAVAILABLE")
    p_rec.add_argument("--peer", default="", help="Peer model identifier")
    p_rec.add_argument("--summary", required=True, help="Compact summary of debate round")
    p_rec.add_argument("--prompt-file", default="", help="Optional path to verbatim reviewer prompt to archive in traces/")
    p_rec.add_argument("--response-file", default="", help="Optional path to verbatim raw reviewer response to archive in traces/")
    p_rec.add_argument("--thread-id", default="", help="Optional durable reviewer thread id for audit trace")
    p_rec.set_defaults(func=cmd_record_round)

    p_ext = sub.add_parser("extend-rounds", help="Extend max_rounds for a target with logged user authorization reason.")
    p_ext.add_argument("--root", default=".", help="Project root directory")
    p_ext.add_argument("--target", required=True, help="feasibility | global_audit | S01..S04")
    p_ext.add_argument("--to", type=int, required=True, help="New max_rounds cap (must exceed current cap, <= 6)")
    p_ext.add_argument("--reason", required=True, help="Explicit user authorization reason recorded in audit log")
    p_ext.set_defaults(func=cmd_extend_rounds)

    p_conf = sub.add_parser("confirm-feasibility", help="Record Phase 1 verdict and Hard Gate 1 user confirmation.")
    p_conf.add_argument("--root", default=".", help="Project root directory")
    p_conf.add_argument("--verdict", choices=VALID_FEASIBILITY_VERDICTS, required=True)
    p_conf.add_argument("--route", default="", help="Selected candidate route name")
    p_conf.add_argument("--user-confirmed", action="store_true", help="User explicitly approved proceeding")
    p_conf.add_argument("--allow-zero-rounds", action="store_true", help="Bypass >=1 debate round requirement")
    p_conf.set_defaults(func=cmd_confirm_feasibility)

    p_frz = sub.add_parser("freeze-section", help="Freeze a finalized Phase 2 section and append contract anchors.")
    p_frz.add_argument("--root", default=".", help="Project root directory")
    p_frz.add_argument("--section", required=True, help="S01..S04")
    p_frz.add_argument("--verdict", default="CONSENSUS", help="Final section verdict (CONSENSUS/DISPUTED/DISPUTED_PATCHED/ACCEPTED)")
    p_frz.add_argument("--anchor", action="append", default=[], help="Anchor line to append to 02_global_contract.md")
    p_frz.add_argument(
        "--unverified-patch",
        action="append",
        default=[],
        help="Concise summary of a post-R2 patch applied after DISPUTED (surfaced to Phase 3 C1 via 02_global_contract.md)",
    )
    p_frz.add_argument("--allow-zero-rounds", action="store_true", help="Bypass >=1 debate round requirement")
    p_frz.set_defaults(func=cmd_freeze_section)

    p_asm = sub.add_parser("assemble", help="Assemble finalized sections into research_design.md.")
    p_asm.add_argument("--root", default=".", help="Project root directory")
    p_asm.add_argument("--output", default="research_design.md", help="Output markdown path relative to root")
    p_asm.add_argument("--version", default="v1.0", help="Document version tag")
    p_asm.add_argument("--allow-partial", action="store_true", help="Allow assembling unfrozen/partial sections")
    p_asm.add_argument(
        "--finalize-patches",
        action="store_true",
        help="Finalize research_design.md after cross-family Phase 3 Round 2/3 PASS_WITH_PATCHES verdict",
    )
    p_asm.add_argument(
        "--patch-note",
        action="append",
        default=[],
        help="Concise note describing each final local patch applied under --finalize-patches (repeatable)",
    )
    p_asm.add_argument(
        "--user-approved-sync",
        action="store_true",
        help="Record user-authorized Hard Gate 2 scope/budget sync on top of an already-accepted global_audit",
    )
    p_asm.set_defaults(func=cmd_assemble)

    p_chk = sub.add_parser("check", help="Run deterministic consistency and hygiene checks.")
    p_chk.add_argument("--root", default=".", help="Project root directory")
    p_chk.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    p_chk.add_argument(
        "--audit-links",
        action="store_true",
        help="Promote cross-section JSON ledger & single-occurrence gate-predicate advisories into warnings",
    )
    p_chk.set_defaults(func=cmd_check)

    p_exp = sub.add_parser("export-handoff", help="Export handoff_to_t3.json, GLOSSARY_seed.md, and experiment progress docs.")
    p_exp.add_argument("--root", default=".", help="Project root directory")
    p_exp.add_argument("--force", action="store_true", help="Overwrite existing GLOSSARY_seed.md")
    p_exp.add_argument(
        "--overwrite-tracking",
        action="store_true",
        help="Overwrite existing experiment/EXPERIMENT_TRACKER.md and EXPERIMENT_LOG.md (default: seed only if missing)",
    )
    p_exp.add_argument(
        "--allow-unaccepted",
        action="store_true",
        help="Debug override: export handoff even if Phase 3 global_audit is not accepted",
    )
    p_exp.set_defaults(func=cmd_export_handoff)

    p_boot = sub.add_parser("bootstrap-downstream", help="Print integration commands for Stage 2 or Stage 3.")
    p_boot.add_argument("--stage", choices=("experiment", "paper"), required=True)
    p_boot.set_defaults(func=cmd_bootstrap_downstream)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
