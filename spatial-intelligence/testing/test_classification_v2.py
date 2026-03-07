"""
Tests for classify_hazards_v2 and helpers in classification.py (Phase 3).

Covers:
- _clusters_to_bboxes: size filtering, type/color assignment
- classify_hazards_v2: full classification with rocks and craters
"""

import sys
from pathlib import Path

import numpy as np
import open3d as o3d
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.classification import (
    classify_hazards_v2,
    _clusters_to_bboxes,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pcd(points):
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(np.array(points, dtype=float))
    return pcd


def _default_config():
    return {
        'thresholds': {'min_hazard_size': 0.20},
        'dbscan': {'eps': 0.50, 'min_points': 3},
    }


# ===========================================================================
# _clusters_to_bboxes
# ===========================================================================

class TestClustersToBboxes:

    def test_rock_passes_size_filter(self):
        """Rock cluster is 1m×1m×1m — well above 0.20m threshold."""
        c = _make_pcd([[0, 0, 0], [1, 1, 1], [0.5, 0.5, 0.5]])
        bboxes = _clusters_to_bboxes([c], 'rock', [1, 0, 0], 0.20, verbose=False)
        assert len(bboxes) == 1
        assert bboxes[0]['type'] == 'rock'
        assert bboxes[0]['color'] == [1, 0, 0]
        assert bboxes[0]['track_id'] is None

    def test_rock_filtered_too_small(self):
        """Rock cluster is 0.1m×0.1m×0.1m — below 0.20m threshold."""
        c = _make_pcd([[0, 0, 0], [0.1, 0.1, 0.1]])
        bboxes = _clusters_to_bboxes([c], 'rock', [1, 0, 0], 0.20, verbose=False)
        assert len(bboxes) == 0

    def test_crater_passes_size_filter(self):
        """Crater only needs XY extent > min_hazard_size."""
        c = _make_pcd([[0, 0, 0], [0.5, 0, 0], [0, 0.5, 0]])
        bboxes = _clusters_to_bboxes([c], 'crater', [1, 0.5, 0], 0.20, verbose=False)
        assert len(bboxes) == 1
        assert bboxes[0]['type'] == 'crater'

    def test_empty_cluster_list(self):
        bboxes = _clusters_to_bboxes([], 'rock', [1, 0, 0], 0.20, verbose=False)
        assert bboxes == []


# ===========================================================================
# classify_hazards_v2
# ===========================================================================

class TestClassifyHazardsV2:

    def test_rocks_and_craters(self):
        """One rock cluster above plane, one crater cluster below."""
        rock = _make_pcd([[0, 0, 1], [0.5, 0.5, 1.5], [0.3, 0.3, 1.2]])
        crater = _make_pcd([[0, 0, -1], [0.5, 0.5, -1.5], [0.3, 0.3, -1.2]])

        bboxes, summary = classify_hazards_v2(
            [rock], [crater], 0.0, _default_config(), verbose=False)

        types = [b['type'] for b in bboxes]
        assert 'rock' in types
        assert 'crater' in types
        assert summary['num_rock_hazards'] == 1
        assert summary['num_crater_hazards'] == 1
        assert summary['total_hazards'] == 2

    def test_no_hazards(self):
        """No rocks or craters → empty bbox list."""
        bboxes, summary = classify_hazards_v2(
            [], [], -2.0, _default_config(), verbose=False)
        assert len(bboxes) == 0
        assert summary['total_hazards'] == 0

    def test_rocks_only(self):
        """Rocks above plane, no craters."""
        rock = _make_pcd([[0, 0, 1], [0.5, 0.5, 1.5], [0.3, 0.3, 1.2]])
        bboxes, summary = classify_hazards_v2(
            [rock], [], 0.0, _default_config(), verbose=False)
        types = [b['type'] for b in bboxes]
        assert 'rock' in types
        assert summary['num_rock_hazards'] == 1

    def test_bbox_schema(self):
        """Every bbox has all required keys."""
        rock = _make_pcd([[0, 0, 1], [0.5, 0.5, 1.5], [0.3, 0.3, 1.2]])
        bboxes, _ = classify_hazards_v2(
            [rock], [], 0.0, _default_config(), verbose=False)
        required_keys = {'type', 'min_bound', 'max_bound', 'center',
                         'extent', 'volume', 'color', 'track_id'}
        for bbox in bboxes:
            assert required_keys.issubset(bbox.keys()), f"Missing keys in {bbox}"
