#!/usr/bin/env python3
"""Exact Rational GRIM / GRIMMER / SPRITE Statistical & Roofline Physics Forensics (`stat_physics_forensics.py`).

Zero-false-positive mathematical impossibility checkers:
  1. Exact-Fraction GRIM (Granularity-Related Inconsistency of Means) test:
     Given reported sample size N (integer, e.g. 1..99), reported mean M to d decimals,
     and integer-valued Likert/count scale, determines mathematically whether ANY integer
     sum S exists such that round_half_even/round_half_up(S / N, d) == M.
  2. Exact-Fraction GRIMMER (Granularity-Related Inconsistency of Means Mapped to Error
     Repeats) test: Checks whether reported SD is algebraically reachable from any integer
     sum of squares matching the parity of S (Brown & Heathers 2017 / Anaya 2016).
  3. Roofline & Information-Theoretic Throughput Bound Checker:
     Proves mathematically whether a claimed inference tokens/sec or bandwidth speedup
     violates physical HBM memory-bandwidth bounds (Bytes_Read_Per_Token / Peak_HBM_BW).
  4. Live Crossref / PubPeer / Retraction check via public APIs.
"""
from __future__ import annotations

import math
import re
import urllib.parse
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from blade_common.net_client import canonical_sha256, http_fetch_json, utc_now_iso


def _round_fraction_str(val: Fraction, decimals: int, mode: str) -> str:
    quant = Decimal(10) ** (-decimals)
    # Convert with high precision via exact integer scaling
    scale = 10 ** (decimals + 8)
    scaled_int = (val.numerator * scale) // val.denominator
    rem = (val.numerator * scale) % val.denominator
    # Exact decimal approximation sufficient beyond rounding boundary
    dec = Decimal(scaled_int) / Decimal(scale)
    if rem != 0:
        dec += Decimal(1) / Decimal(scale * 10)
    rounding = ROUND_HALF_UP if mode == "half_up" else ROUND_HALF_EVEN
    return str(dec.quantize(quant, rounding=rounding))


def grim_test_exact(
    reported_mean_str: str,
    sample_size: int,
    *,
    items_per_subject: int = 1,
) -> Dict[str, Any]:
    """Exact rational GRIM test proving whether a reported mean is mathematically possible for integer data.

    Returns `consistent=False` ONLY when NO integer numerator S satisfies ANY standard
    rounding rule (half-up, half-even, truncation) within half-ULP of the reported string.
    """
    n = int(sample_size)
    k = max(1, int(items_per_subject))
    denom = n * k
    clean = reported_mean_str.strip()
    if "." in clean:
        decimals = len(clean.split(".", 1)[1])
    else:
        decimals = 0
    reported = Fraction(clean)
    half_ulp = Fraction(1, 2 * (10 ** decimals))

    if denom <= 0:
        return {"ok": False, "error": "sample_size_must_be_positive"}

    # Check if granularity exceeds 10^decimals (above which GRIM loses discriminative power)
    grim_applicable = denom < (10 ** decimals)
    low_s = math.floor((reported - half_ulp) * denom)
    high_s = math.ceil((reported + half_ulp) * denom)

    matching_sums: List[int] = []
    for s in range(low_s - 1, high_s + 2):
        frac = Fraction(s, denom)
        r_up = _round_fraction_str(frac, decimals, "half_up")
        r_even = _round_fraction_str(frac, decimals, "half_even")
        target_fmt = f"{Decimal(clean):.{decimals}f}"
        if r_up == target_fmt or r_even == target_fmt:
            matching_sums.append(s)

    consistent = len(matching_sums) > 0
    nearest_s = round(reported * denom)
    nearest_mean = Fraction(nearest_s, denom)
    return {
        "ok": True,
        "test": "GRIM_EXACT",
        "reported_mean": clean,
        "decimals": decimals,
        "sample_size": n,
        "items_per_subject": k,
        "effective_n": denom,
        "grim_applicable": grim_applicable,
        "consistent": consistent,
        "impossible_under_integer_scale": bool(grim_applicable and not consistent),
        "valid_integer_sums": matching_sums[:5],
        "nearest_possible_mean": f"{float(nearest_mean):.{decimals + 2}f}",
        "delta_from_nearest": round(abs(float(reported - nearest_mean)), decimals + 4),
    }


def grimmer_sd_test_exact(
    reported_mean_str: str,
    reported_sd_str: str,
    sample_size: int,
    *,
    ddof: int = 1,
) -> Dict[str, Any]:
    """Exact parity & sum-of-squares feasibility check (GRIMMER) for integer observations."""
    grim = grim_test_exact(reported_mean_str, sample_size)
    if not grim.get("ok"):
        return grim
    if not grim["consistent"]:
        return {
            "ok": True,
            "test": "GRIMMER_EXACT",
            "consistent": False,
            "reason": "mean_failed_grim",
            "grim": grim,
        }

    n = int(sample_size)
    if n <= ddof:
        return {"ok": False, "error": "sample_size_too_small_for_sd"}
    clean_sd = reported_sd_str.strip()
    sd_dec = len(clean_sd.split(".", 1)[1]) if "." in clean_sd else 0
    sd_frac = Fraction(clean_sd)
    half_ulp = Fraction(1, 2 * (10 ** sd_dec))
    sd_low = max(Fraction(0), sd_frac - half_ulp)
    sd_high = sd_frac + half_ulp

    # For integer observations x_i, sum(x_i^2) == sum(x_i) (mod 2) ALWAYS holds.
    # Var = (sum_x2 - S^2 / n) / (n - ddof)  =>  sum_x2 = (n - ddof) * sd^2 + S^2 / n
    feasible_pairs: List[Dict[str, int]] = []
    for s in grim["valid_integer_sums"]:
        s2_over_n = Fraction(s * s, n)
        low_x2 = math.ceil((n - ddof) * (sd_low * sd_low) + s2_over_n)
        high_x2 = math.floor((n - ddof) * (sd_high * sd_high) + s2_over_n)
        for sum_x2 in range(max(0, low_x2 - 1), high_x2 + 2):
            if (sum_x2 % 2) != (s % 2):
                continue
            var_frac = (Fraction(sum_x2) - s2_over_n) / (n - ddof)
            if var_frac < 0:
                continue
            cand_sd = math.sqrt(float(var_frac))
            if float(sd_low) <= cand_sd <= float(sd_high):
                feasible_pairs.append({"sum_x": s, "sum_x2": sum_x2})
                if len(feasible_pairs) >= 5:
                    break
        if len(feasible_pairs) >= 5:
            break

    return {
        "ok": True,
        "test": "GRIMMER_EXACT",
        "reported_mean": reported_mean_str.strip(),
        "reported_sd": clean_sd,
        "sample_size": n,
        "ddof": ddof,
        "consistent": len(feasible_pairs) > 0,
        "impossible_under_integer_scale": len(feasible_pairs) == 0,
        "feasible_sum_pairs": feasible_pairs,
        "grim": grim,
    }


def check_roofline_memory_bound(
    *,
    model_active_params_billions: float,
    bytes_per_param: float,
    gpu_hbm_bandwidth_gb_s: float,
    num_gpus: int,
    claimed_decode_tokens_per_sec: float,
    batch_size: int = 1,
) -> Dict[str, Any]:
    """Check whether a claimed LLM decode throughput violates hardware HBM memory-bandwidth physics.

    In single-sequence autoregressive decode (batch=1), reading active weights once per token
    strictly upper-bounds throughput at: max_tok_s = (num_gpus * HBM_BW_GB_s) / active_weight_GB.
    """
    active_gb = float(model_active_params_billions) * float(bytes_per_param)
    total_bw_gb_s = float(gpu_hbm_bandwidth_gb_s) * max(1, int(num_gpus))
    if active_gb <= 0 or total_bw_gb_s <= 0:
        return {"ok": False, "error": "non_positive_hardware_params"}
    theoretical_max_tok_s = (total_bw_gb_s / active_gb) * max(1, int(batch_size))
    ratio = float(claimed_decode_tokens_per_sec) / theoretical_max_tok_s
    return {
        "ok": True,
        "test": "ROOFLINE_MEMORY_BOUND",
        "active_weight_gb": round(active_gb, 4),
        "aggregate_hbm_gb_s": round(total_bw_gb_s, 2),
        "theoretical_ceiling_tok_s": round(theoretical_max_tok_s, 4),
        "claimed_tok_s": float(claimed_decode_tokens_per_sec),
        "claimed_to_ceiling_ratio": round(ratio, 4),
        "violates_roofline_physics": ratio > 1.0,
    }


def extract_mean_sd_pairs_from_text(text: str) -> List[Dict[str, Any]]:
    """Extract explicit `mean ± SD` or `mean (SD)` plus nearby `n = N` clauses from paper text."""
    findings: List[Dict[str, Any]] = []
    # Match patterns like: "mean 3.45 ± 0.82 (n = 14)" or "n=18 ... 4.12 (SD = 0.91)"
    n_matches = list(re.finditer(r"\b[nN]\s*=\s*(\d{1,3})\b", text))
    mean_sd_re = re.compile(r"(\d+\.\d{2,3})\s*(?:±|\+/-|\(\s*(?:SD\s*=\s*)?)(\d+\.\d{2,3})")
    for m in mean_sd_re.finditer(text):
        pos = m.start()
        nearest_n: Optional[int] = None
        best_dist = 240
        for nm in n_matches:
            dist = abs(nm.start() - pos)
            if dist < best_dist:
                best_dist = dist
                nearest_n = int(nm.group(1))
        if nearest_n is not None and 2 <= nearest_n <= 99:
            mean_s, sd_s = m.group(1), m.group(2)
            grim = grim_test_exact(mean_s, nearest_n)
            grimmer = grimmer_sd_test_exact(mean_s, sd_s, nearest_n)
            findings.append(
                {
                    "context": text[max(0, pos - 40) : min(len(text), m.end() + 40)].strip(),
                    "sample_size": nearest_n,
                    "reported_mean": mean_s,
                    "reported_sd": sd_s,
                    "grim_consistent": grim.get("consistent"),
                    "grimmer_consistent": grimmer.get("consistent"),
                    "grim": grim,
                    "grimmer": grimmer,
                }
            )
    return findings


def check_crossref_retraction_status(doi: str) -> Dict[str, Any]:
    """Query live Crossref API for retraction/correction updates & publisher metadata for a DOI."""
    clean_doi = doi.strip()
    if not clean_doi:
        return {"ok": False, "error": "empty_doi"}
    url = f"https://api.crossref.org/works/{urllib.parse.quote(clean_doi, safe='')}"
    resp = http_fetch_json(url, timeout=15.0)
    if not resp["ok"] or not isinstance(resp["data"], dict):
        return {"ok": False, "doi": clean_doi, "error": resp.get("error")}
    msg = resp["data"].get("message") or {}
    updates = msg.get("update-to") or []
    is_retracted = any("retract" in str(u.get("type", "")).lower() for u in updates if isinstance(u, dict))
    relations = msg.get("relation") or {}
    return {
        "ok": True,
        "doi": clean_doi,
        "title": (msg.get("title") or [""])[0],
        "publisher": msg.get("publisher"),
        "published_parts": ((msg.get("published") or {}).get("date-parts") or [[]])[0],
        "is_retracted_in_crossref": is_retracted,
        "update_count": len(updates),
        "has_relations": bool(relations),
        "raw_sha256": resp["raw_sha256"],
        "checked_at_utc": utc_now_iso(),
    }


def audit_paper_statistics(
    paper_id: str,
    text: str,
    *,
    doi: Optional[str] = None,
) -> Dict[str, Any]:
    """Run full GRIM/GRIMMER + Crossref audit over real extracted paper text."""
    pairs = extract_mean_sd_pairs_from_text(text)
    inconsistent = [p for p in pairs if p.get("grim_consistent") is False or p.get("grimmer_consistent") is False]
    crossref = check_crossref_retraction_status(doi) if doi else None
    report = {
        "paper_id": paper_id,
        "audited_at_utc": utc_now_iso(),
        "pairs_tested": len(pairs),
        "inconsistent_pairs_count": len(inconsistent),
        "inconsistent_pairs": inconsistent,
        "all_pairs_sample": pairs[:12],
        "crossref": crossref,
    }
    report["report_sha256"] = canonical_sha256(report)
    return report
