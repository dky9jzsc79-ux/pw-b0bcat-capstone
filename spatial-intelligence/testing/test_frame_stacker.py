"""Tests for FrameStacker batch accumulation."""

import sys
from pathlib import Path
import numpy as np
import open3d as o3d
import pytest

# Add parent directories to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.frame_stacker import FrameStacker, WINDOW_SIZE, MAX_POINTS


def _pcd_from_points(points: np.ndarray) -> o3d.geometry.PointCloud:
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points)
    return pcd


def test_not_ready_until_window_full():
    """is_ready() returns False until WINDOW_SIZE frames are added."""
    stacker = FrameStacker()
    pts = np.array([[0.0, 0.0, 0.0]])
    for i in range(WINDOW_SIZE - 1):
        stacker.add(_pcd_from_points(pts))
        assert not stacker.is_ready(), f"Should not be ready after {i + 1} frames"
    stacker.add(_pcd_from_points(pts))
    assert stacker.is_ready()


def test_drain_merges_all_frames():
    """drain() returns a cloud with points from all buffered frames."""
    stacker = FrameStacker()
    pts_per_frame = 5
    for i in range(WINDOW_SIZE):
        pts = np.full((pts_per_frame, 3), float(i))
        stacker.add(_pcd_from_points(pts))

    result = stacker.drain()
    assert len(np.asarray(result.points)) == pts_per_frame * WINDOW_SIZE


def test_drain_clears_buffer():
    """After drain(), the buffer is empty and is_ready() is False."""
    stacker = FrameStacker()
    for _ in range(WINDOW_SIZE):
        stacker.add(_pcd_from_points(np.zeros((1, 3))))

    stacker.drain()
    assert len(stacker.buffer) == 0
    assert not stacker.is_ready()


def test_max_points_cap_enforced():
    """Drained result never exceeds MAX_POINTS."""
    stacker = FrameStacker()
    pts = np.random.rand(1000, 3)
    for _ in range(WINDOW_SIZE):
        stacker.add(_pcd_from_points(pts))

    result = stacker.drain()
    assert len(np.asarray(result.points)) <= MAX_POINTS


def test_reset_clears_buffer():
    """reset() empties the buffer."""
    stacker = FrameStacker()
    for _ in range(3):
        stacker.add(_pcd_from_points(np.zeros((1, 3))))
    stacker.reset()
    assert len(stacker.buffer) == 0
    assert not stacker.is_ready()


def test_add_ignores_none():
    """add(None) does not grow the buffer."""
    stacker = FrameStacker()
    stacker.add(None)
    assert len(stacker.buffer) == 0


def test_add_caps_at_window_size():
    """Extra adds beyond WINDOW_SIZE are ignored until drain()."""
    stacker = FrameStacker()
    for _ in range(WINDOW_SIZE + 5):
        stacker.add(_pcd_from_points(np.zeros((1, 3))))
    assert len(stacker.buffer) == WINDOW_SIZE


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

