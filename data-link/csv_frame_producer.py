#!/usr/bin/env python3
"""
CSV Replay Frame Producer for the spatial-intelligence pipeline.

Reads a radar log CSV produced by ``read_tlv_terminal.py --log`` and replays
each frame as an Open3D PointCloud, conforming to the same ``run_threaded``
interface as ``UartFrameProducer`` and ``FrameProducer`` (see ADR-016).

Grouping strategy
-----------------
Each unique ``Timestamp`` value in the log corresponds to one call to
``logToCsv()``, i.e. one parsed radar frame.  Rows sharing a timestamp are
the detected objects for that frame; their X(m)/Y(m)/Z(m) columns form the
(N,3) array passed to ``xyz_to_pointcloud``.

Timing modes
------------
* ``replay_speed`` (default 1.0) — replays using the original inter-frame
  wall-clock gaps recorded in the CSV, scaled by ``replay_speed``
  (e.g. 2.0 = twice as fast).  Set to ``None`` to disable and use
  ``frame_rate`` instead.
* ``frame_rate`` — fixed Hz playback, used when ``replay_speed`` is ``None``.

Usage (standalone test)
-----------------------
    from csv_frame_producer import CsvFrameProducer
    producer = CsvFrameProducer('radar_log_20260204_121407.csv')
    for pcd in producer.iter_frames():
        print(len(pcd.points))

Usage (pipeline integration via main.py)
-----------------------------------------
    python main.py --continuous-gui --replay data-link/radar_log_20260204_121407.csv --infinite
"""

import csv
import sys
import time
import os
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from queue import Full
from typing import Iterator, Optional

import numpy as np

# ---------------------------------------------------------------------------
# Open3D is required; import helper from sibling module when available
# ---------------------------------------------------------------------------
try:
    import open3d as o3d
    _OPEN3D_AVAILABLE = True
except ImportError:
    _OPEN3D_AVAILABLE = False

# Re-use the same conversion helper that UartFrameProducer uses so the output
# is bit-for-bit identical.
_DATALINK_DIR = Path(__file__).parent
sys.path.insert(0, str(_DATALINK_DIR))
from read_tlv_terminal import xyz_to_pointcloud, to_xyz_array


# ---------------------------------------------------------------------------
# Public class
# ---------------------------------------------------------------------------

class CsvFrameProducer:
    """Drop-in replacement for FrameProducer / UartFrameProducer.

    Reads a radar-log CSV file produced by ``read_tlv_terminal.py --log`` and
    replays its frames through the spatial-intelligence pipeline queue.

    Parameters
    ----------
    csv_path:
        Path to the ``.csv`` log file.
    frame_rate:
        Fixed playback frame rate in Hz.  Only used when ``replay_speed`` is
        ``None``.  Defaults to 4.0.
    replay_speed:
        Multiplier applied to original inter-frame gaps.  1.0 = real-time,
        2.0 = double speed, 0.5 = half speed, ``None`` = use fixed
        ``frame_rate``.  Defaults to 1.0 (real-time replay).
    loop:
        If ``True``, restart from the first frame after the last one has been
        sent.  Useful for ``--infinite`` mode.  Defaults to ``False``.
    """

    def __init__(
        self,
        csv_path: str,
        frame_rate: float = 4.0,
        replay_speed: Optional[float] = 1.0,
        loop: bool = False,
    ):
        self.csv_path = Path(csv_path)
        if not self.csv_path.exists():
            raise FileNotFoundError(f"CSV log not found: {self.csv_path}")

        self.frame_rate = frame_rate
        self.replay_speed = replay_speed
        self.loop = loop
        self.running = False

        # Load and index frames at construction time so we fail-fast on bad files.
        self._frames = self._load_frames()

        if not self._frames:
            raise ValueError(f"No valid frames found in {self.csv_path}")

        total_pts = sum(len(xyz) for _, xyz in self._frames)
        print(f"CsvFrameProducer initialized:")
        print(f"  - Source    : {self.csv_path.name}")
        print(f"  - Frames    : {len(self._frames)}")
        print(f"  - Total pts : {total_pts}")
        if self.replay_speed is not None:
            print(f"  - Timing    : original timestamps × {self.replay_speed:.2f}x")
        else:
            print(f"  - Timing    : fixed {self.frame_rate:.1f} Hz")
        print(f"  - Loop      : {self.loop}")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_frames(self):
        """Parse the CSV and return an ordered list of (timestamp, xyz) tuples.

        Returns
        -------
        list of (datetime, np.ndarray shape (N,3))
            Ordered by timestamp, one entry per unique timestamp in the log.
        """
        # Use an OrderedDict keyed by timestamp string to preserve log order
        # while deduplicating rows within the same frame.
        rows_by_ts: "OrderedDict[str, list]" = OrderedDict()

        with open(self.csv_path, newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ts_str = row["Timestamp"]
                rows_by_ts.setdefault(ts_str, []).append(row)

        frames = []
        for ts_str, rows in rows_by_ts.items():
            try:
                ts = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                try:
                    ts = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    # Skip malformed rows
                    continue

            x_list, y_list, z_list = [], [], []
            for row in rows:
                try:
                    x_list.append(float(row["X(m)"]))
                    y_list.append(float(row["Y(m)"]))
                    z_list.append(float(row["Z(m)"]))
                except (ValueError, KeyError):
                    continue  # Skip malformed rows

            if not x_list:
                continue  # Skip empty frames (zero detections)

            xyz = to_xyz_array(x_list, y_list, z_list)
            frames.append((ts, xyz))

        return frames

    def _compute_gaps(self):
        """Return a list of inter-frame sleep durations in seconds.

        The first frame has gap 0.  Subsequent gaps are derived from the
        timestamp differences in the CSV, scaled by ``replay_speed``.
        For fixed-rate mode (``replay_speed`` is None) all gaps are
        ``1 / frame_rate``.
        """
        gaps = [0.0]  # First frame is emitted immediately

        if self.replay_speed is None:
            # Fixed-rate
            fixed_gap = 1.0 / self.frame_rate
            gaps.extend([fixed_gap] * (len(self._frames) - 1))
        else:
            for i in range(1, len(self._frames)):
                dt = (self._frames[i][0] - self._frames[i - 1][0]).total_seconds()
                gaps.append(max(0.0, dt / self.replay_speed))

        return gaps

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def iter_frames(self) -> Iterator[o3d.geometry.PointCloud]:
        """Yield PointCloud objects one per frame (single-threaded convenience).

        Respects timing (blocks between frames).  Loops if ``self.loop`` is
        set.
        """
        if not _OPEN3D_AVAILABLE:
            raise RuntimeError("open3d not installed — cannot produce PointCloud frames")

        gaps = self._compute_gaps()
        while True:
            for (ts, xyz), gap in zip(self._frames, gaps):
                if gap > 0:
                    time.sleep(gap)
                yield xyz_to_pointcloud(xyz)
            if not self.loop:
                break

    def run_threaded(
        self,
        data_queue,
        max_frames: Optional[int] = None,
        stop_event=None,
        pause_event=None,
    ) -> None:
        """Push PointCloud frames into *data_queue* (producer/consumer pattern).

        Matches the ``FrameProducer.run_threaded`` and
        ``UartFrameProducer.run_threaded`` signatures so this class is a
        drop-in replacement in ``spatial-intelligence/pipeline/runners.py``.

        Parameters
        ----------
        data_queue:
            ``queue.LifoQueue`` (or ``Queue``) to push frames into.
        max_frames:
            Stop after this many frames.  ``None`` = replay the whole file
            (or loop forever if ``self.loop`` is set).
        stop_event:
            ``threading.Event`` — when set, terminate immediately.
        pause_event:
            ``threading.Event`` — when set, sleep until cleared.
        """
        if not _OPEN3D_AVAILABLE:
            raise RuntimeError("open3d not installed — cannot produce PointCloud frames")

        self.running = True
        frames_produced = 0
        gaps = self._compute_gaps()

        try:
            while self.running:
                for (ts, xyz), gap in zip(self._frames, gaps):
                    # --- Stop check ---
                    if stop_event and stop_event.is_set():
                        return
                    if not self.running:
                        return
                    if max_frames is not None and frames_produced >= max_frames:
                        return

                    # --- Pause handling ---
                    while pause_event and pause_event.is_set():
                        if stop_event and stop_event.is_set():
                            return
                        time.sleep(0.05)

                    # --- Timing ---
                    if gap > 0:
                        # Sleep in small increments so we can respond to stop quickly
                        deadline = time.monotonic() + gap
                        while time.monotonic() < deadline:
                            if stop_event and stop_event.is_set():
                                return
                            time.sleep(min(0.05, deadline - time.monotonic()))

                    # --- Emit frame ---
                    pcd = xyz_to_pointcloud(xyz)
                    try:
                        data_queue.put(pcd, timeout=0.1)
                        frames_produced += 1
                    except Full:
                        pass  # LIFO queue full — newest frame wins when consumer catches up

                # End of file
                if not self.loop:
                    print(f"CsvFrameProducer: replay complete ({frames_produced} frames)")
                    break
                # Loop: restart gaps list
                gaps = self._compute_gaps()

        finally:
            self.running = False

    def stop(self):
        """Signal the producer to stop (used by runners.py cleanup)."""
        self.running = False


# ---------------------------------------------------------------------------
# Quick standalone smoke-test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Replay a radar CSV log as PointCloud frames")
    p.add_argument("csv_path", help="Path to radar log CSV")
    p.add_argument("--speed", type=float, default=1.0,
                   help="Replay speed multiplier (default 1.0 = real-time)")
    p.add_argument("--rate", type=float, default=None,
                   help="Fixed frame rate Hz (overrides --speed)")
    p.add_argument("--loop", action="store_true", help="Loop indefinitely")
    args = p.parse_args()

    replay_speed = None if args.rate is not None else args.speed
    frame_rate = args.rate or 4.0

    producer = CsvFrameProducer(
        csv_path=args.csv_path,
        frame_rate=frame_rate,
        replay_speed=replay_speed,
        loop=args.loop,
    )

    print("\nReplaying frames (Ctrl+C to stop)...\n")
    for i, pcd in enumerate(producer.iter_frames()):
        print(f"Frame {i+1:4d}: {len(pcd.points):3d} points")
