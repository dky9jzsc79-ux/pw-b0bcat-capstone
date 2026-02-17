"""Temporal PointCloud stacking helper.

Stacks a sliding window of PointCloud frames to increase density for static scenes.
Applies lightweight denoising before accumulation and optional downsampling
after stacking to cap point counts.
"""

from collections import deque
from typing import Deque, Dict, Optional

import numpy as np
import open3d as o3d

from pipeline.config_loader import STACK_DEFAULTS


def merge_stack_config(stack_cfg: Optional[Dict]) -> Dict:
    """Merge user-provided stack config with defaults without mutating input."""
    merged = STACK_DEFAULTS.copy()
    if stack_cfg:
        merged.update(stack_cfg)
    return merged


class FrameStacker:
    """Maintain a sliding window of PointClouds and return their merged result."""

    def __init__(self, stack_cfg: Optional[Dict] = None):
        self.config = merge_stack_config(stack_cfg)
        self.buffer: Deque[o3d.geometry.PointCloud] = deque(maxlen=self.config["window_size"])

    def update_config(self, stack_cfg: Optional[Dict]):
        """Update stack parameters; trim buffer if window size shrinks."""
        new_cfg = merge_stack_config(stack_cfg)
        if new_cfg["window_size"] != self.config["window_size"]:
            # Keep the most recent frames within the new window size
            trimmed = list(self.buffer)[-new_cfg["window_size"] :]
            self.buffer = deque(trimmed, maxlen=new_cfg["window_size"])
        self.config = new_cfg

    def add_and_stack(self, pcd_frame: o3d.geometry.PointCloud) -> o3d.geometry.PointCloud:
        """Add a frame to the buffer and return the stacked result."""
        if pcd_frame is None:
            return o3d.geometry.PointCloud()

        filtered = self._prefilter(pcd_frame)
        self.buffer.append(filtered)
        return self._stack_current()

    def _prefilter(self, pcd_frame: o3d.geometry.PointCloud) -> o3d.geometry.PointCloud:
        """Apply voxel downsampling and statistical outlier removal."""
        cfg = self.config
        # Clone to avoid mutating upstream data
        pcd = o3d.geometry.PointCloud(pcd_frame)

        voxel_size = cfg.get("prefilter_voxel_size", 0.0) or 0.0
        if voxel_size > 0.0:
            pcd = pcd.voxel_down_sample(voxel_size)

        nb_neighbors = cfg.get("statistical_nb_neighbors", 0)
        std_ratio = cfg.get("statistical_std_ratio", 0.0)
        if nb_neighbors and std_ratio:
            try:
                pcd, _ = pcd.remove_statistical_outlier(nb_neighbors=nb_neighbors, std_ratio=std_ratio)
            except Exception:
                # If outlier removal fails, fall back to the current pcd
                pass
        return pcd

    def _stack_current(self) -> o3d.geometry.PointCloud:
        cfg = self.config
        if not self.buffer:
            return o3d.geometry.PointCloud()

        all_have_colors = all(pc.has_colors() for pc in self.buffer)
        all_have_normals = all(pc.has_normals() for pc in self.buffer)

        points = []
        colors = []
        normals = []

        for pc in self.buffer:
            pts = np.asarray(pc.points)
            if pts.size == 0:
                continue
            points.append(pts)
            if all_have_colors:
                colors.append(np.asarray(pc.colors))
            if all_have_normals:
                normals.append(np.asarray(pc.normals))

        if not points:
            return o3d.geometry.PointCloud()

        stacked_points = np.vstack(points)
        stacked = o3d.geometry.PointCloud()
        stacked.points = o3d.utility.Vector3dVector(stacked_points)

        if all_have_colors and colors:
            stacked.colors = o3d.utility.Vector3dVector(np.vstack(colors))
        if all_have_normals and normals:
            stacked.normals = o3d.utility.Vector3dVector(np.vstack(normals))

        stacked = self._maybe_downsample(stacked, len(stacked_points))
        return stacked

    def _maybe_downsample(self, pcd: o3d.geometry.PointCloud, original_count: int) -> o3d.geometry.PointCloud:
        """Optionally downsample stacked cloud to cap point count/latency."""
        cfg = self.config

        if cfg.get("downsample_after_stack", False):
            voxel = cfg.get("output_voxel_size", 0.0) or 0.0
            if voxel > 0.0:
                return pcd.voxel_down_sample(voxel)

        max_points = int(cfg.get("max_points", 0) or 0)
        if max_points and original_count > max_points:
            keep = max_points
            indices = np.random.choice(original_count, size=keep, replace=False)
            return pcd.select_by_index(indices.tolist())

        return pcd
