# **ADR-024: Optical Segmentation Companion Study**

**Status:** Accepted
**Date:** 2026-08-15
**Deciders:** Mason Smith
**Domain:** Repository Structure / Perception Research

## Context

A separate piece of work — a U-Net trained to segment large rocks from
rendered lunar terrain imagery — was produced alongside this project as the
EE 4323 (Digital Image Processing) final project. It targets the same problem
domain as the radar pipeline (find hazardous rocks on lunar terrain) using a
fundamentally different sensing modality and compute model.

With the repository being handed to a new student team, we had to decide
whether that work travels with the radar project or stays separate. Leaving it
out loses context the next team would benefit from; folding it in carelessly
risks it being mistaken for a pipeline component and, worse, someone
installing TensorFlow into the radar virtualenv.

The relationship is worth stating explicitly because it is easy to read
backwards. ADR-002 and the root README establish that mmWave radar was chosen
**because** optical sensing fails at the Lunar South Pole — the sun sits near
the horizon, shadows are long and high-contrast, and cameras lose the hazards
in them. The radar path deliberately avoids GPUs and neural networks to hold
the 80 ms budget (ADR-011) on a Raspberry Pi 5.

The optical study is therefore an investigation of the approach this project
*ruled out for the primary path* — not a competing implementation, and not a
replacement for anything.

## Decision

Vendor the project into this repository at **`optical-segmentation/`** as a
self-contained subproject, with:

1. **No code coupling in either direction.** Nothing in
   `spatial-intelligence/` or `data-link/` imports from it, and it imports
   nothing from them. It is a sibling, not a stage.
2. **A separate environment.** `optical-segmentation/environment/` holds its
   own conda and pip specs. TensorFlow and Open3D conflict on NumPy and
   protobuf versions; the two environments must stay apart.
3. **Cluster portability.** The original SLURM scripts hardcoded absolute
   paths under one user's home directory. They now resolve against
   `$SLURM_SUBMIT_DIR` and write to `slurm/logs/`, with a header block in each
   job flagging the site-specific partition and account settings.
4. **No vendored data.** Only the Kaggle fetch script travels. The dataset,
   TFRecords, checkpoints, and figures are gitignored and regenerated.

## Alternatives Considered

### Option A: Separate repository, cross-linked from both READMEs
- **Pros:** Cleanest separation of stacks; each gets its own environment and
  CI story with no chance of confusion.
- **Cons:** The next team has to find and clone a second repository. Links rot,
  and a handoff document is exactly the place where a stale link means the work
  is simply lost.
- **Rejection Reason:** The handoff goal outweighs the tidiness benefit. One
  clone should contain everything the next team inherits.

### Option B: Git submodule
- **Pros:** Separation *and* discoverability from the parent repo.
- **Cons:** Submodules are a recurring source of confusion — a forgotten
  `--recursive` yields a silently empty directory, and the failure mode is
  opaque to anyone who has not hit it before.
- **Rejection Reason:** Too sharp an edge for a repository whose primary
  audience is a rotating student team.

### Option C: Merge the U-Net into the perception pipeline
- **Pros:** Would make the repository a genuine multi-modal system.
- **Cons:** There is no shared data format, no shared runtime, and no shared
  dependency. The radar sensor returns sparse anomaly points; the U-Net
  consumes dense RGB rasters. Fusing them is a research project, not a
  refactor — and it would put a GPU dependency inside an 80 ms CPU budget.
- **Rejection Reason:** Substantially more work than the handoff warrants, and
  it would compromise the real-time guarantee that motivates the whole radar
  architecture.

## Consequences

### Positive

- **Context preserved.** The next team inherits both the chosen path and the
  documented alternative, with results for each.
- **Fusion groundwork.** The most interesting open question this repository
  poses is now visible: radar sees through shadow but returns only anomalies;
  optical gives dense classification but fails in exactly the lighting the
  mission guarantees. Each covers the other's blind spot.
- **Reusable evaluation framing.** The threshold sweep and pixel-wise
  confusion-matrix methodology transfer to evaluating the radar classifier,
  which currently reports accuracy in `end-to-end/` without an equivalent
  precision/recall treatment.

### Negative

- **Two environments in one repository.** A student who runs `pip install -r
  requirements.txt` from the wrong directory gets a confusing failure. Both
  READMEs warn about this, but the risk is real.
- **No CI for the subproject.** Its pipeline needs a GPU and a Kaggle token,
  so it cannot run in the same test sweep as `spatial-intelligence/`. It is
  verified only by the archived SLURM logs from the original runs.
- **Repository is no longer single-purpose.** The root README must now explain
  two things instead of one.

## Future Work

The obvious next step, and the reason this is worth keeping, is **sensor
fusion**: use the radar's shadow-independent range returns to propose regions,
and an optical classifier to label them where illumination permits — falling
back to radar-only geometry in shadow. That would require a common frame of
reference (the U-Net operates in image space, the pipeline in world space) and
a real dataset with both modalities captured simultaneously, which this project
does not have.

A cheaper intermediate step: run the trained U-Net over the rendered scenes
used in `end-to-end/` and compare its rock detections against the DBSCAN
classifier's on the same geometry. That needs no new data collection and would
give the first quantitative comparison between the two approaches.

## References

- ADR-002: Open3D Library Selection
- ADR-011: 80 ms Performance Budget
- ADR-021: Baseline-Plane + Dual-DBSCAN Pipeline
- `optical-segmentation/README.md`
- `optical-segmentation/Final_Report_masonsmith.pdf`
- Pessia & Jamieson, *Artificial Lunar Rocky Landscape Dataset* (Kaggle)
