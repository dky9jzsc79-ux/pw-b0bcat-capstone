"""Tests for FrameStacker temporal accumulation."""

import sys
from pathlib import Path
import numpy as np
import open3d as o3d
import pytest

# Add parent directories to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.frame_stacker import FrameStacker


def _pcd_from_points(points: np.ndarray) -> o3d.geometry.PointCloud:
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points)
    return pcd


def test_stack_increases_point_count():
    stacker = FrameStacker({"enabled": True, "window_size": 3, "prefilter_voxel_size": 0.0})

    p1 = _pcd_from_points(np.array([[0.0, 0.0, 0.0]]))
    p2 = _pcd_from_points(np.array([[1.0, 0.0, 0.0]]))
    p3 = _pcd_from_points(np.array([[2.0, 0.0, 0.0]]))

    stacker.add_and_stack(p1)
    stacker.add_and_stack(p2)
    stacked = stacker.add_and_stack(p3)

    assert len(np.asarray(stacked.points)) == 3


def test_statistical_outlier_removal_drops_noise():
    base_points = np.zeros((50, 3))
    outlier = np.array([[0.0, 0.0, 3.0]])
    noisy = np.vstack([base_points, outlier])
    stacker = FrameStacker({
        "enabled": True,
        "window_size": 2,
        "prefilter_voxel_size": 0.0,
        "statistical_nb_neighbors": 10,
        "statistical_std_ratio": 0.5,
    })

    stacked = stacker.add_and_stack(_pcd_from_points(noisy))
    assert len(np.asarray(stacked.points)) < noisy.shape[0]


def test_max_points_guard_limits_size():
    pts = np.random.rand(3000, 3)
    stacker = FrameStacker({
        "enabled": True,
        "window_size": 2,
        "prefilter_voxel_size": 0.0,
        "downsample_after_stack": False,
        "max_points": 1000,
    })

    stacked = stacker.add_and_stack(_pcd_from_points(pts))
    stacked = stacker.add_and_stack(_pcd_from_points(pts))

    assert len(np.asarray(stacked.points)) <= 1000


if __name__ == "__main__":
     pytest.main([__file__, "-v", "--tb=short"])
