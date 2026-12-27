---
name: offroad-route-planner
description: >-
  Use this skill when the user asks to research, audit, analyze, or draw off-road
  unpaved crossing routes (越野穿越路线 / 非铺装轨迹) for OvitalMap (奥维互动地图)
  and GPX devices, including OSM unpaved track extraction, Copernicus DEM slope/hazard
  verification, vehicle-specific difficulty and seasonal gear analysis, and exporting
  clean hidden-label .ovkml and .gpx route sets into KML/ and GPX/.
---

# Off-Road Route Planner (6-Step OvitalMap Workflow)

Follow this 6-step, evidence-based workflow whenever designing new off-road crossing
routes or analyzing user-exported `.ovkml`/`.kml` tracks in this workspace. Never
draw straight-line guesses across unverified terrain, and never fabricate coordinates
or road openness.

> **Workspace conventions**: Save OvitalMap-native `.ovkml` files in `KML/` and
> cross-platform `.gpx` backups in `GPX/` at the root of `穿越路线图/`.

---

## Step 1: 路书与合规情报核实 (Route Intel & Compliance Check)

1. Search recent (last 1–2 years) real off-road reports for the target region:
   - Identify popular crossing directions, supply towns, entry/exit gates, and known
     key hazards (steep grades, river/canyon crossings, sand dunes, wind-farm tracks).
   - Explicitly check **forest fire prevention closures (防火封山期)**, nature reserve
     red lines, grassland fencing/private pasture rules, and height/width limit bars.
2. Separate **legally accessible unpaved/rural tracks** from **strictly prohibited core
   zones** (e.g., national forest park core firebreaks, primary drinking-water beds).
   Always state closures and legal limits honestly upfront.

---

## Step 2: 真实路网与地标拉取 (Real OSM Road/Track & POI Extraction)

1. Never guess coordinates. Query OpenStreetMap via Overpass API to inspect actual
   named landmarks, `highway=track`, `surface=unpaved|dirt|sand|gravel|ground`, and
   `highway=unclassified` rural mountain roads.
2. When evaluating whether a region has genuine continuous off-road mileage (vs.
   fragmented 1–3 km dead ends), run the audit helper:
   ```bash
   python3 .agents/skills/offroad-route-planner/scripts/route_toolkit.py audit \
     --bbox <south>,<west>,<north>,<east>
   ```
3. To extract a routable local graph for building tracks, run:
   ```bash
   python3 .agents/skills/offroad-route-planner/scripts/route_toolkit.py fetch-graph \
     --bbox <south>,<west>,<north>,<east> --out /tmp/region_osm.json
   ```
   *(Include `trunk` in the road query so national highways connect mountain clusters;
   for pure paved transit routes, OSRM driving API may be used instead.)*

---

## Step 3: 非铺装优先寻路 + 去回头路校验 (Unpaved-First Routing & Zero Backtrack)

1. Build a weighted graph over the downloaded OSM network that strongly favors
   `highway=track` / explicitly unpaved ways (`weight = 1.0`) over `unclassified`
   (`1.5–1.8`) and paved roads (`3.0–4.5`).
2. Route sequentially through verified landmarks/junctions using Dijkstra, then apply
   **spur backtrack pruning** (stack-pop `A->B->A` reversals) and verify:
   - `dup == 0` (zero repeated/backtracked segments);
   - Exact snap distances to real road/track nodes (flag and fix any large snap gap);
   - Exact breakdown of **total km**, **pure unpaved `track` km (%)**, and **mountain
     `unclassified` road km**.

---

## Step 4: 真实高程与地貌体检 (DEM Elevation, Steep Grade & Landcover Audit)

1. Resample every route (150–400 m spacing) and query real elevation via Open-Meteo
   Copernicus DEM (`https://api.open-meteo.com/v1/elevation`) to calculate:
   - Min / max elevation (m), cumulative gain (`+m`) and loss (`-m`);
   - **Sustained max grade** (400–500 m window) and **short steep pitch** (150–250 m
     window) with exact coordinates of the steepest climbs/descents.
2. For user-exported local `.ovkml`/`.kml` tracks (e.g., `将军泡子环线`), run:
   ```bash
   python3 .agents/skills/offroad-route-planner/scripts/route_toolkit.py analyze-ovkml \
     --input <path/to/track.ovkml>
   ```
   This reports real distance, DEM elevation/grades, OSM surface vs. wild off-OSM
   ratio, sand/woodland polygon coverage, and near-water gully coordinates.

---

## Step 5: 车型化路书与分类标签生成 (Vehicle-Specific Roadbook & Waypoint Tags)

1. Read [references/vehicle-profile.md](./references/vehicle-profile.md) (defaults to
   **坦克300 铁骑02** unless the user specifies another vehicle).
2. Write a structured **plain-text** `<description>` (never HTML tables, so OvitalMap
   import requires NO SHP-template conversion) directly into each route containing:
   - `【路线概况】` & `【实测地形(DEM)】` (verified km, unpaved %, elevation, max grades)
   - `【难度评级】` split into **干季 (Dry)** vs. **恶劣季 (Winter snow / Spring mud / Heavy rain)**
   - `【车型专属调校】` (tire pressure targets, 4H/4L & locker timing, damper setting,
     height-bar clearance, fuel autonomy)
   - `【分季专项装备与管控】` (Winter / Spring / Summer / Autumn + fire-season/fence rules)
3. Add categorized waypoint tags along each route using the project's OvitalMap native
   `<OvAttr><OvIcon>` system documented in [references/ovkml-spec.md](./references/ovkml-spec.md)
   (e.g., `63` start, `119` end, `71` accommodation/basecamp, `70` camp/alt-stay, `72`
   deflate/trailhead POI, `76` dining, `84` tunnel, `87` parking, `88` scenic viewpoint,
   `89` visitor center/ticket gate, `93` lake/water, `69` park/forest, `102` checkpoint,
   `124` caution/warn, `140` fork/junction, `141` merge-back, `174` red hazard star,
   `182` town hub, `185` temple/church, `186` village, `187` bridge, `188` mountain peak).

---

## Step 6: 奥维原生 `.ovkml` + 通用 `.gpx` 封装与校验 (Export & Strict Validation)

1. Follow every formatting rule in [references/ovkml-spec.md](./references/ovkml-spec.md):
   - Coordinate system: `<OvCoordType>CGCS2000</OvCoordType>` on all tracks and pins;
   - Folder structure: **1-to-1 independent subfolders** (each route + its own pins in
     the same subfolder so toggling one checkbox shows/hides that route cleanly);
   - **Hidden map labels (方式 A)**: inline `<Style>` inside every `<Placemark>` with
     `<LabelStyle><color>00ffffff</color></LabelStyle>` and **ZERO `<OvShowName>` tags**;
   - Output `.ovkml` into `KML/` and companion `.gpx` into `GPX/`.
2. Use `scripts/route_toolkit.py build --spec <spec.json> --graph <osm.json>` (or
   equivalent script following the same assertions) to generate both files.

---

## Verification Checklist (Mandatory Before Replying)

Before reporting completion to the user, verify ALL of the following:
- [ ] XML parses cleanly with `xml.etree.ElementTree.parse()` on both `.ovkml` and `.gpx`.
- [ ] `OvShowName` appears **0 times** in every `.ovkml` file.
- [ ] Every `<Point>` has an inline `<LabelStyle><color>00ffffff</color></LabelStyle>`.
- [ ] Every route has `dup == 0` (or any unavoidable loop overlap is explicitly noted) and
      all coordinates lie inside the target geographic bounding box.
- [ ] Files are saved in `KML/` (`.ovkml`) and `GPX/` (`.gpx`) with clickable links.
- [ ] Remind the user of dynamic on-ground limits (live snow depth, new pasture fences,
      seasonal fire checkpoints) that static maps cannot verify.
