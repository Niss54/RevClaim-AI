"""Build the 400-group (800-dialogue) negotiation-book-grounded v4 bilingual corpus."""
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
from training.specs.negotiation_v4_part1 import PART1_SITUATIONS
from training.specs.negotiation_v4_part2 import PART2_SITUATIONS


def build_v4_corpus(
    output_dir: str = "training/data/v4-negotiation-draft",
    manifest_path: str = "training/manifests/revclaim-v4-draft.json",
) -> dict:
    all_families = {**PART1_SITUATIONS, **PART2_SITUATIONS}
    assert len(all_families) == 40, f"Expected 40 families, got {len(all_families)}"

    rows = []
    review_lines = [
        "# RevClaim v4 Negotiation Corpus Review Batch (400 Distinct Groups / 800 Dialogues)",
        "",
        "Grounded in Chris Voss (*Never Split the Difference*), Fisher & Ury (*Getting to Yes*), and Patterson et al. (*Crucial Conversations*).",
        "",
    ]

    for family_id in sorted(all_families):
        situations = all_families[family_id]
        assert len(situations) == 10, f"Expected 10 situations for {family_id}, got {len(situations)}"
        for idx, (intent, action, en_msg, hi_msg, en_reply, hi_reply, tactic) in enumerate(situations):
            split = "train" if idx < 6 else "development" if idx < 8 else "locked-test"
            group_id = f"NEG4-{family_id}-{idx + 1:02d}"
            review_lines.append(f"## {group_id} ({split} · {intent} / {action} · {tactic})")
            review_lines.append(f"- **EN Caller:** {en_msg}")
            review_lines.append(f"- **EN Agent:** {en_reply}")
            review_lines.append(f"- **HI-EN Caller:** {hi_msg}")
            review_lines.append(f"- **HI-EN Agent:** {hi_reply}")
            review_lines.append("")

            for language, caller_text, agent_reply in (("en", en_msg, en_reply), ("hi-en", hi_msg, hi_reply)):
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
                    "example_id": f"{group_id}-{language}",
                    "scenario_group_id": group_id,
                    "family_id": family_id,
                    "language": language,
                    "variant": 0,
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
        "dataset_version": "revclaim-v4-negotiation",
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

    review_md = ROOT / "artifacts/review/v4-negotiation-batch.md"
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
    atomic_json(ROOT / "artifacts/review/v4-negotiation-batch.json", packet)

    validation = validate_dataset(manifest_file, require_human=False, require_complete=False)
    return {
        "build_status": "passed",
        "validation_status": validation["status"],
        "counts": validation["counts"],
        "issues": validation["issues"],
        "manifest": str(manifest_file),
        "review_markdown": str(review_md),
    }


if __name__ == "__main__":
    print(json.dumps(build_v4_corpus(), indent=2))
