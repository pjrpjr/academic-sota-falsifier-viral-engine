# Metamorphic SOTA Falsifier & C99 Eval Guard (`academic-sota-falsifier-viral-engine`)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-pjrpjr-academic-sota-falsifier-viral-engine-3416d22c/badge.svg)](https://www.tensorblock.co/mcp/servers/github-pjrpjr-academic-sota-falsifier-viral-engine-3416d22c)

Deterministic, zero-GPU scientific & AI benchmark integrity verification suite combining:

1. **Symbolic Z3 Metamorphic Invariance Proofs (`blade_guillotine/metamorphic_z3_twins.py`)**
   - Formally proves semantic invariance (`unsat(orig(x) != twin(T(x)))`) using symbolic `z3.Real`, `z3.Int`, and `z3.BitVec` solvers across affine unit rescaling, isomorphic graph relabeling, bit-vector identities, and Python AST alpha-renaming.
   - Pairs AST eval-harness contamination scanning (`scan_eval_harness_contamination`) with exact two-sided McNemar testing (`p < 1e-4`) and 1-click reproducible bundles (`repro.sh`).
2. **Exact-Rational Statistical, Roofline & Scientific Figure Forensics (`blade_guillotine/stat_physics_forensics.py`, `pmc_lossless_image_forensics.py`)**
   - Exact `Fraction` GRIM & GRIMMER mathematical impossibility tests (eliminating floating-point drift).
   - Hardware HBM memory-bandwidth Roofline ceiling verification for claimed LLM decode throughput.
   - Open-access PMC figure downloader with normalized cross-correlation copy-move / rotation / reflection detector and strict lossy-JPEG anti-defamation provenance gating.
3. **Categorical Olog Theorem Transplant & Compiled C99 Eval Guard (`blade_transplant/olog_theorem_compiler.py`)**
   - Automated functor commutativity checks (`F(g o f) == F(g) o F(f)`) paired with a zero-copy C99 CPython C-API 64-bit FNV-1a token k-shingle Jaccard & contamination scanner (`sota_eval_guard_c`).
4. **Live Capital-Exposed Target Ranking & Cryptographic Commit-Reveal (`blade_radar/blood_ev_ranker.py`, `blade_monetize/`)**
   - Ingests live SEC EDGAR, ClinicalTrials.gov v2, CoinGecko, Polymarket Gamma, NIH RePORTER v2, NSF Awards, and `export.arxiv.org` (`submittedDate` descending).
   - Seals commitments with live RFC-3161 timestamps (DigiCert / Sectigo / FreeTSA) and enforces strict isolation (`assert lane != "FCA_QUI_TAM"`) against accidental public disclosure.

## Quick Verification & Zero-Dependency MCP Server

```bash
# Run unit, metamorphic & stdio MCP verification suite (0 ResourceWarnings)
python3 -W error::ResourceWarning -m unittest discover -s tests -v

# Run zero-dependency stdio MCP server directly (5 deterministic tools:
# verify_grim_grimmer, verify_hbm_roofline, verify_mcnemar_exact,
# scan_python_eval_ast, audit_paper_text_stats)
uvx --from git+https://github.com/pjrpjr/academic-sota-falsifier-viral-engine epistemic-verify-mcp

# Reproduce Z3 invariance proofs inside the published bundle
cd repro_bundles/code_agent_eval_strike3 && ./repro.sh
```

## Live Interactive Pre-Check Lab & Verified Upstream Fixes

- **Free 10-Second Browser Pre-Check Lab (GRIM/GRIMMER + GPU HBM Roofline + Eval Proofs)**: [https://pjrpjr.github.io/epistemic-clearing-desk/#precheck](https://pjrpjr.github.io/epistemic-clearing-desk/#precheck)
- **Static Truth Leaderboard (`<50 KB`, zero CDN)**: [https://pjrpjr.github.io/academic-sota-falsifier-viral-engine/](https://pjrpjr.github.io/academic-sota-falsifier-viral-engine/) (`docs/index.html`, `docs/leaderboard.json`, `docs/llms.txt`)
- **Live Upstream Eval-Harness Bug Fixes Caught by This Engine**:
  - [`EleutherAI/lm-evaluation-harness#4797`](https://github.com/EleutherAI/lm-evaluation-harness/pull/4797) — false-positive delimiter stripping (`1/23 == 12/3`) & unreachable `\fbox` in `math_grader.py`
  - [`SWE-bench/SWE-bench#737`](https://github.com/SWE-bench/SWE-bench/pull/737) — Z3-proven UNSAT Mocha branch overwriting `FAILED` with `PASSED` + unreachable RSpec `SKIPPED`
  - [`vibrantlabsai/ragas#3218`](https://github.com/vibrantlabsai/ragas/pull/3218) — `AnswerAccuracy` parser, NaN-asymmetric `average_scores`, and `DataCompyScore` `ZeroDivisionError`
  - [`braintrustdata/autoevals#308`](https://github.com/braintrustdata/autoevals/pull/308) — Python & TypeScript `ZeroDivisionError`/`NaN` parity in `Faithfulness`, `ContextRelevancy`, and `JSONDiff`
  - [`langchain-ai/openevals#356`](https://github.com/langchain-ai/openevals/pull/356) — `mypy` evaluator silently returning `True` on CLI errors, stderr failures, and Windows paths
  - [`withmartian/code-review-benchmark#83`](https://github.com/withmartian/code-review-benchmark/pull/83) — `_HIDDEN_TOOLS` desync causing `1.612x` recall inflation across all 3 LLM judges
  - [`evalplus/evalplus#350`](https://github.com/evalplus/evalplus/pull/350) + [`confident-ai/deepeval#4016`](https://github.com/confident-ai/deepeval/issues/4016) & [`traceloop/openllmetry#4815`](https://github.com/traceloop/openllmetry/issues/4815)
- **Self-Serve Express Audits (Creem LIVE & Base USDC)**: [`$49` SOTA/Paper Express Check (`<4h`)](https://www.creem.io/product/prod_3USAwQ06dTA7znGgLnb6Gm) · [`$79` Smart-Contract/ZK Invariant Scan (`<6h`)](https://www.creem.io/product/prod_5lugU5vgqYBELwXS04Cfa9) · [`$199` 24h Full Eval Repo Audit + Clean Fix PR](https://www.creem.io/product/prod_49QXH261tMQS0owc2GgB4d) — see [Epistemic Liquidation Clearing Desk](https://pjrpjr.github.io/epistemic-clearing-desk/).
- **Hosted Verification Byproduct (MCP / x402)**: `https://bazaar.fastmesh.dev` (`blood_ev_metamorphic_verifier_v1`)
