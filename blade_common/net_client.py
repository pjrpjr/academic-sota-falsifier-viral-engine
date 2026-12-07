"""Shared pure-stdlib HTTP, canonical hashing, and live RFC-3161 TSA sealing client."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

DEFAULT_USER_AGENT = "SovereignEpistemicEngine/1.0 (contact: research@fastmesh.dev)"
BAZAAR_STORE_URL = os.environ.get("BAZAAR_STORE_URL", "https://bazaar.fastmesh.dev")
BAZAAR_BUYER_KEY_PATH = Path(os.environ.get("BAZAAR_BUYER_KEY_PATH", str(Path.home() / ".causal-store-v2" / "buyer_key")))

TSA_ENDPOINTS: Tuple[Tuple[str, str], ...] = (
    ("digicert", "http://timestamp.digicert.com"),
    ("sectigo", "http://timestamp.sectigo.com"),
    ("freetsa", "https://freetsa.org/tsr"),
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(obj)).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _build_opener() -> urllib.request.OpenerDirector:
    proxy_url = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    if proxy_url:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    return urllib.request.build_opener()


def http_fetch_bytes(
    url: str,
    *,
    method: str = "GET",
    body: Optional[bytes] = None,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    """Perform a live HTTP(S) call returning exact status, raw bytes, SHA-256 receipt, and timing."""
    req_headers: Dict[str, str] = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "*/*",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, method=method.upper(), headers=req_headers)
    t0 = time.monotonic()
    opener = _build_opener()
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
            return {
                "ok": 200 <= int(resp.status) < 300,
                "status": int(resp.status),
                "url": resp.geturl(),
                "content_type": resp.headers.get("Content-Type", ""),
                "body": raw,
                "raw_sha256": sha256_bytes(raw),
                "byte_len": len(raw),
                "elapsed_ms": elapsed_ms,
                "fetched_at_utc": utc_now_iso(),
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read(65536)
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
        return {
            "ok": False,
            "status": int(exc.code),
            "url": url,
            "content_type": exc.headers.get("Content-Type", "") if exc.headers else "",
            "body": raw,
            "raw_sha256": sha256_bytes(raw),
            "byte_len": len(raw),
            "elapsed_ms": elapsed_ms,
            "fetched_at_utc": utc_now_iso(),
            "error": f"HTTP {exc.code}: {raw[:300].decode('utf-8', errors='replace')}",
        }
    except Exception as exc:
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
        return {
            "ok": False,
            "status": 0,
            "url": url,
            "content_type": "",
            "body": b"",
            "raw_sha256": "",
            "byte_len": 0,
            "elapsed_ms": elapsed_ms,
            "fetched_at_utc": utc_now_iso(),
            "error": str(exc),
        }


def http_fetch_json(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[Any] = None,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    """Perform a live HTTP(S) JSON request and parse response strictly."""
    req_headers: Dict[str, str] = {"Accept": "application/json"}
    body: Optional[bytes] = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    res = http_fetch_bytes(url, method=method, body=body, headers=req_headers, timeout=timeout)
    data = None
    parse_err = None
    if res["body"]:
        try:
            data = json.loads(res["body"].decode("utf-8", errors="replace"))
        except Exception as exc:
            parse_err = f"json_decode_error:{exc}"
    return {
        "ok": bool(res["ok"] and parse_err is None),
        "status": res["status"],
        "url": res["url"],
        "data": data,
        "raw_sha256": res["raw_sha256"],
        "byte_len": res["byte_len"],
        "elapsed_ms": res["elapsed_ms"],
        "fetched_at_utc": res["fetched_at_utc"],
        "error": res["error"] or parse_err,
    }


def _read_buyer_key() -> str:
    env_key = os.environ.get("BAZAAR_BUYER_KEY", "").strip()
    if env_key:
        return env_key
    if BAZAAR_BUYER_KEY_PATH.is_file():
        lines = BAZAAR_BUYER_KEY_PATH.read_text(encoding="utf-8").strip().splitlines()
        return lines[0].strip() if lines else ""
    return ""


def invoke_bazaar_card(
    card_id: str,
    inputs: Mapping[str, Any],
    *,
    idem_key: str,
    max_price_micros: int = 50000,
    timeout: float = 55.0,
) -> Dict[str, Any]:
    """Invoke a live Causal Bazaar node over HTTPS using the configured buyer key."""
    key = _read_buyer_key()
    if not key:
        return {"ok": False, "card_id": card_id, "error": "missing_bazaar_buyer_key"}
    url = f"{BAZAAR_STORE_URL.rstrip('/')}/use/{urllib.parse.quote(card_id)}"
    payload = {
        "inputs": dict(inputs),
        "idem_key": idem_key,
        "max_price_micros": int(max_price_micros),
    }
    resp = http_fetch_json(
        url,
        method="POST",
        payload=payload,
        headers={
            "Authorization": f"Bearer {key}",
            "Idempotency-Key": idem_key,
        },
        timeout=timeout,
    )
    if not resp["ok"] or not isinstance(resp["data"], dict):
        return {
            "ok": False,
            "card_id": card_id,
            "status": resp["status"],
            "error": resp["error"] or "invalid_bazaar_response",
            "raw": resp["data"],
        }
    return resp["data"]


def _issue_direct_rfc3161_openssl(digest_hex: str, timeout: float = 12.0) -> Dict[str, Any]:
    """Directly build an ASN.1 TimeStampReq via openssl and submit to DigiCert/Sectigo/FreeTSA."""
    clean_hex = digest_hex.strip().lower()
    if len(clean_hex) != 64:
        return {"ok": False, "error": "invalid_sha256_hex"}
    with tempfile.TemporaryDirectory(prefix="rfc3161_") as tmpdir:
        tsq_path = Path(tmpdir) / "req.tsq"
        cmd = [
            "openssl",
            "ts",
            "-query",
            "-digest",
            clean_hex,
            "-sha256",
            "-cert",
            "-no_nonce",
            "-out",
            str(tsq_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if proc.returncode != 0 or not tsq_path.is_file():
            return {"ok": False, "error": f"openssl_ts_query_failed:{proc.stderr.strip()}"}
        tsq_bytes = tsq_path.read_bytes()
        attempts: List[Dict[str, Any]] = []
        for provider, url in TSA_ENDPOINTS:
            resp = http_fetch_bytes(
                url,
                method="POST",
                body=tsq_bytes,
                headers={"Content-Type": "application/timestamp-query"},
                timeout=timeout,
            )
            if resp["ok"] and len(resp["body"]) >= 128:
                tsr_path = Path(tmpdir) / f"{provider}.tsr"
                tsr_path.write_bytes(resp["body"])
                txt = subprocess.run(
                    ["openssl", "ts", "-reply", "-in", str(tsr_path), "-text"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                reply_text = txt.stdout if txt.returncode == 0 else ""
                if "Status: Granted" in reply_text:
                    return {
                        "ok": True,
                        "source": "direct_rfc3161_tsa",
                        "tsa_provider": provider,
                        "tsa_url": url,
                        "pki_status": "granted",
                        "digest_sha256": clean_hex,
                        "tsr_sha256": sha256_bytes(resp["body"]),
                        "tsr_base64": base64.b64encode(resp["body"]).decode("ascii"),
                        "reply_preview": reply_text[:600],
                        "sealed_at_utc": utc_now_iso(),
                    }
            attempts.append({"provider": provider, "status": resp["status"], "error": resp["error"]})
        return {"ok": False, "error": "all_direct_tsas_failed", "attempts": attempts}


def seal_digest_rfc3161(digest_hex: str, *, prefer_bazaar: bool = True) -> Dict[str, Any]:
    """Seal a 64-hex SHA-256 digest with RFC-3161 timestamp via PD-003 Bazaar molecule or direct TSA failover."""
    clean_hex = digest_hex.strip().lower()
    if prefer_bazaar:
        idem = f"pd003_seal_{clean_hex[:16]}_{int(time.time() // 300)}"
        bz = invoke_bazaar_card(
            "multi_tsa_rfc3161_failover_molecule",
            {
                "sha256": clean_hex,
                "mode": "issue",
                "include_tsr_base64": True,
                "tsa_order": ["digicert", "sectigo", "freetsa"],
            },
            idem_key=idem,
            max_price_micros=20000,
        )
        out = bz.get("output") if isinstance(bz.get("output"), dict) else bz
        if bz.get("outcome") == "ok" and isinstance(out, dict) and out.get("ok") and out.get("tsr_sha256"):
            return {
                "ok": True,
                "source": "bazaar:multi_tsa_rfc3161_failover_molecule",
                "run_id": bz.get("run_id"),
                "tsa_provider": out.get("tsa_provider"),
                "tsa_url": out.get("tsa_url"),
                "pki_status": out.get("pki_status"),
                "gen_time_utc": out.get("gen_time_utc"),
                "digest_sha256": clean_hex,
                "tsr_sha256": out.get("tsr_sha256"),
                "tsr_base64": out.get("tsr_base64"),
                "sealed_at_utc": utc_now_iso(),
            }
    return _issue_direct_rfc3161_openssl(clean_hex)
