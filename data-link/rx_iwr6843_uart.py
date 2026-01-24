# file: src/uart_tlv_to_open3d.py
"""
UART → TLV → Open3D PointCloud

Guarantee:
- Only CRC-valid and structurally-valid frames are converted to Open3D.
- Any frame failing CRC, length checks, or TLV count checks is dropped.
- Frame-level CRC means partial salvage of corrupted frames is unsafe and not attempted.

Frame (endianness configurable; default LE):
  MAGIC(8)
  HEADER(total_length:u32, tlv_count:u32)
  TLVs...
  CRC (16 or 32 bits)

total_length counts HEADER+TLVs+CRC (excludes MAGIC).
CRC covers HEADER+TLVs (optionally MAGIC via --crc-include-magic).
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
import crcmod.predefined
import serial  # pyserial
import open3d as o3d

# ---------- Defaults ----------
MAGIC_DEFAULT = bytes.fromhex("02 01 04 03 06 05 08 07")
MAX_FRAME_BYTES = 1_000_000

POINT_TLV_TYPE = 0x01
EXPECTED_POINTS = 500
HEADER_ENDIAN_DEFAULT = "<"     # '<' or '>'
POINT_ENDIAN_DEFAULT = "<"      # '<' or '>'

# ---------- Data ----------
@dataclass(frozen=True)
class Tlv:
    type: int
    value: bytes

@dataclass
class Frame:
    tlvs: List[Tlv]
    crc_recv: int
    crc_calc: int
    tlv_count_hdr: int

# ---------- CRC ----------
def compute_crc(data: bytes, algo: str) -> int:
    crc_fun = crcmod.predefined.mkPredefinedCrcFun(algo)
    return int(crc_fun(data))

def crc_size_for_algo(algo: str) -> int:
    a = algo.replace("_", "").replace("-", "").lower()
    if "16" in a:
        return 2
    if "32" in a:
        return 4
    return 4

def mask_crc(crc_val: int, crc_size: int) -> int:
    return crc_val & ((1 << (crc_size * 8)) - 1)

# ---------- Serial I/O ----------
class SerialReader:
    def __init__(self, port: str, baud: int = 921600, timeout: float = 1.0):
        self.ser = serial.Serial(
            port=port,
            baudrate=baud,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=timeout,
        )

    def read_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.ser.read(n - len(buf))
            if not chunk:
                raise TimeoutError(f"UART timeout while reading {n} bytes (got {len(buf)})")
            buf.extend(chunk)
        return bytes(buf)

    def sync_to_magic(self, magic: bytes) -> None:
        m = len(magic)
        win = bytearray(self.read_exact(m))
        if bytes(win) == magic:
            return
        while True:
            nxt = self.read_exact(1)
            win.pop(0)
            win.extend(nxt)
            if bytes(win) == magic:
                return

    def close(self) -> None:
        try:
            self.ser.close()
        except Exception:
            pass

# ---------- Parser ----------
class TlvParser:
    """Drops any frame with CRC/length/count issues. Only valid frames are returned."""
    def __init__(
        self,
        magic: bytes,
        endian: str,
        crc_algo: str,
        crc_include_magic: bool,
        max_frame_bytes: int,
        strict_tlv_count: bool,
    ):
        if endian not in ("<", ">"):
            raise ValueError("endian must be '<' or '>'")
        self.magic = magic
        self.endian = endian
        self.header_fmt = f"{endian}II"
        self.tlv_hdr_fmt = f"{endian}II"
        self.header_size = struct.calcsize(self.header_fmt)
        self.tlv_hdr_size = struct.calcsize(self.tlv_hdr_fmt)
        self.crc_algo = crc_algo
        self.crc_size = crc_size_for_algo(crc_algo)
        self.crc_include_magic = crc_include_magic
        self.max_frame_bytes = max_frame_bytes
        self.strict_tlv_count = strict_tlv_count
        self._byteorder = "little" if endian == "<" else "big"

    def read_frame(self, sr: SerialReader) -> Frame:
        sr.sync_to_magic(self.magic)

        raw_header = sr.read_exact(self.header_size)
        total_length, tlv_count = struct.unpack(self.header_fmt, raw_header)

        min_len = self.header_size + self.crc_size
        if total_length < min_len or total_length > self.max_frame_bytes:
            raise ValueError(f"Unreasonable frame length: {total_length} (min {min_len})")

        remainder_len = total_length - self.header_size
        remainder = sr.read_exact(remainder_len)

        if len(remainder) < self.crc_size:
            raise ValueError("Truncated frame (missing CRC)")
        payload = remainder[:-self.crc_size]
        crc_bytes = remainder[-self.crc_size:]

        crc_recv = int.from_bytes(crc_bytes, byteorder=self._byteorder, signed=False)
        crc_base = (self.magic + raw_header + payload) if self.crc_include_magic else (raw_header + payload)
        crc_calc_full = compute_crc(crc_base, self.crc_algo)
        crc_calc = mask_crc(crc_calc_full, self.crc_size)
        if crc_calc != crc_recv:
            width = self.crc_size * 2
            raise ValueError(
                f"CRC mismatch recv=0x{crc_recv:0{width}X} calc=0x{crc_calc:0{width}X}"
            )

        tlvs: List[Tlv] = []
        cur = 0
        limit = len(payload)
        while cur + self.tlv_hdr_size <= limit:
            tlv_type, tlv_len = struct.unpack(self.tlv_hdr_fmt, payload[cur : cur + self.tlv_hdr_size])
            if tlv_len < self.tlv_hdr_size:
                raise ValueError(f"Invalid TLV length: {tlv_len}")
            val_start = cur + self.tlv_hdr_size
            val_end = cur + tlv_len
            if val_end > limit:
                raise ValueError("Truncated TLV value")
            tlvs.append(Tlv(type=tlv_type, value=payload[val_start:val_end]))
            cur = val_end

        if self.strict_tlv_count and (tlv_count != len(tlvs)):
            raise ValueError(f"TLV count mismatch: header={tlv_count} parsed={len(tlvs)}")

        return Frame(tlvs=tlvs, crc_recv=crc_recv, crc_calc=crc_calc, tlv_count_hdr=tlv_count)

# ---------- Point decoding / Open3D ----------
def tlv_to_points_xyz_float32(
    value: bytes,
    expected_points: int,
    point_endian: str,
) -> np.ndarray:
    dtype = np.dtype(f"{point_endian}f4")
    if expected_points == 0:
        if len(value) % 12 != 0:
            raise ValueError(f"Point TLV size {len(value)} not divisible by 12 (3*float32)")
        count_pts = len(value) // 12
    else:
        count_pts = expected_points
        need = count_pts * 12
        if len(value) != need:
            raise ValueError(f"Point TLV size {len(value)} != expected {need} bytes")
    arr = np.frombuffer(value, dtype=dtype, count=count_pts * 3)
    return arr.reshape((-1, 3))

def points_to_open3d(pts_xyz: np.ndarray) -> o3d.geometry.PointCloud:
    pc = o3d.geometry.PointCloud()
    pc.points = o3d.utility.Vector3dVector(pts_xyz.astype(np.float64, copy=False))
    return pc

# ---------- Runner / CLI ----------
def run(
    port: str,
    baud: int,
    magic: bytes,
    point_tlv_type: int,
    expected_points: int,
    header_endian: str,
    point_endian: str,
    crc_algo: str,
    crc_include_magic: bool,
    pcd_path: Optional[str],
    out_format: str,
    quiet: bool,
    strict_tlv_count: bool,
) -> None:
    sr = SerialReader(port=port, baud=baud, timeout=1.0)
    parser = TlvParser(
        magic=magic,
        endian=header_endian,
        crc_algo=crc_algo,
        crc_include_magic=crc_include_magic,
        max_frame_bytes=MAX_FRAME_BYTES,
        strict_tlv_count=strict_tlv_count,
    )

    frame_idx = 0
    try:
        while True:
            try:
                frame = parser.read_frame(sr)
            except (TimeoutError, ValueError) as e:
                if not quiet:
                    print(f"[warn] frame error: {e} -> resync", file=sys.stderr)
                continue

            tlv = next((t for t in frame.tlvs if t.type == point_tlv_type), None)
            if not tlv:
                if not quiet:
                    print(f"[info] {frame_idx}: no point TLV in frame ({len(frame.tlvs)} TLVs)")
                frame_idx += 1
                continue

            try:
                pts = tlv_to_points_xyz_float32(
                    tlv.value, expected_points=expected_points, point_endian=point_endian
                )
            except ValueError as e:
                if not quiet:
                    print(f"[warn] {frame_idx}: {e}", file=sys.stderr)
                frame_idx += 1
                continue

            pc = points_to_open3d(pts)

            if not quiet:
                mn = pts.min(axis=0); mx = pts.max(axis=0)
                width = parser.crc_size * 2
                print(
                    f"[ok] frame {frame_idx}: {len(pts)} pts "
                    f"X[{mn[0]:.3f},{mx[0]:.3f}] Y[{mn[1]:.3f},{mx[1]:.3f}] Z[{mn[2]:.3f},{mx[2]:.3f}] "
                    f"TLVs={frame.tlv_count_hdr} CRC=0x{frame.crc_recv:0{width}X}"
                )

            if pcd_path:
                d = os.path.dirname(pcd_path) or "."
                os.makedirs(d, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=d, delete=False, suffix=f".{out_format}") as tmp:
                    tmp_path = tmp.name
                try:
                    ok = o3d.io.write_point_cloud(tmp_path, pc, write_ascii=False, compressed=False)
                    if not ok:
                        raise IOError("Failed to write point cloud")
                    os.replace(tmp_path, pcd_path)
                finally:
                    try:
                        if os.path.exists(tmp_path):
                            os.remove(tmp_path)
                    except Exception:
                        pass

            frame_idx += 1

    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
    finally:
        sr.close()

def _parse_magic_hex(s: str) -> bytes:
    s = s.strip().replace(" ", "")
    if s.startswith(("0x", "0X")):
        s = s[2:]
    if len(s) % 2:
        raise argparse.ArgumentTypeError("Magic hex must have even length")
    return bytes.fromhex(" ".join(s[i:i+2] for i in range(0, len(s), 2)))

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="UART TLV → Open3D PointCloud (drops bad frames)")
    ap.add_argument("--port", required=True)
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--magic", type=str, default=MAGIC_DEFAULT.hex(), help="e.g., 0201040306050807")
    ap.add_argument("--endian", choices=["<", ">"], default=HEADER_ENDIAN_DEFAULT, help="Header/TLV endianness")
    ap.add_argument("--point-endian", choices=["<", ">"], default=POINT_ENDIAN_DEFAULT, help="Point float endianness")
    ap.add_argument("--point-type", type=lambda x: int(x, 0), default=POINT_TLV_TYPE)
    ap.add_argument("--points", type=int, default=EXPECTED_POINTS, help="0=derive from TLV size")
    ap.add_argument("--crc", type=str, default="crc-32", help="crc-32, crc-16, crc-16-ccitt")
    ap.add_argument("--crc-include-magic", action="store_true")
    ap.add_argument("--pcd", type=str, help="Write latest cloud to this path")
    ap.add_argument("--out-format", choices=["pcd", "ply"], default="pcd")
    ap.add_argument("--strict-tlv-count", dest="strict_tlv_count", action="store_true")
    ap.add_argument("--no-strict-tlv-count", dest="strict_tlv_count", action="store_false")
    ap.set_defaults(strict_tlv_count=True)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    magic = _parse_magic_hex(args.magic)
    run(
        port=args.port,
        baud=args.baud,
        magic=magic,
        point_tlv_type=args.point_type,
        expected_points=args.points,
        header_endian=args.endian,
        point_endian=args.point_endian,
        crc_algo=args.crc,
        crc_include_magic=args.crc_include_magic,
        pcd_path=args.pcd,
        out_format=args.out_format,
        quiet=args.quiet,
        strict_tlv_count=args.strict_tlv_count,
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
