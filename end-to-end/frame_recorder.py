"""
FrameRecorder — records raw radar frames to CSV + auto-generates manifest stubs.

Used by the streaming GUI's Record button.  The consumer thread calls
`record_frame()` each iteration when recording is active; the GUI calls
`start()` / `stop()` via a shared state dict.

CSV format matches the existing `data-link/read_tlv_terminal.py` layout so
the resulting file is directly replayable with `CsvFrameProducer`.
"""

import csv
import json
import os
from datetime import datetime
from pathlib import Path

import numpy as np


class FrameRecorder:
    """Records raw PointCloud frames to CSV and writes a manifest stub on stop."""

    def __init__(self, output_dir=None, manifest_dir=None):
        """
        Args:
            output_dir:   Where to write the CSV file.  Defaults to
                          ``data-link/`` inside the project root.
            manifest_dir: Where to write the manifest JSON stub.  Defaults to
                          ``end-to-end/manifests/``.
        """
        project_root = Path(__file__).resolve().parent.parent
        self.output_dir = Path(output_dir) if output_dir else project_root / "data-link"
        self.manifest_dir = Path(manifest_dir) if manifest_dir else project_root / "end-to-end" / "manifests"

        # State
        self._csv_file = None
        self._csv_writer = None
        self._csv_path = None
        self._frame_counter = 0
        self._recording = False

        # Metadata collected during the recording session
        self._metadata = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self, metadata=None):
        """Begin a new recording session.

        Args:
            metadata: dict with optional keys ``config_file``,
                      ``baseline_z``, ``pipeline_config`` (the active
                      Parameters.json dict), ``sensor_cfg`` (DSP .cfg path).
        """
        if self._recording:
            return  # Already recording

        self._metadata = dict(metadata or {})
        self.output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._csv_path = self.output_dir / f"radar_log_{timestamp}.csv"
        self._csv_file = open(self._csv_path, "w", newline="")
        self._csv_writer = csv.writer(self._csv_file)

        headers = [
            "Timestamp", "Frame", "ObjIdx",
            "X(m)", "Y(m)", "Z(m)", "V(m/s)",
            "Range(m)", "Azimuth(deg)", "Elevation(deg)",
            "SNR", "Noise",
        ]
        self._csv_writer.writerow(headers)
        self._frame_counter = 0
        self._recording = True

    def record_frame(self, pcd):
        """Append one PointCloud frame to the CSV.

        Called from the consumer thread on every iteration while recording
        is active.  Accepts an ``open3d.geometry.PointCloud``.
        """
        if not self._recording or self._csv_writer is None:
            return

        xyz = np.asarray(pcd.points)
        n = xyz.shape[0]
        if n == 0:
            self._frame_counter += 1
            return

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        for i in range(n):
            row = [
                ts,
                self._frame_counter,
                i,
                round(float(xyz[i, 0]), 3),
                round(float(xyz[i, 1]), 3),
                round(float(xyz[i, 2]), 3),
                "",   # V(m/s)  — not available from replay/raw pcd
                "",   # Range
                "",   # Azimuth
                "",   # Elevation
                "",   # SNR
                "",   # Noise
            ]
            self._csv_writer.writerow(row)

        self._frame_counter += 1

    def stop(self):
        """Finalise the recording: close CSV, write manifest stub.

        Returns the path to the manifest stub, or ``None`` if nothing was
        recorded.
        """
        if not self._recording:
            return None

        self._recording = False

        # Close CSV
        if self._csv_file is not None:
            self._csv_file.close()
            self._csv_file = None
            self._csv_writer = None

        if self._frame_counter == 0:
            return None

        # Write manifest stub
        manifest = self._build_manifest_stub()
        self.manifest_dir.mkdir(parents=True, exist_ok=True)
        manifest_name = self._csv_path.stem + ".json"
        manifest_path = self.manifest_dir / manifest_name
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        print(f"[Recorder] CSV saved → {self._csv_path}")
        print(f"[Recorder] Manifest stub → {manifest_path}")
        print(f"[Recorder] {self._frame_counter} frames recorded")
        print(f"[Recorder] Fill in 'objects' in the manifest, then run the accuracy test.")

        return manifest_path

    @property
    def is_recording(self):
        return self._recording

    @property
    def frame_count(self):
        return self._frame_counter

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _build_manifest_stub(self):
        """Build the manifest JSON dict with auto-filled fields."""
        baseline_z = self._metadata.get("baseline_z")
        sensor_cfg = self._metadata.get("sensor_cfg", "")
        pipeline_config = self._metadata.get("pipeline_config", {})

        # Extract key pipeline params for reproducibility
        dbscan = pipeline_config.get("dbscan", {})
        thresholds = pipeline_config.get("thresholds", {})
        sensor = pipeline_config.get("sensor", {})
        tracking = pipeline_config.get("tracking", {})

        return {
            "csv_file": self._csv_path.name,
            "description": "TODO: describe the scene (e.g. 'cardboard box at 4 m')",
            "baseline_z": baseline_z,
            "sensor_cfg": sensor_cfg,
            "pipeline_parameters": {
                "dbscan_eps": dbscan.get("eps"),
                "dbscan_min_points": dbscan.get("min_points"),
                "voxel_size": thresholds.get("voxel_size"),
                "min_hazard_size": thresholds.get("min_hazard_size"),
                "sensor_height_m": sensor.get("height_m"),
                "tracking_enabled": tracking.get("enabled"),
            },
            "recorded_frames": self._frame_counter,
            "objects": [
                {
                    "type": "rock",
                    "material": "TODO",
                    "approx_distance_m": 0.0,
                }
            ],
        }
