"""
Unit tests for the radar-to-world coordinate transform (ADR-018).

Validates the transform matrix and the radar_to_world() function
for the LTV IWR6843LEVM inverted mounting configuration:
  - Firmware axes: x=elevation, y=range, z=azimuth
  - Mounted upside-down, 29° downward tilt
  - World frame: X=lateral, Y=forward, Z=up

Usage:
    pytest test_coordinate_transform.py -v
"""

import sys
import numpy as np
import open3d as o3d
import pytest
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.coordinate_transform import build_transform_matrix, radar_to_world


# =============================================================================
# Helpers
# =============================================================================

TILT_DEG = -29.0
THETA = np.radians(29.0)  # positive for trig calculations


def _make_config(orientation: str = "inverted", tilt_deg: float = TILT_DEG) -> dict:
    """Build a minimal config dict for the transform."""
    return {
        "sensor": {
            "height_m": 2.0,
            "tilt_deg": tilt_deg,
            "expected_ground_z_m": -2.0,
            "orientation": orientation,
        }
    }


def _pcd_from_points(pts: np.ndarray) -> o3d.geometry.PointCloud:
    """Create PointCloud from Nx3 array."""
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(pts)
    return pcd


# =============================================================================
# Tests: build_transform_matrix
# =============================================================================

class TestBuildTransformMatrix:
    """Tests for the rotation matrix construction."""

    def test_standard_zero_tilt_is_axis_remap(self):
        """Standard at 0° tilt returns the axis permutation matrix."""
        R = build_transform_matrix(tilt_deg=0.0, inverted=False)
        # fmt: off
        expected = np.array([
            [0.0, 0.0, 1.0],   # X_world = z_radar
            [0.0, 1.0, 0.0],   # Y_world = y_radar
            [1.0, 0.0, 0.0],   # Z_world = x_radar
        ])
        # fmt: on
        np.testing.assert_allclose(R, expected, atol=1e-12)

    def test_standard_with_tilt(self):
        """Standard at 29° tilt includes rotation (no sign flips)."""
        R = build_transform_matrix(tilt_deg=TILT_DEG, inverted=False)
        # fmt: off
        expected = np.array([
            [ 0.0,           0.0,          1.0],
            [ np.sin(THETA), np.cos(THETA), 0.0],
            [ np.cos(THETA),-np.sin(THETA), 0.0],
        ])
        # fmt: on
        np.testing.assert_allclose(R, expected, atol=1e-12)

    def test_matrix_is_orthogonal(self):
        """Rotation matrix should satisfy R @ R^T = I and det(R) = ±1."""
        R = build_transform_matrix(tilt_deg=TILT_DEG, inverted=True)
        np.testing.assert_allclose(R @ R.T, np.eye(3), atol=1e-12)
        assert abs(abs(np.linalg.det(R)) - 1.0) < 1e-12

    def test_matrix_shape(self):
        R = build_transform_matrix(tilt_deg=TILT_DEG, inverted=True)
        assert R.shape == (3, 3)

    def test_zero_tilt_inverted(self):
        """At 0° tilt, inverted mount: pure axis remap with sign flips."""
        R = build_transform_matrix(tilt_deg=0.0, inverted=True)
        # fmt: off
        expected = np.array([
            [ 0.0,  0.0, -1.0],
            [ 0.0,  1.0,  0.0],
            [-1.0,  0.0,  0.0],
        ])
        # fmt: on
        np.testing.assert_allclose(R, expected, atol=1e-12)


# =============================================================================
# Tests: radar_to_world — basic axis mapping
# =============================================================================

class TestRadarToWorldAxes:
    """Verify individual radar axes map to expected world directions."""

    def test_boresight_point(self):
        """
        Radar (0, R, 0) — a point along boresight/range axis.
        Should project to world (0, R·cos θ, −R·sin θ).
        """
        R_val = 10.0
        radar_pt = np.array([[0.0, R_val, 0.0]])
        pcd = _pcd_from_points(radar_pt)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)[0]

        expected = np.array([0.0, R_val * np.cos(THETA), -R_val * np.sin(THETA)])
        np.testing.assert_allclose(world, expected, atol=1e-10)

    def test_azimuth_point(self):
        """
        Radar (0, 0, A) — pure azimuth offset.
        Should map to world (−A, 0, 0) — lateral displacement.
        """
        A = 5.0
        radar_pt = np.array([[0.0, 0.0, A]])
        pcd = _pcd_from_points(radar_pt)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)[0]

        expected = np.array([-A, 0.0, 0.0])
        np.testing.assert_allclose(world, expected, atol=1e-10)

    def test_elevation_point(self):
        """
        Radar (E, 0, 0) — pure elevation offset.
        Should map to world (0, −E·sin θ, −E·cos θ).
        """
        E = 3.0
        radar_pt = np.array([[E, 0.0, 0.0]])
        pcd = _pcd_from_points(radar_pt)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)[0]

        expected = np.array([0.0, -E * np.sin(THETA), -E * np.cos(THETA)])
        np.testing.assert_allclose(world, expected, atol=1e-10)


# =============================================================================
# Tests: radar_to_world — physical scenarios
# =============================================================================

class TestRadarToWorldScenarios:
    """Higher-level physical correctness tests."""

    def test_ground_hit_at_sensor_height(self):
        """
        A boresight return at range h/sin(θ) should map to Z = −h in world
        frame (i.e. the ground plane for a 2m mount).
        """
        h = 2.0
        R_ground = h / np.sin(THETA)
        radar_pt = np.array([[0.0, R_ground, 0.0]])
        pcd = _pcd_from_points(radar_pt)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)[0]

        # Z should equal −h
        assert abs(world[2] - (-h)) < 1e-10, f"Expected Z=-{h}, got Z={world[2]}"
        # Y should be positive (forward)
        assert world[1] > 0, f"Expected positive Y (forward), got {world[1]}"

    def test_standard_orientation_remaps_axes(self):
        """Standard at 0° tilt swaps firmware X↔Z (elev↔azim)."""
        pts = np.array([[1.0, 2.0, 3.0], [-4.0, 5.0, -6.0]])
        pcd = _pcd_from_points(pts.copy())
        config = _make_config("standard", tilt_deg=0.0)

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)
        # X_world = z_radar, Y_world = y_radar, Z_world = x_radar
        expected = np.array([[3.0, 2.0, 1.0], [-6.0, 5.0, -4.0]])
        np.testing.assert_array_equal(world, expected)

    def test_empty_pointcloud(self):
        """Empty PointCloud should not crash."""
        pcd = o3d.geometry.PointCloud()
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        assert len(result.points) == 0

    def test_normals_rotated(self):
        """If the PointCloud has normals, they should be rotated too."""
        pts = np.array([[0.0, 10.0, 0.0]])
        normals = np.array([[0.0, 1.0, 0.0]])  # normal along boresight
        pcd = _pcd_from_points(pts)
        pcd.normals = o3d.utility.Vector3dVector(normals)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world_normal = np.asarray(result.normals)[0]

        expected_normal = np.array([0.0, np.cos(THETA), -np.sin(THETA)])
        np.testing.assert_allclose(world_normal, expected_normal, atol=1e-10)

    def test_multiple_points_batch(self):
        """Transform applies correctly to a batch of points."""
        N = 100
        np.random.seed(99)
        pts = np.random.randn(N, 3)
        pcd = _pcd_from_points(pts.copy())
        config = _make_config("inverted")

        R = build_transform_matrix(TILT_DEG, inverted=True)

        result = radar_to_world(pcd, config)
        world_pts = np.asarray(result.points)
        expected = pts @ R.T

        np.testing.assert_allclose(world_pts, expected, atol=1e-10)

    def test_flat_ground_patch_transforms_to_horizontal(self):
        """
        A flat ground patch in radar frame (boresight returns at varying
        azimuth) should transform to approximately constant Z in world frame.
        """
        h = 2.0
        R_ground = h / np.sin(THETA)
        num = 50
        np.random.seed(7)
        az_offsets = np.random.uniform(-2.0, 2.0, num)  # lateral spread in z_radar

        # All at same range along boresight, spread in azimuth
        radar_pts = np.column_stack([
            np.zeros(num),           # x_radar = 0 (no elevation offset)
            np.full(num, R_ground),  # y_radar = ground range
            az_offsets               # z_radar = azimuth spread
        ])
        pcd = _pcd_from_points(radar_pts)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world_pts = np.asarray(result.points)

        # All Z values should be ≈ −2.0  (ground plane)
        np.testing.assert_allclose(world_pts[:, 2], -h, atol=1e-10)
        # X values should be the negated azimuth offsets
        np.testing.assert_allclose(world_pts[:, 0], -az_offsets, atol=1e-10)
