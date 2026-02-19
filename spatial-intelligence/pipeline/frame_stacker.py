"""Temporal PointCloud stacking helper.

Batch-accumulates 8 frames, then drains them into a single merged PointCloud
capped at 4000 points.  The buffer resets to empty after each drain.
Enabled or disabled via the 'stack.enabled' config flag.
"""

import numpy as np
import open3d as o3d

WINDOW_SIZE = 8
MAX_POINTS = 4000


class FrameStacker:
    """Batch-accumulate WINDOW_SIZE frames, then drain into a single merged cloud."""

    def __init__(self):
        self.buffer: list = []

    def reset(self):
        """Clear the frame buffer."""
        self.buffer.clear()

    def add(self, pcd_frame: o3d.geometry.PointCloud):
        """Append a frame to the buffer (up to WINDOW_SIZE)."""
        if pcd_frame is not None and len(self.buffer) < WINDOW_SIZE:
            self.buffer.append(pcd_frame)

    def is_ready(self) -> bool:
        """Return True when the buffer has WINDOW_SIZE frames."""
        return len(self.buffer) >= WINDOW_SIZE

    def drain(self) -> o3d.geometry.PointCloud:
        """Merge all buffered frames into one cloud (max MAX_POINTS), then clear the buffer."""
        if not self.buffer:
            return o3d.geometry.PointCloud()

        all_have_colors = all(pc.has_colors() for pc in self.buffer)
        all_have_normals = all(pc.has_normals() for pc in self.buffer)

        points_list = []
        colors_list = []
        normals_list = []

        for pc in self.buffer:
            pts = np.asarray(pc.points)
            if pts.size == 0:
                continue
            points_list.append(pts)
            if all_have_colors:
                colors_list.append(np.asarray(pc.colors))
            if all_have_normals:
                normals_list.append(np.asarray(pc.normals))

        self.buffer.clear()

        if not points_list:
            return o3d.geometry.PointCloud()

        all_points = np.vstack(points_list)
        all_colors = np.vstack(colors_list) if all_have_colors and colors_list else None
        all_normals = np.vstack(normals_list) if all_have_normals and normals_list else None

        n = len(all_points)
        if n > MAX_POINTS:
            indices = np.random.choice(n, size=MAX_POINTS, replace=False)
            all_points = all_points[indices]
            if all_colors is not None:
                all_colors = all_colors[indices]
            if all_normals is not None:
                all_normals = all_normals[indices]

        stacked = o3d.geometry.PointCloud()
        stacked.points = o3d.utility.Vector3dVector(all_points)
        if all_colors is not None:
            stacked.colors = o3d.utility.Vector3dVector(all_colors)
        if all_normals is not None:
            stacked.normals = o3d.utility.Vector3dVector(all_normals)

        return stacked
