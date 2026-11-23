"""S00-04 — chạy get_mask.jsx qua launcher Swift (`open -W -n ABSLauncher.app`) để kiểm quyền Automation."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_env
import s00_02_get_mask as g

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "tools" / "s00_04_out" / "ABSLauncher.app"


def via_launcher(jsx: Path, params: Path, out: Path, timeout_s: int) -> dict:
    out.unlink(missing_ok=True)
    subprocess.run(["open", "-W", "-n", str(APP), "--args", str(out), str(g.RUNNER), str(jsx),
                    str(params), str(timeout_s)], check=True, timeout=timeout_s + 30)
    return json.loads(out.read_text("utf-8"))


def main() -> int:
    src = Path(sys.argv[1])
    work = ROOT / "tools" / "s00_04_out" / "job"
    work.mkdir(parents=True, exist_ok=True)
    sha0 = probe_env.compute_sha256(src)
    norm = work / f"{src.stem}_norm.tif"
    w, h = g.normalize_jpeg_to_tiff16(src, norm)
    outm = work / f"{src.stem}_mask.tif"
    outm.unlink(missing_ok=True)
    params = g.make_params("mask", norm, outm, work / "status.json", expected_w=w, expected_h=h)
    pf = work / "params.json"
    pf.write_text(json.dumps(params, ensure_ascii=False), "utf-8")
    (work / "status.json").unlink(missing_ok=True)
    t0 = time.perf_counter()
    res = via_launcher(g.GET_MASK, pf, work / "launcher_result.json", 300)
    el = round(time.perf_counter() - t0, 1)
    print("launcher:", {k: v for k, v in res.items() if k != "stdout"}, f"{el}s")
    if not res.get("ok"):
        return 1
    st = g.validate_status((work / "status.json").read_text("utf-8"), params["nonce"])
    mask = tifffile.imread(str(outm))
    g.check_mask(mask, w, h)
    print(json.dumps({"mask_shape": mask.shape, "dtype": str(mask.dtype), "max": int(mask.max()),
                      "unique": int(np.unique(mask).size), "status_ok": st.get("ok"),
                      "sha_unchanged": probe_env.compute_sha256(src) == sha0, "elapsed_s": el}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
