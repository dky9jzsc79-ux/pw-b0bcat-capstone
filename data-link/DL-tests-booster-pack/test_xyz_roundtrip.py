"""
Data-Link XYZ Round-Trip Tests

Verifies that synthetic PointClouds survive the data-link conversion path:
    generator points → x,y,z lists → to_xyz_array() → xyz_to_pointcloud()

Also validates velocity/SNR metadata packing into RGB channels (ADR-019).

Usage:
    cd data-link/DL-tests-booster-pack && python -m pytest test_xyz_roundtrip.py -v
"""

import sys
import os
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'spatial-intelligence'))

import open3d as o3d
from testing.test_data_gen import PointCloudGenerator
from read_tlv_terminal import to_xyz_array, xyz_to_pointcloud, pack_velocity_snr_as_rgb


GROUND_Z = -2.0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _roundtrip(pcd_orig):
    """Push a PointCloud through the data-link conversion path and return it."""
    pts = np.asarray(pcd_orig.points)
    x, y, z = pts[:, 0].tolist(), pts[:, 1].tolist(), pts[:, 2].tolist()
    xyz = to_xyz_array(x, y, z)              # float64 → float32
    pcd_out = xyz_to_pointcloud(xyz)          # float32 → float64
    return pcd_out, xyz


# ---------------------------------------------------------------------------
# 1. Geometry round-trip
# ---------------------------------------------------------------------------

class TestGeometryRoundTrip:
    """Points survive generator → x,y,z lists → to_xyz_array → xyz_to_pointcloud."""

    def test_roundtrip_flat_ground(self):
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=42)
        pcd_orig = gen.flat_ground(num_points=1000)
        pcd_out, _ = _roundtrip(pcd_orig)

        orig_pts = np.asarray(pcd_orig.points)
        out_pts = np.asarray(pcd_out.points)
        assert out_pts.shape == orig_pts.shape
        np.testing.assert_allclose(out_pts, orig_pts, atol=1e-3,
                                   err_msg="Flat ground points diverged beyond 1 mm")

    def test_roundtrip_mixed_scene(self):
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=7)
        ground = gen.flat_ground(num_points=500)
        rock = gen.rock(width=0.4, depth=0.4, height=0.25,
                        center=(1.0, 5.0, GROUND_Z), num_points=80)
        crater = gen.crater(diameter=0.8, depth=0.2,
                            center=(-1.0, 4.0, GROUND_Z), num_points=60)
        pcd_orig = gen.combine(ground, rock, crater)

        pcd_out, _ = _roundtrip(pcd_orig)

        orig_pts = np.asarray(pcd_orig.points)
        out_pts = np.asarray(pcd_out.points)
        assert out_pts.shape == orig_pts.shape
        np.testing.assert_allclose(out_pts, orig_pts, atol=1e-3)

    def test_roundtrip_preserves_point_count(self):
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=99)
        pcd_orig = gen.flat_ground(num_points=2000)
        pcd_out, _ = _roundtrip(pcd_orig)
        assert len(pcd_out.points) == len(pcd_orig.points)

    def test_empty_cloud(self):
        pcd_orig = o3d.geometry.PointCloud()
        xyz = to_xyz_array([], [], [])
        assert xyz.shape == (0, 3)
        assert xyz.dtype == np.float32
        pcd_out = xyz_to_pointcloud(xyz)
        assert len(pcd_out.points) == 0


# ---------------------------------------------------------------------------
# 2. Float32 precision
# ---------------------------------------------------------------------------

class TestFloat32Precision:
    """to_xyz_array casts to float32; verify precision loss is bounded."""

    def test_precision_bound(self):
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=42)
        pcd_orig = gen.flat_ground(num_points=1000)
        orig_pts = np.asarray(pcd_orig.points)  # float64

        _, xyz_f32 = _roundtrip(pcd_orig)
        assert xyz_f32.dtype == np.float32

        max_err = np.max(np.abs(orig_pts - xyz_f32.astype(np.float64)))
        # Radar coords are in the [-30, 30] m range.
        # float32 has ~7 decimal digits → max error < 1e-3 m for these magnitudes.
        assert max_err < 1e-3, f"Max float32 truncation error {max_err:.2e} exceeds 1 mm"

    def test_precision_at_far_range(self):
        """Points near max range (30 m) still within millimeter precision."""
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=11)
        ground = gen.flat_ground(num_points=200, extent_x=4.0, extent_y=10.0)
        # Shift points to far range
        pts = np.asarray(ground.points)
        pts[:, 1] += 25.0  # Y up to ~30 m
        far_pcd = o3d.geometry.PointCloud()
        far_pcd.points = o3d.utility.Vector3dVector(pts)

        pcd_out, _ = _roundtrip(far_pcd)
        np.testing.assert_allclose(
            np.asarray(pcd_out.points), pts, atol=1e-3,
            err_msg="Far-range points lost precision beyond 1 mm")


# ---------------------------------------------------------------------------
# 3. Velocity / SNR metadata packing
# ---------------------------------------------------------------------------

class TestMetadataPacking:
    """Velocity → R channel, SNR → B channel (ADR-019)."""

    def test_velocity_snr_packing(self):
        n = 50
        velocity = np.linspace(-5.0, 5.0, n)
        snr = np.linspace(0.0, 30.0, n)
        rgb = pack_velocity_snr_as_rgb(velocity, snr, n)

        assert rgb.shape == (n, 3)
        np.testing.assert_array_equal(rgb[:, 0], velocity, err_msg="R != velocity")
        np.testing.assert_array_equal(rgb[:, 1], 0.0, err_msg="G channel not zero")
        np.testing.assert_array_equal(rgb[:, 2], snr, err_msg="B != SNR")

    def test_velocity_only(self):
        """SNR=None → B channel stays zero."""
        n = 20
        velocity = np.ones(n) * 3.5
        rgb = pack_velocity_snr_as_rgb(velocity, None, n)
        np.testing.assert_array_equal(rgb[:, 0], 3.5)
        np.testing.assert_array_equal(rgb[:, 2], 0.0)

    def test_snr_only(self):
        """Velocity=None → R channel stays zero."""
        n = 20
        snr = np.ones(n) * 12.0
        rgb = pack_velocity_snr_as_rgb(None, snr, n)
        np.testing.assert_array_equal(rgb[:, 0], 0.0)
        np.testing.assert_array_equal(rgb[:, 2], 12.0)

    def test_metadata_survives_pointcloud(self):
        """Velocity and SNR survive xyz_to_pointcloud() encoding."""
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=42)
        pcd_orig = gen.flat_ground(num_points=100)
        pts = np.asarray(pcd_orig.points)
        x, y, z = pts[:, 0].tolist(), pts[:, 1].tolist(), pts[:, 2].tolist()
        xyz = to_xyz_array(x, y, z)

        n = xyz.shape[0]
        velocity = np.random.default_rng(0).uniform(-5, 5, n)
        snr = np.random.default_rng(1).uniform(0, 30, n)

        pcd_out = xyz_to_pointcloud(xyz, velocity=velocity, snr=snr)
        colors = np.asarray(pcd_out.colors)

        np.testing.assert_allclose(colors[:, 0], velocity, atol=1e-10,
                                   err_msg="Velocity not preserved in R channel")
        np.testing.assert_allclose(colors[:, 2], snr, atol=1e-10,
                                   err_msg="SNR not preserved in B channel")

    def test_empty_metadata(self):
        """No velocity or SNR → all-zero colors."""
        rgb = pack_velocity_snr_as_rgb(None, None, 10)
        assert rgb.shape == (10, 3)
        np.testing.assert_array_equal(rgb, 0.0)


# ---------------------------------------------------------------------------
# 4. Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Boundary conditions for the conversion functions."""

    def test_single_point(self):
        xyz = to_xyz_array([1.5], [4.0], [-2.0])
        assert xyz.shape == (1, 3)
        pcd = xyz_to_pointcloud(xyz)
        assert len(pcd.points) == 1
        np.testing.assert_allclose(np.asarray(pcd.points)[0], [1.5, 4.0, -2.0], atol=1e-6)

    def test_mismatched_metadata_length(self):
        """Shorter velocity array than point count doesn't crash."""
        xyz = to_xyz_array([0, 1, 2], [0, 1, 2], [0, 0, 0])
        velocity = np.array([1.0])  # only 1 value for 3 points
        pcd = xyz_to_pointcloud(xyz, velocity=velocity, snr=None)
        colors = np.asarray(pcd.colors)
        assert colors[0, 0] == 1.0   # first point has velocity
        assert colors[1, 0] == 0.0   # rest zero-filled
        assert colors[2, 0] == 0.0
