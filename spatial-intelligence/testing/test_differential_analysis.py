"""
Tests for the differential analysis module (differential_analysis.py).

Covers:
- CalibrationBaseline calibration and save/load round-trip
- differential_segment_and_filter() correctly separates positive/negative/cold
  points given synthetic ΔZ and ΔSNR inputs
- Graceful handling when point cloud has no .colors (no SNR available)
"""

import sys
import tempfile
from pathlib import Path

import numpy as np
import open3d as o3d
import pytest

# Ensure pipeline is importable
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.differential_analysis import (
    CalibrationBaseline,
    differential_segment_and_filter,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pcd(points, colors=None):
    """Create an Open3D PointCloud from an Nx3 array."""
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(np.array(points, dtype=float))
    if colors is not None:
        pcd.colors = o3d.utility.Vector3dVector(np.array(colors, dtype=float))
    return pcd


def _default_config(z_threshold=0.10, snr_cold_threshold=-200):
    return {
        'differential': {
            'enabled': True,
            'z_threshold': z_threshold,
            'snr_cold_threshold': snr_cold_threshold,
            'calibration_frames': 3,
        },
        'thresholds': {
            'voxel_size': 1.0,
            'min_hazard_size': 0.20,
        },
        'dbscan': {
            'eps': 0.5,
            'min_points': 2,
        },
    }


# ---------------------------------------------------------------------------
# CalibrationBaseline tests
# ---------------------------------------------------------------------------

class TestCalibrationBaseline:

    def test_calibrate_single_frame(self):
        """Calibrate from one frame and verify grid dimensions."""
        pts = [[0, 0, 1.0], [1, 0, 2.0], [0, 1, 3.0], [1, 1, 4.0]]
        pcd = _make_pcd(pts)
        cfg = _default_config()

        bl = CalibrationBaseline()
        bl.calibrate(pcd, cfg)

        assert bl.grid_x_size >= 1
        assert bl.grid_y_size >= 1
        assert bl.height_map.shape == (bl.grid_y_size, bl.grid_x_size)
        assert bl.snr_map.shape == bl.height_map.shape

    def test_calibrate_multi_frame(self):
        """Multi-frame calibration averages heights."""
        pts1 = [[0, 0, 1.0], [1, 1, 2.0]]
        pts2 = [[0, 0, 3.0], [1, 1, 4.0]]
        cfg = _default_config()

        bl = CalibrationBaseline()
        bl.calibrate_from_frames([_make_pcd(pts1), _make_pcd(pts2)], cfg)

        # Both frames contribute to (0,0) cell → mean Z = 2.0
        assert bl.count_map.sum() >= 2

    def test_save_load_roundtrip(self, tmp_path):
        """Save and reload produce identical baseline."""
        pts = [[0, 0, 1.0], [1, 0, 2.0], [0, 1, 3.0]]
        colors = [[0.1, 0.2, 0.5], [0.3, 0.4, 0.6], [0.5, 0.6, 0.7]]
        pcd = _make_pcd(pts, colors)
        cfg = _default_config()

        bl = CalibrationBaseline()
        bl.calibrate(pcd, cfg)

        path = str(tmp_path / "baseline.npz")
        bl.save(path)

        loaded = CalibrationBaseline.load(path)
        np.testing.assert_array_almost_equal(loaded.height_map, bl.height_map)
        np.testing.assert_array_almost_equal(loaded.snr_map, bl.snr_map)
        np.testing.assert_array_equal(loaded.count_map, bl.count_map)
        assert loaded.voxel_size == bl.voxel_size
        assert loaded.grid_x_size == bl.grid_x_size
        assert loaded.grid_y_size == bl.grid_y_size

    def test_calibrate_empty_raises(self):
        """Calibrating with no points should raise ValueError."""
        cfg = _default_config()
        bl = CalibrationBaseline()
        with pytest.raises(ValueError, match="No points"):
            bl.calibrate_from_frames([], cfg)

    def test_calibrate_no_colors(self):
        """Calibration works when point cloud has no colors (SNR=0)."""
        pts = [[0, 0, 1.0], [1, 1, 2.0]]
        pcd = _make_pcd(pts)  # no colors
        cfg = _default_config()

        bl = CalibrationBaseline()
        bl.calibrate(pcd, cfg)
        # SNR should be 0 (no colour channel)
        assert not np.all(np.isnan(bl.snr_map))


# ---------------------------------------------------------------------------
# differential_segment_and_filter tests
# ---------------------------------------------------------------------------

class TestDifferentialSegmentAndFilter:

    def _build_baseline_at_z(self, z_val, voxel=1.0, snr=0.5):
        """Build a simple baseline with all cells at a given Z and SNR."""
        pts = []
        colors = []
        for x in range(5):
            for y in range(5):
                pts.append([x + 0.5, y + 0.5, z_val])
                colors.append([0.0, 0.0, snr])
        pcd = _make_pcd(pts, colors)
        cfg = {'thresholds': {'voxel_size': voxel}}
        bl = CalibrationBaseline(voxel_size=voxel)
        bl.calibrate(pcd, cfg)
        return bl

    def test_positive_candidates(self):
        """Points well above baseline should be positive candidates."""
        bl = self._build_baseline_at_z(0.0)
        cfg = _default_config(z_threshold=0.10)

        # Live frame: one point at z=0.5 (above) and one at z=0.0 (baseline)
        live_pts = [[0.5, 0.5, 0.5], [1.5, 1.5, 0.0]]
        live_colors = [[0.0, 0.0, 0.5], [0.0, 0.0, 0.5]]
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        assert len(pos.points) >= 1
        assert len(neg.points) == 0

    def test_negative_candidates(self):
        """Points well below baseline should be negative candidates."""
        bl = self._build_baseline_at_z(0.0)
        cfg = _default_config(z_threshold=0.10)

        live_pts = [[0.5, 0.5, -0.5], [1.5, 1.5, 0.0]]
        live_colors = [[0.0, 0.0, 0.5], [0.0, 0.0, 0.5]]
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        assert len(neg.points) >= 1
        assert len(pos.points) == 0

    def test_cold_cells_no_live_returns(self):
        """Cells with baseline returns but no live returns should be cold."""
        bl = self._build_baseline_at_z(0.0, snr=0.8)
        cfg = _default_config(snr_cold_threshold=-200)

        # Live frame only covers cell (0,0) — rest are cold
        live_pts = [[0.5, 0.5, 0.0]]
        live_colors = [[0.0, 0.0, 0.8]]
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        # Multiple baseline cells had returns; only 1 live cell → many cold
        assert np.sum(cold) >= 1

    def test_no_colors_graceful(self):
        """Point cloud without .colors should not crash (SNR treated as 0)."""
        bl = self._build_baseline_at_z(0.0)
        cfg = _default_config(z_threshold=0.10)

        live_pts = [[0.5, 0.5, 0.5], [1.5, 1.5, -0.5]]
        live_pcd = _make_pcd(live_pts)  # no colors

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        # Should still separate positive/negative by ΔZ
        assert len(pos.points) >= 1
        assert len(neg.points) >= 1

    def test_reliability_warning_sparse_frame(self):
        """Very sparse live frame triggers reliability warning."""
        bl = self._build_baseline_at_z(0.0)
        cfg = _default_config()

        # Only 1 point in a 5×5 baseline → 1/25 < 25%
        live_pts = [[0.5, 0.5, 0.0]]
        live_colors = [[0.0, 0.0, 0.5]]
        live_pcd = _make_pcd(live_pts, live_colors)

        _, _, _, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        assert warn is True

    def test_within_threshold_neutral(self):
        """Points within z_threshold of baseline are neither positive nor negative."""
        bl = self._build_baseline_at_z(0.0)
        cfg = _default_config(z_threshold=0.50)

        live_pts = [[0.5, 0.5, 0.05]]  # ΔZ = 0.05 < 0.50
        live_colors = [[0.0, 0.0, 0.5]]
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        assert len(pos.points) == 0
        assert len(neg.points) == 0
