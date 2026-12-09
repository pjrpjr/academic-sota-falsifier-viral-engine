import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestEpistemicVerifyMCP(unittest.TestCase):
    def _rpc(self, payloads):
        raw = "\n".join(json.dumps(p) for p in payloads) + "\n"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "epistemic_verify_mcp.py")],
            input=raw,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def test_initialize_list_and_all_5_tools(self):
        reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                "name": "verify_grim_grimmer",
                "arguments": {"reported_mean": "3.45", "sample_size": 23},
            }},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
                "name": "verify_hbm_roofline",
                "arguments": {"model_active_params_billions": 70, "bytes_per_param": 2.0, "gpu_hbm_bandwidth_gb_s": 3350, "num_gpus": 1, "claimed_decode_tokens_per_sec": 45},
            }},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
                "name": "verify_mcnemar_exact",
                "arguments": {"orig_pass_twin_fail": 18, "orig_fail_twin_pass": 0},
            }},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {
                "name": "scan_python_eval_ast",
                "arguments": {"python_source": "import random\ndef grade(x):\n    random.seed(42)\n    try:\n        return eval(x)\n    except Exception:\n        pass\n"},
            }},
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {
                "name": "audit_paper_text_stats",
                "arguments": {"paper_text": "Across n = 23 participants the score was 3.45 +/- 1.12."},
            }},
        ]
        resps = {r["id"]: r for r in self._rpc(reqs)}
        self.assertEqual(resps[1]["result"]["serverInfo"]["name"], "epistemic-verify-mcp")
        self.assertEqual(len(resps[2]["result"]["tools"]), 5)

        r3 = json.loads(resps[3]["result"]["content"][0]["text"])
        self.assertFalse(r3["consistent"])

        r4 = json.loads(resps[4]["result"]["content"][0]["text"])
        self.assertTrue(r4["violates_roofline_physics"])
        self.assertAlmostEqual(r4["theoretical_ceiling_tok_s"], 23.9286, places=2)

        r5 = json.loads(resps[5]["result"]["content"][0]["text"])
        self.assertTrue(r5["statistically_falsified_p_lt_1e4"])

        r6 = json.loads(resps[6]["result"]["content"][0]["text"])
        self.assertGreaterEqual(r6["total_defects"], 3)
        self.assertIn("GLOBAL_RNG_SEED_MUTATION_IN_EVAL", r6["defects_by_class"])

        r7 = json.loads(resps[7]["result"]["content"][0]["text"])
        self.assertTrue(r7["ok"])


if __name__ == "__main__":
    unittest.main()
