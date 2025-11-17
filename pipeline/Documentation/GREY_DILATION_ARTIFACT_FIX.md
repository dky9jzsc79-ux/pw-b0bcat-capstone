# Fixing Depth Map Grid Artifacts in Stage 4

## Problem Description

Visual artifacts were identified in the "Stage 4: Negative Hazard Detection" depth map visualization in `pipeline-test.ipynb`. The depth map shows a grid pattern with alternating high and low depth values across the entire map, not just in the crater region.

## Initial Investigation

**Initial Hypothesis 1:** The `voxel_down_sample` operation was causing misalignment issues.
- **Status:** Fixed, but artifacts remained
- **Result:** Removing voxel_down_sample was correct (it was redundant), but did not solve the visualization artifacts

**Initial Hypothesis 2:** The `grey_dilation` operation using a square structuring element caused non-isotropic propagation.
- **Status:** Tested with circular structuring element
- **Result:** No improvement - this was not the root cause

## Root Cause Analysis

After systematic investigation, the **actual root cause** was identified:

### The 268 NaN Cells Are EXPECTED
- Test data: 468 ground points quantized to 22×22 grid (484 cells)
- Result: ~222 filled cells, ~262 empty cells
- **This is correct behavior**: Multiple points map to same (x,y) grid position during quantization
- The empty cells represent legitimate gaps where no ground measurements exist

### The Real Problem: Grey Dilation with -999.0 Placeholder

In **Step 3**, the code replaces NaN values with -999.0 before grey_dilation:

```python
height_map_for_dilation = height_map_2d.copy()
height_map_for_dilation[np.isnan(height_map_for_dilation)] = -999.0
baseline_map_2d = grey_dilation(height_map_for_dilation, size=(window_size_voxels, window_size_voxels))
```

**Why this causes artifacts:**
1. Grey dilation takes the **maximum** value in each window
2. Cells far from real measurements (>1m away) stay at -999.0 after dilation
3. Cells near measurements get dilated ground values (~0m)
4. This creates a boundary region with mixed values
5. In **Step 5**, depth inference uses: `baseline_map[nan] - (0.04 + 0.01)`
6. Where baseline is -999.0, inferred height becomes -999.05m
7. Later depth calculation: `depth = baseline - height` produces bizarre values
8. The grid pattern emerges from the 1m dilation window creating sharp boundaries

## Solution

Replace the -999.0 placeholder with **ground plane estimates** from the RANSAC plane equation. This ensures all cells have realistic ground-level values before dilation.

### Implementation

**Replace Step 3 with:**

```python
# Step 3: Generate Baseline Map (with grey_dilation)
print("\n3. Generating baseline map via grey_dilation...")
window_size_m = 1.0
window_size_voxels = int(window_size_m / voxel_size)

print(f"   Window size: {window_size_m}m = {window_size_voxels} voxels")

# Instead of -999.0, use plane equation to estimate ground level for NaN cells
height_map_for_dilation = height_map_2d.copy()

# Fill NaN cells with plane-based ground estimates
nan_mask_for_filling = np.isnan(height_map_for_dilation)
if np.sum(nan_mask_for_filling) > 0:
    # Get grid cell world coordinates
    yi_nan, xi_nan = np.where(nan_mask_for_filling)
    world_x_nan = min_bound[0] + xi_nan * voxel_size
    world_y_nan = min_bound[1] + yi_nan * voxel_size
    
    # Calculate expected z from plane equation: ax + by + cz + d = 0, solve for z
    a, b, c, d = plane_equation
    if c != 0:
        expected_z = -(a * world_x_nan + b * world_y_nan + d) / c
        height_map_for_dilation[nan_mask_for_filling] = expected_z
        print(f"   Filled {np.sum(nan_mask_for_filling)} NaN cells with plane estimates")

# Apply grey_dilation (now with realistic ground estimates instead of -999.0)
baseline_map_2d = grey_dilation(height_map_for_dilation, size=(window_size_voxels, window_size_voxels))

# Restore NaN for empty cells (for tracking purposes in next steps)
baseline_map_2d_with_holes = baseline_map_2d.copy()
baseline_map_2d_with_holes[np.isnan(height_map_2d)] = np.nan
```

### Expected Results After Fix

- **Height map**: Shows measured ground points + partial crater measurements
- **Baseline map**: Smooth, realistic ground level across entire grid (no -999.0 values)
- **Depth map**: Realistic depth calculations everywhere, crater clearly visible without grid artifacts
- All depth values will be physically plausible (0-0.1m range, not mixed with -999m values)