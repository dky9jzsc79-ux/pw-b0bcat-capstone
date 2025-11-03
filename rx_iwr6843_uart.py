# file: src/uart_tlv_to_open3d.py
"""
UART → TLV → Open3D PointCloud
- pyserial for UART
- crcmod for CRC
- open3d + numpy to produce o3d.geometry.PointCloud
- Default: 500 points, each 3×float32 (x,y,z)

Frame (little-endian by default):
  [MAGIC: 8B]
  [HEADER <II>: total_length, tlv_count]   # total_length = HEADER+TLVs+CRC (excludes MAGIC)
  [TLVs...]
  [CRC: <I>]                                # CRC32 over HEADER+TLVs bytes only

TLV:
  [<II>: type, length]                      # length includes this 8B header
  [value bytes]
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import open3d as o3d
import crcmod.predefined
import serial  # pyserial


# ---------- Defaults (override via CLI) ----------
MAGIC_DEFAULT = bytes.fromhex("02 01 04 03 06 05 08 07")
ENDIAN = "<"  # little-endian
HEADER_FMT = "<II"  # total_length(u32), tlv_count(u32)
TLV_HDR_FMT = "<II"  # type(u32), length(u32); length includes header
CRC_ALGO = "crc-32"  # crcmod predefined name
CRC_SIZE = 4
MAX_FRAME_BYTES = 1_000_000

POINT_TLV_TYPE = 0x01
EXPECTED_POINTS = 500
POINT_ENDIAN = "<"  # float32 LE


# ---------- Data structures ----------
@dataclass(frozen=True)
class Tlv:
    type: int
    value: bytes


@dataclass
class Frame:
    tlvs: List[Tlv]
    crc_recv: int
    crc_calc: int


# ---------- CRC ----------
def compute_crc(data: bytes, algo: str = CRC_ALGO) -> int:
    """Uses crcmod for flexibility (why: embedded devices vary)."""
    crc_fun = crcmod.predefined.mkPredefinedCrcFun(algo)
    return int(crc_fun(data))


# ---------- Serial I/O ----------
class SerialReader:
    def __init__(self, port: str, baud: int = 921600, timeout: float = 0.5):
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
    def __init__(
        self,
        magic: bytes = MAGIC_DEFAULT,
        header_fmt: str = HEADER_FMT,
        tlv_hdr_fmt: str = TLV_HDR_FMT,
        crc_algo: str = CRC_ALGO,
        crc_size: int = CRC_SIZE,
        crc_include_magic: bool = False,
        max_frame_bytes: int = MAX_FRAME_BYTES,
    ):
        self.magic = magic
        self.header_fmt = header_fmt
        self.tlv_hdr_fmt = tlv_hdr_fmt
        self.header_size = struct.calcsize(header_fmt)
        self.tlv_hdr_size = struct.calcsize(tlv_hdr_fmt)
        self.crc_algo = crc_algo
        self.crc_size = crc_size
        self.crc_include_magic = crc_include_magic
        self.max_frame_bytes = max_frame_bytes

    def read_frame(self, sr: SerialReader) -> Frame:
        sr.sync_to_magic(self.magic)

        raw_header = sr.read_exact(self.header_size)
        total_length, tlv_count = struct.unpack(self.header_fmt, raw_header)
        if total_length <= self.crc_size or total_length > self.max_frame_bytes:
            raise ValueError(f"Unreasonable frame length: {total_length}")

        remainder = sr.read_exact(total_length)
        payload = remainder[:-self.crc_size]
        crc_bytes = remainder[-self.crc_size:]

        # recv CRC respecting endianness; default LE
        crc_recv = int.from_bytes(crc_bytes, byteorder="little", signed=False)
        crc_base = (self.magic + raw_header + payload) if self.crc_include_magic else (raw_header + payload)
        crc_calc = compute_crc(crc_base, self.crc_algo)
        if crc_calc != crc_recv:
            raise ValueError(f"CRC mismatch recv=0x{crc_recv:08X} calc=0x{crc_calc:08X}")

        # TLVs
        tlvs: List[Tlv] = []
        cur = 0
        limit = len(payload)
        while cur + self.tlv_hdr_size <= limit:
            tlv_type, tlv_len = struct.unpack(self.tlv_hdr_fmt, payload[cur : cur + self.tlv_hdr_size])
            if tlv_len < self.tlv_hdr_size:
                raise ValueError(f"Invalid TLV length: {tlv_len}")
            val_start = cur + self.tlv_hdr_size
            val_end = cur + tlv_len  # length includes header
            if val_end > limit:
                raise ValueError("Truncated TLV value")
            tlvs.append(Tlv(type=tlv_type, value=payload[val_start:val_end]))
            cur = val_end

        return Frame(tlvs=tlvs, crc_recv=crc_recv, crc_calc=crc_calc)


# ---------- Point decoding / Open3D ----------
def tlv_to_points_xyz_float32(
    value: bytes,
    expected_points: int = EXPECTED_POINTS,
    endian: str = POINT_ENDIAN,
) -> np.ndarray:
    need = expected_points * 3 * 4
    if len(value) != need:
        raise ValueError(f"Point TLV size {len(value)} != expected {need} bytes")
    count = expected_points * 3
    arr = np.frombuffer(value, dtype=(np.float32 if endian == "<" else np.dtype(">f4")), count=count)
    
    pts = arr.reshape((-1, 3))
    return pts


def points_to_open3d(pts_xyz: np.ndarray) -> o3d.geometry.PointCloud:
    pc = o3d.geometry.PointCloud()
    # cast to float64 for Open3D consistency; avoids implicit copies later
    pc.points = o3d.utility.Vector3dVector(pts_xyz.astype(np.float64, copy=False))
    return pc


# ---------- Runner / CLI ----------
def run(
    port: str,
    baud: int = 921600,
    magic: bytes = MAGIC_DEFAULT,
    point_tlv_type: int = POINT_TLV_TYPE,
    expected_points: int = EXPECTED_POINTS,
    crc_algo: str = CRC_ALGO,
    crc_include_magic: bool = False,
    pcd_path: Optional[str] = None,
    quiet: bool = False,
) -> None:
    sr = SerialReader(port=port, baud=baud, timeout=0.5)
    parser = TlvParser(
        magic=magic,
        crc_algo=crc_algo,
        crc_include_magic=crc_include_magic,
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
                pts = tlv_to_points_xyz_float32(tlv.value, expected_points=expected_points)
            except ValueError as e:
                if not quiet:
                    print(f"[warn] {frame_idx}: {e}", file=sys.stderr)
                frame_idx += 1
                continue

            pc = points_to_open3d(pts)

            if not quiet:
                mn = pts.min(axis=0); mx = pts.max(axis=0)
                print(
                    f"[ok] frame {frame_idx}: {len(pts)} pts "
                    f"X[{mn[0]:.3f},{mx[0]:.3f}] Y[{mn[1]:.3f},{mx[1]:.3f}] Z[{mn[2]:.3f},{mx[2]:.3f}] "
                    f"CRC=0x{frame.crc_recv:08X}"
                )

            if pcd_path:
                # Use temp+atomic rename (why: avoids partial files if interrupted)
                d = os.path.dirname(pcd_path) or "."
                with tempfile.NamedTemporaryFile(dir=d, delete=False, suffix=".pcd") as tmp:
                    tmp_path = tmp.name
                try:
                    o3d.io.write_point_cloud(tmp_path, pc, write_ascii=False, compressed=False)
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
    ap = argparse.ArgumentParser(description="UART TLV → Open3D PointCloud")
    ap.add_argument("--port", required=True, help="Serial device: /dev/ttyAMA0, /dev/ttyUSB0, etc.")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--magic", type=str, default=MAGIC_DEFAULT.hex(), help="Magic hex: e.g., 0201040306050807")
    ap.add_argument("--point-type", type=lambda x: int(x, 0), default=POINT_TLV_TYPE)
    ap.add_argument("--points", type=int, default=EXPECTED_POINTS)
    ap.add_argument("--crc", type=str, default=CRC_ALGO, help="crc-32, crc-16, crc-16-ccitt (crcmod names)")
    ap.add_argument("--crc-include-magic", action="store_true", help="CRC covers magic+header+payload")
    ap.add_argument("--pcd", type=str, help="Write latest frame to this .pcd path")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    magic = _parse_magic_hex(args.magic)
    run(
        port=args.port,
        baud=args.baud,
        magic=magic,
        point_tlv_type=args.point_type,
        expected_points=args.points,
        crc_algo=args.crc,
        crc_include_magic=args.crc_include_magic,
        pcd_path=args.pcd,
        quiet=args.quiet,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
