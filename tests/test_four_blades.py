#!/usr/bin/env python3
"""Comprehensive unit & metamorphic verification suite for all 4 blades (`tests/test_four_blades.py`)."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from blade_guillotine.metamorphic_z3_twins import (
    mcnemar_exact_p_value,
    prove_affine_arithmetic_twin_z3,
    prove_bitvec_code_twin_z3,
    prove_integer_graph_relabeling_z3,
    synthesize_python_ast_metamorphic_twin,
)
from blade_guillotine.pmc_lossless_image_forensics import scan_lossless_figure_duplication
from blade_guillotine.stat_physics_forensics import (
    check_roofline_memory_bound,
    grim_test_exact,
    grimmer_sd_test_exact,
)
from blade_monetize.commit_reveal_delivery import assert_public_export_allowed
from blade_radar.blood_ev_ranker import compute_blood_ev_entry
from blade_transplant.olog_theorem_compiler import verify_functor_commutativity
from private_alpha_vault.fleet_accel_bridge import (
    gf_p_reduce_poly,
    shingle_jaccard_fast,
    solve_exact_rational_lp_max,
)


def _make_synthetic_bmp_with_cloned_textured_patch(w: int = 96, h: int = 64) -> bytes:
    """Create a 24-bit uncompressed BMP with a distinct high-entropy 20x20 patch cloned 48px away."""
    row_stride = ((w * 3 + 3) // 4) * 4
    img_size = row_stride * h
    file_size = 54 + img_size
    header = struct.pack(
        "<2sIHHI", b"BM", file_size, 0, 0, 54
    ) + struct.pack(
        "<IiiHHIIiiII", 40, w, -h, 1, 24, 0, img_size, 2835, 2835, 0, 0
    )
    buf = bytearray(img_size)
    # Fill distinct low-contrast background gradient
    for r in range(h):
        for c in range(w):
            v = (r * 2 + c) % 40 + 200
            off = r * row_stride + c * 3
            buf[off : off + 3] = bytes((v, v, v))
    # Paint textured 20x20 western-blot-like band pattern at (8, 8) and clone to (8, 56)
    for dr in range(20):
        for dc in range(20):
            val = ((dr * 37 + dc * 73 + (dr * dc * 11)) % 240) + 10
            for c0 in (8, 56):
                off = (8 + dr) * row_stride + (c0 + dc) * 3
                buf[off : off + 3] = bytes((val, val, val))
    return header + bytes(buf)


class TestFourBlades(unittest.TestCase):
    def test_grim_and_grimmer_exact_impossibility(self) -> None:
        # For N=12 integer items, 12 * 3.45 = 41.4 -> impossible! (41/12=3.4167, 42/12=3.50)
        imp = grim_test_exact("3.45", 12)
        self.assertTrue(imp["ok"])
        self.assertFalse(imp["consistent"])
        self.assertTrue(imp["impossible_under_integer_scale"])

        # For N=12, 42/12 = 3.50 -> possible!
        ok = grim_test_exact("3.50", 12)
        self.assertTrue(ok["consistent"])

        # GRIMMER parity/SD check
        g2 = grimmer_sd_test_exact("3.50", "1.00", 12)
        self.assertTrue(g2["ok"])

    def test_roofline_physics_bound(self) -> None:
        # 70B FP16 = 140 GB; H100 3350 GB/s -> max ~23.93 tok/s at batch=1; claiming 120 tok/s violates Roofline!
        res = check_roofline_memory_bound(
            model_active_params_billions=70.0,
            bytes_per_param=2.0,
            gpu_hbm_bandwidth_gb_s=3350.0,
            num_gpus=1,
            claimed_decode_tokens_per_sec=120.0,
            batch_size=1,
        )
        self.assertTrue(res["violates_roofline_physics"])
        self.assertLess(res["theoretical_ceiling_tok_s"], 25.0)

    def test_lossless_image_clone_detection_and_jpeg_guard(self) -> None:
        bmp = _make_synthetic_bmp_with_cloned_textured_patch()
        res_lossless = scan_lossless_figure_duplication(bmp, "fig1_blot.bmp", patch_size=16, stride=4)
        self.assertTrue(res_lossless["ok"])
        self.assertEqual(res_lossless["compression_class"], "lossless_raw")
        self.assertGreater(res_lossless["suspicious_pair_count"], 0)
        self.assertTrue(res_lossless["admissible_lossless_duplication_hit"])

        # Verify JPEG extension triggers anti-defamation compression guard
        res_jpeg = scan_lossless_figure_duplication(bmp, "fig1_blot.jpg", patch_size=16, stride=4)
        self.assertEqual(res_jpeg["compression_class"], "lossy_jpeg_caution")
        self.assertTrue(res_jpeg["public_accusation_blocked_due_to_lossy_jpeg"])
        self.assertFalse(res_jpeg["admissible_lossless_duplication_hit"])

    def test_symbolic_z3_metamorphic_proofs_and_mcnemar(self) -> None:
        aff = prove_affine_arithmetic_twin_z3(7, 13, 3, 5)
        self.assertTrue(aff["invariance_formally_proved"])
        bv = prove_bitvec_code_twin_z3(32)
        self.assertTrue(bv["invariance_formally_proved"])
        gr = prove_integer_graph_relabeling_z3([(0, 1), (1, 2)], {0: 5, 1: 9, 2: 12})
        self.assertTrue(gr["invariance_formally_proved"])
        ast_tw = synthesize_python_ast_metamorphic_twin("def add_one(x):\n    return x + 1\n")
        self.assertNotEqual(ast_tw["original_sha256"], ast_tw["twin_sha256"])
        mc = mcnemar_exact_p_value(20, 0)
        self.assertTrue(mc["statistically_falsified_p_lt_1e4"])

    def test_fca_public_export_barrier(self) -> None:
        with self.assertRaises(PermissionError):
            assert_public_export_allowed("FCA_QUI_TAM")
        assert_public_export_allowed("CATEGORY_KILL_AND_CAPTURE")

    def test_blood_ev_metamorphic_distinctness(self) -> None:
        self.assertIsNone(compute_blood_ev_entry(None, 2, 3.0))
        v1 = compute_blood_ev_entry(10_000_000.0, 2, 2.0)
        v2 = compute_blood_ev_entry(25_000_000.0, 2, 2.0)
        self.assertIsNotNone(v1)
        self.assertIsNotNone(v2)
        self.assertNotEqual(v1, v2)

    def test_olog_functor_commutativity(self) -> None:
        c = verify_functor_commutativity(
            f_src=lambda x: x + 2,
            g_src=lambda y: y * 3,
            F_obj_a=lambda x: x * 10,
            F_obj_b=lambda y: y * 10,
            F_obj_c=lambda z: z * 10,
            F_f=lambda a: a + 20,
            F_g=lambda b: b * 3,
            test_inputs=[1, 5, -3, 12],
        )
        self.assertTrue(c["ok"])

    def test_blade4_native_c99_kernels_exact(self) -> None:
        st, x, opt = solve_exact_rational_lp_max(
            [Fraction(3), Fraction(5)],
            [[Fraction(1), Fraction(0)], [Fraction(0), Fraction(2)], [Fraction(3), Fraction(2)]],
            [Fraction(4), Fraction(12), Fraction(18)],
        )
        self.assertEqual(st, "optimal")
        self.assertEqual(opt, Fraction(36))
        rank, rref = gf_p_reduce_poly([[1, 2, 3], [2, 4, 7]], prime=257)
        self.assertEqual(rank, 2)
        self.assertEqual(rref[0][0], 1)
        idx, sim, inter, hits = shingle_jaccard_fast(
            "alpha beta gamma delta",
            ["one two three four", "alpha beta gamma delta"],
            k=3,
            threshold=0.5,
        )
        self.assertEqual(idx, 1)
        self.assertAlmostEqual(sim, 1.0, places=6)
        self.assertEqual(hits, 1)


if __name__ == "__main__":
    unittest.main()
