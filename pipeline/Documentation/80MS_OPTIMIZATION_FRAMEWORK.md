# 80ms Performance Budget - Optimization Framework

## Executive Summary

**Target**: Reduce pipeline execution from 250ms (4Hz) to **80ms (12.5Hz)** - requiring **3.125x speedup**.

This document outlines the measurement framework and expected optimization strategies to meet the 80ms budget constraint.

## Budget Allocation (80ms Total)

Based on algorithmic complexity analysis:

| Stage | Budget (ms) | % of Total | Complexity | Rationale |
|-------|-------------|------------|------------|-----------|
| Stage 1: Ground Plane (RANSAC) | 15.0 | 18.8% | O(n×iterations) | Most critical, iterative algorithm |
| Stage 2: Pre-filter | 2.0 | 2.5% | O(n) | Simple distance calculations |
| Stage 3: Positive Hazards (DBSCAN) | 12.0 | 15.0% | O(n log n) | Spatial neighbor search |
| Stage 4: Negative Hazards (Depth Map) | 38.0 | 47.5% | O(grid²) | Grey dilation is expensive |
| Stage 5: Classification | 8.0 | 10.0% | O(clusters) | Geometry calculations |
| Overhead (Python, data copies) | 5.0 | 6.2% | - | System overhead |
| **TOTAL** | **80.0** | **100%** | - | - |

### Key Observations:
- **Stage 4 (Depth Map)** gets largest budget due to O(grid²) complexity from `grey_dilation`
- **Stage 1 (RANSAC)** is second priority - iterations scale linearly
- **Stages 2, 3, 5** have smaller budgets due to lower complexity

## Measurement Framework

The updated `pipeline-test-performance.ipynb` now includes:

### 1. Statistical Testing
- **10 iterations** per test for mean, std dev, min, max timing
- Confidence intervals for performance reliability
- Outlier detection

### 2. Budget Tracking
- Real-time comparison: actual vs budget per stage
- Over/under budget flagging with ✓/❌ indicators
- Percentage utilization tracking

### 3. Optimization Testing
Four comprehensive optimization experiments:

#### Experiment 1: RANSAC Iteration Reduction
Tests: 1000, 500, 250, 100, 50 iterations
- **Measures**: Time vs inlier ratio tradeoff
- **Goal**: Find minimum iterations maintaining ≥75% inlier ratio
- **Expected**: ~50 iterations may suffice (20x reduction possible)

#### Experiment 2: Depth Map Voxel Size Increase
Tests: 0.04m, 0.06m, 0.08m, 0.10m, 0.12m voxels
- **Measures**: Time vs grid size vs crater detection quality
- **Goal**: Largest voxel maintaining crater detection (>0.06m depth)
- **Impact**: O(grid²) means 2x voxel = 4x speedup

#### Experiment 3: Input Point Cloud Downsampling
Tests: No downsample, 6cm, 8cm, 10cm, 12cm voxels
- **Measures**: Full pipeline time vs point count vs detection quality
- **Goal**: Find optimal downsample maintaining hazard detection
- **Impact**: Affects ALL stages proportionally

#### Experiment 4: Combined Strategy Analysis
Tests 4 strategy combinations:
- **Conservative**: 500 RANSAC iter + 0.06m depth voxel
- **Moderate**: 6cm input downsample + 250 RANSAC + 0.08m depth voxel
- **Aggressive**: 8cm input + 100 RANSAC + 0.10m depth voxel
- **Maximum**: 10cm input + 50 RANSAC + 0.12m depth voxel

Measures complete pipeline performance with quality verification.

## Expected Optimization Changes

### Baseline Performance (Estimated)
Based on 250ms target with 492 points:

| Stage | Est. Current (ms) | Budget (ms) | Speedup Needed |
|-------|-------------------|-------------|----------------|
| Stage 1 | ~50 | 15 | 3.3x |
| Stage 2 | ~3 | 2 | 1.5x |
| Stage 3 | ~20 | 12 | 1.7x |
| Stage 4 | ~140 | 38 | 3.7x |
| Stage 5 | ~15 | 8 | 1.9x |
| Overhead | ~22 | 5 | 4.4x |
| **Total** | ~250 | 80 | **3.1x** |

### Primary Optimization Strategies

#### 1. Stage 4 Optimization (CRITICAL - 3.7x needed)
**Current**: ~140ms @ 0.04m voxels → 22×22 grid = 484 cells

**Option A: Voxel Size Increase**
- 0.08m voxels → 11×11 grid = 121 cells
- Grid reduction: 4x fewer cells
- Expected speedup: 3-4x (grey_dilation is O(grid²))
- **Predicted time**: 35-47ms ✓ Within budget

**Option B: Alternative Algorithm**
- Replace `grey_dilation` with faster baseline estimation
- E.g., morphological erosion or local max pooling
- Potential speedup: 2-5x
- Requires validation testing

**Recommendation**: Start with Option A (0.08m voxels)

#### 2. Stage 1 Optimization (CRITICAL - 3.3x needed)
**Current**: ~50ms @ 1000 iterations

**RANSAC Iteration Reduction**:
- 1000 → 100 iterations = 10x reduction
- Expected speedup: ~8-10x (some per-iteration overhead)
- Inlier ratio validation required (must maintain ≥75%)
- **Predicted time**: 5-8ms ✓ Within budget

**Alternative**: Early termination when inlier ratio > 90%

**Recommendation**: Test 100 iterations first, increase if quality degrades

#### 3. Input Downsampling (GLOBAL - affects all stages)
**Current**: 492 points (0.84m × 0.84m @ 4cm grid)

**8cm Input Voxel Downsampling**:
- Points: 492 → ~250 (50% reduction)
- Stage 1 speedup: 2x
- Stage 3 speedup: 2x
- Stage 4 *already* using 8cm voxels (no additional benefit)
- Combined with Stage 1/4 changes: **Total ~5-6x speedup**

**Tradeoff**: May miss small hazards <8cm
- Acceptable per spec: minimum hazard is 10cm rocks

**Recommendation**: Apply 8cm input downsampling

#### 4. Stage 3 Optimization (1.7x needed)
**Current**: ~20ms

**DBSCAN Parameter Tuning**:
- Current: eps=0.05m (5cm), min_points=3
- Larger eps → fewer neighbor checks
- Test: eps=0.08m (matches input downsample)
- Expected speedup: 1.5-2x
- **Predicted time**: 10-13ms ✓ Within budget

#### 5. Stage 5 Optimization (1.9x needed)
**Current**: ~15ms

**Bounding Box Calculation Optimization**:
- Use pre-computed min/max instead of `get_axis_aligned_bounding_box()`
- Cache plane normal calculation
- Expected speedup: 2x
- **Predicted time**: 7-8ms ✓ Within budget

### Combined Strategy: "Moderate" Profile

**Parameter Changes**:
```json
{
  "input_preprocessing": {
    "downsample_voxel": 0.08  // NEW: 8cm input downsampling
  },
  "ransac": {
    "num_iterations": 100  // CHANGE: 1000 → 100
  },
  "dbscan": {
    "eps": 0.08  // CHANGE: 0.05 → 0.08 (match input voxel)
  },
  "thresholds": {
    "voxel_size": 0.08  // CHANGE: 0.04 → 0.08 (match input voxel)
  }
}
```

**Expected Performance**:
- Stage 1: 50ms → 8ms (6.3x speedup)
- Stage 2: 3ms → 2ms (1.5x speedup)
- Stage 3: 20ms → 11ms (1.8x speedup)
- Stage 4: 140ms → 35ms (4.0x speedup)
- Stage 5: 15ms → 8ms (1.9x speedup)
- Overhead: 22ms → 5ms (optimization + smaller data)
- **Total: 250ms → 69ms** ✓ **Within 80ms budget (13.8% margin)**

**Quality Impact**:
- Ground plane detection: MAINTAINED (RANSAC still reliable at 100 iter)
- Rock detection: MAINTAINED (8cm matches minimum hazard size)
- Crater detection: MAINTAINED (8cm resolution sufficient for 20cm+ craters)
- Spatial resolution: Reduced from 4cm → 8cm (acceptable per spec)

## Measurement Procedure

### Step 1: Generate Unit Test Data
```bash
cd /Users/msmith/pw-b0bcat/pipeline
source ../venv-mac/bin/activate
python generate_unit_test_data.py
```

This creates 15 test PCD files in `pipeline/test-data/` matching the specifications in `unit_tests.md`:
- Functional tests (8.2.1.1-8.2.1.4, 8.2.2.1-8.2.2.4, 8.2.3.1-8.2.3.4)
- **Performance tests** (8.2.1.5, 8.2.2.5, 8.2.3.5) for 80ms budget analysis

### Step 2: Run Unit Tests with Timing
```bash
cd /Users/msmith/pw-b0bcat/pipeline
source ../venv-mac/bin/activate
python run_unit_tests.py
```

This executes all tests from `unit_tests.md` with:
- 10-iteration statistical timing for performance tests
- Pass/fail validation against expected results
- Budget tracking (actual vs 80ms allocation)
- Detailed performance analysis report

### Step 3: Analyze Performance Results
Review the "80ms BUDGET ANALYSIS" section showing:
- **Stage 1+2 timing**: Actual vs 17ms budget
- **Stage 3+4 timing**: Actual vs 50ms budget  
- **Stage 5+6 timing**: Actual vs 13ms budget
- **Total pipeline estimate**: Sum vs 80ms target
- **Speedup requirements**: Per-stage optimization needs

### Step 4: Run Optimization Experiments (Optional)
For detailed optimization analysis, use `pipeline-test-performance.ipynb`:
```bash
# Open pipeline-test-performance.ipynb in VS Code
# Execute optimization experiment cells (1-4)
```

This provides:
- RANSAC iteration sensitivity analysis
- Voxel size impact measurements
- Input downsampling tradeoff studies
- Combined strategy performance predictions

### Step 5: Implement Changes
- Update `Defaults.json` with selected parameters
- Add input downsampling to `pipeline/manager.py` if needed
- Re-run `python run_unit_tests.py` to validate improvements
- Update `unit_tests.md` "Actual Result" column with measured values

## Risk Mitigation

### If Optimizations Insufficient:

**Tier 1: Algorithmic Alternatives**
- Replace `grey_dilation` with custom fast baseline estimation
- Implement approximate nearest neighbor for DBSCAN
- Use adaptive RANSAC (terminate early when confident)

**Tier 2: Implementation Optimizations**
- Numba JIT compilation for hot loops
- Cython for critical sections (depth map generation)
- Vectorize remaining Python loops

**Tier 3: Architectural Changes**
- Reduce detection range (30m → 20m) to limit input points
- Skip Stage 4 on every other frame (alternate positive/negative)
- Implement progressive refinement (coarse-to-fine)

**Tier 4: Hardware Solutions**
- GPU acceleration for RANSAC and depth map
- Dedicated FPGA for point cloud processing
- Upgrade to higher-performance compute module

## Success Criteria

✓ **Performance**: Mean total time ≤ 80ms over 10 iterations
✓ **Quality**: Ground plane inlier ratio ≥ 75%
✓ **Detection**: Test rock cluster detected
✓ **Detection**: Test crater detected (depth > 0.06m)
✓ **Consistency**: Std deviation < 10% of mean
✓ **Margin**: At least 10% safety margin (≤72ms target)

## Next Steps

1. ✓ Framework created in `pipeline-test-performance.ipynb`
2. → **Run notebook to collect baseline measurements**
3. → Analyze optimization test results
4. → Document exact measured values
5. → Update configuration files with selected parameters
6. → Validate on full test suite
7. → Update unit tests in `unit_tests.md` with new timing targets

---

**Document Status**: Framework Complete - Awaiting Measurements
**Last Updated**: 2025-11-28
**Author**: GitHub Copilot
