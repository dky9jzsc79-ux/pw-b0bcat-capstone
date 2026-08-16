# Activates the tf-gpu conda env and prepends the bundled NVIDIA CUDA 12 wheel libs to LD_LIBRARY_PATH.
# LEAP2 has no CUDA 12 module — only cuda11.0/cuda11.8 — so we rely on the pip-bundled nvidia-*-cu12 wheels.
source ~/miniforge3/etc/profile.d/conda.sh
conda activate tf-gpu
NV_LIBS=$(python -c 'import os, glob, nvidia; p=os.path.dirname(nvidia.__file__); print(":".join(sorted(set(glob.glob(p+"/*/lib")))))')
export LD_LIBRARY_PATH="${NV_LIBS}:${LD_LIBRARY_PATH}"
