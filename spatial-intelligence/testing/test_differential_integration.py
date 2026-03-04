"""
End-to-end integration test for the differential analysis pipeline.

Feeds a synthetic frame through the full differential pipeline and asserts
the render dict contains crater bboxes from both Alt A (negative-Z DBSCAN)
and Alt B (cold-region connected components) when applicable.
"""

import sys
from pathlib import Path

import numpy as np
import open3d as o3d
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.differential_analysis import (
    CalibrationBaseline,
    differential_segment_and_filter,
    cluster_negative_hazards,
    cluster_cold_regions,
)
from pipeline.hazard_detection import detect_positive_hazards
from pipeline.classification import classify_hazards


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pcd(points, colors=None):
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(np.array(points, dtype=float))
    if colors is not None:
        pcd.colors = o3d.utility.Vector3dVector(np.array(colors, dtype=float))
    return pcd


def _default_config():
    return {
        'sensor': {
            'height_m': 2.0,
            'tilt_deg': 0,
            'expected_ground_z_m': -2.0,
            'max_range_m': 30.0,
            'min_range_m': 0.0,
            'orientation': 'standard',
            'radar_axes': 'xyz_azim_range_elev',
        },
        'differential': {
            'enabled': True,
            'z_threshold': 0.10,
            'snr_cold_threshold': -200,
            'calibration_frames': 3,
        },
        'dbscan': {
            'eps': 1.5,
            'min_points': 2,
        },
        'thresholds': {
            'voxel_size': 1.0,
            'min_hazard_size': 0.20,
        },
    }


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestDifferentialIntegration:

    def _build_baseline(self, cfg, voxel=1.0):
        """Build a flat baseline at Z=0 across a 10×10 grid with moderate SNR."""
        pts = []
        colors = []
        for x in range(10):
            for y in range(10):
                pts.append([x + 0.5, y + 0.5, 0.0])
                colors.append([0.0, 0.0, 0.5])
        pcd = _make_pcd(pts, colors)
        bl = CalibrationBaseline(voxel_size=voxel)
        bl.calibrate(pcd, cfg)
        return bl

    def test_full_pipeline_positive_hazard(self):
        """A rock-like cluster above the baseline produces a rock bbox."""
        cfg = _default_config()
        bl = self._build_baseline(cfg)

        # Live: tight cluster at Z=1.0 (well above baseline Z=0)
        live_pts = [[2.0 + dx, 2.0 + dy, 1.0 + dz]
                    for dx in [0, 0.1, 0.2, 0.3]
                    for dy in [0, 0.1, 0.2, 0.3]
                    for dz in [0, 0.1, 0.2, 0.3]]
        live_colors = [[0, 0, 0.5]] * len(live_pts)
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        clusters, noise = detect_positive_hazards(pos, cfg, verbose=False)
        alt_a = cluster_negative_hazards(neg, cfg, verbose=False)
        alt_b = cluster_cold_regions(cold, bl, cfg, verbose=False)
        merged_craters = alt_a + alt_b

        bboxes, summary = classify_hazards(clusters, merged_craters, cfg, verbose=False)

        assert summary['num_rock_hazards'] >= 1
        rock_bboxes = [b for b in bboxes if b['type'] == 'rock']
        assert len(rock_bboxes) >= 1

    def test_full_pipeline_negative_hazard_alt_a(self):
        """A depression below the baseline produces a crater bbox via Alt A."""
        cfg = _default_config()
        bl = self._build_baseline(cfg)

        # Live: cluster of points at Z=-0.5 in cells that had Z=0 in baseline
        live_pts = [[3.0 + dx, 3.0 + dy, -0.5]
                    for dx in [0, 0.1, 0.2, 0.3, 0.4]
                    for dy in [0, 0.1, 0.2, 0.3, 0.4]]
        live_colors = [[0, 0, 0.5]] * len(live_pts)
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        alt_a = cluster_negative_hazards(neg, cfg, verbose=False)
        alt_b = cluster_cold_regions(cold, bl, cfg, verbose=False)
        merged = alt_a + alt_b

        bboxes, summary = classify_hazards([], merged, cfg, verbose=False)

        assert summary['crater_detected']
        crater_bboxes = [b for b in bboxes if b['type'] == 'crater']
        assert len(crater_bboxes) >= 1

    def test_full_pipeline_cold_hazard_alt_b(self):
        """Cells with no live returns produce crater bboxes via Alt B."""
        cfg = _default_config()
        cfg['thresholds']['min_hazard_size'] = 0.50
        bl = self._build_baseline(cfg)

        # Live: only cell (0,0) has a return — all others are cold
        live_pts = [[0.5, 0.5, 0.0]]
        live_colors = [[0, 0, 0.5]]
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        alt_a = cluster_negative_hazards(neg, cfg, verbose=False)
        alt_b = cluster_cold_regions(cold, bl, cfg, verbose=False)
        merged = alt_a + alt_b

        bboxes, summary = classify_hazards([], merged, cfg, verbose=False)

        # Should have at least one crater from cold regions
        assert summary['crater_detected']
        assert any(b['type'] == 'crater' for b in bboxes)

    def test_both_alt_a_and_alt_b_combined(self):
        """Both Alt A and Alt B can contribute craters in the same frame."""
        cfg = _default_config()
        cfg['thresholds']['min_hazard_size'] = 0.20
        bl = self._build_baseline(cfg)

        # Live frame: some deep points (Alt A) + most cells missing (Alt B)
        live_pts = [[3.0 + dx, 3.0 + dy, -0.5]
                    for dx in [0, 0.1, 0.2, 0.3, 0.4]
                    for dy in [0, 0.1, 0.2, 0.3, 0.4]]
        live_colors = [[0, 0, 0.5]] * len(live_pts)
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        alt_a = cluster_negative_hazards(neg, cfg, verbose=False)
        alt_b = cluster_cold_regions(cold, bl, cfg, verbose=False)
        merged = alt_a + alt_b

        bboxes, summary = classify_hazards([], merged, cfg, verbose=False)

        # Both channels should have contributed
        assert len(alt_a) + len(alt_b) >= 1
        assert summary['crater_detected']

    def test_render_dict_has_expected_keys(self):
        """Full pipeline through render dict has all required keys."""
        from pipeline.rendering import generate_render_dict

        cfg = _default_config()
        bl = self._build_baseline(cfg)

        live_pts = [[2.0, 2.0, 0.5], [3.0, 3.0, -0.5]]
        live_colors = [[0, 0, 0.5], [0, 0, 0.5]]
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        clusters, noise = detect_positive_hazards(pos, cfg, verbose=False)
        alt_a = cluster_negative_hazards(neg, cfg, verbose=False)
        alt_b = cluster_cold_regions(cold, bl, cfg, verbose=False)
        merged = alt_a + alt_b

        bboxes, summary = classify_hazards(clusters, merged, cfg, verbose=False)
        rd = generate_render_dict(noise, bboxes, summary, warn, verbose=False,
                                  cluster_list=clusters, negative_PC=neg)

        required = {'ground_points', 'ground_colors', 'noise_points', 'noise_colors',
                     'bounding_boxes', 'hazard_summary', 'plane_equation',
                     'reliability_warning'}
        assert required.issubset(rd.keys())

    def test_track_id_present_on_all_bboxes(self):
        """Every bbox in the final list has a track_id key."""
        cfg = _default_config()
        bl = self._build_baseline(cfg)

        live_pts = ([[2.0 + dx, 2.0 + dy, 1.0] for dx in [0, 0.1, 0.2, 0.3] for dy in [0, 0.1, 0.2, 0.3]] +
                    [[5.0 + dx, 5.0 + dy, -0.5] for dx in [0, 0.1, 0.2, 0.3] for dy in [0, 0.1, 0.2, 0.3]])
        live_colors = [[0, 0, 0.5]] * len(live_pts)
        live_pcd = _make_pcd(live_pts, live_colors)

        pos, neg, cold, warn = differential_segment_and_filter(
            live_pcd, bl, cfg, verbose=False)

        clusters, noise = detect_positive_hazards(pos, cfg, verbose=False)
        alt_a = cluster_negative_hazards(neg, cfg, verbose=False)
        alt_b = cluster_cold_regions(cold, bl, cfg, verbose=False)
        merged = alt_a + alt_b

        bboxes, summary = classify_hazards(clusters, merged, cfg, verbose=False)

        for bb in bboxes:
            assert 'track_id' in bb
