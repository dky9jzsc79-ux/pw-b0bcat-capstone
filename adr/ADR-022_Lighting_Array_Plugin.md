# **ADR-022: Lighting Array Plugin (8-Light Operator Assist)**

**Status:** Accepted
**Date:** 2026-05-18
**Deciders:** Team
**Domain:** Output / Operator Interface

## Context

The LTV's terrain-vehicle deployment at the Lunar South Pole faces high-contrast
lighting: long shadows, near-horizon sun, and frequent eclipsed regions where
optical sensors lose useful contrast. The vehicle carries an **8-light
auxiliary array** intended to compensate for the worst lighting conditions.
The light array is fixed; only PWM intensity per light is software-controlled.

The perception pipeline already produces tracked hazard bounding boxes
(see ADR-021). A downstream component is needed to translate "what hazards
are in front of us and where is the sun" into per-light PWM values. This
decision needed to be captured because (a) the plugin owns a real-world
output (lights) not just a render, and (b) the solar-state thresholds and
hazard-priority rules are policy decisions, not derivable from the geometry
alone.

## Decision

Implement a standalone plugin at `lighting-array/light_array_plugin.py`
exposing `compute_light_states(bboxes, sun_angle_deg) → dict[str, float]`,
returning PWM values in `[0.0, 1.0]` for the following light IDs:

```
high_spot_l,  high_spot_r
low_spot_l,   low_spot_r
far_flood_l,  far_flood_r
close_flood_l, close_flood_r
```

### Solar state

Sun angle (degrees from local horizon) is bucketed into three solar states:

| Sun angle range | State |
|-----------------|-------|
| `[0, 45)`       | `ECLIPSED` |
| `[45, 135)`     | `SIDE_LIT` |
| `[135, 180]`    | `BACKLIT` |

### Hazard selection (MVP)

- The closest rock (smallest `center[1]`) and the closest crater are each
  selected independently.
- Left/right paired lights always receive the same PWM (no per-side
  steering yet).
- In `ECLIPSED` state, distance dimming is applied as a linear inverse on
  `center[1]`, clamped to `[0.1, 1.0]`. In `SIDE_LIT` / `BACKLIT` the
  values come straight from the execution matrix in
  `compute_light_states()`.
- Zero detected hazards → all lights off.

### Integration

The plugin is invoked by `runners.py` after the hazard tracker and before
the render dict is pushed to `render_queue`. The sun angle is sourced from
`config['lighting']['sun_angle_deg']` (GUI slider). When
`lighting.enabled = false`, the plugin is skipped entirely and the
`light_array_state` key is omitted from the render dict.

The plugin is imported lazily by `runners.py` so projects that do not
deploy the light array do not pay the import cost.

## Alternatives Considered

- **Bake lighting logic into the renderer.** Rejected — lighting is a
  hardware output, not a visualisation concern; coupling them would prevent
  headless deployment.
- **ML-based illumination policy.** Deferred — no labeled training set
  exists, and the MVP rule table is interpretable and debuggable.
- **Per-side steering using azimuth of hazards.** Deferred to a future
  iteration; the current pair-only policy is sufficient for the showcase
  hardware.

## Consequences

### Positive

- Lighting policy is testable in isolation (see
  `spatial-intelligence/testing/test_light_array.py`).
- Plugin is optional; disabling it costs nothing.
- Thresholds and the execution matrix are explicit constants at the top of
  the module — easy to tune without touching the perception pipeline.

### Negative

- Only the closest hazard per polarity is considered; multi-hazard
  prioritisation strategies are out of scope.
- Left/right pairing is symmetric; no support for steering lights toward
  off-axis hazards.

## References

- `lighting-array/light_array_plugin.py` — implementation
- `spatial-intelligence/testing/test_light_array.py` — unit tests
- ADR-021 — upstream hazard pipeline that feeds this plugin
- ADR-020 — sensor mounting (determines hazard ranges seen by this plugin)
