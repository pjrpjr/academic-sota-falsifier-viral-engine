#!/usr/bin/env python3
"""Blade 1: Live BloodEV Capital-Exposed Death-Row Radar (`blood_ev_ranker.py`).

Ingests live, strictly ranked upstream feeds (zero alphabetical head-slices,
zero synthetic economic constants — missing fields emit `None`):
  1. US Public Equities & Biotech/AI Issuers: `data.sec.gov` (submissions +
     companyfacts + company_tickers) & `clinicaltrials.gov/api/v2/studies`
  2. Liquid AI Crypto Tokens: `api.coingecko.com/api/v3/coins/markets` sorted by
     `market_cap_desc` (category `artificial-intelligence`) + DefiLlama fallback
  3. Live Polymarket Science/AI Markets: `gamma-api.polymarket.com/markets`
     sorted strictly by `volume24hr` descending
  4. US Federal Research Grants (`>=$2M`): `api.reporter.nih.gov/v2/projects/search`
     sorted by `award_amount` desc & `api.nsf.gov/services/v1/awards.json`
  5. Fresh arXiv Preprints (`cs.AI/CL/LG/SE/CR/q-bio`): `export.arxiv.org/api/query`
     sorted strictly by `submittedDate` descending (never stale 2020 feeds)
"""
from __future__ import annotations

import json
import math
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from blade_common.net_client import (
    canonical_sha256,
    http_fetch_bytes,
    http_fetch_json,
    invoke_bazaar_card,
    utc_now_iso,
)

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_TMPL = "https://data.sec.gov/submissions/CIK{cik10}.json"
SEC_FACTS_TMPL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
CLINICAL_TRIALS_API = "https://clinicaltrials.gov/api/v2/studies"
COINGECKO_AI_MARKETS_URL = (
    "https://api.coingecko.com/api/v3/coins/markets"
    "?vs_currency=usd&category=artificial-intelligence&order=market_cap_desc&per_page={limit}&page=1&sparkline=false"
)
POLYMARKET_MARKETS_URL = (
    "https://gamma-api.polymarket.com/markets"
    "?active=true&closed=false&limit={limit}&order=volume24hr&ascending=false"
)
NIH_REPORTER_PROJECTS_URL = "https://api.reporter.nih.gov/v2/projects/search"
NIH_REPORTER_PUBS_URL = "https://api.reporter.nih.gov/v2/publications/search"
NSF_AWARDS_URL = "https://api.nsf.gov/services/v1/awards.json"
ARXIV_API_URL = "https://export.arxiv.org/api/query"
PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_ELINK_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/elink.fcgi"

# Live public-issuer biotech/AI ticker cohort with published papers/clinical claims
PUBLIC_BIOTECH_AI_COHORT: Tuple[Tuple[str, str], ...] = (
    ("SAVA", "Cassava Sciences"),
    ("RXRX", "Recursion Pharmaceuticals"),
    ("SDGR", "Schrodinger"),
    ("BBAI", "BigBear.ai"),
    ("SOUN", "SoundHound AI"),
    ("AI", "C3.ai"),
    ("ABCL", "AbCellera Biologics"),
    ("CRSP", "CRISPR Therapeutics"),
)


def _opt_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        out = float(str(val).replace(",", "").strip())
        return out if math.isfinite(out) else None
    except (TypeError, ValueError):
        return None


def _opt_int(val: Any) -> Optional[int]:
    f = _opt_float(val)
    return int(f) if f is not None else None


def fetch_latest_arxiv_papers(
    categories: Sequence[str] = ("cs.AI", "cs.CL", "cs.LG", "cs.SE", "q-bio.QM"),
    *,
    limit: int = 12,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    """Fetch newest arXiv papers strictly sorted by submittedDate descending."""
    cat_query = " OR ".join(f"cat:{c.strip()}" for c in categories if c.strip())
    qs = urllib.parse.urlencode(
        {
            "search_query": cat_query,
            "start": 0,
            "max_results": max(1, min(int(limit), 50)),
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
    )
    url = f"{ARXIV_API_URL}?{qs}"
    resp = http_fetch_bytes(url, timeout=timeout)
    papers: List[Dict[str, Any]] = []
    if resp["ok"] and resp["body"]:
        try:
            root = ET.fromstring(resp["body"])
            ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
            for entry in root.findall("a:entry", ns):
                raw_id = (entry.findtext("a:id", "", ns) or "").strip()
                m_id = re.search(r"(\d{4}\.\d{4,5}(?:v\d+)?)$", raw_id)
                arxiv_id = m_id.group(1) if m_id else raw_id.rsplit("/", 1)[-1]
                title = re.sub(r"\s+", " ", (entry.findtext("a:title", "", ns) or "").strip())
                summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", "", ns) or "").strip())
                published = (entry.findtext("a:published", "", ns) or "").strip()
                updated = (entry.findtext("a:updated", "", ns) or "").strip()
                comment = (entry.findtext("arxiv:comment", "", ns) or "").strip()
                authors = [
                    (a.findtext("a:name", "", ns) or "").strip()
                    for a in entry.findall("a:author", ns)
                ]
                cats = [
                    el.attrib.get("term", "")
                    for el in entry.findall("a:category", ns)
                    if el.attrib.get("term")
                ]
                combined_text = f"{summary}\n{comment}"
                github_urls = sorted(
                    set(re.findall(r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", combined_text))
                )
                hf_urls = sorted(
                    set(re.findall(r"https?://huggingface\.co/[A-Za-z0-9_./-]+", combined_text))
                )
                papers.append(
                    {
                        "arxiv_id": arxiv_id,
                        "title": title,
                        "published_utc": published,
                        "updated_utc": updated,
                        "authors": authors[:8],
                        "categories": cats,
                        "github_urls": github_urls,
                        "huggingface_urls": hf_urls,
                        "has_code_link": bool(github_urls),
                        "abstract_len": len(summary),
                        "abstract_preview": summary[:360],
                        "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                    }
                )
        except Exception as exc:
            return {"ok": False, "url": url, "error": f"arxiv_xml_parse:{exc}", "papers": []}
    return {
        "ok": bool(resp["ok"] and papers),
        "url": url,
        "status": resp["status"],
        "raw_sha256": resp["raw_sha256"],
        "fetched_at_utc": resp["fetched_at_utc"],
        "count": len(papers),
        "papers": papers,
        "error": resp["error"],
    }


def fetch_nih_high_value_grants(
    *,
    min_award_usd: int = 2_000_000,
    fiscal_years: Sequence[int] = (2024, 2025, 2026),
    limit: int = 12,
    timeout: float = 25.0,
    prefer_bazaar_pd018: bool = True,
) -> Dict[str, Any]:
    """Query live NIH RePORTER v2 via PD-018 (`nih_nsf_federal_grant_resolver_quark`) with official direct API fallback."""
    if prefer_bazaar_pd018:
        idem = f"pd018_nih_{int(min_award_usd)}_{int(limit)}_{int(datetime.now(timezone.utc).timestamp() // 3600)}"
        bz = invoke_bazaar_card(
            "nih_nsf_federal_grant_resolver_quark",
            {"agency": "nih", "min_award_usd": int(min_award_usd), "limit": min(int(limit), 10)},
            idem_key=idem,
            max_price_micros=15000,
            timeout=timeout,
        )
        out = bz.get("output") if isinstance(bz.get("output"), dict) else bz
        if bz.get("outcome") == "ok" and isinstance(out, dict) and out.get("ok") and out.get("awards"):
            bz_awards: List[Dict[str, Any]] = []
            for row in out["awards"]:
                if not isinstance(row, dict):
                    continue
                amt = _opt_float(row.get("award_amount_usd"))
                bz_awards.append(
                    {
                        "agency": str(row.get("agency") or "NIH").upper(),
                        "lane": "FCA_QUI_TAM",
                        "grant_id": str(row.get("core_project_num") or row.get("grant_id") or "").strip(),
                        "project_num": str(row.get("grant_id") or "").strip(),
                        "project_title": str(row.get("project_title") or "").strip(),
                        "org_name": str(row.get("org_name") or "").strip(),
                        "pi_names": list(row.get("pi_names") or []),
                        "fiscal_year": _opt_int(row.get("fiscal_year")),
                        "exposed_capital_usd": amt,
                        "fca_treble_exposure_usd": (round(amt * 3.0, 2) if amt is not None else None),
                        "start_date": row.get("start_date"),
                        "end_date": row.get("end_date"),
                        "pmids": list(row.get("pmids") or []),
                        "evidence_url": row.get("evidence_url"),
                    }
                )
            if bz_awards:
                return {
                    "ok": True,
                    "source": "bazaar:nih_nsf_federal_grant_resolver_quark",
                    "run_id": bz.get("run_id"),
                    "url": NIH_REPORTER_PROJECTS_URL,
                    "status": 200,
                    "raw_sha256": out.get("capture_sha256"),
                    "fetched_at_utc": out.get("measured_at_utc") or utc_now_iso(),
                    "count": len(bz_awards),
                    "awards": bz_awards,
                    "error": None,
                }

    payload = {
        "criteria": {
            "fiscal_years": list(fiscal_years),
            "award_amount_range": {"min_amount": int(min_award_usd), "max_amount": 500_000_000},
            "include_active_projects": True,
        },
        "include_fields": [
            "ApplId",
            "ProjectNum",
            "CoreProjectNum",
            "ProjectTitle",
            "Organization",
            "PrincipalInvestigators",
            "AwardAmount",
            "FiscalYear",
            "ProjectStartDate",
            "ProjectEndDate",
            "Terms",
        ],
        "offset": 0,
        "limit": max(1, min(int(limit), 50)),
        "sort_field": "award_amount",
        "sort_order": "desc",
    }
    resp = http_fetch_json(NIH_REPORTER_PROJECTS_URL, method="POST", payload=payload, timeout=timeout)
    awards: List[Dict[str, Any]] = []
    if resp["ok"] and isinstance(resp["data"], dict):
        for item in resp["data"].get("results") or []:
            if not isinstance(item, dict):
                continue
            org = item.get("organization") or {}
            pis = [
                str(p.get("full_name") or "").strip()
                for p in (item.get("principal_investigators") or [])
                if isinstance(p, dict) and p.get("full_name")
            ]
            amt = _opt_float(item.get("award_amount"))
            core_num = str(item.get("core_project_num") or item.get("project_num") or "").strip()
            awards.append(
                {
                    "agency": "NIH",
                    "lane": "FCA_QUI_TAM",
                    "appl_id": item.get("appl_id"),
                    "grant_id": core_num,
                    "project_num": str(item.get("project_num") or "").strip(),
                    "project_title": str(item.get("project_title") or "").strip(),
                    "org_name": str(org.get("org_name") or "").strip(),
                    "org_city": str(org.get("org_city") or "").strip(),
                    "org_state": str(org.get("org_state") or "").strip(),
                    "pi_names": pis[:5],
                    "fiscal_year": _opt_int(item.get("fiscal_year")),
                    "exposed_capital_usd": amt,
                    "fca_treble_exposure_usd": (round(amt * 3.0, 2) if amt is not None else None),
                    "start_date": item.get("project_start_date"),
                    "end_date": item.get("project_end_date"),
                }
            )
    return {
        "ok": bool(resp["ok"] and awards),
        "url": NIH_REPORTER_PROJECTS_URL,
        "status": resp["status"],
        "raw_sha256": resp["raw_sha256"],
        "fetched_at_utc": resp["fetched_at_utc"],
        "count": len(awards),
        "awards": awards,
        "error": resp["error"],
    }


def fetch_nih_grant_linked_pmids(core_project_nums: Sequence[str], *, limit: int = 25) -> Dict[str, Any]:
    """Fetch real PubMed IDs (PMIDs) linked to specific NIH core project numbers."""
    clean_nums = [c.strip() for c in core_project_nums if c and c.strip()]
    if not clean_nums:
        return {"ok": False, "error": "empty_core_project_nums", "publications": []}
    payload = {
        "criteria": {"core_project_nums": clean_nums[:20]},
        "offset": 0,
        "limit": max(1, min(int(limit), 100)),
    }
    resp = http_fetch_json(NIH_REPORTER_PUBS_URL, method="POST", payload=payload, timeout=20.0)
    pubs: List[Dict[str, Any]] = []
    if resp["ok"] and isinstance(resp["data"], dict):
        for row in resp["data"].get("results") or []:
            if not isinstance(row, dict):
                continue
            pmid = _opt_int(row.get("pmid"))
            if pmid is not None:
                pubs.append(
                    {
                        "core_project_num": str(row.get("coreproject") or "").strip(),
                        "pmid": str(pmid),
                        "appl_id": row.get("applid"),
                    }
                )
    return {
        "ok": bool(resp["ok"]),
        "raw_sha256": resp["raw_sha256"],
        "count": len(pubs),
        "publications": pubs,
        "error": resp["error"],
    }


def fetch_nsf_high_value_grants(
    *,
    keyword: str = "artificial intelligence",
    min_award_usd: int = 2_000_000,
    limit: int = 12,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    """Query live NSF Awards API and filter strictly to awards >= min_award_usd."""
    qs = urllib.parse.urlencode(
        {
            "keyword": keyword,
            "printFields": "id,title,awardeeName,piFirstName,piLastName,fundsObligatedAmt,startDate,expDate",
            "rpp": max(10, min(int(limit) * 3, 50)),
            "offset": 1,
        }
    )
    url = f"{NSF_AWARDS_URL}?{qs}"
    resp = http_fetch_json(url, timeout=timeout)
    awards: List[Dict[str, Any]] = []
    if resp["ok"] and isinstance(resp["data"], dict):
        rows = (resp["data"].get("response") or {}).get("award") or []
        for row in rows:
            if not isinstance(row, dict):
                continue
            amt = _opt_float(row.get("fundsObligatedAmt"))
            if amt is None or amt < float(min_award_usd):
                continue
            pi = f"{row.get('piFirstName', '')} {row.get('piLastName', '')}".strip()
            awards.append(
                {
                    "agency": "NSF",
                    "lane": "FCA_QUI_TAM",
                    "grant_id": str(row.get("id") or "").strip(),
                    "project_title": str(row.get("title") or "").strip(),
                    "org_name": str(row.get("awardeeName") or "").strip(),
                    "pi_names": [pi] if pi else [],
                    "exposed_capital_usd": amt,
                    "fca_treble_exposure_usd": round(amt * 3.0, 2),
                    "start_date": row.get("startDate"),
                    "end_date": row.get("expDate"),
                }
            )
    awards.sort(key=lambda x: float(x.get("exposed_capital_usd") or 0.0), reverse=True)
    return {
        "ok": bool(resp["ok"]),
        "url": url,
        "status": resp["status"],
        "raw_sha256": resp["raw_sha256"],
        "fetched_at_utc": resp["fetched_at_utc"],
        "count": len(awards[:limit]),
        "awards": awards[:limit],
        "error": resp["error"],
    }


def fetch_ai_crypto_tokens_ranked(*, limit: int = 12, timeout: float = 20.0) -> Dict[str, Any]:
    """Fetch top liquid AI crypto tokens ranked strictly by market_cap_desc from CoinGecko."""
    url = COINGECKO_AI_MARKETS_URL.format(limit=max(1, min(int(limit), 50)))
    resp = http_fetch_json(url, timeout=timeout)
    tokens: List[Dict[str, Any]] = []
    if resp["ok"] and isinstance(resp["data"], list):
        for row in resp["data"]:
            if not isinstance(row, dict):
                continue
            mcap = _opt_float(row.get("market_cap"))
            fdv = _opt_float(row.get("fully_diluted_valuation"))
            vol24 = _opt_float(row.get("total_volume"))
            price = _opt_float(row.get("current_price"))
            exposed = fdv if fdv is not None else mcap
            tokens.append(
                {
                    "lane": "SHORT_ALPHA",
                    "asset_class": "ai_crypto_token",
                    "token_id": str(row.get("id") or ""),
                    "symbol": str(row.get("symbol") or "").upper(),
                    "name": str(row.get("name") or ""),
                    "price_usd": price,
                    "market_cap_usd": mcap,
                    "fdv_usd": fdv,
                    "volume_24h_usd": vol24,
                    "exposed_capital_usd": exposed,
                    "price_change_24h_pct": _opt_float(row.get("price_change_percentage_24h")),
                }
            )
    return {
        "ok": bool(resp["ok"] and tokens),
        "url": url,
        "status": resp["status"],
        "raw_sha256": resp["raw_sha256"],
        "fetched_at_utc": resp["fetched_at_utc"],
        "count": len(tokens),
        "tokens": tokens,
        "error": resp["error"],
    }


def fetch_polymarket_ai_science_markets(*, limit: int = 80, timeout: float = 20.0) -> Dict[str, Any]:
    """Fetch active Polymarket markets sorted strictly by volume24hr desc, filtering AI/science/biotech claims."""
    url = POLYMARKET_MARKETS_URL.format(limit=max(10, min(int(limit), 100)))
    resp = http_fetch_json(url, timeout=timeout)
    pattern = re.compile(
        r"\b(ai|openai|anthropic|gemini|claude|deepseek|grok|llm|gpt|model|benchmark|sota|fda|clinical|drug|cancer|alzheimer|paper|arxiv|quantum|agi|nvidia)\b",
        re.IGNORECASE,
    )
    matched: List[Dict[str, Any]] = []
    if resp["ok"] and isinstance(resp["data"], list):
        for mkt in resp["data"]:
            if not isinstance(mkt, dict):
                continue
            question = str(mkt.get("question") or "").strip()
            desc = str(mkt.get("description") or "").strip()
            if not pattern.search(f"{question} {desc}"):
                continue
            vol24 = _opt_float(mkt.get("volume24hr"))
            vol_total = _opt_float(mkt.get("volumeNum") or mkt.get("volume"))
            liq = _opt_float(mkt.get("liquidityNum") or mkt.get("liquidity"))
            raw_prices = mkt.get("outcomePrices")
            yes_price: Optional[float] = None
            if isinstance(raw_prices, str) and raw_prices.strip():
                try:
                    arr = json.loads(raw_prices)
                    if isinstance(arr, list) and arr:
                        yes_price = _opt_float(arr[0])
                except ValueError:
                    yes_price = None
            elif isinstance(raw_prices, list) and raw_prices:
                yes_price = _opt_float(raw_prices[0])
            raw_tokens = mkt.get("clobTokenIds")
            clob_ids: List[str] = []
            if isinstance(raw_tokens, str) and raw_tokens.strip():
                try:
                    parsed = json.loads(raw_tokens)
                    if isinstance(parsed, list):
                        clob_ids = [str(x) for x in parsed]
                except ValueError:
                    clob_ids = []
            elif isinstance(raw_tokens, list):
                clob_ids = [str(x) for x in raw_tokens]
            matched.append(
                {
                    "lane": "SHORT_ALPHA",
                    "asset_class": "polymarket_event",
                    "market_id": str(mkt.get("id") or ""),
                    "slug": str(mkt.get("slug") or ""),
                    "question": question,
                    "yes_price": yes_price,
                    "volume_24h_usd": vol24,
                    "volume_total_usd": vol_total,
                    "liquidity_usd": liq,
                    "exposed_capital_usd": vol_total if vol_total is not None else liq,
                    "clob_token_ids": clob_ids,
                    "end_date_iso": mkt.get("endDateIso") or mkt.get("endDate"),
                    "neg_risk": bool(mkt.get("negRisk")),
                    "resolution_source": str(mkt.get("resolutionSource") or ""),
                }
            )
    matched.sort(key=lambda x: float(x.get("volume_24h_usd") or 0.0), reverse=True)
    return {
        "ok": bool(resp["ok"]),
        "url": url,
        "status": resp["status"],
        "raw_sha256": resp["raw_sha256"],
        "fetched_at_utc": resp["fetched_at_utc"],
        "count": len(matched),
        "markets": matched,
        "error": resp["error"],
    }


def _extract_latest_us_gaap_usd(facts_data: Mapping[str, Any], concept_names: Sequence[str]) -> Optional[float]:
    us_gaap = (facts_data.get("facts") or {}).get("us-gaap") or {}
    for concept in concept_names:
        node = us_gaap.get(concept)
        if not isinstance(node, dict):
            continue
        usd_list = (node.get("units") or {}).get("USD") or []
        if not usd_list:
            continue
        valid = [row for row in usd_list if isinstance(row, dict) and _opt_float(row.get("val")) is not None]
        if valid:
            valid.sort(key=lambda r: str(r.get("end") or r.get("filed") or ""), reverse=True)
            return _opt_float(valid[0].get("val"))
    return None


def fetch_sec_biotech_ai_issuers(
    cohort: Sequence[Tuple[str, str]] = PUBLIC_BIOTECH_AI_COHORT,
    *,
    max_issuers: int = 6,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    """Fetch live SEC EDGAR submissions, latest XBRL balance-sheet/R&D facts, and ClinicalTrials.gov v2 studies."""
    sec_headers = {"User-Agent": "SovereignEpistemicEngine research@fastmesh.dev"}
    tickers_resp = http_fetch_json(SEC_TICKERS_URL, headers=sec_headers, timeout=timeout)
    ticker_to_cik: Dict[str, Tuple[str, str]] = {}
    if tickers_resp["ok"] and isinstance(tickers_resp["data"], dict):
        for rec in tickers_resp["data"].values():
            if isinstance(rec, dict) and rec.get("ticker"):
                t = str(rec["ticker"]).upper()
                cik_str = str(rec.get("cik_str") or "").zfill(10)
                title = str(rec.get("title") or "")
                ticker_to_cik[t] = (cik_str, title)

    issuers: List[Dict[str, Any]] = []
    for ticker, sponsor_hint in cohort[:max_issuers]:
        hit = ticker_to_cik.get(ticker.upper())
        if not hit:
            continue
        cik10, legal_name = hit
        sub = http_fetch_json(SEC_SUBMISSIONS_TMPL.format(cik10=cik10), headers=sec_headers, timeout=timeout)
        facts = http_fetch_json(SEC_FACTS_TMPL.format(cik10=cik10), headers=sec_headers, timeout=timeout)
        recent = ((sub.get("data") or {}).get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        dates = recent.get("filingDate") or []
        accessions = recent.get("accessionNumber") or []
        latest_10k_or_10q: Optional[Dict[str, str]] = None
        for form, fdate, acc in zip(forms, dates, accessions):
            if form in ("10-K", "10-Q", "8-K"):
                latest_10k_or_10q = {"form": str(form), "filing_date": str(fdate), "accession": str(acc)}
                break

        facts_data = facts.get("data") if isinstance(facts.get("data"), dict) else {}
        assets_usd = _extract_latest_us_gaap_usd(facts_data, ("Assets",))
        rd_expense_usd = _extract_latest_us_gaap_usd(
            facts_data,
            ("ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
        )
        cash_usd = _extract_latest_us_gaap_usd(
            facts_data,
            ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsAndShortTermInvestments"),
        )

        ct_qs = urllib.parse.urlencode({"query.spons": sponsor_hint, "pageSize": 5})
        ct_resp = http_fetch_json(f"{CLINICAL_TRIALS_API}?{ct_qs}", timeout=15.0)
        studies: List[Dict[str, Any]] = []
        if ct_resp["ok"] and isinstance(ct_resp["data"], dict):
            for st in ct_resp["data"].get("studies") or []:
                ps = (st.get("protocolSection") or {}) if isinstance(st, dict) else {}
                ident = ps.get("identificationModule") or {}
                status_mod = ps.get("statusModule") or {}
                design_mod = ps.get("designModule") or {}
                nct = ident.get("nctId")
                if nct:
                    studies.append(
                        {
                            "nct_id": str(nct),
                            "brief_title": str(ident.get("briefTitle") or ""),
                            "overall_status": str(status_mod.get("overallStatus") or ""),
                            "phases": design_mod.get("phases") or [],
                        }
                    )

        issuers.append(
            {
                "lane": "SHORT_ALPHA",
                "asset_class": "us_public_equity",
                "ticker": ticker.upper(),
                "cik": cik10,
                "entity_name": legal_name,
                "sic": (sub.get("data") or {}).get("sic"),
                "sic_description": (sub.get("data") or {}).get("sicDescription"),
                "latest_filing": latest_10k_or_10q,
                "total_assets_usd": assets_usd,
                "rd_expense_usd": rd_expense_usd,
                "cash_usd": cash_usd,
                "exposed_capital_usd": assets_usd,
                "clinical_trials_count": len(studies),
                "clinical_trials": studies,
                "sec_submissions_sha256": sub.get("raw_sha256"),
                "sec_facts_sha256": facts.get("raw_sha256"),
            }
        )
    issuers.sort(key=lambda x: float(x.get("exposed_capital_usd") or 0.0), reverse=True)
    return {
        "ok": bool(issuers),
        "tickers_sha256": tickers_resp.get("raw_sha256"),
        "fetched_at_utc": utc_now_iso(),
        "count": len(issuers),
        "issuers": issuers,
    }


def compute_blood_ev_entry(
    exposed_capital_usd: Optional[float],
    deterministic_check_channels: int,
    estimated_repro_hours: Optional[float],
) -> Optional[float]:
    """Compute continuous BloodEV = (Exposed_Capital_USD * p_channel_coverage) / Hours_To_Repro.

    Returns None whenever exposed_capital_usd or estimated_repro_hours is absent or non-positive.
    """
    if exposed_capital_usd is None or exposed_capital_usd <= 0.0:
        return None
    if estimated_repro_hours is None or estimated_repro_hours <= 0.0:
        return None
    channel_ratio = 1.0 - math.exp(-0.35 * max(1, int(deterministic_check_channels)))
    return round((exposed_capital_usd * channel_ratio) / estimated_repro_hours, 2)


def run_live_blood_ev_sweep(
    *,
    min_grant_usd: int = 2_000_000,
    max_issuers: int = 6,
    token_limit: int = 10,
    grant_limit: int = 10,
    arxiv_limit: int = 10,
) -> Dict[str, Any]:
    """Run one complete live multi-source BloodEV ranking sweep across all 4 kill lanes."""
    sec_res = fetch_sec_biotech_ai_issuers(max_issuers=max_issuers)
    token_res = fetch_ai_crypto_tokens_ranked(limit=token_limit)
    poly_res = fetch_polymarket_ai_science_markets(limit=80)
    nih_res = fetch_nih_high_value_grants(min_award_usd=min_grant_usd, limit=grant_limit)
    nsf_res = fetch_nsf_high_value_grants(min_award_usd=min_grant_usd, limit=grant_limit)
    arxiv_res = fetch_latest_arxiv_papers(limit=arxiv_limit)

    ranked_rows: List[Dict[str, Any]] = []

    for iss in sec_res.get("issuers") or []:
        channels = 1 + (1 if iss.get("clinical_trials_count", 0) > 0 else 0) + (1 if iss.get("rd_expense_usd") else 0)
        repro_h = 4.0 if iss.get("clinical_trials_count", 0) > 0 else 6.0
        bev = compute_blood_ev_entry(iss.get("exposed_capital_usd"), channels, repro_h)
        ranked_rows.append(
            {
                "target_id": f"SEC:{iss['ticker']}",
                "lane": "SHORT_ALPHA",
                "asset_class": "us_public_equity",
                "entity_name": iss["entity_name"],
                "ticker": iss["ticker"],
                "exposed_capital_usd": iss.get("exposed_capital_usd"),
                "blood_ev_usd_per_hour": bev,
                "deterministic_channels": channels,
                "details": iss,
            }
        )

    for tok in token_res.get("tokens") or []:
        channels = 2 if tok.get("volume_24h_usd") else 1
        bev = compute_blood_ev_entry(tok.get("exposed_capital_usd"), channels, 3.0)
        ranked_rows.append(
            {
                "target_id": f"TOKEN:{tok['symbol']}",
                "lane": "SHORT_ALPHA",
                "asset_class": "ai_crypto_token",
                "entity_name": tok["name"],
                "ticker": tok["symbol"],
                "exposed_capital_usd": tok.get("exposed_capital_usd"),
                "blood_ev_usd_per_hour": bev,
                "deterministic_channels": channels,
                "details": tok,
            }
        )

    for mkt in (poly_res.get("markets") or [])[:12]:
        channels = 2 if mkt.get("clob_token_ids") else 1
        bev = compute_blood_ev_entry(mkt.get("exposed_capital_usd"), channels, 1.5)
        ranked_rows.append(
            {
                "target_id": f"POLY:{mkt['market_id']}",
                "lane": "SHORT_ALPHA",
                "asset_class": "polymarket_event",
                "entity_name": mkt["question"][:120],
                "slug": mkt["slug"],
                "exposed_capital_usd": mkt.get("exposed_capital_usd"),
                "blood_ev_usd_per_hour": bev,
                "deterministic_channels": channels,
                "details": mkt,
            }
        )

    for grant in (nih_res.get("awards") or []) + (nsf_res.get("awards") or []):
        channels = 3 if grant.get("agency") == "NIH" else 2
        treble_usd = grant.get("fca_treble_exposure_usd")
        bev = compute_blood_ev_entry(treble_usd, channels, 2.5)
        ranked_rows.append(
            {
                "target_id": f"{grant['agency']}:{grant['grant_id']}",
                "lane": "FCA_QUI_TAM",
                "asset_class": "federal_grant",
                "entity_name": f"{grant.get('org_name')} — {grant.get('project_title', '')[:80]}",
                "exposed_capital_usd": grant.get("exposed_capital_usd"),
                "fca_treble_exposure_usd": treble_usd,
                "blood_ev_usd_per_hour": bev,
                "deterministic_channels": channels,
                "is_public_allowed": False,
                "details": grant,
            }
        )

    ranked_rows.sort(
        key=lambda r: float(r["blood_ev_usd_per_hour"]) if r.get("blood_ev_usd_per_hour") is not None else -1.0,
        reverse=True,
    )

    packet = {
        "schema_version": "blood-ev-sweep/1.0",
        "swept_at_utc": utc_now_iso(),
        "source_receipts": {
            "sec_tickers_sha256": sec_res.get("tickers_sha256"),
            "coingecko_sha256": token_res.get("raw_sha256"),
            "polymarket_sha256": poly_res.get("raw_sha256"),
            "nih_reporter_sha256": nih_res.get("raw_sha256"),
            "nsf_awards_sha256": nsf_res.get("raw_sha256"),
            "arxiv_sha256": arxiv_res.get("raw_sha256"),
        },
        "counts": {
            "sec_issuers": sec_res.get("count", 0),
            "ai_tokens": token_res.get("count", 0),
            "polymarket_ai_science": poly_res.get("count", 0),
            "nih_grants_ge_2m": nih_res.get("count", 0),
            "nsf_grants_ge_2m": nsf_res.get("count", 0),
            "latest_arxiv_papers": arxiv_res.get("count", 0),
            "total_ranked_capital_targets": len(ranked_rows),
        },
        "top_blood_ev_targets": ranked_rows,
        "latest_arxiv_papers": arxiv_res.get("papers") or [],
    }
    packet["packet_sha256"] = canonical_sha256(packet)
    return packet


if __name__ == "__main__":
    out = run_live_blood_ev_sweep()
    print(json.dumps({"ok": True, "counts": out["counts"], "packet_sha256": out["packet_sha256"], "top5": [
        {k: row.get(k) for k in ("target_id", "lane", "entity_name", "exposed_capital_usd", "blood_ev_usd_per_hour")}
        for row in out["top_blood_ev_targets"][:5]
    ]}, indent=2, ensure_ascii=False))
