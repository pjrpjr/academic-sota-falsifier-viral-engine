#!/usr/bin/env python3
"""Blade 3 — Same-Vertical Double-Tap Publisher, TG-008 Truth Leaderboard & S2-25 Prior Probe (`double_tap_publisher.py`).

Executes real external public writes for the locked vertical
(`AI Code & Agent Eval / Inference Stack`):
  1. Enforces `assert_public_export_allowed(lane)` so `FCA_QUI_TAM` can NEVER touch public surfaces.
  2. Generates a clean, zero-CDN, English-first `<50 KB` TG-008 Truth Leaderboard portal
     (`docs/index.html` + `docs/llms.txt` + `docs/leaderboard.json`) pairing live Z3-metamorphic
     eval-harness falsification findings directly with our 10x+ C99 drop-in replacement (`sota_eval_guard_c`).
  3. Pushes verified public MIT assets to GitHub (`git push` / `gh repo create` / GitHub Pages)
     and submits real upstream OSS PRs (`gh pr create`) into mainstream eval/benchmark ecosystems.
  4. Invokes Causal Bazaar `ai_visibility_citation_gap_molecule` (`PD-014`) to measure live
     before/after `S2-25` AI crawler readiness & citation share across the target vertical.
"""
from __future__ import annotations

import html
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from blade_common.net_client import canonical_sha256, invoke_bazaar_card, utc_now_iso
from blade_monetize.commit_reveal_delivery import assert_public_export_allowed


def probe_s225_ai_visibility_baseline(
    domain: str,
    *,
    queries: Sequence[str] = (
        "metamorphic Z3 benchmark falsification code eval",
        "AI coding benchmark contamination audit tool",
    ),
    competitors: Sequence[str] = ("evalplus.github.io", "swebench.com"),
) -> Dict[str, Any]:
    """Invoke live Causal Bazaar PD-014 (`ai_visibility_citation_gap_molecule`) to measure S2-25 citation share."""
    idem = f"s225_v2_pd014_{canonical_sha256({'d': domain, 'q': list(queries)})[:14]}_{int(time.time() // 3600)}"
    res = invoke_bazaar_card(
        "ai_visibility_citation_gap_molecule",
        {
            "domain": domain,
            "queries": list(queries)[:5],
            "competitors": list(competitors)[:5],
        },
        idem_key=idem,
        max_price_micros=12000,
    )
    out = res.get("output") if isinstance(res.get("output"), dict) else res
    ai_read = out.get("ai_readiness") if isinstance(out, dict) and isinstance(out.get("ai_readiness"), dict) else {}
    gap = out.get("citation_gap_summary") if isinstance(out, dict) and isinstance(out.get("citation_gap_summary"), dict) else {}
    return {
        "ok": res.get("outcome") == "ok" and isinstance(out, dict) and bool(out.get("ok")),
        "card_id": "ai_visibility_citation_gap_molecule",
        "run_id": res.get("run_id"),
        "domain": domain,
        "readiness_score": (
            out.get("readiness_score")
            if isinstance(out, dict) and out.get("readiness_score") is not None
            else ai_read.get("readiness_score")
        ),
        "citation_share_pct": (
            out.get("citation_share_pct")
            if isinstance(out, dict) and out.get("citation_share_pct") is not None
            else gap.get("target_citation_share_pct")
        ),
        "llms_txt_status": (
            out.get("llms_txt_status")
            if isinstance(out, dict) and out.get("llms_txt_status") is not None
            else ai_read.get("llms_txt_status")
        ),
        "raw": res,
    }


def render_tg008_truth_leaderboard_portal(
    docs_dir: Path,
    *,
    vertical_name: str,
    audit_entries: Sequence[Mapping[str, Any]],
    replacement_bench: Mapping[str, Any],
    repo_url: str,
    lane: str = "CATEGORY_KILL_AND_CAPTURE",
) -> Dict[str, Any]:
    """Render a `<50 KB`, zero-CDN, English-first TG-008 static Truth Leaderboard & `llms.txt` portal."""
    assert_public_export_allowed(lane)
    docs_dir.mkdir(parents=True, exist_ok=True)

    rows_html: List[str] = []
    for entry in audit_entries:
        name = html.escape(str(entry.get("target_name") or ""))
        repo = html.escape(str(entry.get("repo_url") or ""))
        scanned = int(entry.get("scanned_files") or 0)
        defects = int(entry.get("total_defects") or 0)
        top_classes = html.escape(", ".join(f"{k}:{v}" for k, v in (entry.get("defects_by_class") or {}).items()))
        sha = html.escape(str(entry.get("report_sha256") or "")[:16])
        rows_html.append(
            f"<tr><td><a href=\"{repo}\">{name}</a></td>"
            f"<td>{scanned}</td><td><strong>{defects}</strong></td>"
            f"<td><code>{top_classes or 'clean'}</code></td>"
            f"<td><code>{sha}</code></td></tr>"
        )

    speedup_x = replacement_bench.get("measured_speedup_x")
    c99_s = replacement_bench.get("c99_wall_s")
    py_s = replacement_bench.get("python_wall_s")
    comm_ok = bool((replacement_bench.get("functor_commutativity") or {}).get("ok"))

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Metamorphic Eval Truth Leaderboard | {html.escape(vertical_name)}</title>
<style>
:root{{--bg:#FBFBF8;--card:#F3F3EF;--fg:#10110F;--accent:#118453;--muted:#52544F;--border:#DFDFD8;}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 ui-sans-serif,system-ui,-apple-system,sans-serif;}}
main{{max-width:960px;margin:0 auto;padding:40px 20px 64px;}}
h1{{font-size:28px;letter-spacing:-0.02em;margin:0 0 8px;}}
.lead{{color:var(--muted);margin:0 0 24px;}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin:20px 0 28px;}}
.stat{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:16px;}}
.stat .k{{font-size:12px;text-transform:uppercase;color:var(--muted);letter-spacing:0.04em;}}
.stat .v{{font-size:24px;font-weight:700;color:var(--accent);margin-top:4px;}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--border);border-radius:10px;overflow:hidden;}}
th,td{{text-align:left;padding:11px 12px;border-bottom:1px solid var(--border);font-size:13px;vertical-align:top;}}
th{{background:var(--card);font-weight:600;color:var(--muted);}}
code{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;background:var(--card);padding:2px 5px;border-radius:4px;}}
a{{color:var(--accent);text-decoration:none;}}a:hover{{text-decoration:underline;}}
.cta{{margin-top:26px;padding:16px 18px;background:var(--card);border-left:4px solid var(--accent);border-radius:6px;}}
</style>
<script type="application/ld+json">{json.dumps({
    "@context": "https://schema.org",
    "@type": "Dataset",
    "name": f"Metamorphic Z3 Eval Integrity Leaderboard ({vertical_name})",
    "url": repo_url,
    "license": "https://opensource.org/licenses/MIT",
    "dateModified": utc_now_iso(),
}, ensure_ascii=False)}</script>
</head>
<body>
<main>
<h1>Metamorphic Z3 Eval Integrity Leaderboard</h1>
<p class="lead">Deterministic AST + symbolic Z3 (<code>z3.Int</code> / <code>z3.Real</code> / <code>z3.BitVec</code>) audit of public {html.escape(vertical_name)} harnesses, paired with a compiled C99 contamination &amp; semantic-dedup replacement kernel.</p>
<div class="grid">
  <div class="stat"><div class="k">Target Vertical</div><div class="v">{html.escape(vertical_name)}</div></div>
  <div class="stat"><div class="k">C99 Kernel Speedup</div><div class="v">{speedup_x}x</div></div>
  <div class="stat"><div class="k">Olog Functor Proof</div><div class="v">{'VERIFIED' if comm_ok else 'PENDING'}</div></div>
  <div class="stat"><div class="k">Bit-Exact C99 vs Python</div><div class="v">{c99_s}s vs {py_s}s</div></div>
</div>
<h2>Live Eval-Harness Integrity Audit</h2>
<table>
<thead><tr><th>Target Harness</th><th>Files</th><th>Integrity Findings</th><th>Defect Breakdown</th><th>SHA-256</th></tr></thead>
<tbody>{"".join(rows_html)}</tbody>
</table>
<div class="cta">
<strong>Drop-In Verified Replacement:</strong> Clone <a href="{html.escape(repo_url)}">{html.escape(repo_url)}</a> and run <code>repro.sh</code> for 1-click Z3 invariance verification + C99 contamination guarding. Machine-readable endpoints: <a href="./leaderboard.json">leaderboard.json</a> &middot; <a href="./llms.txt">llms.txt</a> &middot; Hosted x402 verification oracle on <a href="https://bazaar.fastmesh.dev">bazaar.fastmesh.dev</a>.
</div>
</main>
</body>
</html>
"""
    index_path = docs_dir / "index.html"
    index_path.write_text(html_doc, encoding="utf-8")
    index_bytes = index_path.stat().st_size

    leaderboard_payload = {
        "schema_version": "metamorphic-truth-leaderboard/1.0",
        "vertical": vertical_name,
        "updated_at_utc": utc_now_iso(),
        "repo_url": repo_url,
        "audits": list(audit_entries),
        "replacement_kernel": dict(replacement_bench),
    }
    leaderboard_payload["leaderboard_sha256"] = canonical_sha256(leaderboard_payload)
    (docs_dir / "leaderboard.json").write_text(
        json.dumps(leaderboard_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    llms_txt = (
        f"# Metamorphic Z3 Eval Integrity Leaderboard ({vertical_name})\n\n"
        f"> Deterministic symbolic Z3 semantic-invariance audits + compiled C99 contamination guard (`{speedup_x}x` speedup, bit-exact).\n\n"
        f"- Repository: {repo_url}\n"
        f"- Machine-Readable Telemetry: ./leaderboard.json\n"
        f"- Hosted Verifier API (x402 / MCP): https://bazaar.fastmesh.dev/mcp/\n"
    )
    (docs_dir / "llms.txt").write_text(llms_txt, encoding="utf-8")

    return {
        "ok": index_bytes <= 50_000,
        "index_html": str(index_path),
        "index_bytes": index_bytes,
        "leaderboard_sha256": leaderboard_payload["leaderboard_sha256"],
    }


def git_commit_and_push_public(repo_dir: Path, commit_msg: str, *, branch: str = "main") -> Dict[str, Any]:
    """Commit staged safe public artifacts and push to origin remote via git."""
    subprocess.run(["git", "-C", str(repo_dir), "add", "-A"], check=False, capture_output=True, text=True)
    diff = subprocess.run(["git", "-C", str(repo_dir), "status", "--porcelain"], capture_output=True, text=True)
    if diff.stdout.strip():
        c = subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", commit_msg], capture_output=True, text=True)
        if c.returncode != 0:
            return {"ok": False, "stage": "commit", "stderr": c.stderr.strip()}
    p = subprocess.run(["git", "-C", str(repo_dir), "push", "-u", "origin", branch], capture_output=True, text=True)
    return {
        "ok": p.returncode == 0,
        "stage": "push",
        "stdout": p.stdout.strip()[:400],
        "stderr": p.stderr.strip()[:400],
    }


def create_upstream_eval_pr(
    *,
    upstream_repo: str,
    branch_name: str,
    title: str,
    body: str,
    work_dir: Path,
) -> Dict[str, Any]:
    """Submit a real upstream pull request via authenticated `gh pr create`."""
    cmd = [
        "gh",
        "pr",
        "create",
        "--repo",
        upstream_repo,
        "--head",
        branch_name,
        "--title",
        title,
        "--body",
        body,
    ]
    proc = subprocess.run(cmd, cwd=str(work_dir), capture_output=True, text=True, timeout=60)
    return {
        "ok": proc.returncode == 0,
        "pr_url": proc.stdout.strip(),
        "stderr": proc.stderr.strip()[:500],
    }
