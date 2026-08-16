# ADR-017: Remove TLV Type 7 (SNR/Noise) Parsing

**Status:** Superseded by [ADR-019](ADR-019_PointCloud_RGB_Metadata_for_Velocity_SNR.md) (2026-05-18)
**Date:** 2026-02-18  
**Deciders:** Radar Development Team

> **Note:** TLV type 7 parsing was restored by ADR-019, which uses the SNR field as metadata packed into the Open3D PointCloud RGB channels. `parser_mmw_demo.py` currently parses TLV7 when present; `read_tlv_terminal.py` retains SNR/Noise in CSV logs and exposes `pack_velocity_snr_as_rgb()`. The removal described below is no longer in effect.

## Context

The DSP configuration file (DSP_cfg/) was updated to no longer produce TLV type 7 packets from the IWR6843 radar sensor. TLV type 7 previously contained Signal-to-Noise Ratio (SNR) and Noise measurements for each detected object.

With the cfg change, the radar output no longer includes these TLV type 7 packets, making the existing parsing code for SNR and Noise data obsolete and potentially error-prone if executed with `debug=True`.

## Decision

We have decided to **completely remove SNR/Noise parsing logic** from both the parser layer and application layer, including:

1. **parser_mmw_demo.py**
   - Remove the TLV type 7 parsing block (lines ~267-299)
   - Remove dead `detectedSNR_array` and `detectedNoise_array` initializations
   - Fix debug print statements to no longer reference SNR/Noise arrays
   - Update return tuple to exclude SNR/Noise arrays

2. **read_tlv_terminal.py**
   - Remove SNR/Noise from CSV header row
   - Update `logToCsv()` function signature and implementation
   - Remove SNR/Noise from frame object dictionary
   - Remove SNR/Noise from terminal output display
   - Update `parser_one_mmw_demo_output_packet()` unpacking to exclude SNR/Noise

## Rationale

1. **No Dead Code:** The cfg file no longer produces TLV type 7, so parsing this data is unnecessary and confusing.
2. **Avoid Runtime Errors:** With SNR/Noise arrays not being populated, attempting to access them in debug mode would trigger `IndexError: list index out of range`.
3. **Cleaner API:** By removing these fields from the parser return value and frame objects, we reduce cognitive load and make the intent clearer: we only care about position, velocity, and range data.
4. **Simpler CSV Logs:** CSV output files are now leaner and focused on the data actually being collected.
5. **Code Maintainability:** Less code to maintain means fewer potential bugs and easier onboarding for future developers.

## Consequences

### Benefits
- **Safety:** Eliminates runtime errors from attempting to access empty SNR/Noise arrays.
- **Clarity:** The code now accurately reflects what data is actually being collected and processed.
- **Reduced Noise:** CSV logs no longer contain empty or unused SNR/Noise columns.

### Drawbacks
- **Backward Compatibility:** Any downstream systems or scripts expecting SNR/Noise values will need to be updated.
- **Data Loss:** If SNR/Noise data is ever needed in the future, the cfg file would need to be reconfigured and the parsing code would need to be re-implemented.

## Implementation Details

### Files Modified
- `data-link/parser_mmw_demo.py`
- `data-link/read_tlv_terminal.py`

### Breaking Changes
- `parser_one_mmw_demo_output_packet()` now returns 13 values instead of 15
- `logToCsv()` function signature changed from 10 parameters to 8
- Frame object dictionary no longer contains "snr" and "noise" keys
- CSV header row shortened by 2 columns

### Testing Recommendations
- Test with debug mode enabled to ensure no `IndexError` in print statements
- Verify CSV output contains correct headers and data
- Verify terminal output formatting remains clean without SNR/Noise columns
- Test streaming and parsing with live radar data

## Related ADRs
- ADR-002: Open3D Library Selection
- ADR-016: DataLink/SpatialIntelligence Merge
