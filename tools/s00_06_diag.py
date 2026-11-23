"""Chẩn đoán S00-06: ΔE theo nhóm pixel (F' bị kẹp / không kẹp / α ≈ 0)."""
import sys
from pathlib import Path

import numpy as np
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s00_06_psd_poc as m

S = "/Users/phuthanh/HINHANH/26.10 Stu Win"
job = Path(sys.argv[1])
scale = float(sys.argv[2])
d = m.load_inputs(Path(S + "/PWD09667.jpg"), Path(S + "/Nền/12.jpg"), Path(S + "/tif/PWD09667.tif"), scale, job)
r = m.app_pipeline(d, 0.008, 7)
A = d["A"]
a3 = A[..., None]
raw = (r["T_g"] - (1 - a3) * r["U_g"]) / np.maximum(a3, m.EPS_A)
clamp = (((raw < 0) | (raw > 1)).any(axis=2)) & (A >= m.EPS_A)
ps = tifffile.imread(str(job / "ps_flatten.tif"))
a16 = m.u16(r["final_g"])
from skimage import color

icc = d["icc"]
de = np.concatenate([
    color.deltaE_ciede2000(icc.lab(a16[y:y+256] / 65535.0), icc.lab(ps[y:y+256] / 65535.0)).astype(np.float32)
    for y in range(0, a16.shape[0], 256)])
for nm, mk in (("α≥0.98", A >= 0.98), ("0.02<α<0.98 không kẹp", (A > 0.02) & (A < 0.98) & ~clamp),
               ("0.02<α<0.98 kẹp", (A > 0.02) & (A < 0.98) & clamp), ("0<α≤0.02", (A > 0) & (A <= 0.02)),
               ("α=0", A == 0)):
    x = de[mk]
    print(f"{nm}: n={x.size} mean={x.mean() if x.size else 0:.3f} p99={np.percentile(x,99) if x.size else 0:.3f} max={x.max() if x.size else 0:.3f}")
print("A unique", np.unique(A).size, "kẹp tổng", int(clamp.sum()))
