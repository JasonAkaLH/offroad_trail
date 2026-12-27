# OvitalMap (OMapQT) Native `.ovkml` Format Specification

Verified against macOS `OMapQT.app` (`v10.7.6`). Follow these exact rules so imported
routes render cleanly with hidden labels and zero coordinate drift.

## 1. Coordinate System
- Always tag every track and waypoint `<Placemark>` with:
  ```xml
  <OvCoordType>CGCS2000</OvCoordType>
  ```
- Source data from OpenStreetMap (WGS-84) is equivalent to CGCS2000 at centimeter level.
- Do **not** pre-apply GCJ-02 shift unless the user explicitly asks for a GCJ-02 version
  for an uncalibrated domestic basemap.

## 2. Hidden Map Labels (方式 A — Clutter-Free Icons)
- **Never** include `<OvAttr><OvShowName>1</OvShowName></OvAttr>` (and omit `<OvShowName>`
  entirely).
- Put `<Style>` **inline** inside each `<Placemark>` (avoid relying on `<styleUrl>` for
  `LabelStyle`), using OvitalMap's exact hidden-label signature:
  ```xml
  <Style>
    <IconStyle>
      <Icon><href>http://maps.google.com/mapfiles/kml/paddle/red-stars.png</href></Icon>
      <hotSpot x="0.5" y="0.0" xunits="fraction" yunits="fraction" />
      <color>ff2233ff</color>
      <scale>0.9</scale>
    </IconStyle>
    <LabelStyle>
      <color>00ffffff</color>
    </LabelStyle>
  </Style>
  ```
- Recommended icon scales: `0.8` for standard waypoints, `0.9` for red `⚠️` hazard stars.

## 3. Track Styling (KML `aabbggrr` Color Order)
Remember KML colors are **Alpha-Blue-Green-Red (`aabbggrr`)**, not RGB:
- Primary off-road line (vivid orange-red): `ff2233ff` (width `4`)
- Secondary line (vivid cyan-blue): `ffffaa00` (width `4`)
- Branch / sand / ridge line (vivid gold-yellow): `ff00ddff` (width `4`)
- Heavy / steep climb line (vivid magenta-purple): `ffff44cc` (width `4`)

Include both `<Style><LineStyle>` and `<OvStyle><TrackStyle>` inline:
```xml
<Style>
  <LineStyle><color>ff2233ff</color><width>4</width></LineStyle>
</Style>
<OvStyle>
  <TrackStyle><type>0</type><width>4</width><LineType>0</LineType></TrackStyle>
</OvStyle>
```

## 4. Folder Hierarchy (1-to-1 Toggleable Subfolders)
- Wrap the route set in one top-level `<Folder><name>地区名</name>`.
- Inside it, place **each route and its own dedicated waypoint pins in one independent
  subfolder** (`01-...`, `02-...`, `03-...`). That way toggling a single subfolder checkbox
  in OvitalMap Favorites cleanly shows/hides that exact route and its pins together.

## 5. Descriptions & Import Guidance
- Use **plain text** inside `<description>` (line breaks `\n`, bracketed headings like
  `【路线概况】`, `【实测地形(DEM)】`, `【难度评级】`). Never embed HTML `<table>`
  key-value pairs.
- Remind users when importing into OvitalMap: **do NOT check** “将备注的HTML键值对转换为SHP模版”.
