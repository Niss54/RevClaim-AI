"""Export a self-contained walkthrough with measured policy replies and provider samples."""
import asyncio
import base64
import hashlib
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.api.demo_router import DemoRequest, demo_turn


async def export():
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RevClaim | Listening demo</title>
<style>body{background:#f6f5f0;color:#173b36;font:17px/1.55 system-ui;margin:0}
main{max-width:48rem;margin:auto;padding:3rem 1.4rem}h1{font-size:clamp(2rem,6vw,3.5rem);line-height:1.05}
details,article{background:white;border:1px solid #cbd7d3;border-radius:.75rem;padding:1rem;margin:.8rem 0}
summary{cursor:pointer;font-weight:650}strong{color:#155e53}audio{max-width:100%}</style><main>
<h1>RevClaim listens before recording a promise.</h1><p>Explore five recorded controller decisions from a fictional billing conversation. Each example starts with a fresh session. All actions use the sandbox.</p>"""]
    for language, caller in [
        ("hi-en","Shayad Friday ko aadha pay karun. Pukka mat likhna."),
        ("en-IN","Please let me finish first."), ("hi-en","Invoice ka amount galat hai."),
        ("en-IN","Connect me to the freelancer."), ("en-IN","Stop calling me.")]:
        result = await demo_turn(DemoRequest(language=language, messages=[caller]))
        actions = ", ".join(r["detail_status"] for r in result["tool_receipts"]) or "None"
        parts.append(f'<details><summary>{escape(caller)}</summary><p>{escape(result["reply"])}</p>'
                     f'<small>Intent <strong>{escape(result["intent"])}</strong> · State {result["state"]} · Sandbox actions {actions}</small></details>')
    parts.append("<h2>Listen in both languages</h2><p>These synthesized voice samples were generated separately from the controller replay.</p>")
    for path in sorted((ROOT/"artifacts/evaluation/listening").glob("*/listening.json")):
        for clip in json.loads(path.read_text())["clips"]:
            raw=(path.parent/clip["path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=clip["sha256"]:
                raise ValueError("Audio checksum mismatch")
            parts.append(f'<article><strong>{escape(clip["language"])}</strong><p>{escape(clip["reference"])}</p>'
                         f'<audio controls preload="none" src="data:audio/wav;base64,{base64.b64encode(raw).decode()}"></audio></article>')
    parts.append("</main></html>")
    target=ROOT/"artifacts/demo/RevClaim-walkthrough.html"
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text("".join(parts),encoding="utf8")
    print(target)


if __name__ == "__main__":
    asyncio.run(export())
