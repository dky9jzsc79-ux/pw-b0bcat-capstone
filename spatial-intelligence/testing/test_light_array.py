"""
Tests for the lighting-array simulation plugin.

Covers:
  - Solar state classification (boundary values)
  - Execution Matrix rows (BACKLIT+rock, BACKLIT+crater, SIDE_LIT, ECLIPSED+rock/crater)
  - Zero-hazard fallback (all lights off)
  - Distance-dimming clamp behaviour
  - Closest-hazard selection
"""

import sys
from pathlib import Path

# Ensure the lighting-array package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "lighting-array"))

import pytest
from light_array_plugin import (
    compute_solar_state,
    compute_light_states,
    SOLAR_BACKLIT, SOLAR_SIDE_LIT, SOLAR_ECLIPSED,
    ALL_LIGHTS,
    HIGH_SPOT_L, HIGH_SPOT_R,
    LOW_SPOT_L, LOW_SPOT_R,
    FAR_FLOOD_L, FAR_FLOOD_R,
    CLOSE_FLOOD_L, CLOSE_FLOOD_R,
)


# ---- helpers ---------------------------------------------------------------

def _make_bbox(hazard_type, center_y, center_x=0.0, center_z=0.0):
    """Create a minimal bbox dict for testing."""
    return {
        "type": hazard_type,
        "center": [center_x, center_y, center_z],
        "min_bound": [center_x - 0.5, center_y - 0.5, center_z - 0.5],
        "max_bound": [center_x + 0.5, center_y + 0.5, center_z + 0.5],
        "extent": [1.0, 1.0, 1.0],
        "volume": 1.0,
        "color": [1.0, 0.0, 0.0] if hazard_type == "rock" else [0.0, 0.0, 1.0],
        "track_id": None,
    }


def _active_lights(state):
    """Return set of light keys with PWM > 0."""
    return {k for k, v in state.items() if v > 0.0}


# ---- compute_solar_state ---------------------------------------------------

class TestSolarState:
    def test_eclipsed_low(self):
        assert compute_solar_state(0.0) == SOLAR_ECLIPSED

    def test_eclipsed_boundary(self):
        assert compute_solar_state(45.0) == SOLAR_ECLIPSED

    def test_side_lit_just_above(self):
        assert compute_solar_state(45.1) == SOLAR_SIDE_LIT

    def test_side_lit_mid(self):
        assert compute_solar_state(90.0) == SOLAR_SIDE_LIT

    def test_side_lit_boundary(self):
        assert compute_solar_state(135.0) == SOLAR_SIDE_LIT

    def test_backlit_just_above(self):
        assert compute_solar_state(135.1) == SOLAR_BACKLIT

    def test_backlit_max(self):
        assert compute_solar_state(180.0) == SOLAR_BACKLIT

    def test_clamp_below_zero(self):
        assert compute_solar_state(-10.0) == SOLAR_ECLIPSED

    def test_clamp_above_180(self):
        assert compute_solar_state(200.0) == SOLAR_BACKLIT


# ---- zero-hazard fallback ---------------------------------------------------

class TestZeroHazard:
    def test_empty_bboxes_all_off(self):
        state = compute_light_states([], 90.0)
        assert all(v == 0.0 for v in state.values())
        assert len(state) == 8

    def test_all_keys_present(self):
        state = compute_light_states([], 0.0)
        assert set(state.keys()) == set(ALL_LIGHTS)


# ---- Execution Matrix rows --------------------------------------------------

class TestBacklitRock:
    """BACKLIT + POSITIVE → far_flood pair @ 1.0"""

    def test_far_flood_active(self):
        rock = _make_bbox("rock", center_y=10.0)
        state = compute_light_states([rock], sun_angle_deg=160.0)
        assert state[FAR_FLOOD_L] == 1.0
        assert state[FAR_FLOOD_R] == 1.0

    def test_other_lights_off(self):
        rock = _make_bbox("rock", center_y=10.0)
        state = compute_light_states([rock], sun_angle_deg=160.0)
        assert state[HIGH_SPOT_L] == 0.0
        assert state[LOW_SPOT_L] == 0.0
        assert state[CLOSE_FLOOD_L] == 0.0


class TestBacklitCrater:
    """BACKLIT + NEGATIVE → high_spot pair @ 1.0"""

    def test_high_spot_active(self):
        crater = _make_bbox("crater", center_y=8.0)
        state = compute_light_states([crater], sun_angle_deg=150.0)
        assert state[HIGH_SPOT_L] == 1.0
        assert state[HIGH_SPOT_R] == 1.0

    def test_far_flood_off(self):
        crater = _make_bbox("crater", center_y=8.0)
        state = compute_light_states([crater], sun_angle_deg=150.0)
        assert state[FAR_FLOOD_L] == 0.0


class TestBacklitBoth:
    """BACKLIT + rock + crater → far_flood AND high_spot active."""

    def test_both_pairs(self):
        rock = _make_bbox("rock", center_y=12.0)
        crater = _make_bbox("crater", center_y=8.0)
        state = compute_light_states([rock, crater], sun_angle_deg=160.0)
        assert state[FAR_FLOOD_L] == 1.0
        assert state[HIGH_SPOT_L] == 1.0


class TestSideLit:
    """SIDE_LIT + any hazard → low_spot pair @ 1.0"""

    def test_rock(self):
        rock = _make_bbox("rock", center_y=5.0)
        state = compute_light_states([rock], sun_angle_deg=90.0)
        assert state[LOW_SPOT_L] == 1.0
        assert state[LOW_SPOT_R] == 1.0

    def test_crater(self):
        crater = _make_bbox("crater", center_y=5.0)
        state = compute_light_states([crater], sun_angle_deg=90.0)
        assert state[LOW_SPOT_L] == 1.0
        assert state[LOW_SPOT_R] == 1.0

    def test_other_lights_off(self):
        rock = _make_bbox("rock", center_y=5.0)
        state = compute_light_states([rock], sun_angle_deg=90.0)
        assert state[HIGH_SPOT_L] == 0.0
        assert state[FAR_FLOOD_L] == 0.0
        assert state[CLOSE_FLOOD_L] == 0.0


class TestEclipsedRock:
    """ECLIPSED + rock → low_spot pair, distance-dimmed."""

    def test_close_rock_high_pwm(self):
        rock = _make_bbox("rock", center_y=3.0)
        state = compute_light_states([rock], sun_angle_deg=10.0, max_range=30.0)
        assert state[LOW_SPOT_L] == 1.0  # 30/3 = 10.0, clamped to 1.0

    def test_far_rock_dimmed(self):
        rock = _make_bbox("rock", center_y=60.0)
        state = compute_light_states([rock], sun_angle_deg=10.0, max_range=30.0)
        assert state[LOW_SPOT_L] == pytest.approx(0.5, abs=0.01)  # 30/60 = 0.5

    def test_very_far_rock_clamped(self):
        rock = _make_bbox("rock", center_y=600.0)
        state = compute_light_states([rock], sun_angle_deg=10.0, max_range=30.0)
        assert state[LOW_SPOT_L] == pytest.approx(0.1, abs=0.01)  # clamped at 0.1


class TestEclipsedCrater:
    """ECLIPSED + crater → close_flood pair, distance-dimmed."""

    def test_close_flood_active(self):
        crater = _make_bbox("crater", center_y=5.0)
        state = compute_light_states([crater], sun_angle_deg=20.0, max_range=30.0)
        assert state[CLOSE_FLOOD_L] == 1.0  # 30/5 = 6.0, clamped to 1.0
        assert state[CLOSE_FLOOD_R] == 1.0

    def test_low_spot_off(self):
        crater = _make_bbox("crater", center_y=5.0)
        state = compute_light_states([crater], sun_angle_deg=20.0)
        assert state[LOW_SPOT_L] == 0.0


# ---- closest-hazard selection -----------------------------------------------

class TestClosestHazard:
    """Multi-hazard: the closest (smallest center[1]) wins per polarity."""

    def test_closest_rock_selected(self):
        near = _make_bbox("rock", center_y=3.0)
        far = _make_bbox("rock", center_y=20.0)
        state = compute_light_states([far, near], sun_angle_deg=10.0, max_range=30.0)
        # PWM based on near rock (3m): 30/3 = 10 → clamped 1.0
        assert state[LOW_SPOT_L] == 1.0

    def test_far_rock_lower_pwm(self):
        """If only the far rock exists, PWM should be lower."""
        far = _make_bbox("rock", center_y=60.0)
        state = compute_light_states([far], sun_angle_deg=10.0, max_range=30.0)
        assert state[LOW_SPOT_L] == pytest.approx(0.5, abs=0.01)


# ---- paired lights always match (MVP) ---------------------------------------

class TestPairedLights:
    def test_left_equals_right(self):
        rock = _make_bbox("rock", center_y=10.0)
        crater = _make_bbox("crater", center_y=10.0)
        state = compute_light_states([rock, crater], sun_angle_deg=160.0)
        assert state[FAR_FLOOD_L] == state[FAR_FLOOD_R]
        assert state[HIGH_SPOT_L] == state[HIGH_SPOT_R]
        assert state[LOW_SPOT_L] == state[LOW_SPOT_R]
        assert state[CLOSE_FLOOD_L] == state[CLOSE_FLOOD_R]
