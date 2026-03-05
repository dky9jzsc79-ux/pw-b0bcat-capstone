"""
Tests for the Phase 3 baseline-plane functions in differential_analysis.py.

Covers:
- capture_ground_z: Y-filter, mean-Z computation, ground bbox output
- build_baseline_z: averaging, empty input
- identify_ground_cluster: closest-centroid selection, empty input
- segment_by_plane: above/below split, empty input, color preservation
"""

import sys
from pathlib import Path

import numpy as np
import open3d as o3d
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.differential_analysis import (
    capture_ground_z,
    build_baseline_z,
    identify_ground_cluster,
    segment_by_plane,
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


def _default_config(calibration_y_max=2.0):
    return {
        'differential': {
            'calibration_y_max': calibration_y_max,
            'calibration_frames': 10,
        },
        'dbscan': {'eps': 0.50, 'min_points': 3},
        'thresholds': {'min_hazard_size': 0.20},
    }


# ===========================================================================
# capture_ground_z
# ===========================================================================

class TestCaptureGroundZ:
    """Tests for capture_ground_z()."""

    def test_single_cluster_within_y_limit(self):
        """Cluster centroid Y=1.0 is within [0, 2] → accepted."""
        pts = [[0, 1.0, -2.0], [0.1, 1.1, -1.8], [-0.1, 0.9, -2.2]]
        cluster = _make_pcd(pts)
        mean_z, bbox = capture_ground_z([cluster], _default_config())
        assert mean_z == pytest.approx(-2.0, abs=0.01)
        assert bbox['type'] == 'ground'
        assert bbox['color'] == [0.0, 0.4, 1.0]

    def test_cluster_outside_y_limit_rejected(self):
        """Cluster centroid Y=5.0 is outside [0, 2] → ValueError."""
        pts = [[0, 5.0, -2.0], [0.1, 5.1, -1.8]]
        cluster = _make_pcd(pts)
        with pytest.raises(ValueError, match="No clusters"):
            capture_ground_z([cluster], _default_config())

    def test_multiple_clusters_merged(self):
        """Two clusters both within Y-limit, their points are merged."""
        c1 = _make_pcd([[0, 0.5, -1.0], [0, 0.6, -1.0]])
        c2 = _make_pcd([[0, 1.0, -3.0], [0, 1.1, -3.0]])
        mean_z, bbox = capture_ground_z([c1, c2], _default_config())
        assert mean_z == pytest.approx(-2.0, abs=0.01)

    def test_mixed_clusters_y_filter(self):
        """One cluster within, one outside. Only the within-Y cluster counts."""
        inside = _make_pcd([[0, 1.0, -2.0], [0, 1.0, -2.0]])
        outside = _make_pcd([[0, 5.0, 10.0], [0, 5.0, 10.0]])
        mean_z, _ = capture_ground_z([inside, outside], _default_config())
        assert mean_z == pytest.approx(-2.0, abs=0.01)

    def test_empty_clusters_raises(self):
        with pytest.raises(ValueError):
            capture_ground_z([], _default_config())

    def test_ground_bbox_bounds(self):
        """AABB should tightly bound the ground points."""
        pts = [[0, 1.0, -2.0], [1.0, 1.5, -1.0], [-1.0, 0.5, -3.0]]
        cluster = _make_pcd(pts)
        _, bbox = capture_ground_z([cluster], _default_config())
        np.testing.assert_allclose(bbox['min_bound'], [-1.0, 0.5, -3.0])
        np.testing.assert_allclose(bbox['max_bound'], [1.0, 1.5, -1.0])


# ===========================================================================
# build_baseline_z
# ===========================================================================

class TestBuildBaselineZ:
    """Tests for build_baseline_z()."""

    def test_average_of_values(self):
        assert build_baseline_z([-2.0, -1.8, -2.2]) == pytest.approx(-2.0, abs=1e-9)

    def test_single_value(self):
        assert build_baseline_z([-1.5]) == pytest.approx(-1.5)

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="empty"):
            build_baseline_z([])


# ===========================================================================
# identify_ground_cluster
# ===========================================================================

class TestIdentifyGroundCluster:
    """Tests for identify_ground_cluster()."""

    def test_selects_closest_to_baseline(self):
        """Three clusters at Z≈-2, Z≈0, Z≈2. Baseline at -2 → first selected."""
        c_low = _make_pcd([[0, 0, -2.0], [0, 0, -2.1]])
        c_mid = _make_pcd([[0, 0, 0.0], [0, 0, 0.1]])
        c_high = _make_pcd([[0, 0, 2.0], [0, 0, 2.1]])
        ground, remaining = identify_ground_cluster([c_low, c_mid, c_high], -2.0)
        assert len(ground.points) == 2
        assert np.asarray(ground.points)[:, 2].mean() == pytest.approx(-2.05, abs=0.01)
        assert len(remaining) == 2

    def test_empty_cluster_list(self):
        ground, remaining = identify_ground_cluster([], -2.0)
        assert len(ground.points) == 0
        assert remaining == []

    def test_single_cluster(self):
        c = _make_pcd([[0, 0, -1.5]])
        ground, remaining = identify_ground_cluster([c], -2.0)
        assert len(ground.points) == 1
        assert remaining == []


# ===========================================================================
# segment_by_plane
# ===========================================================================

class TestSegmentByPlane:
    """Tests for segment_by_plane()."""

    def test_above_below_split(self):
        """Points above and below baseline_z are correctly separated."""
        pts = [
            [0, 0, 1.0],   # above
            [0, 0, 0.5],   # above
            [0, 0, -0.5],  # below
            [0, 0, -1.0],  # below
        ]
        pcd = _make_pcd(pts)
        pos, neg = segment_by_plane(pcd, baseline_z=0.0)
        assert len(pos.points) == 2
        assert len(neg.points) == 2
        assert all(p[2] >= 0.0 for p in np.asarray(pos.points))
        assert all(p[2] < 0.0 for p in np.asarray(neg.points))

    def test_on_plane_goes_positive(self):
        """Point exactly at baseline_z goes to positive."""
        pcd = _make_pcd([[0, 0, 0.0]])
        pos, neg = segment_by_plane(pcd, baseline_z=0.0)
        assert len(pos.points) == 1
        assert len(neg.points) == 0

    def test_all_above(self):
        pcd = _make_pcd([[0, 0, 1.0], [0, 0, 2.0]])
        pos, neg = segment_by_plane(pcd, baseline_z=0.0)
        assert len(pos.points) == 2
        assert len(neg.points) == 0

    def test_all_below(self):
        pcd = _make_pcd([[0, 0, -1.0], [0, 0, -2.0]])
        pos, neg = segment_by_plane(pcd, baseline_z=0.0)
        assert len(pos.points) == 0
        assert len(neg.points) == 2

    def test_empty_point_cloud(self):
        pcd = o3d.geometry.PointCloud()
        pos, neg = segment_by_plane(pcd, baseline_z=0.0)
        assert len(pos.points) == 0
        assert len(neg.points) == 0

    def test_colors_preserved(self):
        """Colors should follow the split."""
        pts = [[0, 0, 1.0], [0, 0, -1.0]]
        colors = [[1, 0, 0], [0, 1, 0]]
        pcd = _make_pcd(pts, colors)
        pos, neg = segment_by_plane(pcd, baseline_z=0.0)
        np.testing.assert_allclose(np.asarray(pos.colors), [[1, 0, 0]])
        np.testing.assert_allclose(np.asarray(neg.colors), [[0, 1, 0]])
