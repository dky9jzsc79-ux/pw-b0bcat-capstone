"""
AABB Temporal Tracking for hazard bounding boxes.

Associates detections across frames using 3D IoU matching and smooths
bounding box positions with Exponential Moving Average (EMA).

Tracks persist through brief detection gaps (coasting) and are pruned
after exceeding max_coast_frames consecutive misses.
"""

import numpy as np


class TrackedHazard:
    """State for a single tracked hazard across frames.

    Attributes:
        track_id: Unique integer identifier for this track.
        bbox: dict — latest raw detection bbox (same schema as pipeline bbox dicts).
        smooth_bbox: dict — EMA-smoothed bbox with smoothed min/max bounds.
        hazard_type: str — 'rock' or 'crater'.
        age: int — total number of frames since first detection.
        hits: int — number of frames where the track was matched.
        misses: int — consecutive frames without a match.
    """

    def __init__(self, track_id: int, bbox: dict, ema_alpha: float = 0.6):
        self.track_id = track_id
        self.bbox = dict(bbox)
        self.hazard_type = bbox.get('type', 'unknown')
        self.age = 1
        self.hits = 1
        self.misses = 0
        self._ema_alpha = ema_alpha

        # Initialise smooth bbox as a copy of the first detection
        self.smooth_bbox = dict(bbox)
        self.smooth_bbox['min_bound'] = list(bbox['min_bound'])
        self.smooth_bbox['max_bound'] = list(bbox['max_bound'])

    # ------------------------------------------------------------------
    def update(self, bbox: dict) -> None:
        """Update track with a new matched detection.

        Applies EMA smoothing on the min/max bounds and resets the miss counter.
        """
        self.bbox = dict(bbox)
        self.hazard_type = bbox.get('type', self.hazard_type)
        self.age += 1
        self.hits += 1
        self.misses = 0

        alpha = self._ema_alpha
        old_min = np.array(self.smooth_bbox['min_bound'])
        old_max = np.array(self.smooth_bbox['max_bound'])
        new_min = np.array(bbox['min_bound'])
        new_max = np.array(bbox['max_bound'])

        smoothed_min = alpha * new_min + (1.0 - alpha) * old_min
        smoothed_max = alpha * new_max + (1.0 - alpha) * old_max

        self.smooth_bbox = dict(bbox)
        self.smooth_bbox['min_bound'] = smoothed_min.tolist()
        self.smooth_bbox['max_bound'] = smoothed_max.tolist()

        # Recompute derived fields from smoothed bounds
        center = ((smoothed_min + smoothed_max) / 2.0).tolist()
        extent = (smoothed_max - smoothed_min).tolist()
        self.smooth_bbox['center'] = center
        self.smooth_bbox['extent'] = extent

    # ------------------------------------------------------------------
    def coast(self) -> None:
        """Increment miss counter when no matching detection is found."""
        self.age += 1
        self.misses += 1


def _compute_3d_iou(bbox_a: dict, bbox_b: dict) -> float:
    """Compute 3-D Intersection over Union of two axis-aligned bounding boxes.

    Each bbox must have 'min_bound' and 'max_bound' (length-3 lists / arrays).
    Returns a float in [0, 1].
    """
    min_a = np.array(bbox_a['min_bound'])
    max_a = np.array(bbox_a['max_bound'])
    min_b = np.array(bbox_b['min_bound'])
    max_b = np.array(bbox_b['max_bound'])

    # Intersection extents per axis
    inter_min = np.maximum(min_a, min_b)
    inter_max = np.minimum(max_a, max_b)
    inter_extent = np.maximum(inter_max - inter_min, 0.0)

    inter_vol = float(np.prod(inter_extent))
    vol_a = float(np.prod(np.maximum(max_a - min_a, 0.0)))
    vol_b = float(np.prod(np.maximum(max_b - min_b, 0.0)))

    union_vol = vol_a + vol_b - inter_vol
    if union_vol <= 0.0:
        return 0.0
    return inter_vol / union_vol


class HazardTracker:
    """Frame-to-frame AABB tracker using greedy 3D IoU association.

    Args:
        config: Pipeline configuration dict.  The ``tracking`` sub-dict is
            expected to contain ``iou_threshold``, ``ema_alpha``, and
            ``max_coast_frames``.
    """

    def __init__(self, config: dict):
        tracking_cfg = config.get('tracking', {})
        self.iou_threshold: float = tracking_cfg.get('iou_threshold', 0.3)
        self.ema_alpha: float = tracking_cfg.get('ema_alpha', 0.6)
        self.max_coast_frames: int = tracking_cfg.get('max_coast_frames', 2)
        self.enabled: bool = tracking_cfg.get('enabled', True)

        self._tracks: list[TrackedHazard] = []
        self._next_id: int = 1

    # ------------------------------------------------------------------
    def reload_config(self, config: dict) -> None:
        """Hot-reload tracking parameters from an updated config dict.

        Called by the runner when ``Parameters.json`` is re-read so that
        slider changes in the GUI take effect on the next frame.
        """
        tracking_cfg = config.get('tracking', {})
        old_iou, old_alpha = self.iou_threshold, self.ema_alpha
        self.iou_threshold = tracking_cfg.get('iou_threshold', self.iou_threshold)
        self.ema_alpha = tracking_cfg.get('ema_alpha', self.ema_alpha)
        self.max_coast_frames = int(tracking_cfg.get('max_coast_frames', self.max_coast_frames))
        self.enabled = tracking_cfg.get('enabled', self.enabled)
        if self.iou_threshold != old_iou or self.ema_alpha != old_alpha:
            print(f"[CONFIG APPLY] Tracker updated  "
                  f"iou={old_iou}->{self.iou_threshold}  "
                  f"alpha={old_alpha}->{self.ema_alpha}")

    # ------------------------------------------------------------------
    def update(self, current_bboxes: list[dict]) -> list[dict]:
        """Associate *current_bboxes* with existing tracks.

        1. Compute IoU between every (track, detection) pair.
        2. Greedy assignment: highest IoU first, above threshold.
        3. Unmatched detections → new tracks.
        4. Unmatched tracks → coast; prune if stale.

        Returns a **new** list of bbox dicts with ``track_id`` populated.
        """
        if not self.enabled:
            return current_bboxes

        # Build IoU matrix  (rows = tracks, cols = detections)
        num_tracks = len(self._tracks)
        num_dets = len(current_bboxes)

        if num_tracks == 0 and num_dets == 0:
            return []

        # --- Matching ---
        matched_track_indices: set[int] = set()
        matched_det_indices: set[int] = set()
        assignments: list[tuple[int, int]] = []  # (track_idx, det_idx)

        if num_tracks > 0 and num_dets > 0:
            iou_matrix = np.zeros((num_tracks, num_dets), dtype=float)
            for t_idx, track in enumerate(self._tracks):
                ref_bbox = track.smooth_bbox
                for d_idx, det in enumerate(current_bboxes):
                    iou_matrix[t_idx, d_idx] = _compute_3d_iou(ref_bbox, det)

            # Greedy assignment (flatten, sort descending, pick non-conflicting)
            flat_indices = np.argsort(-iou_matrix, axis=None)  # descending
            for flat in flat_indices:
                t_idx = int(flat // num_dets)
                d_idx = int(flat % num_dets)
                iou_val = iou_matrix[t_idx, d_idx]
                if iou_val < self.iou_threshold:
                    break  # All remaining are below threshold
                if t_idx in matched_track_indices or d_idx in matched_det_indices:
                    continue
                assignments.append((t_idx, d_idx))
                matched_track_indices.add(t_idx)
                matched_det_indices.add(d_idx)

        # --- Update matched tracks ---
        for t_idx, d_idx in assignments:
            self._tracks[t_idx].update(current_bboxes[d_idx])

        # --- Coast unmatched tracks ---
        for t_idx in range(num_tracks):
            if t_idx not in matched_track_indices:
                self._tracks[t_idx].coast()

        # --- Create new tracks for unmatched detections ---
        for d_idx in range(num_dets):
            if d_idx not in matched_det_indices:
                new_track = TrackedHazard(
                    track_id=self._next_id,
                    bbox=current_bboxes[d_idx],
                    ema_alpha=self.ema_alpha,
                )
                self._next_id += 1
                self._tracks.append(new_track)

        # --- Prune stale tracks ---
        self._tracks = [
            t for t in self._tracks if t.misses <= self.max_coast_frames
        ]

        # --- Build output bbox list ---
        output: list[dict] = []
        for track in self._tracks:
            out_bbox = dict(track.smooth_bbox)
            out_bbox['track_id'] = track.track_id
            output.append(out_bbox)

        return output
