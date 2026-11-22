"""Sinh ảnh thử tổng hợp và ICC LUT profile phục vụ kiểm chứng môi trường S00-01."""

from __future__ import annotations

import ctypes
import struct
import zlib
from pathlib import Path

import cv2
import numpy as np
import pillow_heif
from PIL import Image

SYSTEM_DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")
SYSTEM_SRGB_ICC = Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc")
SYSTEM_ROMM_ICC = Path("/System/Library/ColorSync/Profiles/ROMM RGB.icc")

# Ma trận chuyển đổi tuyến tính sRGB -> CIE XYZ (thích ứng trắng D50 theo chuẩn ICC)
SRGB_TO_XYZ_D50 = np.array(
    [
        [0.4360747, 0.3850649, 0.1430804],
        [0.2225045, 0.7168786, 0.0606169],
        [0.0139322, 0.0971045, 0.7141733],
    ],
    dtype=np.float64,
)


def load_system_icc_bytes(preferred: Path = SYSTEM_DISPLAY_P3_ICC) -> bytes:
    """Đọc bytes profile ICC chuẩn của hệ thống (chỉ đọc)."""
    if preferred.is_file():
        return preferred.read_bytes()
    if SYSTEM_SRGB_ICC.is_file():
        return SYSTEM_SRGB_ICC.read_bytes()
    raise FileNotFoundError(f"Không tìm thấy profile ICC hệ thống tại {preferred}")


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def inject_png_chunks(
    png_bytes: bytes,
    icc_bytes: bytes | None = None,
    cicp: tuple[int, int, int, int] | None = None,
) -> bytes:
    """Chèn chunk iCCP và/hoặc cICP vào dữ liệu PNG ngay sau IHDR."""
    sig = b"\x89PNG\r\n\x1a\n"
    if not png_bytes.startswith(sig):
        raise ValueError("Dữ liệu không phải PNG hợp lệ")
    offset = len(sig)
    ihdr_len = struct.unpack(">I", png_bytes[offset : offset + 4])[0]
    ihdr_end = offset + 12 + ihdr_len
    extra = bytearray()
    if icc_bytes is not None:
        compressed = zlib.compress(icc_bytes)
        payload = b"ProbeICC\x00\x00" + compressed
        extra.extend(_png_chunk(b"iCCP", payload))
    if cicp is not None:
        extra.extend(_png_chunk(b"cICP", struct.pack(">4B", *cicp)))
    return png_bytes[:ihdr_end] + bytes(extra) + png_bytes[ihdr_end:]


def parse_png_color_chunks(png_bytes: bytes) -> dict[str, object]:
    """Phân tích chunk màu (iCCP, cICP, sRGB, gAMA, cHRM) trong PNG bằng stdlib."""
    sig = b"\x89PNG\r\n\x1a\n"
    if not png_bytes.startswith(sig):
        raise ValueError("Tệp không có chữ ký PNG hợp lệ")
    pos = len(sig)
    result: dict[str, object] = {}
    while pos + 8 <= len(png_bytes):
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        ctype = png_bytes[pos + 4 : pos + 8].decode("ascii", errors="replace")
        data = png_bytes[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == "iCCP":
            nul_idx = data.find(b"\x00")
            if nul_idx >= 0 and nul_idx + 2 <= len(data):
                name = data[:nul_idx].decode("latin1")
                icc_raw = zlib.decompress(data[nul_idx + 2 :])
                result["iCCP_name"] = name
                result["iCCP_bytes"] = icc_raw
        elif ctype == "cICP" and len(data) == 4:
            result["cICP"] = tuple(struct.unpack(">4B", data))
        elif ctype == "sRGB" and len(data) == 1:
            result["sRGB_intent"] = data[0]
        elif ctype == "gAMA" and len(data) == 4:
            result["gAMA"] = struct.unpack(">I", data)[0] / 100000.0
        elif ctype == "cHRM" and len(data) == 32:
            result["cHRM"] = tuple(v / 100000.0 for v in struct.unpack(">8I", data))
        elif ctype == "IEND":
            break
    return result


def make_synthetic_rgb16(width: int = 64, height: int = 64) -> np.ndarray:
    """Tạo mảng ảnh RGB 16-bit tổng hợp với dải giá trị 0..65535 (> 255)."""
    x = np.linspace(0, 65535, width, dtype=np.uint16)
    y = np.linspace(0, 65535, height, dtype=np.uint16)
    xx, yy = np.meshgrid(x, y)
    r = xx
    g = yy
    b = ((xx.astype(np.uint32) + yy.astype(np.uint32)) // 2).astype(np.uint16)
    arr = np.stack([r, g, b], axis=-1).astype(np.uint16)
    # Điểm mốc cố định có giá trị > 255 để kiểm chứng không bị hạ bit
    arr[0, 0] = [300, 1024, 4096]
    arr[1, 1] = [65535, 32768, 16384]
    return arr


def generate_png16(out_path: Path, icc_bytes: bytes | None = None) -> tuple[Path, np.ndarray]:
    """Tạo ảnh PNG RGB 16-bit tổng hợp kèm chunk iCCP và cICP."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rgb = make_synthetic_rgb16()
    bgr = rgb[..., ::-1]
    ok, encoded = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError("cv2.imencode PNG 16-bit thất bại")
    raw_png = inject_png_chunks(encoded.tobytes(), icc_bytes=icc_bytes, cicp=(1, 13, 0, 1))
    out_path.write_bytes(raw_png)
    return out_path, rgb


def generate_tiff16_pair(
    out_dir: Path, icc_bytes: bytes
) -> dict[str, tuple[Path, np.ndarray]]:
    """Tạo hai ảnh TIFF RGB 16-bit tổng hợp (interleaved và planar) kèm tag 34675 & 274."""
    import tifffile

    out_dir.mkdir(parents=True, exist_ok=True)
    rgb = make_synthetic_rgb16()
    outputs: dict[str, tuple[Path, np.ndarray]] = {}
    specs = [
        ("interleaved", out_dir / "synthetic_16bit_interleaved.tif", "contig", 1),
        ("planar", out_dir / "synthetic_16bit_planar.tif", "separate", 1),
    ]
    for key, path, planar_cfg, orientation in specs:
        extratags = [
            (274, "H", 1, orientation, False),
            (34675, "B", len(icc_bytes), icc_bytes, False),
        ]
        if planar_cfg == "separate":
            data_to_write = np.ascontiguousarray(np.transpose(rgb, (2, 0, 1)))
        else:
            data_to_write = rgb
        tifffile.imwrite(
            str(path),
            data_to_write,
            photometric="rgb",
            planarconfig=planar_cfg,
            compression="zlib",
            predictor=True,  # Deflate + predictor 2 (ARCHITECTURE.md 1.1)
            extratags=extratags,
        )
        outputs[key] = (path, rgb)
    return outputs


def generate_heic10(out_path: Path) -> tuple[Path, np.ndarray] | None:
    """Tạo ảnh HEIC 10-bit tổng hợp qua pillow_heif; trả None nếu thiếu encoder 10-bit."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 64, 64
    ramp_x = np.linspace(0, 1023, width, dtype=np.uint16)
    ramp_y = np.linspace(0, 1023, height, dtype=np.uint16)
    xx, yy = np.meshgrid(ramp_x, ramp_y)
    arr10 = np.stack([xx, yy, ((xx + yy) // 2).astype(np.uint16)], axis=-1).astype(np.uint16)
    try:
        heif_file = pillow_heif.from_bytes("RGB;10", (width, height), arr10.tobytes())
        heif_file.save(str(out_path), quality=-1)
    except (pillow_heif.HeifError, OSError, RuntimeError, ValueError):
        return None
    return out_path, arr10


def _apply_exif_orientation(arr: np.ndarray, orientation: int) -> np.ndarray:
    """Áp biến đổi chuẩn theo mã EXIF Orientation (1..8) để tạo tham chiếu."""
    if orientation == 1:
        return arr.copy()
    if orientation == 2:
        return np.fliplr(arr).copy()
    if orientation == 3:
        return np.rot90(arr, 2).copy()
    if orientation == 4:
        return np.flipud(arr).copy()
    if orientation == 5:
        return np.transpose(arr, (1, 0, 2)).copy()
    if orientation == 6:
        return np.rot90(arr, 3).copy()
    if orientation == 7:
        return np.transpose(np.rot90(arr, 2), (1, 0, 2)).copy()
    if orientation == 8:
        return np.rot90(arr, 1).copy()
    raise ValueError(f"EXIF orientation không hợp lệ: {orientation}")


def generate_heic_orientations(out_dir: Path) -> dict[int, tuple[Path, np.ndarray]]:
    """Tạo bộ 8 ảnh HEIC theo 8 hướng EXIF (1..8) với 4 góc màu phân biệt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = 48, 32
    base = np.zeros((height, width, 3), dtype=np.uint8)
    base[0:8, 0:12] = [255, 0, 0]       # Trên-trái: Đỏ
    base[0:8, 36:48] = [0, 255, 0]      # Trên-phải: Xanh lá
    base[24:32, 0:12] = [0, 0, 255]     # Dưới-trái: Xanh dương
    base[24:32, 36:48] = [255, 255, 0]  # Dưới-phải: Vàng

    outputs: dict[int, tuple[Path, np.ndarray]] = {}
    for orientation in range(1, 9):
        exif = Image.Exif()
        exif[274] = orientation
        path = out_dir / f"synthetic_ori_{orientation}.heic"
        heif_file = pillow_heif.from_bytes("RGB", (width, height), base.tobytes())
        heif_file.save(str(path), exif=exif.tobytes(), quality=-1)
        expected = _apply_exif_orientation(base, orientation)
        outputs[orientation] = (path, expected)
    return outputs


def generate_synthetic_lut_icc(lcms: ctypes.CDLL, out_path: Path) -> Path:
    """Tạo profile ICC v4.3 dạng 3D LUT (A2B0/A2B1, B2A0/B2A1, DToB0/DToB1) bằng liblcms2."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lcms.cmsCreateProfilePlaceholder.argtypes = [ctypes.c_void_p]
    lcms.cmsCreateProfilePlaceholder.restype = ctypes.c_void_p
    lcms.cmsSetProfileVersion.argtypes = [ctypes.c_void_p, ctypes.c_double]
    lcms.cmsSetDeviceClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lcms.cmsSetColorSpace.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lcms.cmsSetPCS.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lcms.cmsD50_XYZ.restype = ctypes.c_void_p
    lcms.cmsWriteTag.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    lcms.cmsWriteTag.restype = ctypes.c_int
    lcms.cmsPipelineAlloc.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    lcms.cmsPipelineAlloc.restype = ctypes.c_void_p
    lcms.cmsPipelineFree.argtypes = [ctypes.c_void_p]
    lcms.cmsPipelineInsertStage.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    lcms.cmsPipelineInsertStage.restype = ctypes.c_int
    lcms.cmsStageAllocCLut16bit.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint16),
    ]
    lcms.cmsStageAllocCLut16bit.restype = ctypes.c_void_p
    lcms.cmsStageAllocCLutFloat.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_float),
    ]
    lcms.cmsStageAllocCLutFloat.restype = ctypes.c_void_p
    lcms.cmsStageAllocToneCurves.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    lcms.cmsStageAllocToneCurves.restype = ctypes.c_void_p
    lcms.cmsBuildGamma.argtypes = [ctypes.c_void_p, ctypes.c_double]
    lcms.cmsBuildGamma.restype = ctypes.c_void_p
    lcms.cmsFreeToneCurve.argtypes = [ctypes.c_void_p]
    lcms.cmsMLUalloc.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lcms.cmsMLUalloc.restype = ctypes.c_void_p
    lcms.cmsMLUsetASCII.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
    ]
    lcms.cmsMLUsetASCII.restype = ctypes.c_int
    lcms.cmsMLUfree.argtypes = [ctypes.c_void_p]
    lcms.cmsSaveProfileToMem.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    lcms.cmsSaveProfileToMem.restype = ctypes.c_int
    lcms.cmsCloseProfile.argtypes = [ctypes.c_void_p]

    profile = lcms.cmsCreateProfilePlaceholder(None)
    if not profile:
        raise RuntimeError("Không tạo được profile ICC rỗng qua liblcms2")
    try:
        lcms.cmsSetProfileVersion(profile, 4.3)
        lcms.cmsSetDeviceClass(profile, 0x70727472)  # 'prtr'
        lcms.cmsSetColorSpace(profile, 0x52474220)   # 'RGB '
        lcms.cmsSetPCS(profile, 0x58595A20)          # 'XYZ '
        if not lcms.cmsWriteTag(profile, 0x77747074, lcms.cmsD50_XYZ()):  # 'wtpt'
            raise RuntimeError("Không ghi được tag wtpt vào profile LUT")

        mlu = lcms.cmsMLUalloc(None, 1)
        try:
            lcms.cmsMLUsetASCII(mlu, b"en", b"US", b"Probe 3D LUT ICC")
            lcms.cmsWriteTag(profile, 0x64657363, mlu)  # 'desc'
            lcms.cmsWriteTag(profile, 0x63707274, mlu)  # 'cprt'
        finally:
            lcms.cmsMLUfree(mlu)

        grid_n = 17
        grid = np.linspace(0.0, 1.0, grid_n, dtype=np.float64)
        rr, gg, bb = np.meshgrid(grid, grid, grid, indexing="ij")
        pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
        pcs_scale = 1.0 + 32767.0 / 32768.0
        xyz_raw = pts @ SRGB_TO_XYZ_D50.T
        xyz_pcs = np.clip(xyz_raw / pcs_scale, 0.0, 1.0)
        tbl_a2b = np.ascontiguousarray(np.round(xyz_pcs * 65535.0).astype(np.uint16).reshape(-1))
        rgb_back = np.clip((pts * pcs_scale) @ np.linalg.inv(SRGB_TO_XYZ_D50).T, 0.0, 1.0)
        tbl_b2a = np.ascontiguousarray(np.round(rgb_back * 65535.0).astype(np.uint16).reshape(-1))

        gamma_1 = lcms.cmsBuildGamma(None, 1.0)
        curves = (ctypes.c_void_p * 3)(gamma_1, gamma_1, gamma_1)
        try:
            for tag_sig, tbl in (
                (0x41324230, tbl_a2b),  # 'A2B0'
                (0x41324231, tbl_a2b),  # 'A2B1'
                (0x42324130, tbl_b2a),  # 'B2A0'
                (0x42324131, tbl_b2a),  # 'B2A1'
            ):
                pipe = lcms.cmsPipelineAlloc(None, 3, 3)
                try:
                    lcms.cmsPipelineInsertStage(
                        pipe, 1, lcms.cmsStageAllocToneCurves(None, 3, curves)
                    )
                    clut = lcms.cmsStageAllocCLut16bit(
                        None,
                        grid_n,
                        3,
                        3,
                        tbl.ctypes.data_as(ctypes.POINTER(ctypes.c_uint16)),
                    )
                    lcms.cmsPipelineInsertStage(pipe, 1, clut)
                    lcms.cmsPipelineInsertStage(
                        pipe, 1, lcms.cmsStageAllocToneCurves(None, 3, curves)
                    )
                    if not lcms.cmsWriteTag(profile, tag_sig, pipe):
                        raise RuntimeError(f"Không ghi được tag {tag_sig:#x} vào profile LUT")
                finally:
                    lcms.cmsPipelineFree(pipe)

            pipe_flt = lcms.cmsPipelineAlloc(None, 3, 3)
            try:
                tbl_flt = np.ascontiguousarray(xyz_raw.astype(np.float32).reshape(-1))
                clut_flt = lcms.cmsStageAllocCLutFloat(
                    None,
                    grid_n,
                    3,
                    3,
                    tbl_flt.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                )
                lcms.cmsPipelineInsertStage(pipe_flt, 1, clut_flt)
                for mpe_sig in (0x44324230, 0x44324231):  # 'DToB0', 'DToB1'
                    if not lcms.cmsWriteTag(profile, mpe_sig, pipe_flt):
                        raise RuntimeError(f"Không ghi được tag {mpe_sig:#x} vào profile LUT")
            finally:
                lcms.cmsPipelineFree(pipe_flt)
        finally:
            lcms.cmsFreeToneCurve(gamma_1)

        size = ctypes.c_uint32(0)
        if not lcms.cmsSaveProfileToMem(profile, None, ctypes.byref(size)) or size.value == 0:
            raise RuntimeError("Không tính được kích thước profile LUT")
        buf = (ctypes.c_uint8 * size.value)()
        if not lcms.cmsSaveProfileToMem(profile, buf, ctypes.byref(size)):
            raise RuntimeError("Không xuất được profile LUT ra bộ nhớ")
        out_path.write_bytes(bytes(buf))
    finally:
        lcms.cmsCloseProfile(profile)
    return out_path
