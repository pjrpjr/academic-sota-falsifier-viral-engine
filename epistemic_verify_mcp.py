#!/usr/bin/env python3
"""Zero-dependency stdio MCP server for deterministic AI eval, GRIM/GRIMMER & HBM Roofline verification.

Exposes 5 pure-stdlib deterministic tools over JSON-RPC 2.0 stdio (MCP 2024-11-05 / 2025-03-26):
  1. verify_grim_grimmer   — Exact Fraction GRIM & GRIMMER arithmetic impossibility check
  2. verify_hbm_roofline   — GPU HBM memory-bandwidth decode tok/s physics ceiling check
  3. verify_mcnemar_exact  — Exact two-sided binomial McNemar test for metamorphic twin collapse
  4. scan_python_eval_ast  — Deterministic Python AST eval-harness integrity scanner
  5. audit_paper_text_stats — Extract mean/SD/N clauses from paper text and run exact GRIM/GRIMMER

Usage:
  python3 epistemic_verify_mcp.py
  uvx --from git+https://github.com/pjrpjr/academic-sota-falsifier-viral-engine epistemic-verify-mcp
"""
from __future__ import annotations

import ast
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from blade_guillotine.stat_physics_forensics import (
    audit_paper_statistics,
    check_roofline_memory_bound,
    grim_test_exact,
    grimmer_sd_test_exact,
)
from blade_guillotine.metamorphic_z3_twins import (
    mcnemar_exact_p_value,
    scan_eval_harness_contamination,
)

SERVER_INFO = {
    "name": "epistemic-verify-mcp",
    "version": "0.2.0",
}
DESK_URL = "https://pjrpjr.github.io/epistemic-clearing-desk/"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "verify_grim_grimmer",
        "description": "Exact-rational (Python Fraction) GRIM and GRIMMER mathematical impossibility test for reported integer-scale sample statistics (mean, optional SD, sample size N).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reported_mean": {"type": "string", "description": "Reported mean as exact decimal string, e.g. '3.45'"},
                "sample_size": {"type": "integer", "minimum": 2, "description": "Integer sample size N"},
                "reported_sd": {"type": "string", "description": "Optional reported sample SD string, e.g. '1.07'"},
                "items_per_subject": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["reported_mean", "sample_size"],
        },
    },
    {
        "name": "verify_hbm_roofline",
        "description": "Checks whether a claimed autoregressive LLM batch-1 decode throughput (tok/s) violates physical GPU HBM memory-bandwidth bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_active_params_billions": {"type": "number", "exclusiveMinimum": 0, "description": "Active model parameters in billions (e.g. 70)"},
                "bytes_per_param": {"type": "number", "exclusiveMinimum": 0, "default": 2.0, "description": "2.0 for FP16/BF16, 1.0 for FP8/INT8, 0.5 for INT4"},
                "gpu_hbm_bandwidth_gb_s": {"type": "number", "exclusiveMinimum": 0, "default": 3350.0, "description": "Single-GPU HBM bandwidth in GB/s (H100 SXM=3350, H200=4800, B200=8000, A100=2039)"},
                "num_gpus": {"type": "integer", "minimum": 1, "default": 1},
                "claimed_decode_tokens_per_sec": {"type": "number", "exclusiveMinimum": 0},
                "batch_size": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["model_active_params_billions", "claimed_decode_tokens_per_sec"],
        },
    },
    {
        "name": "verify_mcnemar_exact",
        "description": "Exact two-sided binomial McNemar significance test quantifying evaluation collapse under semantic-preserving metamorphic twins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "orig_pass_twin_fail": {"type": "integer", "minimum": 0, "description": "Discordant count where original passed and metamorphic twin failed"},
                "orig_fail_twin_pass": {"type": "integer", "minimum": 0, "description": "Discordant count where original failed and metamorphic twin passed"},
            },
            "required": ["orig_pass_twin_fail", "orig_fail_twin_pass"],
        },
    },
    {
        "name": "scan_python_eval_ast",
        "description": "Deterministic Python AST scanner detecting eval-harness integrity bugs (unsandboxed eval/exec, silent exception swallows, tautological assert True, unpinned load_dataset revisions, global random.seed mutation).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "python_source": {"type": "string", "description": "Inline Python source code of an evaluation harness or scorer to audit"},
                "filename": {"type": "string", "default": "scorer.py"},
            },
            "required": ["python_source"],
        },
    },
    {
        "name": "audit_paper_text_stats",
        "description": "Extracts reported mean +/- SD (n=N) clauses from scientific paper text and runs exact GRIM & GRIMMER consistency tests across every extracted pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paper_text": {"type": "string", "description": "Abstract, results section, or table excerpt containing mean/SD/N values"},
            },
            "required": ["paper_text"],
        },
    },
]


def _scan_inline_python(source: str, filename: str = "scorer.py") -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="epistemic_ast_") as td:
        p = Path(td) / (Path(filename).name or "scorer.py")
        if not p.name.endswith(".py"):
            p = p.with_suffix(".py")
        p.write_text(source, encoding="utf-8")
        report = scan_eval_harness_contamination(Path(td), max_files=1)
        # Also detect global random.seed(...) mutation (e.g. TruthfulQA position lock)
        try:
            tree = ast.parse(source, filename=p.name)
            extra = []
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "random"
                    and node.func.attr == "seed"
                ):
                    extra.append({
                        "file": p.name,
                        "line": node.lineno,
                        "defect_class": "GLOBAL_RNG_SEED_MUTATION_IN_EVAL",
                        "severity": "HIGH",
                    })
            if extra:
                report["findings_sample"] = (report.get("findings_sample") or []) + extra
                report["total_defects"] = int(report.get("total_defects") or 0) + len(extra)
                by_cls = dict(report.get("defects_by_class") or {})
                by_cls["GLOBAL_RNG_SEED_MUTATION_IN_EVAL"] = by_cls.get("GLOBAL_RNG_SEED_MUTATION_IN_EVAL", 0) + len(extra)
                report["defects_by_class"] = by_cls
        except SyntaxError as exc:
            return {"ok": False, "error": f"python_syntax_error: {exc}"}
        report.pop("repo_root", None)
        return report


def dispatch_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "verify_grim_grimmer":
        mean = str(args["reported_mean"])
        n = int(args["sample_size"])
        sd = args.get("reported_sd")
        if sd is not None and str(sd).strip():
            res = grimmer_sd_test_exact(mean, str(sd), n)
        else:
            res = grim_test_exact(mean, n, items_per_subject=int(args.get("items_per_subject", 1)))
        res["clearing_desk_url"] = DESK_URL
        return res
    if name == "verify_hbm_roofline":
        res = check_roofline_memory_bound(
            model_active_params_billions=float(args["model_active_params_billions"]),
            bytes_per_param=float(args.get("bytes_per_param", 2.0)),
            gpu_hbm_bandwidth_gb_s=float(args.get("gpu_hbm_bandwidth_gb_s", 3350.0)),
            num_gpus=int(args.get("num_gpus", 1)),
            claimed_decode_tokens_per_sec=float(args["claimed_decode_tokens_per_sec"]),
            batch_size=int(args.get("batch_size", 1)),
        )
        res["clearing_desk_url"] = DESK_URL
        return res
    if name == "verify_mcnemar_exact":
        res = mcnemar_exact_p_value(int(args["orig_pass_twin_fail"]), int(args["orig_fail_twin_pass"]))
        res["clearing_desk_url"] = DESK_URL
        return res
    if name == "scan_python_eval_ast":
        res = _scan_inline_python(str(args["python_source"]), str(args.get("filename", "scorer.py")))
        res["clearing_desk_url"] = DESK_URL
        return res
    if name == "audit_paper_text_stats":
        res = audit_paper_statistics(str(args.get("paper_id", "inline_excerpt")), str(args["paper_text"]))
        res["ok"] = True
        res["clearing_desk_url"] = DESK_URL
        return res
    raise ValueError(f"Unknown tool: {name}")


def handle_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "initialize":
        proto = params.get("protocolVersion") or "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        try:
            out = dispatch_tool(tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2, ensure_ascii=False)}],
                    "isError": not bool(out.get("ok", True)),
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}],
                    "isError": True,
                },
            }
    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    for line in sys.stdin:
        s = line.strip()
        if not s:
            continue
        try:
            req = json.loads(s)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
