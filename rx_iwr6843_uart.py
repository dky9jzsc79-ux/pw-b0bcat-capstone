#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Raspberry Pi RX for TI IWR6843LEVM over USB-UART
- 921600 8N1, CTS/RTS off
- Enhanced 48-byte header (little-endian)
- TLV parsing (POINTS_XYZ_F32)
- CRC-32C verification
- Jitter monitor with ±20% margin

Deps: pyserial, numpy
Usage:
  python rx_iwr6843_uart.py --port /dev/ttyUSB0
  # or better: /dev/serial/by-id/usb-Silicon_Labs_CP2105_...

"""

import sys, time, argparse, struct
from collections import deque
import numpy as np

try:
    import serial  # pyserial
except ImportError:
    print("ERROR: pyserial not found. pip install pyserial", file=sys.stderr); sys.exit(1)

# -----------------------------
# Protocol constants (locked to your choices)
# -----------------------------
BAUD = 921600
BYTES_PER_SERIAL_BITFRAME = 10  # 8N1 = ~10 bits per byte
JITTER_MARGIN = 0.20  # ±20%

# TI magic word (common in TI mmWave demos)
# Many references show on-wire byte order as 02 01 04 03 06 05 08 07
MAGIC_TI_A = b"\x02\x01\x04\x03\x06\x05\x08\x07"
# Some stacks use 01 02 03 04 05 06 07 08
MAGIC_TI_B = b"\x01\x02\x03\x04\x05\x06\x07\x08"
MAGICS = (MAGIC_TI_A, MAGIC_TI_B)

# Enhanced 48B header (little-endian)
# <IIIIIIIHH16s  -> 4*7 + 2+2 + 16 = 48
HDR_FMT = "<IIIIIIIHH16s"
HDR_SIZE = 48

# TLV header
TLV_HDR_FMT = "<II"
TLV_HDR_SIZE = 8

# TLV type for points (float32 xyz interleaved)
TLV_TYPE_POINTS_XYZ_F32 = 0x00000001

# Frame sanity limit (UART ~60-70kbit per frame; 64 KiB guard is generous)
MAX_FRAME_SIZE = 64 * 1024

# -----------------------------
# CRC-32C (Castagnoli) pure Python (table-driven)
# Poly = 0x1EDC6F41, reflected
# -----------------------------
def _crc32c_table():
    poly = 0x1EDC6F41
    tbl = []
    for n in range(256):
        c = n
        for _ in range(8):
            if c & 1:
                c = (c >> 1) ^ poly
            else:
                c >>= 1
        tbl.append(c & 0xFFFFFFFF)
    return tbl

_CRC32C_TABLE = _crc32c_table()

def crc32c(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc = _CRC32C_TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return (crc ^ 0xFFFFFFFF) & 0xFFFFFFFF

# -----------------------------
# Header helpers
# -----------------------------
def parse_header(hdr: bytes):
    (version_flags, frame_size, seq_no, timestamp_ms, tlv_count,
     point_count, stream_id, header_crc16, header_size, reserved) = struct.unpack(HDR_FMT, hdr)
    return {
        "version_flags": version_flags,
        "frame_size": frame_size,
        "seq_no": seq_no,
        "timestamp_ms": timestamp_ms,
        "tlv_count": tlv_count,
        "point_count": point_count,
        "stream_id": stream_id,
        "header_crc16": header_crc16,  # not enforced unless flag bit says so
        "header_size": header_size,
        "reserved": reserved,
    }

def version_from_flags(vf: int) -> int:
    return vf & 0xFF

def endian_from_flags(vf: int) -> int:
    return (vf >> 8) & 0xFF  # 1 = little, 2 = big (we expect 1)

def packing_mode_from_flags(vf: int) -> int:
    return (vf >> 16) & 0xFF  # 0=float32 xyz (today)

def flags_from_flags(vf: int) -> int:
    return (vf >> 24) & 0xFF  # bit0 could indicate header CRC present, etc.

# -----------------------------
# TLV parsing
# -----------------------------
def parse_tlvs(body: memoryview, tlv_count: int):
    """Yield (type, payload_view) for each TLV. Payload is a memoryview (already 4B-aligned on wire)."""
    offset = 0
    length = len(body)
    for _ in range(tlv_count):
        if offset + TLV_HDR_SIZE > length:
            raise ValueError("Truncated TLV header")
        t, l = struct.unpack_from(TLV_HDR_FMT, body, offset)
        offset += TLV_HDR_SIZE
        if l < 0 or offset + l > length:
            raise ValueError("Invalid TLV length")
        payload = body[offset:offset+l]
        offset += l
        # 4-byte alignment pad on wire (0..3 bytes)
        pad = (-l) & 3
        if offset + pad > length:
            raise ValueError("Invalid TLV pad")
        offset += pad
        yield (t, payload)
    # It's ok if there are leftover bytes before CRC region (but we expect exact sum)

def decode_points_xyz_f32(payload_mv: memoryview, expected_points: int):
    if (len(payload_mv) % 4) != 0:
        raise ValueError("Points payload not 4-byte aligned")
    arr = np.frombuffer(payload_mv, dtype=np.float32)
    if arr.size % 3 != 0:
        raise ValueError("Points payload not a multiple of 3 floats")
    npts = arr.size // 3
    # If header carries point_count, we can sanity-check
    if expected_points and npts != expected_points:
        # Not fatal—trust TLV length as source of truth, but warn
        print(f"[warn] point_count header={expected_points} TLV-derived={npts}", file=sys.stderr)
    return arr.reshape((-1, 3))

# -----------------------------
# RX Loop
# -----------------------------
def open_serial(port: str):
    return serial.Serial(
        port=port,
        baudrate=BAUD,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        rtscts=False,  # CTS off per your choice
        timeout=0.05,  # short non-blocking reads
        write_timeout=0.1,
        exclusive=True
    )

def find_magic(buf: bytearray):
    """Return (idx, magic_bytes) or (-1, None) if not found."""
    # Search for either accepted magic sequence
    b = bytes(buf)
    best_idx = -1
    best_magic = None
    for m in MAGICS:
        i = b.find(m)
        if i != -1 and (best_idx == -1 or i < best_idx):
            best_idx, best_magic = i, m
    return best_idx, best_magic

def run(port: str, show_stats: bool = True):
    ser = open_serial(port)
    print(f"[info] Opened {ser.name} @ {BAUD} 8N1 (CTS off)")

    buf = bytearray()
    frames = 0
    last_t = None
    fps_avg = None
    inter_arrivals = deque(maxlen=50)

    try:
        while True:
            # Pull in bytes
            chunk = ser.read(4096)
            if chunk:
                buf += chunk
            else:
                # tiny sleep to avoid busy-loop
                time.sleep(0.001)

            # Try to locate a magic word
            while True:
                idx, magic_used = find_magic(buf)
                if idx < 0:
                    # keep last 7 bytes for possible partial magic
                    if len(buf) > 7:
                        del buf[:-7]
                    break

                # Do we have a full header?
                if len(buf) < idx + 8 + HDR_SIZE:
                    # wait for more bytes
                    # (but drop bytes before magic to keep buffer bounded)
                    if idx > 0:
                        del buf[:idx]
                    break

                # Parse header
                hdr_start = idx + 8
                hdr_bytes = bytes(buf[hdr_start:hdr_start + HDR_SIZE])
                hdr = parse_header(hdr_bytes)

                # Basic sanity
                frame_size = hdr["frame_size"]
                header_size = hdr["header_size"]
                if header_size != HDR_SIZE or frame_size < (8 + HDR_SIZE + TLV_HDR_SIZE + 4) or frame_size > MAX_FRAME_SIZE:
                    # Bad header -> slide by one byte and retry
                    del buf[:idx+1]
                    continue

                # Do we have the full frame?
                if len(buf) < idx + frame_size:
                    # need more bytes
                    if idx > 0:
                        del buf[:idx]
                    break

                # We have a full frame candidate
                frame = bytes(buf[idx:idx + frame_size])
                # Compute CRC-32C over [header..end of TLVs], i.e., exclude magic(0:8) and last 4 CRC bytes
                crc_region = frame[8:frame_size - 4]
                crc_read = struct.unpack_from("<I", frame, frame_size - 4)[0]
                crc_calc = crc32c(crc_region)

                if crc_calc != crc_read:
                    print("[warn] CRC-32C mismatch -> drop frame and resync", file=sys.stderr)
                    # drop this magic and rescan from next byte after it
                    del buf[:idx+1]
                    continue

                # Looks good — parse TLVs
                body = memoryview(frame)[8 + HDR_SIZE : frame_size - 4]
                points_xyz = None

                try:
                    for t, payload in parse_tlvs(body, hdr["tlv_count"]):
                        if t == TLV_TYPE_POINTS_XYZ_F32:
                            points_xyz = decode_points_xyz_f32(payload, hdr["point_count"])
                        # other TLV types can be added here (STATS, CONFIG_HASH, etc.)
                except Exception as e:
                    print(f"[warn] TLV parse error ({e}) -> drop frame", file=sys.stderr)
                    del buf[:idx+1]
                    continue

                # Consume the frame from buffer
                del buf[:idx + frame_size]

                # Telemetry / jitter check
                now = time.time()
                if last_t is not None:
                    ia = (now - last_t) * 1000.0
                    inter_arrivals.append(ia)
                    # Expected wire time from frame size @ 8N1:
                    bits = frame_size * BYTES_PER_SERIAL_BITFRAME
                    expect_ms = (bits / BAUD) * 1000.0
                    low, high = expect_ms * (1.0 - JITTER_MARGIN), expect_ms * (1.0 + JITTER_MARGIN)
                    if ia < low or ia > high:
                        print(f"[jitter] Δt={ia:.1f} ms (expected ~{expect_ms:.1f} ms, ±{int(JITTER_MARGIN*100)}%)", file=sys.stderr)
                last_t = now

                frames += 1
                if show_stats:
                    if points_xyz is not None:
                        npts = points_xyz.shape[0]
                    else:
                        npts = 0
                    if len(inter_arrivals) >= 5:
                        fps = 1000.0 / (sum(inter_arrivals) / len(inter_arrivals))
                        fps_avg = 0.9*(fps_avg or fps) + 0.1*fps
                    print(f"[ok] seq={hdr['seq_no']} tlvs={hdr['tlv_count']} points={npts} frame_size={frame_size}B"
                          + (f" fps≈{fps_avg:.2f}" if fps_avg else ""))

                # ---- HANDOFF POINTS HERE (leave for you to wire later) ----
                # Example placeholder:
                # if points_xyz is not None:
                #     handle_points(points_xyz)  # points_xyz is an (N,3) float32 numpy array

    except KeyboardInterrupt:
        print("\n[info] Stopping (Ctrl-C)")
    finally:
        try:
            ser.close()
        except Exception:
            pass

# -----------------------------
# CLI
# -----------------------------
def main():
    ap = argparse.ArgumentParser(description="RX script for TI IWR6843LEVM UART frames")
    ap.add_argument("--port", required=True, help="Serial device path (e.g., /dev/ttyUSB0 or /dev/serial/by-id/...)")
    args = ap.parse_args()
    run(args.port)

if __name__ == "__main__":
    main()
