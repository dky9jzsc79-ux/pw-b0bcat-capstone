"""
Tests for AABB Temporal Tracking (hazard_tracker.py).

Covers:
- 3D IoU matching across frames
- EMA smoothing convergence
- Coasting and pruning of stale tracks
- New track creation for unmatched detections
- Type preservation across rock/crater bbox types
"""

import sys
from pathlib import Path

import numpy as np
import pytest

# Ensure pipeline is importable
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.hazard_tracker import TrackedHazard, HazardTracker, _compute_3d_iou


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_bbox(min_bound, max_bound, bbox_type='rock', color=None, track_id=None):
    """Create a bbox dict matching the pipeline schema."""
    min_b = list(min_bound)
    max_b = list(max_bound)
    center = [(min_b[i] + max_b[i]) / 2 for i in range(3)]
    extent = [max_b[i] - min_b[i] for i in range(3)]
    return {
        'type': bbox_type,
        'min_bound': min_b,
        'max_bound': max_b,
        'center': center,
        'extent': extent,
        'volume': extent[0] * extent[1] * extent[2],
        'color': color or ([1.0, 0.0, 0.0] if bbox_type == 'rock' else [1.0, 0.5, 0.0]),
        'track_id': track_id,
    }


def _default_config(iou_threshold=0.3, ema_alpha=0.6, max_coast_frames=2, enabled=True):
    return {
        'tracking': {
            'enabled': enabled,
            'iou_threshold': iou_threshold,
            'ema_alpha': ema_alpha,
            'max_coast_frames': max_coast_frames,
        }
    }


# ===========================================================================
# 3D IoU Tests
# ===========================================================================

class TestIoU:
    def test_identical_boxes(self):
        """Identical boxes produce IoU = 1.0."""
        b = _make_bbox([0, 0, 0], [1, 1, 1])
        assert _compute_3d_iou(b, b) == pytest.approx(1.0)

    def test_no_overlap(self):
        """Disjoint boxes produce IoU = 0.0."""
        a = _make_bbox([0, 0, 0], [1, 1, 1])
        b = _make_bbox([2, 2, 2], [3, 3, 3])
        assert _compute_3d_iou(a, b) == pytest.approx(0.0)

    def test_half_overlap(self):
        """Two unit cubes overlapping by half along X yield IoU = 1/3."""
        a = _make_bbox([0, 0, 0], [1, 1, 1])
        b = _make_bbox([0.5, 0, 0], [1.5, 1, 1])
        # Intersection = 0.5, union = 1 + 1 - 0.5 = 1.5
        assert _compute_3d_iou(a, b) == pytest.approx(0.5 / 1.5)

    def test_contained(self):
        """Smaller box fully inside larger box."""
        outer = _make_bbox([0, 0, 0], [4, 4, 4])
        inner = _make_bbox([1, 1, 1], [2, 2, 2])
        expected = 1.0 / (64.0 + 1.0 - 1.0)
        assert _compute_3d_iou(outer, inner) == pytest.approx(expected)

    def test_zero_volume_box(self):
        """A flat (zero-volume) box returns IoU = 0."""
        flat = _make_bbox([0, 0, 0], [1, 1, 0])
        normal = _make_bbox([0, 0, 0], [1, 1, 1])
        assert _compute_3d_iou(flat, normal) == pytest.approx(0.0)


# ===========================================================================
# IoU Matching Across Frames
# ===========================================================================

class TestIoUMatching:
    def test_same_track_id_for_overlapping_bboxes(self):
        """Two overlapping bboxes across frames get the same track_id."""
        cfg = _default_config(iou_threshold=0.1)
        tracker = HazardTracker(cfg)

        frame1 = [_make_bbox([0, 0, 0], [1, 1, 1])]
        result1 = tracker.update(frame1)
        assert len(result1) == 1
        tid = result1[0]['track_id']
        assert tid is not None

        # Slightly shifted — still overlaps significantly
        frame2 = [_make_bbox([0.1, 0.1, 0.1], [1.1, 1.1, 1.1])]
        result2 = tracker.update(frame2)
        assert len(result2) == 1
        assert result2[0]['track_id'] == tid

    def test_distinct_tracks_for_disjoint(self):
        """Two non-overlapping detections get distinct track_ids."""
        cfg = _default_config()
        tracker = HazardTracker(cfg)

        frame = [
            _make_bbox([0, 0, 0], [1, 1, 1]),
            _make_bbox([10, 10, 10], [11, 11, 11]),
        ]
        result = tracker.update(frame)
        ids = [b['track_id'] for b in result]
        assert len(set(ids)) == 2


# ===========================================================================
# EMA Smoothing
# ===========================================================================

class TestEMASmoothing:
    def test_smooth_bbox_converges(self):
        """smooth_bbox converges toward the detection over multiple frames."""
        # Use iou_threshold=0.0 so a single track always matches the single detection
        cfg = _default_config(ema_alpha=0.5, iou_threshold=0.0)
        tracker = HazardTracker(cfg)

        # Frame 1: initial detection at [0,0,0]-[1,1,1]
        frame1 = [_make_bbox([0, 0, 0], [1, 1, 1])]
        r1 = tracker.update(frame1)

        # Frame 2: detection jumps to [2,2,2]-[3,3,3]
        frame2 = [_make_bbox([2, 2, 2], [3, 3, 3])]
        r2 = tracker.update(frame2)
        # After 1 EMA step with alpha=0.5: smoothed_min = 0.5*2 + 0.5*0 = 1.0
        np.testing.assert_allclose(r2[0]['min_bound'], [1.0, 1.0, 1.0], atol=1e-9)
        np.testing.assert_allclose(r2[0]['max_bound'], [2.0, 2.0, 2.0], atol=1e-9)

        # Frame 3: detection stays at [2,2,2]-[3,3,3]
        r3 = tracker.update(frame2)
        # smoothed_min = 0.5*2 + 0.5*1 = 1.5
        np.testing.assert_allclose(r3[0]['min_bound'], [1.5, 1.5, 1.5], atol=1e-9)
        np.testing.assert_allclose(r3[0]['max_bound'], [2.5, 2.5, 2.5], atol=1e-9)

    def test_alpha_1_no_smoothing(self):
        """With alpha=1.0 smoothing is disabled — smooth_bbox equals raw detection."""
        cfg = _default_config(ema_alpha=1.0, iou_threshold=0.0)
        tracker = HazardTracker(cfg)

        tracker.update([_make_bbox([0, 0, 0], [1, 1, 1])])
        r = tracker.update([_make_bbox([5, 5, 5], [6, 6, 6])])
        np.testing.assert_allclose(r[0]['min_bound'], [5, 5, 5])
        np.testing.assert_allclose(r[0]['max_bound'], [6, 6, 6])


# ===========================================================================
# Coasting
# ===========================================================================

class TestCoasting:
    def test_track_survives_one_missed_frame(self):
        """A track that misses one frame survives (coast)."""
        cfg = _default_config(max_coast_frames=2)
        tracker = HazardTracker(cfg)

        frame1 = [_make_bbox([0, 0, 0], [1, 1, 1])]
        r1 = tracker.update(frame1)
        tid = r1[0]['track_id']

        # Empty frame — track coasts
        r2 = tracker.update([])
        assert len(r2) == 1
        assert r2[0]['track_id'] == tid

    def test_track_pruned_after_max_coast(self):
        """After max_coast_frames consecutive misses the track is pruned."""
        cfg = _default_config(max_coast_frames=2)
        tracker = HazardTracker(cfg)

        tracker.update([_make_bbox([0, 0, 0], [1, 1, 1])])

        # Coast: miss 1
        r = tracker.update([])
        assert len(r) == 1

        # Coast: miss 2
        r = tracker.update([])
        assert len(r) == 1

        # Miss 3 — exceeds max_coast_frames, should be pruned
        r = tracker.update([])
        assert len(r) == 0

    def test_coast_reset_on_rematch(self):
        """A coasting track that is re-matched resets its miss counter."""
        cfg = _default_config(max_coast_frames=1)
        tracker = HazardTracker(cfg)

        bbox = _make_bbox([0, 0, 0], [1, 1, 1])
        tracker.update([bbox])
        # Miss one frame
        tracker.update([])
        # Re-match
        r = tracker.update([bbox])
        assert len(r) == 1
        # Miss again — should survive because misses reset
        r = tracker.update([])
        assert len(r) == 1


# ===========================================================================
# New Track Creation
# ===========================================================================

class TestNewTrackCreation:
    def test_unmatched_detection_gets_new_id(self):
        """An unmatched detection in a subsequent frame gets a fresh track_id."""
        cfg = _default_config()
        tracker = HazardTracker(cfg)

        frame1 = [_make_bbox([0, 0, 0], [1, 1, 1])]
        r1 = tracker.update(frame1)

        # Distant new detection
        frame2 = [
            _make_bbox([0, 0, 0], [1, 1, 1]),   # matches track 1
            _make_bbox([50, 50, 50], [51, 51, 51]),  # new
        ]
        r2 = tracker.update(frame2)
        ids = {b['track_id'] for b in r2}
        assert len(ids) == 2, "Expected two distinct track IDs"
        assert r1[0]['track_id'] in ids, "Original track should persist"

    def test_first_frame_creates_tracks(self):
        """First frame with N detections creates N tracks."""
        cfg = _default_config()
        tracker = HazardTracker(cfg)

        bboxes = [
            _make_bbox([i * 10, 0, 0], [i * 10 + 1, 1, 1])
            for i in range(5)
        ]
        result = tracker.update(bboxes)
        ids = [b['track_id'] for b in result]
        assert len(set(ids)) == 5


# ===========================================================================
# Type Preservation
# ===========================================================================

class TestTypePreservation:
    def test_track_id_on_rock_bbox(self):
        """track_id is populated on rock-type bboxes."""
        cfg = _default_config()
        tracker = HazardTracker(cfg)
        result = tracker.update([_make_bbox([0, 0, 0], [1, 1, 1], bbox_type='rock')])
        assert result[0]['track_id'] is not None
        assert result[0]['type'] == 'rock'

    def test_track_id_on_crater_bbox(self):
        """track_id is populated on crater-type bboxes."""
        cfg = _default_config()
        tracker = HazardTracker(cfg)
        result = tracker.update([_make_bbox([0, 0, 0], [1, 1, 1], bbox_type='crater')])
        assert result[0]['track_id'] is not None
        assert result[0]['type'] == 'crater'

    def test_mixed_types(self):
        """Mixed rock and crater detections all receive track_ids."""
        cfg = _default_config()
        tracker = HazardTracker(cfg)
        bboxes = [
            _make_bbox([0, 0, 0], [1, 1, 1], bbox_type='rock'),
            _make_bbox([5, 5, 5], [6, 6, 6], bbox_type='crater'),
        ]
        result = tracker.update(bboxes)
        for b in result:
            assert b['track_id'] is not None
        types = {b['type'] for b in result}
        assert types == {'rock', 'crater'}


# ===========================================================================
# Tracker Disabled
# ===========================================================================

class TestDisabled:
    def test_disabled_passes_through(self):
        """When tracking is disabled, bboxes pass through unchanged."""
        cfg = _default_config(enabled=False)
        tracker = HazardTracker(cfg)
        bboxes = [_make_bbox([0, 0, 0], [1, 1, 1])]
        result = tracker.update(bboxes)
        assert result is bboxes  # Same object, untouched
