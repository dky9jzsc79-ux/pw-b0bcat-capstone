"""
Radar-to-world coordinate transform for the IWR6843LEVM.

The IWR6843 firmware outputs point clouds with axes that map
directly to the world frame without permutation:

    x = elevation  → X (height / up)
    y = range      → Y (forward)
    z = azimuth    → Z (lateral)

The transform applies a tilt rotation about the Z (azimuth) axis
so that boresight returns at the configured downward angle produce
correct height values.  For **inverted** (upside-down) mounting the
elevation axis is also negated.

    Standard:   R_tilt only
    Inverted:   negate x, then R_tilt

The sensor sits at the world-frame origin; the ground plane appears
at X ≈ −height_m after calibration.
"""

import numpy as np
import open3d as o3d


def build_transform_matrix(tilt_deg: float, inverted: bool) -> np.ndarray:
    """Build the 3×3 radar-to-world rotation matrix.

    Applies tilt rotation about the Z (azimuth) axis.  For inverted
    mounting the elevation (x) axis is negated before tilt.

    Args:
        tilt_deg: Sensor tilt angle in degrees (negative = downward).
        inverted: True when the sensor is mounted upside-down.

    Returns:
        3×3 numpy array.
    """
    theta = np.radians(abs(tilt_deg))
    s, c = np.sin(theta), np.cos(theta)

    if inverted:
        # Negate x (upside-down) then tilt about Z
        # fmt: off
        return np.array([
            [-c, -s,  0.0],
            [-s,  c,  0.0],
            [ 0.0, 0.0, 1.0],
        ])
        # fmt: on
    else:
        # Tilt about Z only
        # fmt: off
        return np.array([
            [ c, -s,  0.0],
            [ s,  c,  0.0],
            [ 0.0, 0.0, 1.0],
        ])
        # fmt: on


def radar_to_world(pcd: o3d.geometry.PointCloud, config: dict) -> o3d.geometry.PointCloud:
    """Transform a point cloud from radar-native to world frame in-place.

    Reads ``config['sensor']['orientation']`` (``"standard"`` or
    ``"inverted"``) and ``config['sensor']['tilt_deg']`` to select and
    apply the appropriate rotation matrix.

    Args:
        pcd:    Open3D PointCloud in radar-native coordinates.
        config: Pipeline configuration dictionary.

    Returns:
        The same PointCloud with points (and normals) rotated.
    """
    sensor = config["sensor"]
    inverted = sensor["orientation"] == "inverted"
    R = build_transform_matrix(sensor["tilt_deg"], inverted)

    points = np.asarray(pcd.points)
    if points.size == 0:
        return pcd

    pcd.points = o3d.utility.Vector3dVector(points @ R.T)

    if pcd.has_normals():
        normals = np.asarray(pcd.normals)
        pcd.normals = o3d.utility.Vector3dVector(normals @ R.T)

    return pcd


def get_sensor_axes_world(config: dict) -> np.ndarray:
    """Return the sensor's local axes expressed in the world frame.

    Returns a 3×3 array where each *row* is a unit-length world-frame
    direction corresponding to a sensor axis:

        row 0 → sensor X  (elevation)
        row 1 → sensor Y  (boresight / range)
        row 2 → sensor Z  (azimuth)

    The transform is ``world = radar @ R.T``, so a sensor unit vector
    ``e_i`` maps to column *i* of R (equivalently row *i* of ``R.T``).
    """
    sensor = config["sensor"]
    inverted = sensor["orientation"] == "inverted"
    R = build_transform_matrix(sensor["tilt_deg"], inverted)
    # world = radar @ R.T  ⇒  e_i @ R.T = R.T[i,:] = R[:,i]
    # Returning R.T so each row is a sensor axis in world coords.
    return R.T
