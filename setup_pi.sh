#!/bin/bash
#
# Raspberry Pi 5 Setup Script for PointCloud Hazard Detection Pipeline
# 
# Purpose: Automate installation of dependencies and environment setup
# Target: Raspberry Pi 5 (8GB) running Raspberry Pi OS 64-bit
# 
# Usage:
#   chmod +x setup_pi.sh
#   ./setup_pi.sh
#
# Author: pw-b0bcat project
# Version: 1.0.0
# Last Updated: 2025-11-16

set -e  # Exit on any error

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PROJECT_DIR="$HOME/pw-b0bcat"
VENV_DIR="$PROJECT_DIR/venv-pi"
PYTHON_VERSION="3.11"

# Helper functions
print_header() {
    echo -e "\n${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}\n"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

check_command() {
    if command -v $1 &> /dev/null; then
        print_success "$1 is installed"
        return 0
    else
        print_warning "$1 is not installed"
        return 1
    fi
}

# Welcome message
clear
print_header "Raspberry Pi 5 Setup Script"
echo "PointCloud Hazard Detection Pipeline"
echo "This script will install all dependencies and set up the environment."
echo ""
echo "Estimated time: 15-30 minutes (or 2-4 hours if compiling Open3D)"
echo ""
read -p "Press Enter to continue or Ctrl+C to abort..."

# Step 1: System checks
print_header "Step 1: System Verification"

# Check if running on Raspberry Pi
if [ ! -f /proc/device-tree/model ]; then
    print_error "Not running on Raspberry Pi. This script is designed for Raspberry Pi 5."
    exit 1
fi

MODEL=$(cat /proc/device-tree/model)
echo "Detected: $MODEL"

# Check if 64-bit
ARCH=$(uname -m)
if [ "$ARCH" != "aarch64" ]; then
    print_error "Not running 64-bit OS. Please install Raspberry Pi OS 64-bit."
    exit 1
fi
print_success "64-bit ARM architecture confirmed"

# Check Python version
if ! command -v python3 &> /dev/null; then
    print_error "Python 3 not found. Please install Python 3.11 or later."
    exit 1
fi

PYTHON_VER=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
echo "Python version: $PYTHON_VER"

if [ "$PYTHON_VER" != "3.11" ] && [ "$PYTHON_VER" != "3.12" ]; then
    print_warning "Python version is $PYTHON_VER. Recommended: 3.11"
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# Check available RAM
TOTAL_RAM=$(free -g | awk '/^Mem:/{print $2}')
if [ "$TOTAL_RAM" -lt 7 ]; then
    print_warning "Total RAM is ${TOTAL_RAM}GB. Recommended: 8GB"
fi

# Check available disk space
AVAILABLE_SPACE=$(df -BG / | awk 'NR==2 {print $4}' | sed 's/G//')
if [ "$AVAILABLE_SPACE" -lt 10 ]; then
    print_error "Insufficient disk space (${AVAILABLE_SPACE}GB available). Need at least 10GB free."
    exit 1
fi
print_success "Sufficient disk space: ${AVAILABLE_SPACE}GB available"

# Step 2: Update system packages
print_header "Step 2: System Update"

echo "Updating package lists..."
sudo apt update

echo "Upgrading installed packages (this may take several minutes)..."
sudo apt upgrade -y

print_success "System packages updated"

# Step 3: Install build tools
print_header "Step 3: Install Build Tools"

echo "Installing essential build tools..."
sudo apt install -y \
    build-essential \
    cmake \
    pkg-config \
    git \
    vim \
    tmux \
    htop

print_success "Build tools installed"

# Step 4: Install Python development tools
print_header "Step 4: Install Python Development Tools"

echo "Installing Python development packages..."
sudo apt install -y \
    python3-dev \
    python3-pip \
    python3-venv \
    python3-tk

print_success "Python development tools installed"

# Step 5: Install NumPy/SciPy dependencies
print_header "Step 5: Install NumPy/SciPy Dependencies"

echo "Installing scientific computing libraries..."
sudo apt install -y \
    libopenblas-dev \
    liblapack-dev \
    gfortran \
    libatlas-base-dev

print_success "NumPy/SciPy dependencies installed"

# Step 6: Install Matplotlib dependencies
print_header "Step 6: Install Matplotlib Dependencies"

echo "Installing graphics libraries for matplotlib..."
sudo apt install -y \
    libfreetype6-dev \
    libpng-dev \
    libjpeg-dev

print_success "Matplotlib dependencies installed"

# Step 7: Install Open3D dependencies
print_header "Step 7: Install Open3D Dependencies"

echo "Installing Open3D prerequisites..."
sudo apt install -y \
    libgl1-mesa-dev \
    libglu1-mesa-dev \
    libx11-dev \
    libeigen3-dev \
    libflann-dev

print_success "Open3D dependencies installed"

# Step 8: Create project directory
print_header "Step 8: Create Project Directory"

if [ -d "$PROJECT_DIR" ]; then
    print_warning "Project directory already exists: $PROJECT_DIR"
    read -p "Remove and recreate? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf "$PROJECT_DIR"
        mkdir -p "$PROJECT_DIR"
        print_success "Recreated project directory"
    else
        print_warning "Using existing directory"
    fi
else
    mkdir -p "$PROJECT_DIR"
    print_success "Created project directory: $PROJECT_DIR"
fi

cd "$PROJECT_DIR"

# Step 9: Create Python virtual environment
print_header "Step 9: Create Python Virtual Environment"

if [ -d "$VENV_DIR" ]; then
    print_warning "Virtual environment already exists"
    read -p "Remove and recreate? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf "$VENV_DIR"
    else
        print_warning "Using existing virtual environment"
    fi
fi

if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
    print_success "Virtual environment created"
fi

# Activate virtual environment
source "$VENV_DIR/bin/activate"

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip setuptools wheel
print_success "pip upgraded"

# Step 10: Clone repository (if not already present)
print_header "Step 10: Clone Repository"

if [ ! -f "$PROJECT_DIR/main.py" ]; then
    echo "Repository files not found."
    echo "Please transfer code from Mac or clone from git repository."
    echo ""
    echo "Option 1: Clone from git (recommended)"
    read -p "Enter git repository URL (or press Enter to skip): " GIT_URL
    
    if [ ! -z "$GIT_URL" ]; then
        git clone "$GIT_URL" "$PROJECT_DIR"
        print_success "Repository cloned"
    else
        print_warning "Skipping git clone. Transfer files manually using:"
        echo "  rsync -avz --exclude 'venv-mac' --exclude '__pycache__' ~/pw-b0bcat/ pi@$(hostname):~/pw-b0bcat/"
        read -p "Press Enter when files are transferred..."
    fi
else
    print_success "Repository files already present"
fi

# Step 11: Install Python dependencies
print_header "Step 11: Install Python Dependencies"

if [ -f "$PROJECT_DIR/requirements.txt" ]; then
    echo "Installing dependencies from requirements.txt..."
    echo "This may take 10-15 minutes (compiling NumPy/SciPy for ARM)..."
    
    pip install -r "$PROJECT_DIR/requirements.txt"
    print_success "Python dependencies installed"
else
    print_warning "requirements.txt not found. Installing core dependencies manually..."
    pip install numpy==1.24.2 scipy==1.10.1 matplotlib==3.7.1
    print_success "Core dependencies installed"
fi

# Step 12: Install Open3D
print_header "Step 12: Install Open3D"

echo "Attempting to install Open3D from pre-built wheel..."

if pip install open3d; then
    print_success "Open3D installed successfully from wheel"
    
    # Verify installation
    if python3 -c "import open3d as o3d; print('Open3D version:', o3d.__version__)" 2>/dev/null; then
        print_success "Open3D verified working"
    else
        print_error "Open3D installed but import failed"
    fi
else
    print_warning "Pre-built wheel not available. Open3D compilation required."
    echo ""
    echo "Building Open3D from source takes 2-4 hours on Raspberry Pi 5."
    read -p "Proceed with compilation? (y/n) " -n 1 -r
    echo
    
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Cloning Open3D repository..."
        cd ~
        git clone --depth 1 --branch v0.18.0 https://github.com/isl-org/Open3D.git
        cd Open3D
        
        echo "Creating build directory..."
        mkdir -p build && cd build
        
        echo "Configuring CMake (headless build)..."
        cmake -DCMAKE_BUILD_TYPE=Release \
              -DBUILD_SHARED_LIBS=ON \
              -DBUILD_PYTHON_MODULE=ON \
              -DBUILD_CUDA_MODULE=OFF \
              -DBUILD_GUI=OFF \
              -DBUILD_WEBRTC=OFF \
              -DBUILD_EXAMPLES=OFF \
              ..
        
        echo "Compiling Open3D (this will take 2-4 hours)..."
        make -j4
        
        echo "Installing Python module..."
        make install-pip-package
        
        cd "$PROJECT_DIR"
        print_success "Open3D built and installed from source"
    else
        print_warning "Skipping Open3D compilation. Install manually later."
    fi
fi

# Step 13: Verify installation
print_header "Step 13: Verify Installation"

echo "Testing imports..."

FAILED=0

if python3 -c "import numpy; print('NumPy:', numpy.__version__)" 2>/dev/null; then
    print_success "NumPy working"
else
    print_error "NumPy import failed"
    FAILED=1
fi

if python3 -c "import scipy; print('SciPy:', scipy.__version__)" 2>/dev/null; then
    print_success "SciPy working"
else
    print_error "SciPy import failed"
    FAILED=1
fi

if python3 -c "import matplotlib; print('Matplotlib:', matplotlib.__version__)" 2>/dev/null; then
    print_success "Matplotlib working"
else
    print_error "Matplotlib import failed"
    FAILED=1
fi

if python3 -c "import open3d; print('Open3D:', open3d.__version__)" 2>/dev/null; then
    print_success "Open3D working"
else
    print_warning "Open3D import failed (may need manual compilation)"
fi

if [ $FAILED -eq 1 ]; then
    print_error "Some dependencies failed to import"
    exit 1
fi

# Step 14: Run validation test
print_header "Step 14: Run Validation Test"

if [ -f "$PROJECT_DIR/validate_pipeline.py" ]; then
    if [ -f "$PROJECT_DIR/golden_test_data.pcd" ]; then
        echo "Running pipeline validation test..."
        
        if python3 "$PROJECT_DIR/validate_pipeline.py"; then
            print_success "Pipeline validation PASSED"
        else
            print_warning "Pipeline validation failed. Check output above."
        fi
    else
        print_warning "golden_test_data.pcd not found. Skipping validation test."
    fi
else
    print_warning "validate_pipeline.py not found. Skipping validation test."
fi

# Step 15: Performance configuration
print_header "Step 15: Performance Configuration (Optional)"

echo "Would you like to apply performance optimizations?"
echo "  - Maximize CPU frequency (2.4GHz)"
echo "  - Increase GPU memory allocation (256MB)"
echo "  - Enable PCIe Gen 3 (for NVMe SSD)"
echo ""
read -p "Apply optimizations? (y/n) " -n 1 -r
echo

if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Backing up config.txt..."
    sudo cp /boot/firmware/config.txt /boot/firmware/config.txt.backup
    
    echo "Applying performance settings..."
    
    # Check if settings already exist
    if ! grep -q "arm_freq=2400" /boot/firmware/config.txt; then
        echo "arm_freq=2400" | sudo tee -a /boot/firmware/config.txt
    fi
    
    if ! grep -q "over_voltage=6" /boot/firmware/config.txt; then
        echo "over_voltage=6" | sudo tee -a /boot/firmware/config.txt
    fi
    
    if ! grep -q "gpu_mem=256" /boot/firmware/config.txt; then
        echo "gpu_mem=256" | sudo tee -a /boot/firmware/config.txt
    fi
    
    if ! grep -q "dtparam=pciex1_gen=3" /boot/firmware/config.txt; then
        echo "dtparam=pciex1_gen=3" | sudo tee -a /boot/firmware/config.txt
    fi
    
    print_success "Performance settings applied"
    print_warning "Reboot required for changes to take effect"
else
    print_warning "Skipping performance optimizations"
fi

# Step 16: Create systemd service (optional)
print_header "Step 16: Create Systemd Service (Optional)"

echo "Would you like to create a systemd service for automatic startup?"
read -p "(y/n) " -n 1 -r
echo

if [[ $REPLY =~ ^[Yy]$ ]]; then
    SERVICE_FILE="/etc/systemd/system/hazard-detection.service"
    
    echo "Creating systemd service file..."
    sudo tee "$SERVICE_FILE" > /dev/null <<EOF
[Unit]
Description=PointCloud Hazard Detection Pipeline
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$PROJECT_DIR
ExecStart=$VENV_DIR/bin/python3 main.py --continuous --infinite --rate 4.0
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
    
    sudo systemctl daemon-reload
    print_success "Systemd service created"
    
    echo "Enable service to start on boot?"
    read -p "(y/n) " -n 1 -r
    echo
    
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        sudo systemctl enable hazard-detection.service
        print_success "Service enabled for automatic startup"
    else
        print_warning "Service created but not enabled. Enable with:"
        echo "  sudo systemctl enable hazard-detection.service"
    fi
else
    print_warning "Skipping systemd service creation"
fi

# Final summary
print_header "Installation Complete!"

echo "Summary:"
echo "  - Project directory: $PROJECT_DIR"
echo "  - Virtual environment: $VENV_DIR"
echo "  - Python version: $(python3 --version)"
echo ""
echo "Next steps:"
echo "  1. Activate virtual environment:"
echo "     source $VENV_DIR/bin/activate"
echo ""
echo "  2. Test basic pipeline:"
echo "     cd $PROJECT_DIR"
echo "     python3 main.py"
echo ""
echo "  3. Test continuous mode:"
echo "     python3 main.py --continuous --frames 10 --rate 4.0"
echo ""
echo "  4. Run benchmark:"
echo "     python3 main.py --continuous --frames 100 --rate 4.0"
echo ""

if grep -q "arm_freq=2400" /boot/firmware/config.txt; then
    echo "  5. Reboot to apply performance settings:"
    echo "     sudo reboot"
    echo ""
fi

echo "For more information, see:"
echo "  - PI_DEPLOYMENT_GUIDE.md"
echo "  - IMPLEMENTATION_LOG.md"
echo ""

print_success "Setup complete! Happy hazard detecting!"
