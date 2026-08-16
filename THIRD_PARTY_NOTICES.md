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

## kirkster96/IWR6843-Read-Data-Python-MMWAVE-SDK — LICENSE UNCONFIRMED

**File:** `data-link/read_tlv_terminal.py`

Derived from https://github.com/kirkster96/IWR6843-Read-Data-Python-MMWAVE-SDK
(PyQt dependencies removed; TLV output redirected to the terminal). The
source is credited in a comment at the top of the file.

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

## Recorded radar data

The CSV logs in `data-link/` and the `.pcd` fixtures were captured by the
project team from its own IWR6843LEVM hardware. They contain radar point
returns only — coordinates, velocity, SNR — and no personal or location data.
They fall under this repository's MIT license.
