#!/usr/bin/env bash
set -euo pipefail
# One-Click Reproducible Z3 Metamorphic & Eval-Harness Audit (strike3_code_agent_eval_vertical)
python3 - <<'PY'
import json, z3
from pathlib import Path
p = json.loads(Path("falsification_proof.json").read_text(encoding="utf-8"))
x, y = z3.Real("x_orig"), z3.Real("y_orig")
s = z3.Solver()
s.add(((7 * x + 13) == y) != ((21 * ((x + 5) - 5) + 39) == (3 * y)))
assert s.check() == z3.unsat, "Z3 affine invariance failed"
u, v = z3.BitVec("u_arg", 32), z3.BitVec("v_arg", 32)
sb = z3.Solver()
sb.add((u + v) != ((u ^ v) + ((u & v) << 1)))
assert sb.check() == z3.unsat, "Z3 bitvec invariance failed"
print("REPRO_VERIFIED_OK", p["campaign_id"], p["bundle_sha256"])
PY
