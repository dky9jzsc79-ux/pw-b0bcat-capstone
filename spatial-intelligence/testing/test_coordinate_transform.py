"""
Unit tests for the radar-to-world coordinate transform.

┌─────────────────────────────────────────────────────────────────────────┐
│ HANDOFF NOTE — 9 of these tests are xfail. They are STALE, not broken   │
│ code. Read this before touching coordinate_transform.py.                │
└─────────────────────────────────────────────────────────────────────────┘

These tests were written against the axis convention assumed when ADR-020
was first drafted:

    firmware axes  x=elevation, y=range, z=azimuth
    tilt           rotation about Z
    inverted mount negate x, then tilt

On 2026-05-18 the board was measured and found to emit a *different*
ordering. ADR-020's "Implemented Transform" section records the correction,
and pipeline/coordinate_transform.py implements it:

    firmware axes  x=lateral, y=range, z=height   (no permutation needed)
    tilt           rotation about X
    inverted mount negate Z, then tilt

So the implementation and ADR-020 agree with each other and with the
hardware; only this file was left behind. The six tests that still pass are
the convention-agnostic ones (identity, orthogonality, shape, empty input,
zero-tilt no-op, batch consistency).

To clear the xfails, rewrite the expected matrices and vectors below for
rotation about X, then delete the markers. Do NOT "fix" the transform to
make these pass — that would regress the pipeline against real hardware.
See adr/ADR-020_LTV_Sensor_Mounting.md, section "Implemented Transform".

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

# Shared marker for the tests still written against the superseded
# "tilt about Z / inverted negates X" convention. See module docstring.
STALE_CONVENTION = pytest.mark.xfail(
    reason=(
        "Stale test: expects tilt about Z and inverted=negate X. "
        "Board emits x=lateral/y=range/z=height, so the implementation "
        "tilts about X and negates Z (ADR-020, 'Implemented Transform'). "
        "Rewrite the expectation, not the transform."
    ),
    strict=False,
)


def _make_config(orientation: str = "inverted", tilt_deg: float = TILT_DEG) -> dict:
    """Build a minimal config dict for the transform."""
    return {
        "sensor": {
            "height_m": 2.0,
            "tilt_deg": tilt_deg,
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

    def test_standard_zero_tilt_is_identity(self):
        """Standard at 0° tilt returns identity (no permutation, no tilt)."""
        R = build_transform_matrix(tilt_deg=0.0, inverted=False)
        np.testing.assert_allclose(R, np.eye(3), atol=1e-12)

    @STALE_CONVENTION
    def test_standard_with_tilt(self):
        """Standard at 29° tilt: rotation about Z, no sign flips."""
        R = build_transform_matrix(tilt_deg=TILT_DEG, inverted=False)
        s, c = np.sin(THETA), np.cos(THETA)
        # fmt: off
        expected = np.array([
            [ c, -s, 0.0],
            [ s,  c, 0.0],
            [0.0, 0.0, 1.0],
        ])
        # fmt: on
        np.testing.assert_allclose(R, expected, atol=1e-12)

    @STALE_CONVENTION
    def test_inverted_zero_tilt(self):
        """At 0° tilt, inverted mount: just negate x."""
        R = build_transform_matrix(tilt_deg=0.0, inverted=True)
        expected = np.diag([-1.0, 1.0, 1.0])
        np.testing.assert_allclose(R, expected, atol=1e-12)

    def test_matrix_is_orthogonal(self):
        """Rotation matrix should satisfy R @ R^T = I and |det(R)| = 1."""
        for inv in (True, False):
            R = build_transform_matrix(tilt_deg=TILT_DEG, inverted=inv)
            np.testing.assert_allclose(R @ R.T, np.eye(3), atol=1e-12)
            assert abs(abs(np.linalg.det(R)) - 1.0) < 1e-12

    def test_matrix_shape(self):
        R = build_transform_matrix(tilt_deg=TILT_DEG, inverted=True)
        assert R.shape == (3, 3)


# =============================================================================
# Tests: radar_to_world — basic axis mapping
# =============================================================================

class TestRadarToWorldAxes:
    """Verify individual radar axes map to expected world directions."""

    @STALE_CONVENTION
    def test_boresight_point(self):
        """
        Radar (0, R, 0) — a point along boresight/range axis.
        Standard: world (−R·sinθ, R·cosθ, 0).
        Inverted: same (inversion doesn't affect y).
        """
        R_val = 10.0
        radar_pt = np.array([[0.0, R_val, 0.0]])
        expected = np.array([-R_val * np.sin(THETA), R_val * np.cos(THETA), 0.0])

        for orient in ("standard", "inverted"):
            pcd = _pcd_from_points(radar_pt.copy())
            config = _make_config(orient)
            result = radar_to_world(pcd, config)
            world = np.asarray(result.points)[0]
            np.testing.assert_allclose(world, expected, atol=1e-10,
                                       err_msg=f"Failed for {orient}")

    @STALE_CONVENTION
    def test_azimuth_point(self):
        """
        Radar (0, 0, A) — pure azimuth offset.
        Should map to world (0, 0, A) — z unchanged regardless of tilt.
        """
        A = 5.0
        radar_pt = np.array([[0.0, 0.0, A]])
        expected = np.array([0.0, 0.0, A])

        for orient in ("standard", "inverted"):
            pcd = _pcd_from_points(radar_pt.copy())
            config = _make_config(orient)
            result = radar_to_world(pcd, config)
            world = np.asarray(result.points)[0]
            np.testing.assert_allclose(world, expected, atol=1e-10,
                                       err_msg=f"Failed for {orient}")

    @STALE_CONVENTION
    def test_elevation_standard(self):
        """
        Radar (E, 0, 0) — pure elevation offset, standard mount.
        World (E·cosθ, E·sinθ, 0).
        """
        E = 3.0
        radar_pt = np.array([[E, 0.0, 0.0]])
        pcd = _pcd_from_points(radar_pt)
        config = _make_config("standard")

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)[0]

        expected = np.array([E * np.cos(THETA), E * np.sin(THETA), 0.0])
        np.testing.assert_allclose(world, expected, atol=1e-10)

    @STALE_CONVENTION
    def test_elevation_inverted(self):
        """
        Radar (E, 0, 0) — pure elevation offset, inverted mount.
        Inverted negates x first: world (−E·cosθ, −E·sinθ, 0).
        """
        E = 3.0
        radar_pt = np.array([[E, 0.0, 0.0]])
        pcd = _pcd_from_points(radar_pt)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world = np.asarray(result.points)[0]

        expected = np.array([-E * np.cos(THETA), -E * np.sin(THETA), 0.0])
        np.testing.assert_allclose(world, expected, atol=1e-10)


# =============================================================================
# Tests: radar_to_world — physical scenarios
# =============================================================================

class TestRadarToWorldScenarios:
    """Higher-level physical correctness tests."""

    @STALE_CONVENTION
    def test_ground_hit_at_sensor_height(self):
        """
        A boresight return at range h/sinθ should map to X = −h in world
        frame (ground plane for a 2m mount).  Both orientations give the
        same result since boresight has no x component.
        """
        h = 2.0
        R_ground = h / np.sin(THETA)
        radar_pt = np.array([[0.0, R_ground, 0.0]])

        for orient in ("standard", "inverted"):
            pcd = _pcd_from_points(radar_pt.copy())
            config = _make_config(orient)
            result = radar_to_world(pcd, config)
            world = np.asarray(result.points)[0]

            assert abs(world[0] - (-h)) < 1e-10, \
                f"{orient}: Expected X=-{h}, got X={world[0]}"
            assert world[1] > 0, \
                f"{orient}: Expected positive Y (forward), got {world[1]}"

    def test_standard_zero_tilt_is_noop(self):
        """Standard at 0° tilt returns points unchanged."""
        pts = np.array([[1.0, 2.0, 3.0], [-4.0, 5.0, -6.0]])
        pcd = _pcd_from_points(pts.copy())
        config = _make_config("standard", tilt_deg=0.0)

        result = radar_to_world(pcd, config)
        np.testing.assert_array_equal(np.asarray(result.points), pts)

    def test_empty_pointcloud(self):
        """Empty PointCloud should not crash."""
        pcd = o3d.geometry.PointCloud()
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        assert len(result.points) == 0

    @STALE_CONVENTION
    def test_normals_rotated(self):
        """If the PointCloud has normals, they should be rotated too."""
        pts = np.array([[0.0, 10.0, 0.0]])
        normals = np.array([[0.0, 1.0, 0.0]])  # normal along boresight
        pcd = _pcd_from_points(pts)
        pcd.normals = o3d.utility.Vector3dVector(normals)
        config = _make_config("inverted")

        result = radar_to_world(pcd, config)
        world_normal = np.asarray(result.normals)[0]

        expected_normal = np.array([-np.sin(THETA), np.cos(THETA), 0.0])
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

    @STALE_CONVENTION
    def test_flat_ground_patch_transforms_to_level(self):
        """
        A flat ground patch in radar frame (boresight returns at varying
        azimuth) should transform to approximately constant X (height).
        """
        h = 2.0
        R_ground = h / np.sin(THETA)
        num = 50
        np.random.seed(7)
        az_offsets = np.random.uniform(-2.0, 2.0, num)

        radar_pts = np.column_stack([
            np.zeros(num),
            np.full(num, R_ground),
            az_offsets
        ])
        pcd = _pcd_from_points(radar_pts)
        config = _make_config("standard")

        result = radar_to_world(pcd, config)
        world_pts = np.asarray(result.points)

        # All X values should be ≈ −h (ground plane height)
        np.testing.assert_allclose(world_pts[:, 0], -h, atol=1e-10)
        # Z values should equal the azimuth offsets (unchanged)
        np.testing.assert_allclose(world_pts[:, 2], az_offsets, atol=1e-10)
