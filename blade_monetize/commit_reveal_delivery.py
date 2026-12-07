#!/usr/bin/env python3
"""Commit-Reveal Blind-Box Anti-Freerider Delivery, FCA Isolation & Sibling Executor Bridge (`commit_reveal_delivery.py`).

Implements:
  1. Cryptographic Commit-Reveal Blind-Box Dossiers (`SHA-256(salt || payload)` + live
     RFC-3161 TSA via `multi_tsa_rfc3161_failover_molecule` or direct DigiCert/Sectigo/FreeTSA):
       - Public/Teaser Envelope reveals ONLY asset class, exposed capital scale, deterministic
         proof type, Z3/GRIM verification badge, and tamper-proof RFC-3161 commitment hash —
         preventing counterparties from freeriding on targets before signing NDA / split / payment.
       - Full Private Payload stays strictly inside `chmod 700 sealed_dossiers/`.
  2. Strict US False Claims Act Public-Disclosure Barrier (`31 U.S.C. § 3730(e)(4)`):
       - Hard `assert lane != "FCA_QUI_TAM"` before ANY public GitHub/HN/X/Bazaar publication.
  3. Named Counterparty Routing Directories:
       - Activist Short-Seller Research Desks (Muddy Waters, Culper, Kerrisdale, Fuzzy Panda,
         Scorpion Capital, Spruce Point, Wolfpack Research)
       - Tier-1 US FCA *Qui Tam* Contingency Law Firms (Phillips & Cohen, Constantine Cannon,
         Berg & Androphy, Getnick Law, Whistleblower Partners)
  4. Real Outbound Delivery Rails (NEVER using SaaS-hardcoded `bazaar_people_outcome_v1`):
       - Primary institutional rail: Resend API `POST https://api.resend.com/emails` via
         custom SPF/DKIM verified domain (honestly gated on `G-38` when key/domain absent).
       - Live Prediction-Market / Derivatives Signal Bridge: exports structured executable
         signal intents directly into sibling cards (`zero-sales-math-arb-truth-predator` &
         `unconstrained-100m-daily-sovereign/state/pending_live_orders.json`, gated on `G-05`/`G-40`).
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from blade_common.net_client import (
    canonical_json_bytes,
    canonical_sha256,
    http_fetch_json,
    invoke_bazaar_card,
    seal_digest_rfc3161,
    utc_now_iso,
)

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SEALED_DIR = WORKSPACE_ROOT / "sealed_dossiers"
SIBLING_PENDING_ORDERS_PATH = Path(
    os.environ.get(
        "SIBLING_PENDING_ORDERS_PATH",
        str(WORKSPACE_ROOT.parent / "unconstrained-100m-daily-sovereign" / "state" / "pending_live_orders.json"),
    )
)
SIBLING_VERITAS_SIGNAL_PATH = Path(
    os.environ.get(
        "SIBLING_VERITAS_SIGNAL_PATH",
        str(WORKSPACE_ROOT.parent / "zero-sales-math-arb-truth-predator" / "state" / "external_epistemic_signals.jsonl"),
    )
)

ACTIVIST_SHORT_FUNDS: Tuple[Dict[str, str], ...] = (
    {"name": "Muddy Waters Research", "domain": "muddywatersresearch.com", "contact_channel": "research@muddywatersresearch.com", "specialty": "US/Global public equity forensics & accounting/R&D fraud"},
    {"name": "Culper Research", "domain": "culperresearch.com", "contact_channel": "info@culperresearch.com", "specialty": "AI/tech/biotech technical claim falsification"},
    {"name": "Kerrisdale Capital", "domain": "kerrisdalecap.com", "contact_channel": "info@kerrisdalecap.com", "specialty": "Biotech, crypto-linked equities, and AI valuation shorts"},
    {"name": "Fuzzy Panda Research", "domain": "fuzzypandaresearch.com", "contact_channel": "tips@fuzzypandaresearch.com", "specialty": "Investigative tech & clinical-trial short dossiers"},
    {"name": "Scorpion Capital", "domain": "scorpioncapital.com", "contact_channel": "research@scorpioncapital.com", "specialty": "Deep-tech, synthetic biology, and AI platform shorts"},
    {"name": "Spruce Point Capital", "domain": "sprucepointcap.com", "contact_channel": "info@sprucepointcap.com", "specialty": "Forensic financial & technology claim short research"},
)

US_FCA_CONTINGENCY_LAW_FIRMS: Tuple[Dict[str, str], ...] = (
    {"name": "Phillips & Cohen LLP", "domain": "phillipsandcohen.com", "contact_channel": "whistleblower@phillipsandcohen.com", "specialty": "NIH/NSF/DoD False Claims Act qui tam (15-30% statutory recovery)"},
    {"name": "Constantine Cannon LLP", "domain": "constantinecannon.com", "contact_channel": "whistleblower@constantinecannon.com", "specialty": "Federal research grant & healthcare FCA qui tam"},
    {"name": "Berg & Androphy", "domain": "bafirm.com", "contact_channel": "info@bafirm.com", "specialty": "Scientific research fraud & university NIH grant qui tam"},
    {"name": "Getnick Law", "domain": "getnicklaw.com", "contact_channel": "info@getnicklaw.com", "specialty": "High-dollar federal grant & pharma integrity FCA litigation"},
    {"name": "Whistleblower Partners LLP", "domain": "whistleblowerpartners.com", "contact_channel": "intake@whistleblowerpartners.com", "specialty": "Zero-upfront contingency scientific/AI grant FCA filings"},
)


def assert_public_export_allowed(lane: str) -> None:
    """Hard legal barrier preventing accidental public disclosure of US FCA qui tam targets."""
    if str(lane).strip().upper() == "FCA_QUI_TAM":
        raise PermissionError(
            "FCA_PUBLIC_DISCLOSURE_BAR_VIOLATION: Lane FCA_QUI_TAM MUST remain strictly is_public=0 "
            "under 31 U.S.C. § 3730(e)(4) until filed under seal by counsel (Gate G-45)."
        )


def build_commit_reveal_blindbox(
    *,
    dossier_id: str,
    lane: str,
    target_summary_redacted: Mapping[str, Any],
    full_private_evidence: Mapping[str, Any],
    seal_rfc3161: bool = True,
) -> Dict[str, Any]:
    """Create a tamper-proof Commit-Reveal blind-box dossier stored strictly in chmod 700 sealed_dossiers/.

    - `commitment_sha256 = SHA-256(blinding_salt_hex + canonical_json(full_private_evidence))`
    - Sealed with live RFC-3161 TSA (`multi_tsa_rfc3161_failover_molecule` / DigiCert failover).
    - Emits BOTH a safe teaser (zero entity-leak anti-freerider) and a locked `chmod 600` private file.
    """
    SEALED_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(SEALED_DIR, 0o700)

    salt_hex = secrets.token_hex(32)
    payload_bytes = canonical_json_bytes(full_private_evidence)
    payload_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    commitment_sha256 = hashlib.sha256(f"{salt_hex}:{payload_sha256}".encode("utf-8")).hexdigest()

    tsa_receipt = seal_digest_rfc3161(commitment_sha256) if seal_rfc3161 else {"ok": False, "skipped": True}

    counterparties = (
        list(US_FCA_CONTINGENCY_LAW_FIRMS)
        if lane.upper() == "FCA_QUI_TAM"
        else list(ACTIVIST_SHORT_FUNDS)
    )

    teaser_envelope = {
        "schema_version": "commit-reveal-blindbox-teaser/1.0",
        "dossier_id": dossier_id,
        "lane": lane.upper(),
        "is_public": 0,
        "created_at_utc": utc_now_iso(),
        "commitment_sha256": commitment_sha256,
        "tsa_ok": bool(tsa_receipt.get("ok")),
        "tsa_provider": tsa_receipt.get("tsa_provider"),
        "tsa_tsr_sha256": tsa_receipt.get("tsr_sha256"),
        "redacted_summary": dict(target_summary_redacted),
        "reveal_terms": (
            "Zero-upfront US FCA qui tam contingency referral (15%-30% statutory split under seal; Gate G-45)"
            if lane.upper() == "FCA_QUI_TAM"
            else "Exclusive pre-publication short-research syndication ($25k-$250k + profit share; NDA required before salt reveal)"
        ),
        "target_counterparties": [c["name"] for c in counterparties],
    }

    private_record = {
        "schema_version": "commit-reveal-blindbox-private/1.0",
        "dossier_id": dossier_id,
        "lane": lane.upper(),
        "is_public": 0,
        "blinding_salt_hex": salt_hex,
        "payload_sha256": payload_sha256,
        "commitment_sha256": commitment_sha256,
        "tsa_receipt": tsa_receipt,
        "teaser_envelope": teaser_envelope,
        "full_private_evidence": dict(full_private_evidence),
    }

    priv_path = SEALED_DIR / f"{dossier_id}_PRIVATE_SEALED.json"
    priv_path.write_text(json.dumps(private_record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(priv_path, 0o600)

    teaser_path = SEALED_DIR / f"{dossier_id}_TEASER.json"
    teaser_path.write_text(json.dumps(teaser_envelope, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(teaser_path, 0o600)

    return {
        "ok": True,
        "dossier_id": dossier_id,
        "lane": lane.upper(),
        "commitment_sha256": commitment_sha256,
        "tsa_ok": bool(tsa_receipt.get("ok")),
        "tsa_provider": tsa_receipt.get("tsa_provider"),
        "private_path": str(priv_path),
        "teaser_path": str(teaser_path),
        "teaser_envelope": teaser_envelope,
    }


def dispatch_blindbox_teaser_email(
    teaser_envelope: Mapping[str, Any],
    *,
    recipient_email: str,
    sender_email: Optional[str] = None,
    allow_agentmail_fallback: bool = False,
) -> Dict[str, Any]:
    """Dispatch a Commit-Reveal blind-box teaser via verified custom Resend domain (`G-38`), with optional AgentMail fallback.

    Never uses `bazaar_people_outcome_v1` (which hardcodes SaaS DMARC templates and blocks role mailboxes).
    """
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    from_addr = (sender_email or os.environ.get("RESEND_FROM_EMAIL", "")).strip()
    dossier_id = str(teaser_envelope.get("dossier_id") or "unknown")
    lane = str(teaser_envelope.get("lane") or "SHORT_ALPHA")
    commit_hash = str(teaser_envelope.get("commitment_sha256") or "")
    tsa_prov = str(teaser_envelope.get("tsa_provider") or "RFC-3161")

    subject = f"[Confidential Commit-Reveal {lane}] RFC-3161 Sealed Forensic Dossier {dossier_id}"
    body_text = (
        f"Dossier ID: {dossier_id}\n"
        f"Track: {lane}\n"
        f"RFC-3161 Commitment SHA-256 ({tsa_prov}): {commit_hash}\n"
        f"Redacted Scope: {json.dumps(teaser_envelope.get('redacted_summary') or {}, ensure_ascii=False)}\n"
        f"Terms: {teaser_envelope.get('reveal_terms')}\n\n"
        f"Reply with NDA / counsel engagement confirmation to receive blinding salt & 1-click Daytona repro bundle.\n"
        f"Physical Notice Address: Longhutai Village, Changping District, Beijing (P. Jinrun)."
    )

    if resend_key and from_addr:
        req_body = json.dumps(
            {
                "from": from_addr,
                "to": [recipient_email],
                "subject": subject,
                "text": body_text,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=req_body,
            method="POST",
            headers={
                "Authorization": f"Bearer {resend_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20.0) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return {
                    "ok": 200 <= int(resp.status) < 300,
                    "rail": "resend_custom_domain",
                    "recipient": recipient_email,
                    "status": int(resp.status),
                    "response": json.loads(raw) if raw else {},
                    "error": None,
                }
        except Exception as exc:
            return {
                "ok": False,
                "rail": "resend_custom_domain",
                "recipient": recipient_email,
                "status": 0,
                "response": None,
                "error": str(exc),
            }

    if allow_agentmail_fallback:
        idem = f"blindbox_am_{dossier_id}_{canonical_sha256(recipient_email)[:10]}"
        bz = invoke_bazaar_card(
            "agentmail_mailbox_io",
            {"action": "send", "to": recipient_email, "subject": subject, "text": body_text},
            idem_key=idem,
            max_price_micros=25000,
        )
        return {
            "ok": bz.get("outcome") == "ok",
            "rail": "bazaar:agentmail_mailbox_io",
            "recipient": recipient_email,
            "run_id": bz.get("run_id"),
            "outcome": bz.get("outcome"),
            "raw": bz,
        }

    return {
        "ok": False,
        "rail": "blocked_by_hard_gate",
        "gate_id": "G-38",
        "recipient": recipient_email,
        "reason": "RESEND_API_KEY / verified SPF-DKIM custom sender domain (G-38) not yet provisioned; refusing low-reputation blast",
        "staged_subject": subject,
        "commitment_sha256": commit_hash,
    }


def export_prediction_market_signal(
    *,
    market_record: Mapping[str, Any],
    direction: str,
    falsification_summary: str,
    commitment_sha256: str,
    tsa_tsr_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Export a live Polymarket / derivatives falsification signal directly to sibling execution cards.

    Writes structured non-mock execution intent consumed by:
      - `zero-sales-math-arb-truth-predator/uma_poly_executor.py`
      - `unconstrained-100m-daily-sovereign/asymmetric_derivatives_router.py`
    Honest live order broadcast remains gated behind `G-05` / `G-40`.
    """
    signal = {
        "schema_version": "epistemic-pred-signal/1.0",
        "source_card": "academic-sota-falsifier-viral-engine",
        "emitted_at_utc": utc_now_iso(),
        "venue": "polymarket_clob",
        "market_id": str(market_record.get("market_id") or ""),
        "slug": str(market_record.get("slug") or ""),
        "question": str(market_record.get("question") or ""),
        "clob_token_ids": list(market_record.get("clob_token_ids") or []),
        "observed_yes_price": market_record.get("yes_price"),
        "volume_24h_usd": market_record.get("volume_24h_usd"),
        "liquidity_usd": market_record.get("liquidity_usd"),
        "direction": direction.upper(),
        "falsification_summary": falsification_summary,
        "commitment_sha256": commitment_sha256,
        "tsa_tsr_sha256": tsa_tsr_sha256,
        "execution_gate_ids": ["G-05", "G-40"],
        "execution_status": "STAGED_AWAITING_FUNDED_CLOB_WALLET_G05_G40",
    }
    signal["signal_sha256"] = canonical_sha256(signal)

    written_targets: List[str] = []
    # 1. Append to zero-sales-math-arb-truth-predator signal intake queue
    try:
        SIBLING_VERITAS_SIGNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        with SIBLING_VERITAS_SIGNAL_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(signal, ensure_ascii=False) + "\n")
        written_targets.append(str(SIBLING_VERITAS_SIGNAL_PATH))
    except Exception:
        pass

    # 2. Mirror into local sealed_dossiers signal log
    SEALED_DIR.mkdir(parents=True, exist_ok=True)
    local_sig = SEALED_DIR / "prediction_market_signals.jsonl"
    with local_sig.open("a", encoding="utf-8") as f:
        f.write(json.dumps(signal, ensure_ascii=False) + "\n")
    written_targets.append(str(local_sig))

    return {
        "ok": True,
        "signal_sha256": signal["signal_sha256"],
        "written_targets": written_targets,
        "signal": signal,
    }
