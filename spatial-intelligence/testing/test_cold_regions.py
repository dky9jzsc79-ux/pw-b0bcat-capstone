"""
Tests for Alt B: Cold-region connected-component labelling (cluster_cold_regions).

Covers:
- Connected-component behaviour on a synthetic boolean cold-cell grid
- World-coordinate AABB reconstruction from grid cell coordinates
- Small regions filtered by min_hazard_size
- Empty cold grid returns no bboxes
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.differential_analysis import CalibrationBaseline, cluster_cold_regions


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_baseline(voxel_size=1.0, grid_x=5, grid_y=5, z_val=0.0, min_xy=None):
    """Create a synthetic CalibrationBaseline with uniform height and SNR."""
    bl = CalibrationBaseline(voxel_size=voxel_size)
    bl.grid_x_size = grid_x
    bl.grid_y_size = grid_y
    if min_xy is None:
        min_xy = [0.0, 0.0]
    bl.grid_bounds = {
        'min_xy': list(min_xy),
        'max_xy': [min_xy[0] + grid_x * voxel_size, min_xy[1] + grid_y * voxel_size],
    }
    bl.height_map = np.full((grid_y, grid_x), z_val)
    bl.snr_map = np.full((grid_y, grid_x), 0.5)
    bl.count_map = np.ones((grid_y, grid_x), dtype=int)
    return bl


def _default_config(min_hazard_size=0.20):
    return {
        'thresholds': {
            'voxel_size': 1.0,
            'min_hazard_size': min_hazard_size,
        },
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestClusterColdRegions:

    def test_single_connected_region(self):
        """One contiguous cold region produces exactly one crater bbox."""
        bl = _make_baseline(voxel_size=1.0, grid_x=5, grid_y=5)
        cold = np.zeros((5, 5), dtype=bool)
        cold[1:3, 1:3] = True  # 2×2 block

        cfg = _default_config(min_hazard_size=0.50)
        bboxes = cluster_cold_regions(cold, bl, cfg, verbose=False)

        assert len(bboxes) == 1
        bb = bboxes[0]
        assert bb['type'] == 'crater'
        assert bb['track_id'] is None
        assert bb['color'] == [1.0, 0.5, 0.0]

    def test_world_coordinate_reconstruction(self):
        """Bbox min/max bounds correspond to grid cell world coordinates."""
        voxel = 2.0
        bl = _make_baseline(voxel_size=voxel, grid_x=10, grid_y=10, min_xy=[10.0, 20.0])
        cold = np.zeros((10, 10), dtype=bool)
        cold[2, 3] = True  # single cell at grid (row=2, col=3)
        cold[2, 4] = True  # adjacent cell → connected

        cfg = _default_config(min_hazard_size=0.10)
        bboxes = cluster_cold_regions(cold, bl, cfg, verbose=False)

        assert len(bboxes) == 1
        bb = bboxes[0]
        # x: min_xy[0] + col_min*voxel to min_xy[0] + (col_max+1)*voxel
        expected_x_min = 10.0 + 3 * voxel
        expected_x_max = 10.0 + (4 + 1) * voxel
        expected_y_min = 20.0 + 2 * voxel
        expected_y_max = 20.0 + (2 + 1) * voxel

        assert abs(bb['min_bound'][0] - expected_x_min) < 1e-6
        assert abs(bb['max_bound'][0] - expected_x_max) < 1e-6
        assert abs(bb['min_bound'][1] - expected_y_min) < 1e-6
        assert abs(bb['max_bound'][1] - expected_y_max) < 1e-6

    def test_two_disconnected_regions(self):
        """Two separate cold regions yield two bboxes."""
        bl = _make_baseline(voxel_size=1.0, grid_x=10, grid_y=10)
        cold = np.zeros((10, 10), dtype=bool)
        cold[0:2, 0:2] = True  # region 1 top-left
        cold[8:10, 8:10] = True  # region 2 bottom-right

        cfg = _default_config(min_hazard_size=0.50)
        bboxes = cluster_cold_regions(cold, bl, cfg, verbose=False)

        assert len(bboxes) == 2

    def test_empty_cold_grid(self):
        """No cold cells → no crater bboxes."""
        bl = _make_baseline()
        cold = np.zeros((5, 5), dtype=bool)
        cfg = _default_config()

        bboxes = cluster_cold_regions(cold, bl, cfg, verbose=False)
        assert bboxes == []

    def test_small_region_filtered(self):
        """Cold region too small (< min_hazard_size) is filtered."""
        voxel = 0.05
        bl = _make_baseline(voxel_size=voxel, grid_x=20, grid_y=20)
        cold = np.zeros((20, 20), dtype=bool)
        cold[5, 5] = True  # single cell → 0.05m < 0.20m

        cfg = _default_config(min_hazard_size=0.20)
        bboxes = cluster_cold_regions(cold, bl, cfg, verbose=False)

        assert len(bboxes) == 0

    def test_bbox_schema(self):
        """Every returned bbox dict has required keys."""
        bl = _make_baseline(voxel_size=1.0, grid_x=5, grid_y=5)
        cold = np.zeros((5, 5), dtype=bool)
        cold[0:3, 0:3] = True

        cfg = _default_config(min_hazard_size=0.50)
        bboxes = cluster_cold_regions(cold, bl, cfg, verbose=False)

        assert len(bboxes) >= 1
        required = {'type', 'min_bound', 'max_bound', 'center', 'extent',
                     'volume', 'color', 'track_id'}
        for bb in bboxes:
            assert required.issubset(bb.keys())
