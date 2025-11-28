**8.2 Spatial Intelligence Subsystem Unit Tests**

All tests are performed using the "File Injection" method (loading pre-recorded .pcd files) to isolate software logic from hardware variances.

**Test Data Generation Assumptions:** As the physical mounting point is modular, test data generation nominally assumes: Sensor Height = 0.5 meters, Sensor Tilt = 0°. With a detection range of 30m and Field of View of ±60° Azimuth and ±40° Elevation, all test PointClouds (PCD files) are written within this coordinate system with 500 points unless stated otherwise, and ground plane at Z = -0.5.

---

**8.2.1 Ground Plane Segmentation and Filtering**

Confirm RANSAC and filtering module runs correctly on raw point cloud data with anticipated edge cases.

| \# | Procedure | Expected Result | Actual Result | Comments |
| :---- | :---- | :---- | :---- | :---- |
| **1** | PCD: uniform flat ground plane. Config: ransac.distance\_threshold=0.01, ransac.num\_iterations=9, thresholds.inlier\_ratio=0.65. Run segment\_and\_filter(). | Inlier ratio ~95-100%. reliability\_warning=False. plane\_equation ~\[0,0,1,0.5\]. Proceeds to next stage. |  | Verifies baseline functionality. |
| **2** | PCD: ground (380 pts) + 0.4×0.4×0.25m rock (70 pts) + 1.2m crater (50 pts). Config: ransac.distance\_threshold=0.01. Run segment\_and\_filter(). | ground\_PC ~380 pts, positive\_PC ~70 pts, negative\_PC ~50 pts. Sum equals 500. No points lost. |  | Verifies pre-cluster filtering and data integrity. |
| **3** | PCD: uniform 3D noise. Config: same as Test 1. | Inlier ratio \< 0.65. reliability\_warning=True. Pipeline continues but flags unreliable data. |  | Edge case: Verifies reliability detection system. |
| **4** | PCD: 50 points (sensor minimum). Config: default parameters. | segment\_plane() operates at minimum threshold. System handles gracefully (no crash). |  | Edge case: Verifies stability at sensor lower limit. |
| **5** | PCD: mixed scene with 6 rocks (15-25 pts each). Config: default. Measure execution time for segment\_and\_filter(). | Execution time \< 50ms (contribution to 4Hz = 250ms budget). |  | Performance: Verifies Stage 1+2 timing. |

---

**8.2.2 Parallel Hazard Detection**

Confirm DBSCAN clustering and depth map generation run correctly on segmented point cloud subsets with anticipated edge cases.

| \# | Procedure | Expected Result | Actual Result | Comments |
| :---- | :---- | :---- | :---- | :---- |
| **1** | PCD: single 0.35×0.35×0.2m rock (85 pts in positive\_PC). Config: dbscan.eps=0.05, dbscan.min\_points=10. Run detect\_positive\_hazards(). | positive\_cluster\_list length = 1. Cluster contains 85 pts. noise\_PC ~0 pts. |  | Verifies basic DBSCAN clustering. |
| **2** | PCD: ground with 1.2m diameter × 0.35m deep crater (100 pts in negative\_PC). Config: thresholds.voxel\_size=0.04, depth\_threshold=0.04, depth\_window=1.0. Run detect\_negative\_hazards(). | np.max(depth\_map\_array) ~0.35m ±0.04m. Crater detected. |  | Verifies hybrid depth map accuracy. |
| **3** | PCD: 65 sparse random points (no clusters). Config: dbscan.eps=0.05, min\_points=10. Run detect\_positive\_hazards(). | positive\_cluster\_list length = 0. noise\_PC = 65 pts (all noise). |  | Edge case: Verifies noise filtering logic. |
| **4** | PCD: ground with 2cm wide crack (below 4cm radar resolution). Config: voxel\_size=0.04. Run detect\_negative\_hazards(). | depth\_map values \< 0.04m threshold. No hazard detected (expected). |  | Edge case: Verifies resolution limits. |
| **5** | PCD: 6 rocks (115 pts total positive\_PC) + crater with occlusion (60 pts negative\_PC). Config: parallel=True. Measure Stages 3+4 combined execution time. | Combined execution time \< 100ms. grey\_dilation fills occlusion zones. DBSCAN identifies 6 clusters. |  | Performance: Verifies parallel execution meets timing budget. |

---

**8.2.3 Classification and Output**

Confirm hazard classification and output serialization run correctly on detected hazard structures with anticipated edge cases.

| \# | Procedure | Expected Result | Actual Result | Comments |
| :---- | :---- | :---- | :---- | :---- |
| **1** | Stage Inputs: positive\_cluster\_list (1 cube, 95 pts), depth\_map\_array (no craters), plane\_equation \[0,0,1,0.5\]. Config: slope\_degrees=35. Run classify\_hazards(). | bounding\_box\_list\[0\]: type='rock', extent ~\[0.35,0.35,0.3\], color=\[1,0,0\]. hazard\_summary\['num\_rock\_hazards'\]=1. |  | Verifies AABB generation and rock classification. |
| **2** | Stage Inputs: ground\_PC (385 pts), noise\_PC (18 pts), bounding\_box\_list (2 rocks + 1 crater), plane\_equation \[0,0,1,0.5\]. Run generate\_render\_dict(). | render\_dict keys: 'ground\_points', 'ground\_colors', 'noise\_points', 'noise\_colors', 'bounding\_boxes', 'hazard\_summary', 'plane\_equation', 'reliability\_warning'. All NumPy arrays, no Open3D objects. |  | Verifies output schema and serialization. |
| **3** | Stage Inputs: positive\_cluster\_list (4 pebbles, 3-4cm each, 8-12 pts). Config: min height/width=0.01m. Run classify\_hazards(). | hazard\_summary\['num\_rock\_hazards'\]=0. All pebbles filtered (below 1cm threshold). |  | Edge case: Verifies minimum dimension filtering. |
| **4** | Stage Inputs: ground\_PC (500 pts max, flat only), noise\_PC (0 pts), bounding\_box\_list=\[\]. Run generate\_render\_dict(). | render\_dict\['ground\_points'\].shape=(500,3). bounding\_boxes=\[\]. hazard\_summary\['total\_hazards'\]=0. No errors on empty state. |  | Edge case: Verifies idle state stability. |
| **5** | Stage Inputs: positive\_cluster\_list (6 rocks), depth\_map\_array (2 craters), plane\_equation (30° slope). Run classify\_hazards() + generate\_render\_dict(). Measure Stages 5+6 execution time. | Combined execution time \< 50ms. Slope detected. 6 rocks + 2 craters classified. render\_dict assembled. |  | Performance: Verifies classification + output timing. |

