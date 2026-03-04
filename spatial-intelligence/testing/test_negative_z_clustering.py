"""
Tests for Alt A: Negative-Z DBSCAN clustering (cluster_negative_hazards).

Covers:
- DBSCAN clusters negative-Z candidates into crater AABBs
- Output dicts have correct keys: type='crater', color, track_id=None
- Small clusters are filtered by min_hazard_size
"""

import sys
from pathlib import Path

import numpy as np
import open3d as o3d
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.differential_analysis import cluster_negative_hazards


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pcd(points):
    """Create an Open3D PointCloud from an Nx3 array."""
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(np.array(points, dtype=float))
    return pcd


def _default_config(eps=0.5, min_points=2, min_hazard_size=0.20):
    return {
        'dbscan': {
            'eps': eps,
            'min_points': min_points,
        },
        'thresholds': {
            'voxel_size': 0.50,
            'min_hazard_size': min_hazard_size,
        },
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestClusterNegativeHazards:

    def test_single_cluster_produces_crater_bbox(self):
        """A tight cluster of negative-Z points produces one crater AABB."""
        pts = [
            [0.0, 0.0, -0.5],
            [0.1, 0.0, -0.6],
            [0.0, 0.1, -0.5],
            [0.1, 0.1, -0.7],
            [0.2, 0.2, -0.5],
            [0.3, 0.3, -0.4],
        ]
        pcd = _make_pcd(pts)
        cfg = _default_config(eps=0.5, min_points=2, min_hazard_size=0.10)

        bboxes = cluster_negative_hazards(pcd, cfg, verbose=False)

        assert len(bboxes) >= 1
        bb = bboxes[0]
        assert bb['type'] == 'crater'
        assert bb['track_id'] is None
        assert bb['color'] == [1.0, 0.5, 0.0]
        assert 'min_bound' in bb
        assert 'max_bound' in bb

    def test_empty_pcd_returns_no_bboxes(self):
        """Empty point cloud produces no crater bboxes."""
        pcd = o3d.geometry.PointCloud()  # no points set
        cfg = _default_config()

        bboxes = cluster_negative_hazards(pcd, cfg, verbose=False)
        assert bboxes == []

    def test_small_cluster_filtered(self):
        """Clusters smaller than min_hazard_size are filtered out."""
        # Points within a 0.05m extent — below 0.20m min
        pts = [
            [0.00, 0.00, -0.5],
            [0.01, 0.01, -0.5],
            [0.02, 0.00, -0.5],
        ]
        pcd = _make_pcd(pts)
        cfg = _default_config(eps=0.5, min_points=2, min_hazard_size=0.20)

        bboxes = cluster_negative_hazards(pcd, cfg, verbose=False)
        assert len(bboxes) == 0

    def test_two_separate_clusters(self):
        """Two well-separated clusters produce two crater bboxes."""
        cluster_a = [[0.0 + dx, 0.0 + dy, -0.5] for dx in np.linspace(0, 0.4, 5) for dy in np.linspace(0, 0.4, 5)]
        cluster_b = [[5.0 + dx, 5.0 + dy, -0.5] for dx in np.linspace(0, 0.4, 5) for dy in np.linspace(0, 0.4, 5)]
        pts = cluster_a + cluster_b
        pcd = _make_pcd(pts)
        cfg = _default_config(eps=0.5, min_points=2, min_hazard_size=0.10)

        bboxes = cluster_negative_hazards(pcd, cfg, verbose=False)
        assert len(bboxes) == 2

    def test_bbox_dict_schema(self):
        """Every returned bbox dict has the required keys."""
        pts = [[x * 0.1, y * 0.1, -0.5] for x in range(5) for y in range(5)]
        pcd = _make_pcd(pts)
        cfg = _default_config(eps=0.5, min_points=2, min_hazard_size=0.05)

        bboxes = cluster_negative_hazards(pcd, cfg, verbose=False)
        assert len(bboxes) >= 1
        required_keys = {'type', 'min_bound', 'max_bound', 'center', 'extent',
                         'volume', 'color', 'track_id'}
        for bb in bboxes:
            assert required_keys.issubset(bb.keys()), f"Missing keys: {required_keys - bb.keys()}"
