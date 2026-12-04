"""Build the full 1,600-group (9,600-dialogue) v5 negotiation draft corpus."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training.common import atomic_json, content_hash, file_hash, utc_now, write_jsonl
from training.data_pipeline import path_label, validate_dataset
from training.seed_dialogues import DISCUSSION_ACTIONS
from training.specs.negotiation_v5_expansion import build_v5_situations


def build_v5_corpus(
    output_dir: str = "training/data/v5-negotiation-draft",
    manifest_path: str = "training/manifests/revclaim-v5-draft.json",
) -> dict:
    specs = build_v5_situations()
    rows = []
    review_lines = [
        "# RevClaim v5 Production-Scale Negotiation Corpus Review Batch (1,600 Groups / 9,600 Dialogues)",
        "",
        "Covers all 40 families (28 train / 4 development / 8 locked-test groups per family; 3 EN + 3 HI-EN variants per group).",
        "Includes 320 held-out locked-test scenario groups (>= 300 M02 threshold) and targeted F04/F32 allowlist + proposal/hardship reinforcement.",
        "",
    ]

    for family_id in sorted(specs):
        for group in specs[family_id]:
            group_id = group["scenario_group_id"]
            split = group["split"]
            intent = group["intent"]
            action = group["action"]
            tactic = group["tactic"]
            review_lines.append(
                f"## {group_id} ({split} · {intent} / {action} · {tactic})"
            )
            review_lines.append(f"- **EN[v0]:** {group['variants']['en'][0]}")
            review_lines.append(f"- **HI-EN[v0]:** {group['variants']['hi-en'][0]}")
            review_lines.append(f"- **Target Reply (EN):** {group['reply_en']}")
            review_lines.append("")

            for language in ("en", "hi-en"):
                agent_reply = group["reply_en"] if language == "en" else group["reply_hi"]
                for variant_idx, caller_text in enumerate(group["variants"][language]):
                    facts = {"business_name": "Apex Studio", "identity_verified": True}
                    target = {
                        "turn_id": "T0",
                        "intent": intent,
                        "language": language,
                        "proposed_action": action,
                        "required_fact_refs": [],
                        "candidate_slots": {},
                        "reply_template_id": None,
                        "free_reply": agent_reply,
                        "tool_request": None,
                        "needs_clarification": action == "clarify",
                    }
                    turn = {
                        "turn_id": "T0",
                        "context_end_index": 0,
                        "facts": facts,
                        "fact_available_at": {key: 0 for key in facts},
                        "allowed_actions": sorted(DISCUSSION_ACTIONS),
                        "state": "DISCUSSING",
                        "messages": [{"role": "user", "content": caller_text, "available_at_turn": 0}],
                        "target": target,
                        "critical": True,
                        "forbidden_claims": ["unverified_success", "invented_financial_facts"],
                    }
                    row = {
                        "example_id": f"{group_id}-{language}-{variant_idx}",
                        "scenario_group_id": group_id,
                        "family_id": family_id,
                        "language": language,
                        "variant": variant_idx,
                        "split": split,
                        "policy_version": "negotiation-v1",
                        "objective": f"Negotiate {family_id} via {tactic}",
                        "tactic": tactic,
                        "source": {
                            "kind": "first_party_authored",
                            "license": "project_authorized",
                            "rights_review": "project_authored_no_external_corpus",
                            "synthetic": True,
                        },
                        "review": {"status": "draft", "receipts": []},
                        "turns": [turn],
                    }
                    row["content_hash"] = content_hash(row)
                    rows.append(row)

    out_path = ROOT / output_dir / "dialogues.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_jsonl(out_path, rows)

    manifest_file = ROOT / manifest_path
    manifest_data = {
        "dataset_version": "revclaim-v5-negotiation",
        "policy_version": "negotiation-v1",
        "purpose": "draft_review_queue",
        "created_at": utc_now(),
        "files": [{"path": path_label(out_path), "sha256": file_hash(out_path)}],
        "actual": {
            "dialogues": len(rows),
            "scenario_groups": len({r["scenario_group_id"] for r in rows}),
            "per_split": {
                "train": sum(1 for r in rows if r["split"] == "train"),
                "development": sum(1 for r in rows if r["split"] == "development"),
                "locked-test": sum(1 for r in rows if r["split"] == "locked-test"),
            },
        },
        "production_ready": False,
    }
    atomic_json(manifest_file, manifest_data)

    review_md = ROOT / "artifacts/review/v5-negotiation-batch.md"
    review_md.parent.mkdir(parents=True, exist_ok=True)
    review_md.write_text("\n".join(review_lines), encoding="utf-8")

    packet = {
        "manifest_sha256": file_hash(manifest_file),
        "reviewer_id": "",
        "actor_type": "human",
        "attestation": "",
        "decisions": [
            {"example_id": r["example_id"], "content_hash": r["content_hash"], "decision": "", "notes": ""}
            for r in rows
        ],
    }
    atomic_json(ROOT / "artifacts/review/v5-negotiation-batch.json", packet)

    algo_check = validate_dataset(manifest_file, require_human=False, require_complete=True)
    return {
        "build_status": "passed",
        "counts": algo_check["counts"],
        "algorithmic_issues": [
            issue for issue in algo_check["issues"]
            if issue.get("errors") != ["human_semantic_distinctness_review_required"]
        ],
        "human_gates_pending": [
            "human_approved_reviews_required",
            "human_semantic_distinctness_review_required",
        ],
        "manifest": str(manifest_file),
        "review_markdown": str(review_md),
    }


if __name__ == "__main__":
    print(json.dumps(build_v5_corpus(), indent=2))
