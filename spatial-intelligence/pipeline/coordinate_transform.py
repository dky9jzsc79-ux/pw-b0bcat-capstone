"""
Radar-to-world coordinate transform for the IWR6843LEVM.

Converts point clouds from the radar's native frame to the pipeline's
world frame (X=lateral, Y=forward, Z=up) based on sensor mounting
configuration.

Mounting configuration (ADR-018):
- Sensor height: 2.0m on LTV
- Tilt: 26° downward from horizontal
- Orientation: Inverted (upside-down) for radiation pattern optimisation
- Firmware axes: x=elevation, y=range, z=azimuth

World frame convention (pipeline standard):
- X: lateral (left-right)
- Y: forward (range direction)
- Z: up (height axis)
- Sensor at origin (0, 0, 0), ground at Z = -height_m
"""

import numpy as np
import open3d as o3d


def build_transform_matrix(tilt_deg: float, inverted: bool = True) -> np.ndarray:
    """
    Build the 3×3 rotation matrix for radar-to-world coordinate transform.

    For the IWR6843LEVM mounted inverted with firmware axes
    (x=elevation, y=range, z=azimuth):

    Step 1 – Axis remap + inversion flip (upside-down board):
        The firmware outputs x_r=elevation, y_r=range, z_r=azimuth.
        Mounted inverted, the physical elevation axis flips sign and the
        azimuth axis flips sign.  Mapping to a boresight-aligned
        intermediate frame (X'=lateral, Y'=boresight/range, Z'=up):

            X' = -z_r          (azimuth → lateral, sign flip from inversion)
            Y' =  y_r          (range → boresight, unchanged)
            Z' = -x_r          (elevation → vertical, sign flip from inversion)

    Step 2 – Tilt rotation about X' (pitch down by θ):
        The sensor boresight is tilted θ degrees below horizontal.
        Rotate the intermediate frame so Y' projects onto the world
        Y-Z plane:

            X_w =  X'
            Y_w =  Y' cos θ  +  Z' sin θ
            Z_w = -Y' sin θ  +  Z' cos θ

        (Negative sin in the Z row because we are pitching the boresight
        *downward*, equivalent to rotating world axes *up* relative to sensor.)

    Combined (substituting Step 1 into Step 2):

        ┌ X_w ┐   ┌  0        0       -1  ┐ ┌ x_r ┐
        │ Y_w │ = │ -sinθ     cosθ      0 │ │ y_r │
        └ Z_w ┘   └ -cosθ    -sinθ      0 ┘ └ z_r ┘

    For a non-inverted (standard) mount with standard TI axes
    (x=azimuth, y=range, z=elevation) the function returns the
    identity matrix (no transform needed).

    Args:
        tilt_deg: Downward tilt angle in degrees (positive = tilted down).
                  Stored as negative in config (e.g. -26), so abs() is applied.
        inverted: True if the board is mounted upside-down (LTV config).
                  False returns identity (standard/test orientation).

    Returns:
        3×3 numpy rotation matrix (float64).
    """
    if not inverted:
        return np.eye(3)

    theta = np.radians(abs(tilt_deg))
    sin_t = np.sin(theta)
    cos_t = np.cos(theta)

    # fmt: off
    R = np.array([
        [  0.0,    0.0,   -1.0],
        [-sin_t,  cos_t,   0.0],
        [-cos_t, -sin_t,   0.0],
    ])
    # fmt: on
    return R


def radar_to_world(pcd_frame: o3d.geometry.PointCloud,
                    config: dict) -> o3d.geometry.PointCloud:
    """
    Transform a PointCloud from radar frame to world frame in-place.

    Reads ``config['sensor']['orientation']`` to decide whether a
    transform is needed:
      - ``"inverted"``  → apply the full remap + tilt rotation
      - ``"standard"``  → no-op (points already in world frame)

    The tilt angle is taken from ``config['sensor']['tilt_deg']``.

    Args:
        pcd_frame: Open3D PointCloud in radar-native coordinates.
        config: Pipeline configuration dictionary.

    Returns:
        The same PointCloud object with points (and normals, if present)
        rotated into world frame.  Returns the original object unmodified
        when orientation is ``"standard"``.
    """
    sensor_cfg = config.get('sensor', {})
    orientation = sensor_cfg.get('orientation', 'standard')

    if orientation == 'standard':
        return pcd_frame

    inverted = orientation == 'inverted'
    tilt_deg = sensor_cfg.get('tilt_deg', 0.0)
    R = build_transform_matrix(tilt_deg, inverted=inverted)

    # Rotate points: p_world = R @ p_radar  (vectorised as  P @ R^T)
    points = np.asarray(pcd_frame.points)
    if points.size == 0:
        return pcd_frame
    pcd_frame.points = o3d.utility.Vector3dVector(points @ R.T)

    # Rotate normals if present
    if pcd_frame.has_normals():
        normals = np.asarray(pcd_frame.normals)
        pcd_frame.normals = o3d.utility.Vector3dVector(normals @ R.T)

    return pcd_frame
