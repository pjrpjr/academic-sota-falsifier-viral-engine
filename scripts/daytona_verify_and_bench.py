#!/usr/bin/env python3
"""Daytona `omega-foundry-fullstack-v2` Cloud Repro & Native Linux x86_64 C99/Z3 Verifier (`daytona_verify_and_bench.py`).

Obeys omega-cloud-foundry safety invariants:
  - Streams verification payload over stdin (`bash -s`, never >128KB argv).
  - Enforces `auto_stop_min <= 10` and ALWAYS calls `daytona_delete` in `finally`.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
DAYTONA_SPAWN_PATH = Path(
    os.environ.get("DAYTONA_SPAWN_PATH", str(WORKSPACE_ROOT.parents[1] / "daytona-spawn.py"))
)


def _load_daytona():
    spec = importlib.util.spec_from_file_location("daytona_spawn_mod", str(DAYTONA_SPAWN_PATH))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_daytona_linux_verification() -> Dict[str, Any]:
    ds = _load_daytona()
    sandbox_id = None
    t0 = time.monotonic()
    try:
        spawn_res = ds.api_call(
            "POST",
            "/api/sandbox",
            {
                "snapshot": "omega-foundry-fullstack-v2",
                "target": "us",
                "autoStopInterval": 8,
                "networkBlockAll": True,
            },
            timeout=90,
        )
        if not spawn_res.get("ok"):
            return {"ok": False, "stage": "spawn", "error": spawn_res}
        data = spawn_res.get("data") or {}
        sandbox_id = data.get("id")
        if not sandbox_id:
            return {"ok": False, "stage": "spawn_no_id", "raw": spawn_res}

        # Wait for started state
        for _ in range(30):
            st = ds.api_call("GET", f"/api/sandbox/{sandbox_id}", timeout=30)
            sdata = st.get("data") or {}
            if str(sdata.get("state") or "").lower() == "started":
                break
            time.sleep(2)

        # Stream Z3 + C99 CPython C-API Linux x86_64 verification inside air-gapped Daytona sandbox
        verify_script = r"""
set -euo pipefail
export PATH="/opt/omega_venv/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
python3 - <<'PY'
import hashlib, json, subprocess, sysconfig, tempfile, time, z3
from pathlib import Path

# 1. Verify symbolic Z3 metamorphic proofs on Linux x86_64
x, y = z3.Real("x_orig"), z3.Real("y_orig")
s = z3.Solver()
s.add(((7 * x + 13) == y) != ((21 * ((x + 5) - 5) + 39) == (3 * y)))
assert s.check() == z3.unsat
u, v = z3.BitVec("u_arg", 32), z3.BitVec("v_arg", 32)
sb = z3.Solver()
sb.add((u + v) != ((u ^ v) + ((u & v) << 1)))
assert sb.check() == z3.unsat

# 2. Verify gcc -O3 -std=c99 CPython C-API build & execution on Linux x86_64
c_src = r'''
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>
static PyObject* py_sum_sq(PyObject* self, PyObject* args) {
    long long n = 0;
    if (!PyArg_ParseTuple(args, "L", &n)) return NULL;
    __int128 acc = 0;
    for (long long i = 1; i <= n; i++) acc += (__int128)i * (__int128)i;
    return PyLong_FromLongLong((long long)acc);
}
static PyMethodDef M[] = {{"sum_sq", py_sum_sq, METH_VARARGS, ""}, {NULL, NULL, 0, NULL}};
static struct PyModuleDef D = {PyModuleDef_HEAD_INIT, "daytona_c99_probe", "", -1, M};
PyMODINIT_FUNC PyInit_daytona_c99_probe(void) { return PyModule_Create(&D); }
'''
with tempfile.TemporaryDirectory() as td:
    cp = Path(td) / "probe.c"
    so = Path(td) / ("daytona_c99_probe" + (sysconfig.get_config_var("EXT_SUFFIX") or ".so"))
    cp.write_text(c_src, encoding="utf-8")
    inc = sysconfig.get_path("include")
    subprocess.run(["gcc", "-O3", "-std=c99", "-shared", "-fPIC", f"-I{inc}", str(cp), "-o", str(so), "-lm"], check=True)
    import importlib.util
    sp = importlib.util.spec_from_file_location("daytona_c99_probe", str(so))
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    assert mod.sum_sq(100) == 338350
    so_sha = hashlib.sha256(so.read_bytes()).hexdigest()
print(json.dumps({"ok": True, "z3_version": z3.get_version_string(), "linux_c99_so_sha256": so_sha, "airgapped": True}))
PY
"""
        exec_res = ds.remote_exec(sandbox_id, verify_script, timeout=90)
        return {
            "ok": bool(exec_res.get("ok") and int(exec_res.get("exit_code", 1)) == 0),
            "sandbox_id": sandbox_id,
            "elapsed_s": round(time.monotonic() - t0, 2),
            "exec": exec_res,
        }
    finally:
        if sandbox_id:
            try:
                ds.api_call("DELETE", f"/api/sandbox/{sandbox_id}", timeout=30)
            except Exception:
                pass


if __name__ == "__main__":
    print(json.dumps(run_daytona_linux_verification(), indent=2, ensure_ascii=False))
