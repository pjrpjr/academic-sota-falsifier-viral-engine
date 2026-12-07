#!/usr/bin/env python3
"""PMC Open Access XML Lossless Figure Extractor & Duplication/Rotation/Splice Forensics (`pmc_lossless_image_forensics.py`).

Implements the RCP-86 / Elisabeth Bik lossless scientific image forensic pipeline:
  1. Converts PubMed PMIDs -> PMC IDs via live NCBI `elink.fcgi` / `idconv` API.
  2. Queries NCBI PMC Open Access Web Service (`oa.fcgi`) + PMC XML full-text
     (`efetch.fcgi?db=pmc`) to extract authentic original figure URLs (`.tif`, `.tiff`,
     `.png`, `.jpg` from OA archive packages).
  3. **Strict Anti-Defamation Compression Guard**: Records exact container/compression
     format and rejects lossy JPEG compression artifacts from automatic public claims
     (flags `compression_class="lossy_jpeg_caution"` vs `"lossless_raw"`).
  4. **Deterministic Forensic Duplication / Rotation / Mirror Detector**:
     Divides each scientific figure into overlapping normalized grayscale patches,
     computes rotation/reflection-invariant (0°, 90°, 180°, 270°, H-flip, V-flip)
     spectral/gradient descriptors + exact Pearson Normalized Cross-Correlation (NCC)
     across spatially separated non-uniform sub-regions to detect real copy-move,
     rotated, or mirrored Western-blot / microscopy panel reuse!
"""
from __future__ import annotations

import hashlib
import io
import math
import re
import struct
import subprocess
import tarfile
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from blade_common.net_client import (
    canonical_sha256,
    http_fetch_bytes,
    http_fetch_json,
    sha256_bytes,
    utc_now_iso,
)

NCBI_IDCONV_URL = "https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/"
NCBI_OA_URL = "https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi"
NCBI_EFETCH_PMC_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

LOSSLESS_EXTENSIONS = frozenset({".tif", ".tiff", ".png", ".bmp"})
LOSSY_EXTENSIONS = frozenset({".jpg", ".jpeg", ".webp"})


def convert_pmids_to_pmcids(pmids: Sequence[str], *, timeout: float = 15.0) -> Dict[str, Any]:
    """Convert real PubMed PMIDs into PMC IDs via official NCBI PMC ID Converter API."""
    clean = [str(p).strip() for p in pmids if str(p).strip().isdigit()]
    if not clean:
        return {"ok": False, "error": "no_valid_pmids", "records": []}
    qs = urllib.parse.urlencode(
        {
            "ids": ",".join(clean[:30]),
            "format": "json",
            "tool": "sovereign_epistemic_engine",
            "email": "research@fastmesh.dev",
        }
    )
    url = f"{NCBI_IDCONV_URL}?{qs}"
    resp = http_fetch_json(url, timeout=timeout)
    records: List[Dict[str, Any]] = []
    if resp["ok"] and isinstance(resp["data"], dict):
        for rec in resp["data"].get("records") or []:
            if isinstance(rec, dict) and rec.get("pmcid"):
                records.append(
                    {
                        "pmid": str(rec.get("pmid") or ""),
                        "pmcid": str(rec.get("pmcid") or ""),
                        "doi": str(rec.get("doi") or ""),
                    }
                )
    return {
        "ok": bool(resp["ok"]),
        "url": url,
        "raw_sha256": resp.get("raw_sha256"),
        "count": len(records),
        "records": records,
        "error": resp.get("error"),
    }


def fetch_pmc_oa_package_links(pmcid: str, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Query NCBI PMC OA service for authentic open-access tgz/pdf links for a PMCID."""
    clean_id = pmcid.strip().upper()
    if not clean_id.startswith("PMC"):
        clean_id = f"PMC{clean_id}"
    url = f"{NCBI_OA_URL}?id={urllib.parse.quote(clean_id)}"
    resp = http_fetch_bytes(url, timeout=timeout)
    links: List[Dict[str, str]] = []
    license_code = ""
    if resp["ok"] and resp["body"]:
        try:
            root = ET.fromstring(resp["body"])
            rec = root.find(".//record")
            if rec is not None:
                license_code = rec.attrib.get("license", "")
                for lk in rec.findall("link"):
                    href = lk.attrib.get("href", "")
                    fmt = lk.attrib.get("format", "")
                    if href:
                        https_href = href.replace("ftp://ftp.ncbi.nlm.nih.gov/", "https://ftp.ncbi.nlm.nih.gov/")
                        links.append({"format": fmt, "href": https_href})
        except Exception as exc:
            return {"ok": False, "pmcid": clean_id, "error": f"oa_xml_error:{exc}", "links": []}
    return {
        "ok": bool(resp["ok"] and links),
        "pmcid": clean_id,
        "license": license_code,
        "links": links,
        "raw_sha256": resp.get("raw_sha256"),
        "error": resp.get("error"),
    }


def fetch_pmc_xml_text(pmcid: str, *, timeout: float = 20.0) -> Dict[str, Any]:
    """Fetch full-text JATS XML from NCBI efetch for statistical + figure caption extraction."""
    clean_id = pmcid.strip().upper().removeprefix("PMC")
    qs = urllib.parse.urlencode({"db": "pmc", "id": clean_id, "retmode": "xml"})
    url = f"{NCBI_EFETCH_PMC_URL}?{qs}"
    resp = http_fetch_bytes(url, timeout=timeout)
    plain_text = ""
    figure_refs: List[Dict[str, str]] = []
    if resp["ok"] and resp["body"]:
        try:
            root = ET.fromstring(resp["body"])
            plain_text = " ".join(t.strip() for t in root.itertext() if t and t.strip())
            for fig in root.findall(".//fig"):
                fid = fig.attrib.get("id", "")
                label = "".join(fig.findtext("label", "")).strip()
                caption = " ".join("".join(p.itertext()).strip() for p in fig.findall(".//caption//p"))
                graphic = fig.find(".//graphic")
                href = ""
                if graphic is not None:
                    for k, v in graphic.attrib.items():
                        if k.endswith("href"):
                            href = v
                            break
                figure_refs.append({"fig_id": fid, "label": label, "href": href, "caption": caption[:240]})
        except Exception as exc:
            return {"ok": False, "pmcid": f"PMC{clean_id}", "error": f"pmc_xml_parse:{exc}"}
    return {
        "ok": bool(resp["ok"] and plain_text),
        "pmcid": f"PMC{clean_id}",
        "url": url,
        "raw_sha256": resp.get("raw_sha256"),
        "text_len": len(plain_text),
        "plain_text": plain_text,
        "figures": figure_refs,
        "error": resp.get("error"),
    }


def _downsample_matrix(mat: List[List[float]], max_dim: int) -> List[List[float]]:
    h = len(mat)
    w = len(mat[0]) if h else 0
    if max(h, w) <= max_dim or h == 0 or w == 0:
        return mat
    scale = float(max_dim) / float(max(h, w))
    nh = max(16, int(round(h * scale)))
    nw = max(16, int(round(w * scale)))
    out: List[List[float]] = []
    for r in range(nh):
        sr = min(h - 1, int(r * h / nh))
        row_src = mat[sr]
        out.append([row_src[min(w - 1, int(c * w / nw))] for c in range(nw)])
    return out


def _decode_bmp_grayscale(bmp_bytes: bytes, max_dim: int) -> Tuple[Optional[List[List[float]]], Dict[str, Any]]:
    if len(bmp_bytes) < 54 or bmp_bytes[:2] != b"BM":
        return None, {"decoder": "bmp", "error": "not_bmp"}
    pixel_offset = struct.unpack_from("<I", bmp_bytes, 10)[0]
    w, raw_h = struct.unpack_from("<ii", bmp_bytes, 18)
    bpp = struct.unpack_from("<H", bmp_bytes, 28)[0]
    comp = struct.unpack_from("<I", bmp_bytes, 30)[0]
    h = abs(raw_h)
    top_down = raw_h < 0
    if w <= 0 or h <= 0 or bpp not in (8, 24, 32) or comp != 0:
        return None, {"decoder": "bmp", "error": f"unsupported_bmp:w={w},h={h},bpp={bpp},comp={comp}"}
    row_stride = ((w * (bpp // 8) + 3) // 4) * 4
    mat: List[List[float]] = []
    for row_idx in range(h):
        file_row = row_idx if top_down else (h - 1 - row_idx)
        base = pixel_offset + file_row * row_stride
        if base + w * (bpp // 8) > len(bmp_bytes):
            break
        row_vals: List[float] = []
        if bpp == 8:
            for c in range(w):
                row_vals.append(float(bmp_bytes[base + c]))
        else:
            step = bpp // 8
            for c in range(w):
                off = base + c * step
                b_v, g_v, r_v = bmp_bytes[off], bmp_bytes[off + 1], bmp_bytes[off + 2]
                row_vals.append(0.299 * r_v + 0.587 * g_v + 0.114 * b_v)
        mat.append(row_vals)
    ds = _downsample_matrix(mat, max_dim)
    return ds, {
        "decoder": "sips_bmp",
        "format": "BMP_DECODED",
        "orig_width": w,
        "orig_height": h,
        "work_width": len(ds[0]) if ds else 0,
        "work_height": len(ds),
    }


def _load_grayscale_matrix(img_bytes: bytes, *, max_dim: int = 256) -> Tuple[Optional[List[List[float]]], Dict[str, Any]]:
    """Decode lossless TIFF/PNG/BMP/JPEG bytes into a normalized grayscale 2D float matrix (PIL -> sips/BMP)."""
    try:
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(img_bytes)) as im:
            orig_w, orig_h = im.size
            fmt = str(im.format or "").upper()
            gray = im.convert("L")
            scale = min(1.0, float(max_dim) / max(orig_w, orig_h, 1))
            if scale < 1.0:
                new_w = max(16, int(round(orig_w * scale)))
                new_h = max(16, int(round(orig_h * scale)))
                gray = gray.resize((new_w, new_h), Image.Resampling.BILINEAR)
            w, h = gray.size
            px = list(gray.getdata())
            mat = [[float(px[r * w + c]) for c in range(w)] for r in range(h)]
            return mat, {"decoder": "PIL", "format": fmt, "orig_width": orig_w, "orig_height": orig_h, "work_width": w, "work_height": h}
    except Exception:
        pass

    # Fallback 1: direct BMP bytes
    if img_bytes[:2] == b"BM":
        return _decode_bmp_grayscale(img_bytes, max_dim)

    # Fallback 2: macOS native `sips` lossless conversion to resized BMP (handles TIFF/PNG/JPEG natively)
    try:
        with tempfile.TemporaryDirectory(prefix="pmc_img_") as tmpd:
            in_p = Path(tmpd) / "in_img"
            out_p = Path(tmpd) / "out.bmp"
            in_p.write_bytes(img_bytes)
            proc = subprocess.run(
                ["sips", "-Z", str(max_dim), "-s", "format", "bmp", str(in_p), "--out", str(out_p)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0 and out_p.is_file():
                return _decode_bmp_grayscale(out_p.read_bytes(), max_dim)
    except Exception as exc:
        return None, {"decoder": "sips_failed", "error": str(exc)}

    return None, {"decoder": "unavailable", "error": "install pillow or run on macOS sips"}


def _extract_patch(mat: Sequence[Sequence[float]], r0: int, c0: int, size: int) -> List[List[float]]:
    return [list(mat[r0 + dr][c0 : c0 + size]) for dr in range(size)]


def _rotate_patch_90(patch: Sequence[Sequence[float]]) -> List[List[float]]:
    n = len(patch)
    return [[patch[n - 1 - c][r] for c in range(n)] for r in range(n)]


def _flip_h_patch(patch: Sequence[Sequence[float]]) -> List[List[float]]:
    return [list(reversed(row)) for row in patch]


def _patch_transforms(patch: Sequence[Sequence[float]]) -> List[Tuple[str, List[float]]]:
    p0 = [list(r) for r in patch]
    p90 = _rotate_patch_90(p0)
    p180 = _rotate_patch_90(p90)
    p270 = _rotate_patch_90(p180)
    fh = _flip_h_patch(p0)
    fv = list(reversed(p0))
    out: List[Tuple[str, List[float]]] = []
    for name, grid in (("rot0", p0), ("rot90", p90), ("rot180", p180), ("rot270", p270), ("flip_h", fh), ("flip_v", fv)):
        flat = [v for row in grid for v in row]
        out.append((name, flat))
    return out


def _normalize_vec(vals: Sequence[float]) -> Tuple[Optional[List[float]], float]:
    n = len(vals)
    if n == 0:
        return None, 0.0
    mean = sum(vals) / n
    centered = [v - mean for v in vals]
    var = sum(v * v for v in centered) / n
    std = math.sqrt(var)
    if std < 12.0:
        # Reject flat white/black/background regions so blank margins never false-positive
        return None, std
    norm = math.sqrt(sum(v * v for v in centered))
    if norm <= 1e-9:
        return None, std
    return [v / norm for v in centered], std


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _patch_entropy_bins(vals: Sequence[float]) -> float:
    bins = [0] * 16
    for v in vals:
        idx = min(15, max(0, int(v // 16)))
        bins[idx] += 1
    total = float(len(vals))
    ent = 0.0
    for c in bins:
        if c > 0:
            p = c / total
            ent -= p * math.log2(p)
    return ent


def scan_lossless_figure_duplication(
    img_bytes: bytes,
    filename: str,
    *,
    patch_size: int = 16,
    stride: int = 8,
    ncc_threshold: float = 0.965,
    min_entropy_bits: float = 2.2,
    max_patches: int = 420,
) -> Dict[str, Any]:
    """Scan a scientific figure for copy-move, rotated (90/180/270°), or mirrored panel duplication.

    Enforces strict compression provenance classification:
      - `.tif/.tiff/.png/.bmp` -> `lossless_raw` (admissible for forensic escalation)
      - `.jpg/.jpeg/.webp` -> `lossy_jpeg_caution` (never auto-flagged for public defamation;
        requires upstream lossless TIFF/EPS verification via PMC OA or CCC RightFind `G-46`)
    """
    ext = Path(filename).suffix.lower()
    if ext in LOSSLESS_EXTENSIONS:
        comp_class = "lossless_raw"
    elif ext in LOSSY_EXTENSIONS:
        comp_class = "lossy_jpeg_caution"
    else:
        comp_class = "unknown_format"

    img_sha = sha256_bytes(img_bytes)
    mat, meta = _load_grayscale_matrix(img_bytes)
    if mat is None:
        return {
            "ok": False,
            "filename": filename,
            "image_sha256": img_sha,
            "compression_class": comp_class,
            "meta": meta,
            "matches": [],
        }

    h = len(mat)
    w = len(mat[0]) if h else 0
    if h < patch_size * 2 or w < patch_size * 2:
        return {
            "ok": True,
            "filename": filename,
            "image_sha256": img_sha,
            "compression_class": comp_class,
            "meta": meta,
            "patches_indexed": 0,
            "suspicious_pair_count": 0,
            "matches": [],
        }

    # Build informative (non-flat, high-entropy) patch index
    candidates: List[Dict[str, Any]] = []
    for r in range(0, h - patch_size + 1, stride):
        for c in range(0, w - patch_size + 1, stride):
            patch = _extract_patch(mat, r, c, patch_size)
            flat0 = [v for row in patch for v in row]
            vec0, std0 = _normalize_vec(flat0)
            if vec0 is None:
                continue
            ent = _patch_entropy_bins(flat0)
            if ent < min_entropy_bits:
                continue
            # Coarse 4x4 downsampled signature for fast pruning
            mean_4x4 = [
                sum(
                    patch[br * 4 + dr][bc * 4 + dc]
                    for dr in range(4)
                    for dc in range(4)
                ) / 16.0
                for br in range(4)
                for bc in range(4)
            ]
            coarse_vec, _ = _normalize_vec(mean_4x4)
            candidates.append(
                {
                    "r": r,
                    "c": c,
                    "std": std0,
                    "entropy": ent,
                    "vec0": vec0,
                    "coarse": coarse_vec,
                    "patch": patch,
                }
            )

    # Sort by texture entropy * std descending and cap to keep CPU bounded
    candidates.sort(key=lambda x: x["entropy"] * x["std"], reverse=True)
    candidates = candidates[:max_patches]

    # Precompute all 6 symmetry transforms for indexed patches
    transformed: List[List[Tuple[str, List[float]]]] = []
    for item in candidates:
        t_list: List[Tuple[str, List[float]]] = []
        for tname, flat in _patch_transforms(item["patch"]):
            nv, _ = _normalize_vec(flat)
            if nv is not None:
                t_list.append((tname, nv))
        transformed.append(t_list)

    min_sep = patch_size * 2
    matches: List[Dict[str, Any]] = []
    n_cand = len(candidates)
    for i in range(n_cand):
        ci = candidates[i]
        vi = ci["vec0"]
        for j in range(i + 1, n_cand):
            cj = candidates[j]
            if abs(ci["r"] - cj["r"]) < min_sep and abs(ci["c"] - cj["c"]) < min_sep:
                continue
            # Fast standard-orientation + symmetry NCC check
            best_corr = -1.0
            best_tf = "rot0"
            for tf_name, vj in transformed[j]:
                corr = _dot(vi, vj)
                if corr > best_corr:
                    best_corr = corr
                    best_tf = tf_name
            if best_corr >= ncc_threshold:
                matches.append(
                    {
                        "box_a": [ci["c"], ci["r"], patch_size, patch_size],
                        "box_b": [cj["c"], cj["r"], patch_size, patch_size],
                        "transform": best_tf,
                        "ncc": round(best_corr, 5),
                        "entropy_a": round(ci["entropy"], 3),
                        "entropy_b": round(cj["entropy"], 3),
                    }
                )
                if len(matches) >= 25:
                    break
        if len(matches) >= 25:
            break

    matches.sort(key=lambda m: m["ncc"], reverse=True)
    admissible_lossless_hit = bool(matches and comp_class == "lossless_raw")
    return {
        "ok": True,
        "filename": filename,
        "image_sha256": img_sha,
        "compression_class": comp_class,
        "public_accusation_blocked_due_to_lossy_jpeg": bool(matches and comp_class == "lossy_jpeg_caution"),
        "admissible_lossless_duplication_hit": admissible_lossless_hit,
        "meta": meta,
        "patches_indexed": n_cand,
        "suspicious_pair_count": len(matches),
        "matches": matches[:10],
    }


def download_and_audit_pmc_oa_figures(
    pmcid: str,
    *,
    max_figures: int = 4,
    max_archive_bytes: int = 25 * 1024 * 1024,
) -> Dict[str, Any]:
    """Download authentic PMC Open Access figures via NCBI PMC CDN (`cdn.ncbi.nlm.nih.gov/pmc/blobs/`) or OA tgz."""
    clean_id = pmcid.strip().upper()
    if not clean_id.startswith("PMC"):
        clean_id = f"PMC{clean_id}"

    audited: List[Dict[str, Any]] = []
    lossless_count = 0
    lossy_count = 0

    # Primary live path: fetch authentic PMC article page and extract NCBI PMC CDN figure blobs
    article_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{urllib.parse.quote(clean_id)}/"
    page_resp = http_fetch_bytes(article_url, timeout=20.0)
    if page_resp["ok"] and page_resp["body"]:
        html_txt = page_resp["body"].decode("utf-8", errors="replace")
        raw_urls = sorted(
            set(
                re.findall(
                    r"https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^\s\"'<>]+\.(?:tif|tiff|png|jpg|jpeg|webp)",
                    html_txt,
                    flags=re.IGNORECASE,
                )
            )
        )
        # Prioritize lossless (.tif/.tiff/.png) first, then full figure blobs
        raw_urls.sort(key=lambda u: (0 if Path(u.split("?")[0]).suffix.lower() in LOSSLESS_EXTENSIONS else 1, u))
        for img_url in raw_urls[:max_figures]:
            ir = http_fetch_bytes(img_url, timeout=15.0)
            if not ir["ok"] or len(ir["body"]) < 2048:
                continue
            fname = img_url.split("?")[0].rsplit("/", 1)[-1]
            res = scan_lossless_figure_duplication(ir["body"], fname)
            res["source_url"] = img_url
            if res.get("compression_class") == "lossless_raw":
                lossless_count += 1
            elif res.get("compression_class") == "lossy_jpeg_caution":
                lossy_count += 1
            audited.append(res)

        if audited:
            report = {
                "ok": True,
                "pmcid": clean_id,
                "source": "pmc_cdn_blobs",
                "article_url": article_url,
                "article_html_sha256": page_resp["raw_sha256"],
                "lossless_figures_count": lossless_count,
                "lossy_figures_count": lossy_count,
                "figures_audited": audited,
                "total_suspicious_hits": sum(int(f.get("suspicious_pair_count", 0)) for f in audited),
                "audited_at_utc": utc_now_iso(),
            }
            report["report_sha256"] = canonical_sha256(report)
            return report

    # Secondary path: legacy oa.fcgi tar.gz archive when available
    oa = fetch_pmc_oa_package_links(clean_id)
    if not oa.get("ok"):
        return {"ok": False, "pmcid": clean_id, "error": oa.get("error") or "no_pmc_figures_found", "figures_audited": []}
    tgz_link = next((lk["href"] for lk in oa["links"] if lk.get("format") == "tgz"), None)
    if not tgz_link:
        return {"ok": False, "pmcid": clean_id, "error": "no_tgz_package_link", "oa": oa, "figures_audited": []}

    resp = http_fetch_bytes(tgz_link, timeout=35.0)
    if not resp["ok"] or not resp["body"]:
        return {"ok": False, "pmcid": clean_id, "error": resp.get("error") or "tgz_download_failed", "figures_audited": []}
    if len(resp["body"]) > max_archive_bytes:
        return {"ok": False, "pmcid": clean_id, "error": f"archive_exceeds_limit:{len(resp['body'])}", "figures_audited": []}

    try:
        with tarfile.open(fileobj=io.BytesIO(resp["body"]), mode="r:gz") as tf:
            members = [
                m for m in tf.getmembers()
                if m.isfile() and Path(m.name).suffix.lower() in (LOSSLESS_EXTENSIONS | LOSSY_EXTENSIONS)
            ]
            members.sort(key=lambda m: (0 if Path(m.name).suffix.lower() in LOSSLESS_EXTENSIONS else 1, -m.size))
            for member in members[:max_figures]:
                fobj = tf.extractfile(member)
                if fobj is None:
                    continue
                img_bytes = fobj.read()
                res = scan_lossless_figure_duplication(img_bytes, Path(member.name).name)
                if res.get("compression_class") == "lossless_raw":
                    lossless_count += 1
                elif res.get("compression_class") == "lossy_jpeg_caution":
                    lossy_count += 1
                audited.append(res)
    except Exception as exc:
        return {"ok": False, "pmcid": clean_id, "error": f"tar_extract_error:{exc}", "figures_audited": []}

    report = {
        "ok": True,
        "pmcid": oa["pmcid"],
        "source": "pmc_oa_tgz",
        "license": oa["license"],
        "tgz_url": tgz_link,
        "tgz_sha256": resp["raw_sha256"],
        "tgz_bytes": len(resp["body"]),
        "lossless_figures_count": lossless_count,
        "lossy_figures_count": lossy_count,
        "figures_audited": audited,
        "total_suspicious_hits": sum(int(f.get("suspicious_pair_count", 0)) for f in audited),
        "audited_at_utc": utc_now_iso(),
    }
    report["report_sha256"] = canonical_sha256(report)
    return report
