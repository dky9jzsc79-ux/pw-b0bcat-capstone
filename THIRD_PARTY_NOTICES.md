# Third-Party Notices

This project incorporates or derives from the components below. The MIT
license in `LICENSE` covers only the original work; each component here
remains under its own terms.

---

## Texas Instruments mmWave SDK demo code — BSD 3-Clause

**Files:** `data-link/parser_mmw_demo.py`, `data-link/mmw_parse_script.py`

Copyright (c) 2020, Texas Instruments Incorporated — www.ti.com

Both files retain the complete BSD 3-Clause header at the top of the source,
which is what the license requires for source redistribution. **Do not strip
those headers.** BSD-3 also forbids using the TI name or its contributors'
names to endorse or promote derived products without prior written
permission.

BSD 3-Clause is permissive and imposes no restriction on the rest of this
repository.

---

## kirkster96/IWR6843-Read-Data-Python-MMWAVE-SDK — MIT

**File:** `data-link/read_tlv_terminal.py`

Derived from https://github.com/kirkster96/IWR6843-Read-Data-Python-MMWAVE-SDK
(PyQt dependencies removed; TLV output redirected to the terminal). The
source is credited in a comment at the top of the file.

Upstream is MIT, which permits this redistribution provided the copyright
notice below is retained. Keep the attribution comment at the top of
`read_tlv_terminal.py` and keep this section intact. MIT is compatible with
this repository's own MIT license, so no further action is needed.

MIT License

Copyright (c) 2019 Ibai Gorordo

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

---

## Runtime dependencies

Installed from PyPI via `requirements.txt`, not vendored into this repository.
Their licenses are their own and are not redistributed here. Principal ones:

| Package | License |
|---|---|
| Open3D | MIT |
| NumPy | BSD 3-Clause |
| SciPy | BSD 3-Clause |
| Matplotlib | PSF-based (matplotlib license) |
| pyserial | BSD 3-Clause |
| crcmod | MIT |

All are permissive and compatible with MIT distribution.

---

## Artificial Lunar Rocky Landscape Dataset — NOT redistributed

**Used by:** `optical-segmentation/`

Romain Pessia and Genya Ishigami (Space Robotics Group, Keio University),
published on Kaggle as the *Artificial Lunar Rocky Landscape Dataset*.

**This repository does not contain any of the dataset.** Only
`optical-segmentation/src/fetch_data.py` — a script that downloads it through
the Kaggle API using *your own* credentials — is included. Raw images, derived
TFRecords, and trained checkpoints are gitignored.

Anyone using the subproject must accept the dataset's terms on Kaggle and
supply their own API token. Check the current dataset card for the license and
citation requirements before publishing any results derived from it; dataset
terms on Kaggle can change independently of this repository.

---

## TensorFlow and the optical-segmentation environment

`optical-segmentation/environment/` specifies TensorFlow and its supporting
stack, installed from conda/PyPI rather than vendored here. TensorFlow is
Apache-2.0; the surrounding scientific-Python packages are BSD/MIT. None are
redistributed by this repository.

---

## Recorded radar data

The CSV logs in `data-link/` and the `.pcd` fixtures were captured by the
project team from its own IWR6843LEVM hardware. They contain radar point
returns only — coordinates, velocity, SNR — and no personal or location data.
They fall under this repository's MIT license.
