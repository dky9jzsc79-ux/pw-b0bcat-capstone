"""
Radar-to-world axis remap for the IWR6843LEVM.

The IWR6843 firmware outputs point clouds with axes:
    x = elevation, y = range, z = azimuth

The pipeline's world frame convention is:
    X = lateral (left-right), Y = forward (range), Z = up (height)

This module applies a fixed permutation matrix to remap firmware
axes into the world frame.  No tilt or inversion is applied — the
sensor is assumed to be mounted level and right-side-up.

    X_world = z_radar   (azimuth  → lateral)
    Y_world = y_radar   (range    → forward)
    Z_world = x_radar   (elevation → up)
"""

import numpy as np
import open3d as o3d

# Permutation matrix: firmware (x_elev, y_range, z_azim) → world (X_lat, Y_fwd, Z_up)
# fmt: off
_AXIS_REMAP = np.array([
    [0.0, 0.0, 1.0],   # X_world = z_radar
    [0.0, 1.0, 0.0],   # Y_world = y_radar
    [1.0, 0.0, 0.0],   # Z_world = x_radar
])
# fmt: on


def remap_axes(pcd_frame: o3d.geometry.PointCloud) -> o3d.geometry.PointCloud:
    """Remap firmware axes to the pipeline world frame in-place.

    Args:
        pcd_frame: Open3D PointCloud in radar-native coordinates.

    Returns:
        The same PointCloud with points (and normals) remapped.
    """
    points = np.asarray(pcd_frame.points)
    if points.size == 0:
        return pcd_frame

    pcd_frame.points = o3d.utility.Vector3dVector(points @ _AXIS_REMAP.T)

    if pcd_frame.has_normals():
        normals = np.asarray(pcd_frame.normals)
        pcd_frame.normals = o3d.utility.Vector3dVector(normals @ _AXIS_REMAP.T)

    return pcd_frame
