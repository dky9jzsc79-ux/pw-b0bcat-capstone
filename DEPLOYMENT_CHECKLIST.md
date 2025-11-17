# Pre-Deployment Checklist for Raspberry Pi 5

**Project**: PointCloud Hazard Detection Pipeline  
**Version**: 1.0.0-mac-validated  
**Target Platform**: Raspberry Pi 5 (8GB)  
**Deployment Date**: _______________  
**Deployed By**: _______________

---

## Phase 1: Mac Environment Validation

### Code Freeze Verification

- [ ] All Phase 1-3 development complete
- [ ] All git changes committed (`git status` shows clean working tree)
- [ ] No uncommitted changes in any pipeline files
- [ ] No uncommitted changes in interface files
- [ ] All test files passing
- [ ] `__pycache__/` directories excluded from version control
- [ ] `venv-mac/` excluded from version control
- [ ] `Parameters.json` excluded from git (in `.gitignore`)

**Git Status Check**:
```bash
cd ~/pw-b0bcat
git status
# Expected: "nothing to commit, working tree clean"
```

### Pipeline Testing

#### Basic Sequential Pipeline
- [ ] `python main.py` executes without errors
- [ ] Output shows: "✓ Pipeline execution successful!"
- [ ] Detects expected hazards from `golden_test_data.pcd`
- [ ] No Python exceptions or warnings (except RANSAC reliability if applicable)
- [ ] Execution time <5 seconds for 500-point test dataset

**Test Command**:
```bash
python main.py
# Expected: 4-6 hazards detected, no errors
```

#### Validation Script
- [ ] `python validate_pipeline.py` passes all checks
- [ ] Output shows: "✓ VALIDATION PASSED"
- [ ] All stages execute successfully (1-6)
- [ ] Data types validated (NumPy arrays, Python primitives)
- [ ] Bounding box structure validated
- [ ] No import errors

**Test Command**:
```bash
python validate_pipeline.py
# Expected: "✓ VALIDATION PASSED" at end
```

#### Continuous Mode Testing
- [ ] Continuous mode runs for 10 frames at 4Hz
- [ ] Average frame rate ≥ 3.8 Hz (Mac baseline)
- [ ] No memory leaks (RAM stable across 100 frames)
- [ ] Graceful shutdown with Ctrl+C
- [ ] Queue size stays reasonable (<10 frames)

**Test Commands**:
```bash
# Short test (10 frames)
python main.py --continuous --frames 10 --rate 4.0
# Expected: ~2.5s duration, 4.0 Hz average

# Extended test (100 frames)
python main.py --continuous --frames 100 --rate 4.0
# Expected: ~25s duration, no crashes
```

#### GUI Testing
- [ ] Integrated GUI launches without errors
- [ ] Parameter sliders update `Parameters.json`
- [ ] 3D visualization displays correctly
- [ ] Pause/Resume/Stop controls work
- [ ] Real-time FPS counter accurate
- [ ] GUI closes cleanly without hanging

**Test Commands**:
```bash
# Basic GUI test
python main.py --visualize

# Streaming GUI test (10 frames)
python main.py --continuous-gui --frames 10 --rate 4.0
# Expected: Live visualization updates, clean shutdown
```

### Configuration Management

- [ ] `Defaults.json` exists and is valid JSON
- [ ] `Parameters.json` auto-generated from `Defaults.json` if missing
- [ ] Parameters.json updates reflect in pipeline behavior
- [ ] RANSAC threshold reasonable (0.0001 - 0.01m)
- [ ] DBSCAN parameters reasonable (eps: 0.02-0.05m, min_points: 3-5)
- [ ] Depth threshold set (default: 0.04m)

**Validation**:
```bash
python -m json.tool Defaults.json > /dev/null && echo "✓ Valid JSON"
python -m json.tool Parameters.json > /dev/null && echo "✓ Valid JSON"
```

### Test Data Availability

- [ ] `golden_test_data.pcd` exists (500 points, ~20KB)
- [ ] Test data loads without errors
- [ ] Test data representative of production scenarios
- [ ] Alternative test datasets prepared (optional)

**Check**:
```bash
ls -lh golden_test_data.pcd
# Expected: ~20KB file
```

---

## Phase 2: Git Repository Preparation

### Version Tagging

- [ ] All changes committed to `main` branch
- [ ] Create annotated git tag: `v1.0.0-mac-validated`
- [ ] Tag message includes Phase 1-3 summary
- [ ] Tag pushed to remote repository (if using GitHub)

**Commands**:
```bash
# Create annotated tag
git tag -a v1.0.0-mac-validated -m "Mac-validated release: Phases 1-3 complete"

# Verify tag
git tag -l -n9 v1.0.0-mac-validated

# Push tag to remote (if applicable)
git push origin v1.0.0-mac-validated
```

### Documentation Completeness

- [ ] `README.md` updated with deployment info
- [ ] `USAGE_GUIDE.txt` current and accurate
- [ ] `PI_DEPLOYMENT_GUIDE.md` created and reviewed
- [ ] `IMPLEMENTATION_LOG.md` updated with Phase 1-3 status
- [ ] `FILE_REFACTORING_PLAN.md` reflects actual implementation
- [ ] All documentation in `pipeline/Documentation/` accurate

### Backup Creation

- [ ] Full project backup created on Mac
- [ ] Backup stored in separate location (external drive, cloud)
- [ ] Backup includes:
  - [ ] All source code (`pipeline/`, `interface/`, `main.py`)
  - [ ] Configuration files (`Defaults.json`)
  - [ ] Test data (`golden_test_data.pcd`)
  - [ ] Documentation (`pipeline/Documentation/`)
  - [ ] Git history (`.git/`)

**Backup Command**:
```bash
# Create timestamped backup
tar -czf ~/Desktop/pw-b0bcat-backup-$(date +%Y%m%d).tar.gz \
    --exclude='venv-mac' \
    --exclude='__pycache__' \
    --exclude='Parameters.json' \
    ~/pw-b0bcat

# Verify backup
ls -lh ~/Desktop/pw-b0bcat-backup-*.tar.gz
```

---

## Phase 3: Raspberry Pi Hardware Preparation

### Pi Hardware Checklist

- [ ] Raspberry Pi 5 (8GB RAM model)
- [ ] Raspberry Pi OS (64-bit) installed on microSD/SSD
- [ ] Active cooling solution installed (fan + heatsink)
- [ ] Official 27W power supply connected
- [ ] Network connection configured (Ethernet or WiFi)
- [ ] SSH enabled and accessible from Mac
- [ ] Hostname set: `pi-hazard-detection` (optional)

**SSH Test**:
```bash
ssh pi@pi-hazard-detection.local
# OR
ssh pi@<pi-ip-address>
```

### Initial Pi System Checks

- [ ] OS version: Raspberry Pi OS 64-bit (Bookworm or later)
- [ ] Python version: 3.11.x (check with `python3 --version`)
- [ ] Available RAM: ≥7GB (check with `free -h`)
- [ ] Available storage: ≥10GB free (check with `df -h`)
- [ ] CPU frequency: 2.4GHz capable (check with `lscpu`)

**Check Commands** (run on Pi via SSH):
```bash
# OS version
cat /etc/os-release | grep PRETTY_NAME

# Architecture (should be aarch64)
uname -m

# Python version
python3 --version

# Resources
free -h
df -h
lscpu | grep "Model name\|MHz"
```

### Performance Configuration

- [ ] CPU frequency set to max (2400MHz)
- [ ] GPU memory allocation increased (256MB)
- [ ] Swap space configured (≥2GB)
- [ ] PCIe Gen 3 enabled (if using NVMe)
- [ ] Thermal monitoring enabled

**Apply Settings** (in `/boot/firmware/config.txt`):
```ini
arm_freq=2400
over_voltage=6
gpu_mem=256
dtparam=pciex1_gen=3
```

---

## Phase 4: Dependency Deployment

### System Libraries Installation

- [ ] Build tools installed (gcc, make, cmake)
- [ ] Python development packages installed
- [ ] NumPy/SciPy dependencies installed (BLAS, LAPACK)
- [ ] Matplotlib dependencies installed (FreeType, libpng)
- [ ] Tkinter installed (for GUI)
- [ ] Open3D prerequisites installed (Eigen, FLANN)

**Use Automated Script**:
```bash
# Transfer setup script to Pi
scp ~/pw-b0bcat/setup_pi.sh pi@pi-hazard-detection.local:~/

# Run on Pi
ssh pi@pi-hazard-detection.local
chmod +x ~/setup_pi.sh
./setup_pi.sh
```

### Python Environment Setup

- [ ] Virtual environment created: `~/pw-b0bcat/venv-pi`
- [ ] pip upgraded to latest version
- [ ] NumPy installed (may take 5-10 minutes)
- [ ] SciPy installed (may take 5-10 minutes)
- [ ] Matplotlib installed
- [ ] All requirements.txt dependencies installed

**Manual Installation** (if setup_pi.sh fails):
```bash
cd ~/pw-b0bcat
python3 -m venv venv-pi
source venv-pi/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Open3D Installation

- [ ] Open3D pre-built wheel installed (preferred)
- [ ] OR: Open3D compiled from source (2-4 hours)
- [ ] Import test successful: `import open3d as o3d`
- [ ] Version check: `o3d.__version__` returns valid version

**Test**:
```bash
source ~/pw-b0bcat/venv-pi/bin/activate
python3 -c "import open3d as o3d; print('Open3D version:', o3d.__version__)"
```

---

## Phase 5: Pipeline Deployment

### Code Transfer

- [ ] Code transferred to Pi (git clone or rsync)
- [ ] All Python files present (`pipeline/`, `interface/`, `main.py`)
- [ ] Configuration files present (`Defaults.json`)
- [ ] Test data transferred (`golden_test_data.pcd`)
- [ ] Documentation transferred (optional)
- [ ] File permissions correct (scripts executable)

**Transfer Method 1 - Git Clone**:
```bash
ssh pi@pi-hazard-detection.local
cd ~/pw-b0bcat
git clone https://github.com/<your-repo>/pw-b0bcat.git .
git checkout v1.0.0-mac-validated
```

**Transfer Method 2 - rsync**:
```bash
# From Mac
rsync -avz --exclude 'venv-mac' --exclude '__pycache__' \
      ~/pw-b0bcat/ pi@pi-hazard-detection.local:~/pw-b0bcat/
```

### Initial Pipeline Testing on Pi

- [ ] Virtual environment activates correctly
- [ ] `validate_pipeline.py` passes on Pi
- [ ] `python main.py` executes without errors
- [ ] Hazard detection results match Mac output
- [ ] No import errors or missing dependencies

**Test Commands** (on Pi):
```bash
source ~/pw-b0bcat/venv-pi/bin/activate
cd ~/pw-b0bcat

# Run validation
python3 validate_pipeline.py
# Expected: "✓ VALIDATION PASSED"

# Run basic pipeline
python3 main.py
# Expected: Successful execution, hazards detected
```

---

## Phase 6: Performance Validation

### Single-Frame Performance

- [ ] Single frame processes in ≤500ms
- [ ] Stage timings reasonable (Stage 4 is bottleneck)
- [ ] Memory usage stable (<4GB)
- [ ] CPU usage reasonable (<80%)

**Benchmark**:
```bash
# Create benchmark script (see PI_DEPLOYMENT_GUIDE.md)
python3 benchmark_pipeline.py
# Expected: Total time 150-250ms per frame
```

### Continuous Mode Performance

- [ ] 4Hz operation achievable with test data
- [ ] 10-frame test averages ≥3.8 Hz
- [ ] 100-frame test averages ≥3.8 Hz
- [ ] No frame drops or queue overflow
- [ ] Graceful shutdown with Ctrl+C

**Test**:
```bash
# 10-frame test
python3 main.py --continuous --frames 10 --rate 4.0

# 100-frame test
python3 main.py --continuous --frames 100 --rate 4.0
# Monitor with: htop (in separate SSH session)
```

### Thermal Performance

- [ ] CPU temperature <75°C during sustained operation
- [ ] No thermal throttling warnings
- [ ] Fan operating correctly (if installed)
- [ ] No performance degradation over time

**Monitor Temperature**:
```bash
# Check current temperature
vcgencmd measure_temp

# Monitor during operation
watch -n 1 vcgencmd measure_temp

# Check throttling status
vcgencmd get_throttled
# Expected: throttled=0x0 (no throttling)
```

### Memory Stability

- [ ] Memory usage stable over 100+ frames
- [ ] No memory leaks detected
- [ ] Swap usage minimal (<100MB)
- [ ] No out-of-memory errors

**Monitor Memory**:
```bash
# Before running
free -h

# During operation (in separate SSH session)
watch -n 2 free -h
```

---

## Phase 7: Hardware Integration (Optional - Production Only)

### PointCloud Input Source

- [ ] Hardware device connected (RealSense, ZED, LiDAR)
- [ ] Device drivers installed
- [ ] Device recognized by system (`lsusb` or equivalent)
- [ ] Hardware module implemented (`realsense_producer.py` or similar)
- [ ] Live data tested with pipeline

**Example - RealSense**:
```bash
# Install RealSense SDK
sudo apt install librealsense2-dev librealsense2-utils
pip install pyrealsense2

# Test device
realsense-viewer  # Should show live feed
```

### End-to-End Hardware Test

- [ ] Live point clouds captured from hardware
- [ ] Pipeline processes live data successfully
- [ ] Latency acceptable (<250ms capture + process)
- [ ] Hazard detection functional with real-world data
- [ ] No hardware disconnection issues

---

## Phase 8: Production Readiness

### Extended Stability Testing

- [ ] 1-hour continuous operation completed
- [ ] No crashes or exceptions during test
- [ ] Performance stable throughout test
- [ ] Memory usage constant (no leaks)
- [ ] Thermal performance acceptable

**Test**:
```bash
# Run for 1 hour at 4Hz (14,400 frames)
timeout 3600 python3 main.py --continuous --infinite --rate 4.0
```

### Error Handling

- [ ] Missing frame handling tested
- [ ] Hardware disconnect recovery tested
- [ ] Configuration reload tested
- [ ] Graceful shutdown verified (Ctrl+C, SIGTERM)

### Logging Configuration

- [ ] Pipeline events logged to file
- [ ] Error logging configured
- [ ] Log rotation configured (optional)
- [ ] Log location: `~/pw-b0bcat/pipeline.log`

**Add to `main.py`**:
```python
import logging
logging.basicConfig(
    filename='/home/pi/pw-b0bcat/pipeline.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
```

### Systemd Service (Optional)

- [ ] Service file created: `/etc/systemd/system/hazard-detection.service`
- [ ] Service starts without errors
- [ ] Service enabled for automatic startup
- [ ] Service restarts on failure

**Test Service**:
```bash
sudo systemctl start hazard-detection.service
sudo systemctl status hazard-detection.service
sudo systemctl stop hazard-detection.service
```

---

## Phase 9: Rollback Plan

### Backup Verification

- [ ] Mac backup accessible and valid
- [ ] Backup can be extracted and tested
- [ ] Previous Pi system state documented
- [ ] Rollback steps documented

### Rollback Procedure

**If deployment fails**:
1. Stop pipeline: `pkill -f "python main.py"`
2. Deactivate service: `sudo systemctl stop hazard-detection.service`
3. Remove deployment: `rm -rf ~/pw-b0bcat`
4. Restore from backup or revert to previous version

**Emergency Rollback**:
```bash
# From Mac, restore backup to Pi
scp ~/Desktop/pw-b0bcat-backup-*.tar.gz pi@pi-hazard-detection.local:~/
ssh pi@pi-hazard-detection.local
tar -xzf pw-b0bcat-backup-*.tar.gz
```

---

## Phase 10: Post-Deployment Monitoring

### Initial Monitoring (First 24-48 Hours)

- [ ] Check logs every 4-6 hours
- [ ] Monitor CPU/RAM/temp via SSH
- [ ] Verify hazard detection accuracy with known test cases
- [ ] Check for any unexpected warnings/errors

**Monitoring Commands**:
```bash
# View recent logs
tail -n 50 ~/pw-b0bcat/pipeline.log

# Monitor system resources
htop

# Check service status
sudo systemctl status hazard-detection.service
```

### Performance Tuning

- [ ] Measure actual frame rate with production data
- [ ] Adjust parameters if needed (RANSAC iterations, voxel size)
- [ ] Optimize for sustained 4Hz if below target
- [ ] Document any parameter changes

### Documentation Updates

- [ ] Document actual Pi performance (vs. Mac baseline)
- [ ] Update `IMPLEMENTATION_LOG.md` with deployment date/status
- [ ] Note any issues encountered and resolutions
- [ ] Update parameters if tuning required

---

## Sign-Off

### Pre-Deployment Sign-Off

- [ ] All Mac tests passing
- [ ] Code frozen and tagged
- [ ] Backup created and verified
- [ ] Pi hardware ready

**Signed**: _______________ **Date**: _______________

### Post-Deployment Sign-Off

- [ ] Pipeline deployed successfully
- [ ] All validation tests passing on Pi
- [ ] Performance meets 4Hz target
- [ ] Production ready

**Signed**: _______________ **Date**: _______________

---

## Quick Reference

**Key Performance Metrics**:
- Target frame rate: ≥4.0 Hz (250ms per frame)
- Memory usage: <4GB sustained
- CPU temperature: <75°C sustained
- CPU usage: <80% sustained

**Critical Files**:
- Pipeline entry point: `~/pw-b0bcat/main.py`
- Configuration: `~/pw-b0bcat/Defaults.json`
- Test data: `~/pw-b0bcat/golden_test_data.pcd`
- Validation: `~/pw-b0bcat/validate_pipeline.py`

**Useful Commands**:
```bash
# Activate environment
source ~/pw-b0bcat/venv-pi/bin/activate

# Run single frame
python3 main.py

# Run continuous
python3 main.py --continuous --frames 10 --rate 4.0

# Check service
sudo systemctl status hazard-detection.service

# View logs
tail -f ~/pw-b0bcat/pipeline.log
```
