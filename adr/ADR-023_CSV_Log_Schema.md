# **ADR-023: CSV Log Schema for Live Capture and Replay**

**Status:** Accepted
**Date:** 2026-05-18
**Deciders:** Team
**Domain:** Data Link / Tooling

## Context

Live radar runs need a durable on-disk format so a session can be replayed
offline without the physical sensor connected. Replay is critical for
regression testing, tuning DBSCAN / baseline parameters against repeatable
data, and demoing the pipeline when hardware is unavailable.

The producer side (`data-link/read_tlv_terminal.py`'s `logToCsv()`) and the
replay side (`data-link/csv_frame_producer.py`'s `CsvFrameProducer`) must
agree on a stable column schema. Without an explicit decision, ad-hoc
schema drift would silently break replay of older logs.

## Decision

Adopt a single CSV schema, written one row per detected object and grouped
into frames by the `Timestamp` column:

```
Timestamp, Frame, ObjIdx, X(m), Y(m), Z(m), V(m/s),
Range(m), Azimuth(deg), Elevation(deg), SNR, Noise
```

Conventions:

- **One row = one detected object.** A "frame" is the set of rows sharing a
  `Timestamp` value. The replay producer reconstructs a single Open3D
  `PointCloud` per unique timestamp.
- **`Timestamp`** is the wall-clock time the frame was parsed off the UART
  (string, monotonically non-decreasing within a file).
- **`Frame`** is the radar's own frame counter; included for diagnostics
  but not used by the replay producer for grouping.
- **`X(m) / Y(m) / Z(m)`** are in radar-native coordinates (the coordinate
  transform from ADR-020 is applied downstream of `CsvFrameProducer`, not
  baked into the file).
- **`V`, `Range`, `Azimuth`, `Elevation`** are radar-derived scalars; only
  X/Y/Z is consumed by the current pipeline, but the remainder is retained
  so future consumers can use velocity or polar data without re-capturing.
- **`SNR`, `Noise`** come from TLV type 7. They are written when present
  and left empty otherwise. See ADR-019 for how SNR can be packed into
  Open3D RGB metadata downstream.

## Alternatives Considered

- **One row = one frame (with packed point arrays).** Rejected — column
  count would be variable and unreadable by standard CSV tooling.
- **Binary log format (e.g., raw TLV dump).** Rejected — opaque, requires
  the parser to inspect; CSV is greppable and diffable.
- **Parquet / Arrow.** Deferred — adds a dependency for marginal benefit
  at current volumes; revisit if logs exceed ~100 MB / session.
- **Drop SNR/Noise columns (per ADR-017).** Reversed by ADR-019; the
  columns are kept but are allowed to be empty.

## Consequences

### Positive

- One file replays cleanly through `CsvFrameProducer` without sidecar
  metadata.
- Human-readable; trivial to inspect with `head`, `awk`, or a spreadsheet.
- Backward compatible with empty SNR/Noise columns from cfg profiles that
  do not emit TLV7.

### Negative

- Row-per-object overhead — large captures grow quickly (manageable at
  current 4–12 Hz frame rates).
- No schema version column; future schema changes will need either a
  version header or a new filename convention to remain replay-compatible.
- Timestamps are wall-clock strings, not durations relative to capture
  start; replay timing recomputes deltas at load time.

## References

- `data-link/read_tlv_terminal.py` — writer (`logToCsv()`)
- `data-link/csv_frame_producer.py` — reader (`CsvFrameProducer`)
- `data-link/test_csv_logging.py` — round-trip tests
- ADR-016 — DataLink / Spatial-Intelligence merge (defined the producer
  contract this format feeds)
- ADR-017 — TLV7 removal (reversed by ADR-019; schema retains columns)
- ADR-019 — RGB metadata encoding for velocity/SNR downstream
