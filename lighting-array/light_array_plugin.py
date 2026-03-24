"""
Lighting Array Simulation Plugin (MVP).

Consumes tracked AABB bounding boxes and a sun-angle parameter to compute
PWM intensity values for an 8-light hardware array on the LTV.

The plugin cross-references Solar State (BACKLIT / SIDE_LIT / ECLIPSED)
with Hazard Polarity (rock / crater) to select which lights fire and at
what intensity. See prompt.md for the full Execution Matrix.

MVP simplifications (to be iterated):
  - Left/Right paired lights always receive the same PWM value.
  - Multi-hazard: closest hazard per polarity (smallest center[1]) wins.
  - Distance dimming: linear inverse on center[1], clamped [0.1, 1.0],
    applied only in ECLIPSED states.
  - Zero-hazard fallback: all lights OFF (0.0).
"""

# ---------------------------------------------------------------------------
# 8-light identifiers
# ---------------------------------------------------------------------------
HIGH_SPOT_L = "high_spot_l"
HIGH_SPOT_R = "high_spot_r"
LOW_SPOT_L = "low_spot_l"
LOW_SPOT_R = "low_spot_r"
FAR_FLOOD_L = "far_flood_l"
FAR_FLOOD_R = "far_flood_r"
CLOSE_FLOOD_L = "close_flood_l"
CLOSE_FLOOD_R = "close_flood_r"

ALL_LIGHTS = [
    HIGH_SPOT_L, HIGH_SPOT_R,
    LOW_SPOT_L, LOW_SPOT_R,
    FAR_FLOOD_L, FAR_FLOOD_R,
    CLOSE_FLOOD_L, CLOSE_FLOOD_R,
]

# Light-pair groupings (MVP: both sides always get the same value)
LIGHT_PAIRS = {
    "high_spot": (HIGH_SPOT_L, HIGH_SPOT_R),
    "low_spot": (LOW_SPOT_L, LOW_SPOT_R),
    "far_flood": (FAR_FLOOD_L, FAR_FLOOD_R),
    "close_flood": (CLOSE_FLOOD_L, CLOSE_FLOOD_R),
}

# ---------------------------------------------------------------------------
# Solar-state thresholds (degrees)
# ---------------------------------------------------------------------------
ECLIPSED_MAX = 45.0
SIDE_LIT_MAX = 135.0
# Above SIDE_LIT_MAX → BACKLIT

SOLAR_BACKLIT = "BACKLIT"
SOLAR_SIDE_LIT = "SIDE_LIT"
SOLAR_ECLIPSED = "ECLIPSED"

# Default max range for distance dimming (metres)
_DEFAULT_MAX_RANGE = 30.0


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_solar_state(sun_angle_deg: float) -> str:
    """Classify the sun-to-heading angle into a lighting state.

    Args:
        sun_angle_deg: Delta angle between LTV heading and sun vector (0–180).

    Returns:
        One of ``BACKLIT``, ``SIDE_LIT``, or ``ECLIPSED``.
    """
    angle = _clamp(float(sun_angle_deg), 0.0, 180.0)
    if angle <= ECLIPSED_MAX:
        return SOLAR_ECLIPSED
    if angle <= SIDE_LIT_MAX:
        return SOLAR_SIDE_LIT
    return SOLAR_BACKLIT


def _closest_by_forward(bboxes, hazard_type):
    """Return the bbox of *hazard_type* closest to the LTV (smallest center[1])."""
    candidates = [b for b in bboxes if b.get("type") == hazard_type]
    if not candidates:
        return None
    return min(candidates, key=lambda b: b["center"][1])


def _all_off():
    """Return a dict with all 8 lights at 0.0."""
    return {light: 0.0 for light in ALL_LIGHTS}


def _set_pair(state, pair_name, pwm):
    """Set both lights in a pair to *pwm* (clamped 0–1)."""
    pwm = _clamp(pwm, 0.0, 1.0)
    left, right = LIGHT_PAIRS[pair_name]
    state[left] = pwm
    state[right] = pwm


def _distance_dim(bbox, max_range=_DEFAULT_MAX_RANGE):
    """Compute distance-based PWM attenuation for ECLIPSED states.

    Linear inverse: ``max_range / forward_distance``, clamped [0.1, 1.0].
    """
    forward = bbox["center"][1]
    if forward <= 0.0:
        return 1.0
    return _clamp(max_range / forward, 0.1, 1.0)


def compute_light_states(
    bboxes: list,
    sun_angle_deg: float,
    max_range: float = _DEFAULT_MAX_RANGE,
) -> dict:
    """Compute PWM intensities for the 8-light array.

    Implements the Execution Matrix from the design prompt:

    +-----------+----------+-------------------------------+
    | Solar     | Polarity | Active lights                 |
    +-----------+----------+-------------------------------+
    | BACKLIT   | rock     | far_flood pair @ 1.0          |
    | BACKLIT   | crater   | high_spot pair @ 1.0          |
    | SIDE_LIT  | any      | low_spot pair @ 1.0           |
    | ECLIPSED  | rock     | low_spot pair (dimmed)        |
    | ECLIPSED  | crater   | close_flood pair (dimmed)     |
    +-----------+----------+-------------------------------+

    When multiple hazard types are present the Execution Matrix rows are
    evaluated independently and the resulting PWM values are *merged*
    (max of each light across both evaluations).

    Args:
        bboxes: List of tracked bbox dicts (with ``type``, ``center``, etc.)
        sun_angle_deg: Delta angle between LTV heading and sun vector (0–180).
        max_range: Sensor max range for distance dimming (metres).

    Returns:
        Dict mapping each of the 8 light IDs to a float in [0.0, 1.0].
    """
    state = _all_off()

    if not bboxes:
        return state

    solar = compute_solar_state(sun_angle_deg)
    rock = _closest_by_forward(bboxes, "rock")
    crater = _closest_by_forward(bboxes, "crater")

    if solar == SOLAR_BACKLIT:
        if rock:
            _set_pair(state, "far_flood", 1.0)
        if crater:
            _set_pair(state, "high_spot", 1.0)

    elif solar == SOLAR_SIDE_LIT:
        if rock or crater:
            _set_pair(state, "low_spot", 1.0)

    elif solar == SOLAR_ECLIPSED:
        if rock:
            pwm = _distance_dim(rock, max_range)
            _set_pair(state, "low_spot", pwm)
        if crater:
            pwm = _distance_dim(crater, max_range)
            # Merge: keep whichever is higher for close_flood pair
            _set_pair(state, "close_flood", pwm)

    return state
