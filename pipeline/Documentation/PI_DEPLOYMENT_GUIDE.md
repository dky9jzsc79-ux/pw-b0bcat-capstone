# Raspberry Pi 5 Deployment Guide

**Purpose**: Complete guide for deploying the PointCloud Hazard Detection Pipeline to Raspberry Pi 5  
**Target Platform**: Raspberry Pi 5 (8GB RAM) running Raspberry Pi OS (64-bit)  
**Python Version**: 3.11.2 (matching Mac development environment)  
**Last Updated**: 2025-11-16

---

## Table of Contents

1. [Hardware Requirements](#hardware-requirements)
2. [Pre-Deployment Checklist](#pre-deployment-checklist)
3. [Initial Pi Setup](#initial-pi-setup)
4. [Dependency Installation](#dependency-installation)
5. [Open3D Installation](#open3d-installation)
6. [Pipeline Deployment](#pipeline-deployment)
7. [Performance Validation](#performance-validation)
8. [Hardware Integration](#hardware-integration)
9. [Troubleshooting](#troubleshooting)
10. [Performance Tuning](#performance-tuning)

---

## Hardware Requirements

### Minimum Specifications

**Raspberry Pi 5 (8GB RAM)**
- **CPU**: ARM Cortex-A76 quad-core @ 2.4GHz
- **RAM**: 8GB LPDDR4X-4267
- **Storage**: 32GB+ microSD card (Class 10/UHS-I) or NVMe SSD (recommended)
- **Power**: Official 27W USB-C power supply (5.1V/5A)
- **Cooling**: Active cooling (heatsink + fan) required for sustained workloads

**PointCloud Input Source** (one of):
- Intel RealSense D435/D455 depth camera (USB 3.0)
- Stereolabs ZED Mini/ZED 2 (USB 3.0)
- Custom LiDAR module (UART/I2C/SPI interface)
- Network-streamed point cloud data

**Display** (optional):
- HDMI monitor for GUI mode (headless mode available)
- SSH access for remote operation

### Recommended Accessories

- **Heat management**: Argon ONE V3 case with active cooling
- **Storage**: NVMe SSD via PCIe HAT for faster I/O
- **Networking**: Gigabit Ethernet (onboard) or USB WiFi dongle
- **UPS**: Battery backup for field deployment

---

## Pre-Deployment Checklist

### Mac Environment (Complete Before Deployment)

✅ **Phase 1-3 Complete**: All pipeline stages validated on Mac  
✅ **Tests Passing**: `validate_pipeline.py` succeeds  
✅ **Continuous Mode Tested**: 4Hz frame rate achievable with test data  
✅ **GUI Tested**: Streaming visualization works without errors  
✅ **Git Clean**: All changes committed, no unstaged modifications  
✅ **Tagged Release**: Version tagged (e.g., `v1.0.0-mac-validated`)

### Files to Deploy

```
pw-b0bcat/
├── pipeline/              # Core pipeline modules
│   ├── __init__.py
│   ├── ground_plane.py
│   ├── hazard_detection.py
│   ├── classification.py
│   ├── rendering.py
│   ├── data_producer.py
│   └── config_loader.py
├── interface/             # GUI components
│   ├── __init__.py
│   ├── integrated_gui.py
│   └── streaming_gui.py
├── main.py               # Pipeline orchestrator
├── Defaults.json         # Factory config (version controlled)
├── golden_test_data.pcd  # Validation dataset
├── requirements.txt      # Python dependencies
└── validate_pipeline.py  # Validation script
```

**Do NOT Deploy**:
- `venv-mac/` - Mac-specific virtual environment
- `__pycache__/` - Python bytecode caches
- `Parameters.json` - Runtime config (regenerated on Pi)
- `.git/` - Optional (can clone directly on Pi instead)

---

## Initial Pi Setup

### 1. Install Raspberry Pi OS

**Download**: Raspberry Pi OS (64-bit) - Bookworm or later  
**Method**: Use Raspberry Pi Imager (recommended)

**Configuration** (during imaging):
- Enable SSH
- Set hostname: `pi-hazard-detection`
- Configure WiFi credentials (if applicable)
- Set username/password: `pi` / `<your_password>`
- Set locale/timezone

**First Boot**:
```bash
# SSH into Pi from Mac
ssh pi@pi-hazard-detection.local

# Update system packages
sudo apt update && sudo apt upgrade -y

# Install essential tools
sudo apt install -y git vim tmux htop
```

### 2. Verify System Resources

```bash
# Check Python version (should be 3.11.x)
python3 --version

# Check available RAM
free -h

# Check storage
df -h

# Check CPU info
lscpu

# Verify 64-bit OS
uname -m  # Should output: aarch64
```

### 3. Configure Performance Settings

```bash
# Maximize CPU performance (disable throttling)
echo "arm_freq=2400" | sudo tee -a /boot/firmware/config.txt
echo "over_voltage=6" | sudo tee -a /boot/firmware/config.txt

# Enable PCIe Gen 3 (if using NVMe SSD)
echo "dtparam=pciex1_gen=3" | sudo tee -a /boot/firmware/config.txt

# Increase GPU memory allocation (for visualization)
echo "gpu_mem=256" | sudo tee -a /boot/firmware/config.txt

# Reboot to apply changes
sudo reboot
```

---

## Dependency Installation

### 1. System Libraries

```bash
# Core build tools
sudo apt install -y build-essential cmake pkg-config

# Python development headers
sudo apt install -y python3-dev python3-pip python3-venv

# NumPy/SciPy dependencies
sudo apt install -y libopenblas-dev liblapack-dev gfortran

# Matplotlib dependencies (for GUI)
sudo apt install -y libfreetype6-dev libpng-dev libjpeg-dev

# Tkinter (for GUI)
sudo apt install -y python3-tk

# Optional: Graphics libraries (for Open3D visualization)
sudo apt install -y libgl1-mesa-dev libglu1-mesa-dev libx11-dev
```

### 2. Python Virtual Environment

```bash
# Create project directory
mkdir -p ~/pw-b0bcat
cd ~/pw-b0bcat

# Create virtual environment (Python 3.11)
python3 -m venv venv-pi

# Activate virtual environment
source venv-pi/bin/activate

# Upgrade pip
pip install --upgrade pip setuptools wheel
```

### 3. Install Python Dependencies

```bash
# Install from requirements.txt
pip install -r requirements.txt

# Key packages (if installing manually):
pip install numpy==1.24.2
pip install scipy==1.10.1
pip install matplotlib==3.7.1
```

**Expected Installation Time**: 10-15 minutes (compiling NumPy/SciPy on ARM)

---

## Open3D Installation

### Option A: Pre-built Wheel (Recommended - Fastest)

```bash
# Check if ARM64 wheel is available for Python 3.11
pip install open3d

# Verify installation
python3 -c "import open3d as o3d; print(o3d.__version__)"
```

**Status**: As of November 2024, Open3D provides pre-built wheels for ARM64 Linux. If installation succeeds, skip to [Pipeline Deployment](#pipeline-deployment).

### Option B: Build from Source (If Wheel Unavailable)

**⚠️ Warning**: Compilation takes 2-4 hours on Raspberry Pi 5.

```bash
# Install build dependencies
sudo apt install -y libeigen3-dev libflann-dev libpng-dev libjpeg-dev

# Clone Open3D repository
cd ~
git clone --depth 1 --branch v0.18.0 https://github.com/isl-org/Open3D.git
cd Open3D

# Create build directory
mkdir build && cd build

# Configure CMake (headless build, no GUI)
cmake -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_SHARED_LIBS=ON \
      -DBUILD_PYTHON_MODULE=ON \
      -DBUILD_CUDA_MODULE=OFF \
      -DBUILD_GUI=OFF \
      -DBUILD_WEBRTC=OFF \
      -DBUILD_EXAMPLES=OFF \
      ..

# Compile (use all 4 cores)
make -j4

# Install Python module
make install-pip-package

# Verify installation
python3 -c "import open3d as o3d; print(o3d.__version__)"
```

**Expected Build Time**: 2-4 hours

### Option C: Headless Open3D (No Visualization)

If GUI is not needed on Pi (Mac handles visualization via SSH X11 forwarding):

```bash
# Build without visualization dependencies
cmake -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_SHARED_LIBS=ON \
      -DBUILD_PYTHON_MODULE=ON \
      -DBUILD_GUI=OFF \
      -DENABLE_HEADLESS_RENDERING=ON \
      ..
```

**Note**: Pipeline stages 1-5 work without visualization. Stage 6 (rendering) generates `render_dict` but GUI display requires X11 forwarding or remote display.

---

## Pipeline Deployment

### 1. Transfer Code from Mac

**Method 1: Git Clone** (recommended)
```bash
cd ~/pw-b0bcat
git clone https://github.com/<your-username>/pw-b0bcat.git .
git checkout v1.0.0-mac-validated
```

**Method 2: rsync** (if not using GitHub)
```bash
# From Mac terminal
rsync -avz --exclude 'venv-mac' --exclude '__pycache__' \
      ~/pw-b0bcat/ pi@pi-hazard-detection.local:~/pw-b0bcat/
```

### 2. Validate Test Data Transfer

```bash
cd ~/pw-b0bcat

# Verify golden test data exists
ls -lh golden_test_data.pcd

# Expected: ~20KB file with 500 points
```

### 3. Run Validation Test

```bash
source venv-pi/bin/activate

# Single-frame validation
python3 validate_pipeline.py

# Expected output: "✓ VALIDATION PASSED"
```

### 4. Test Sequential Pipeline

```bash
# Run basic pipeline
python3 main.py

# Expected: Pipeline processes 500 points, detects hazards
```

### 5. Test Continuous Mode (Headless)

```bash
# Process 10 frames at 4Hz
python3 main.py --continuous --frames 10 --rate 4.0

# Expected: ~2.5s execution, 4Hz average rate
```

---

## Performance Validation

### 1. Benchmark Each Stage

Create `benchmark_pipeline.py`:
```python
import time
import open3d as o3d
from pipeline.config_loader import load_config
from pipeline import ground_plane, hazard_detection, classification, rendering

config = load_config()
pcd = o3d.io.read_point_cloud('golden_test_data.pcd')

# Time each stage
stages = []

t0 = time.time()
ground_PC, pos_PC, neg_PC, plane_eq, warn = ground_plane.segment_and_filter(pcd, config, verbose=False)
stages.append(('Stage 1+2', time.time() - t0))

t0 = time.time()
clusters, noise = hazard_detection.detect_positive_hazards(pos_PC, config, verbose=False)
stages.append(('Stage 3', time.time() - t0))

t0 = time.time()
depth_map, meta = hazard_detection.detect_negative_hazards(ground_PC, neg_PC, plane_eq, config, verbose=False)
stages.append(('Stage 4', time.time() - t0))

t0 = time.time()
bbox, summary = classification.classify_hazards(clusters, depth_map, plane_eq, meta, config, verbose=False)
stages.append(('Stage 5', time.time() - t0))

t0 = time.time()
render_dict = rendering.generate_render_dict(ground_PC, noise, bbox, summary, plane_eq, verbose=False)
stages.append(('Stage 6', time.time() - t0))

# Print results
total = sum(t for _, t in stages)
print("\n=== Stage Timing (ms) ===")
for stage, t in stages:
    print(f"{stage}: {t*1000:.1f}ms ({t/total*100:.1f}%)")
print(f"Total: {total*1000:.1f}ms ({1/total:.1f} Hz)")
```

**Expected Performance Targets** (Pi 5):
```
Stage 1+2: 30-50ms (ground plane + filtering)
Stage 3:   20-40ms (DBSCAN clustering)
Stage 4:   60-100ms (depth map generation) ← Bottleneck
Stage 5:   10-20ms (classification)
Stage 6:   5-10ms (render dict assembly)
Total:     125-220ms (4.5-8 Hz)
```

**Target**: ≤250ms per frame (4Hz minimum)

### 2. Continuous Performance Test

```bash
# Run 100 frames to check sustained performance
python3 main.py --continuous --frames 100 --rate 4.0

# Monitor CPU/memory during execution
htop  # In separate SSH session
```

**Metrics to Track**:
- Average frame rate: ≥4.0 Hz
- CPU usage: <80% sustained
- Memory usage: <4GB
- Temperature: <75°C (with active cooling)

---

## Hardware Integration

### Connecting PointCloud Input Source

**Example: Intel RealSense D435**

1. **Install RealSense SDK**:
```bash
sudo apt install -y librealsense2-dev librealsense2-utils
pip install pyrealsense2
```

2. **Create Hardware Input Module** (`pipeline/realsense_producer.py`):
```python
import pyrealsense2 as rs
import numpy as np
import open3d as o3d

class RealSenseProducer:
    def __init__(self, width=640, height=480, fps=30):
        self.pipeline = rs.pipeline()
        config = rs.config()
        config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.pipeline.start(config)
    
    def get_frame(self):
        frames = self.pipeline.wait_for_frames()
        depth_frame = frames.get_depth_frame()
        
        # Convert to Open3D PointCloud
        pc = rs.pointcloud()
        points = pc.calculate(depth_frame)
        
        vertices = np.asanyarray(points.get_vertices())
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(vertices.view(np.float32).reshape(-1, 3))
        
        return pcd
    
    def stop(self):
        self.pipeline.stop()
```

3. **Update `main.py`** to use hardware input:
```python
# Add command-line argument
parser.add_argument('--hardware', action='store_true', help='Use hardware input')

# In main():
if args.hardware:
    from pipeline.realsense_producer import RealSenseProducer
    producer = RealSenseProducer()
    # Replace test data with live frames
```

---

## Troubleshooting

### Issue: "Import 'open3d' could not be resolved"

**Solution**:
```bash
# Verify Open3D installation
python3 -c "import open3d; print(open3d.__version__)"

# If fails, reinstall
pip uninstall open3d
pip install open3d --no-cache-dir
```

### Issue: Pipeline runs <4Hz on Pi

**Diagnosis**:
```bash
# Check CPU frequency (should be 2400 MHz)
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq

# Check for thermal throttling
vcgencmd get_throttled
# Output should be: throttled=0x0
```

**Solutions**:
1. **Enable active cooling**: Ensure fan is running
2. **Reduce voxel resolution**: Increase `voxel_size` in `Defaults.json` (4cm → 6cm)
3. **Decrease DBSCAN iterations**: Lower `ransac.num_iterations` (1000 → 500)
4. **Disable verbose output**: Set `verbose=False` in all pipeline calls

### Issue: GUI does not display on Pi

**Solution 1: SSH X11 Forwarding**
```bash
# From Mac, SSH with X11 forwarding
ssh -X pi@pi-hazard-detection.local

# Run GUI mode
python3 main.py --continuous-gui
```

**Solution 2: Headless Operation**
```bash
# Run pipeline without GUI
python3 main.py --continuous --frames 100

# Visualize results on Mac via rsync
rsync pi@pi-hazard-detection.local:~/pw-b0bcat/results/*.pcd ~/Desktop/
```

### Issue: Out of Memory Errors

**Solutions**:
1. **Increase swap space**:
```bash
sudo dphys-swapfile swapoff
sudo sed -i 's/CONF_SWAPSIZE=100/CONF_SWAPSIZE=2048/' /etc/dphys-swapfile
sudo dphys-swapfile setup
sudo dphys-swapfile swapon
```

2. **Downsample input point clouds**: Reduce resolution from hardware source

3. **Process fewer frames concurrently**: Reduce queue size in `data_producer.py`

---

## Performance Tuning

### 1. Optimize RANSAC Parameters

Test different configurations in `Defaults.json`:

```json
{
  "ransac": {
    "distance_threshold": 0.01,     // Increase for faster, less accurate
    "ransac_n": 3,                  // Keep at 3 (minimum for plane)
    "num_iterations": 500           // Decrease for speed (was 1000)
  }
}
```

### 2. Optimize DBSCAN Parameters

```json
{
  "dbscan": {
    "eps": 0.05,                    // Increase to merge more clusters
    "min_points": 5                 // Increase to filter small clusters
  }
}
```

### 3. Voxel Downsampling

Add explicit downsampling in `ground_plane.py`:

```python
# After loading pcd_frame, downsample
pcd_frame = pcd_frame.voxel_down_sample(voxel_size=0.02)  # 2cm voxels
```

### 4. Parallel Execution (Phase 3 Feature)

Enable parallel Stages 3 & 4:

```bash
# Parallel mode (default in Phase 3)
python3 main.py --continuous --frames 100 --rate 4.0
```

**Expected Speedup**: 15-25% improvement over sequential mode

---

## Production Deployment Checklist

### Pre-Deployment
- [ ] All Mac tests passing (validate_pipeline.py)
- [ ] Continuous mode runs at 4Hz for 100+ frames on Mac
- [ ] GUI tested and functional on Mac
- [ ] Git repository clean (no uncommitted changes)
- [ ] Release tagged (e.g., v1.0.0-mac-validated)
- [ ] Pi hardware prepared (OS installed, cooling verified)

### Deployment
- [ ] Code transferred to Pi (git clone or rsync)
- [ ] Virtual environment created (venv-pi)
- [ ] Dependencies installed (requirements.txt)
- [ ] Open3D installed and verified
- [ ] Validation test passed (validate_pipeline.py)
- [ ] Sequential pipeline tested (main.py)
- [ ] Continuous mode tested (10 frames at 4Hz)
- [ ] Performance benchmarked (≤250ms per frame)

### Hardware Integration
- [ ] PointCloud source connected (camera/LiDAR)
- [ ] Hardware input module implemented
- [ ] Live data tested with pipeline
- [ ] End-to-end latency measured (<250ms)
- [ ] Error handling tested (missing frames, disconnects)

### Production Validation
- [ ] 1-hour continuous run completed successfully
- [ ] No memory leaks observed (constant RAM usage)
- [ ] Thermal performance acceptable (<75°C sustained)
- [ ] Hazard detection accuracy validated with known test cases
- [ ] Operator interface tested (GUI or headless)

### Monitoring & Maintenance
- [ ] Logging configured (pipeline events, errors)
- [ ] Watchdog service configured (auto-restart on crash)
- [ ] Remote access verified (SSH, VNC if needed)
- [ ] Backup/restore procedure documented
- [ ] Rollback plan prepared (previous version available)

---

## Post-Deployment

### System Monitoring

Create systemd service for automatic startup:

**`/etc/systemd/system/hazard-detection.service`**:
```ini
[Unit]
Description=PointCloud Hazard Detection Pipeline
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/pw-b0bcat
ExecStart=/home/pi/pw-b0bcat/venv-pi/bin/python3 main.py --continuous --infinite --rate 4.0
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable service:
```bash
sudo systemctl enable hazard-detection.service
sudo systemctl start hazard-detection.service
sudo systemctl status hazard-detection.service
```

### Performance Logging

Add to `main.py`:
```python
import logging

logging.basicConfig(
    filename='/home/pi/pw-b0bcat/pipeline.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
```

### Remote Monitoring

```bash
# Check pipeline status
ssh pi@pi-hazard-detection.local "tail -f ~/pw-b0bcat/pipeline.log"

# Check system resources
ssh pi@pi-hazard-detection.local "htop"
```

---

## Known Limitations

1. **Open3D Visualization**: Full GUI requires X11 display or X11 forwarding
   - **Workaround**: Run headless, visualize results on Mac via rsync

2. **ARM64 Compilation**: Some dependencies may require source builds
   - **Impact**: Initial setup time 2-4 hours for Open3D compilation

3. **Performance Variability**: RANSAC non-deterministic (inlier ratio varies)
   - **Impact**: Ground plane reliability threshold may need tuning (0.65 → 0.60)

4. **Memory Constraints**: Large point clouds (>100k points) may require downsampling
   - **Recommendation**: Downsample to 10k-20k points for 4Hz operation

5. **Thermal Throttling**: Extended operation at high CPU usage may throttle CPU
   - **Requirement**: Active cooling (fan + heatsink) mandatory

---

## Support & Contact

**Documentation**: See `pipeline/Documentation/` for additional guides  
**Issues**: Track deployment issues in `IMPLEMENTATION_LOG.md`  
**Performance Data**: Benchmark results in `ALGORITHM_COMPLEXITY_ANALYSIS.md`

**Next Steps After Deployment**:
- Monitor performance for 24-48 hours
- Tune parameters based on real-world data
- Implement hardware-specific optimizations
- Add production logging and monitoring dashboards
