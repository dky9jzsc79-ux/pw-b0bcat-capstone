"""
Radar-to-world coordinate transform for the IWR6843LEVM.

The IWR6843 firmware outputs point clouds with axes:
    x = elevation, y = range, z = azimuth

The pipeline's world frame convention is:
    X = lateral (left-right), Y = forward (range), Z = up (height)

For **standard** (right-side-up, level) mounting the transform is
the axis permutation matrix (firmware axis order → world frame),
without sign flips or tilt rotation.

For **inverted** (upside-down) mounting with a downward tilt angle θ
the transform matrix (ADR-020) is:

    R = [[ 0,    0,   -1 ],
         [-sinθ, cosθ, 0 ],
         [-cosθ,-sinθ, 0 ]]

where θ = abs(tilt_deg).  The sensor sits at the world-frame origin;
the ground plane appears at Z ≈ −height_m after calibration.
"""

import numpy as np
import open3d as o3d

# Legacy permutation matrix kept for backward compatibility.
# fmt: off
_AXIS_REMAP = np.array([
    [0.0, 0.0, 1.0],   # X_world = z_radar
    [0.0, 1.0, 0.0],   # Y_world = y_radar
    [1.0, 0.0, 0.0],   # Z_world = x_radar
])
# fmt: on


def build_transform_matrix(tilt_deg: float, inverted: bool) -> np.ndarray:
    """Build the 3×3 radar-to-world rotation matrix.

    Combines firmware axis remapping with tilt rotation.  For
    **inverted** mounting the elevation and azimuth axes are also
    sign-flipped (upside-down).

    Args:
        tilt_deg: Sensor tilt angle in degrees (negative = downward).
        inverted: True when the sensor is mounted upside-down.

    Returns:
        3×3 numpy array.
    """
    theta = np.radians(abs(tilt_deg))
    s, c = np.sin(theta), np.cos(theta)

    if inverted:
        # ADR-020: axis remap + sign flips + tilt
        # fmt: off
        return np.array([
            [ 0.0,  0.0, -1.0],
            [  -s,    c,  0.0],
            [  -c,   -s,  0.0],
        ])
        # fmt: on
    else:
        # Standard: axis remap + tilt (no sign flips)
        # fmt: off
        return np.array([
            [ 0.0,  0.0,  1.0],
            [   s,    c,  0.0],
            [   c,   -s,  0.0],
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


def remap_axes(pcd_frame: o3d.geometry.PointCloud) -> o3d.geometry.PointCloud:
    """Legacy axis remap — kept for backward compatibility.

    Applies a fixed permutation (no tilt/inversion).  New code should
    use :func:`radar_to_world` instead.
    """
    points = np.asarray(pcd_frame.points)
    if points.size == 0:
        return pcd_frame

    pcd_frame.points = o3d.utility.Vector3dVector(points @ _AXIS_REMAP.T)

    if pcd_frame.has_normals():
        normals = np.asarray(pcd_frame.normals)
        pcd_frame.normals = o3d.utility.Vector3dVector(normals @ _AXIS_REMAP.T)

    return pcd_frame
