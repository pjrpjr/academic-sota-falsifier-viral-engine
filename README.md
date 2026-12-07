# Metamorphic SOTA Falsifier & C99 Eval Guard (`academic-sota-falsifier-viral-engine`)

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

## Quick Verification

```bash
# Run unit & metamorphic verification suite (0 ResourceWarnings)
python3 -W error::ResourceWarning -m unittest tests/test_four_blades.py -v

# Reproduce Z3 invariance proofs inside the published bundle
cd repro_bundles/code_agent_eval_strike3 && ./repro.sh
```

## Live Truth Leaderboard & Hosted Verification

- **Static Truth Leaderboard (`<50 KB`, zero CDN)**: `docs/index.html` & `docs/leaderboard.json` & `docs/llms.txt`
- **Hosted Verification Byproduct (MCP / x402)**: `https://bazaar.fastmesh.dev` (`blood_ev_metamorphic_verifier_v1`)
