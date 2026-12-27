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

## 2. Hidden Map Labels (方式 A — Clutter-Free Icons) & OvitalMap Native Icon System
- **Never** include `<OvAttr><OvShowName>1</OvShowName></OvAttr>` (and omit `<OvShowName>`
  entirely).
- Include `<OvAttr><OvIcon>ID</OvIcon><OvIconNum>0</OvIconNum></OvAttr>` alongside an
  inline `<Style>` inside each Point `<Placemark>` (never rely on `<styleUrl>` for
  `LabelStyle`), using OvitalMap's exact hidden-label signature:
  ```xml
  <OvAttr>
    <OvIcon>174</OvIcon>
    <OvIconNum>0</OvIconNum>
  </OvAttr>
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
- **Standard Project `OvIcon` Taxonomy** (verified against user's macOS OMapQT exports):
  | Category | `OvIcon` | KML `<href>` | Default `<color>` | Scale |
  | :--- | :---: | :--- | :---: | :---: |
  | 起点 / 出发集结 (`start`) | `63` | `shapes/horsebackriding.png` | `ff00cc33` | `0.8` |
  | 终点 / 收官出口 (`end`) | `119` | `shapes/sunny.png` | `ff00cc33` | `0.8` |
  | 正式住宿 / 大本营 (`stay`) | `71` | `shapes/ranger_station.png` | `ff00cc33` | `0.8` |
  | 备选住宿 / 营地 (`camp`) | `70` | `shapes/campfire.png` | `ff00cc33` | `0.8` |
  | 放气点 / 野路入口 (`deflate`) | `72` | `shapes/poi.png` | `ff00aaff` | `0.8` |
  | 午饭 / 餐饮补给 (`dining`) | `76` | `shapes/dining.png` | `ff00cc33` | `0.8` |
  | 隧道 (`tunnel`) | `84` | `shapes/subway.png` | `ff00ddff` | `0.8` |
  | 停车场 / 停车路口 (`parking`) | `87` | `shapes/parking_lot.png` | `ff00cc33` | `0.8` |
  | 观景台 / 景点地标 (`scenic`) | `88` | `shapes/flag.png` | `ffffaa00` | `0.8` |
  | 游客中心 / 售票处 (`info`) | `89` | `shapes/info.png` | `ffffaa00` | `0.8` |
  | 湖泊 / 江湾水景 (`water`) | `93` | `shapes/water.png` | `ffffaa00` | `0.8` |
  | 湿地 / 森林公园 / 林场 (`park`) | `69` | `shapes/parks.png` | `ffffaa00` | `0.8` |
  | 检查站 / 警务站 / 管理站 (`police`) | `102` | `shapes/police.png` | `ff00aaff` | `0.8` |
  | 警示 / 修路 / 等待点 (`warn`) | `124` | `shapes/caution.png` | `ff00aaff` | `0.8` |
  | 分岔口 / 切出点 (`junction`) | `140` | `shapes/open-diamond.png` | `ffff44cc` | `0.8` |
  | 汇合口 / 接回原线 (`merge`) | `141` | `shapes/square.png` | `ffff44cc` | `0.8` |
  | 高危垭口 / 极陡坡 / 湿沟 (`danger`) | `174` | `paddle/red-stars.png` | `ff2233ff` | `0.9` |
  | 大城镇 / 县城枢纽 (`city`) | `182` | `pushpin/ylw-pushpin.png` | `ff00cc33` | `0.8` |
  | 寺院 / 教堂 (`temple`) | `185` | `pushpin/ylw-pushpin.png` | `ffffaa00` | `0.8` |
  | 村庄 / 小镇补给 (`village`) | `186` | `pushpin/ylw-pushpin.png` | `ff00aaff` | `0.8` |
  | 大桥 (`bridge`) | `187` | `pushpin/ylw-pushpin.png` | `ff00ddff` | `0.8` |
  | 主峰 / 山峰地标 (`peak`) | `188` | `pushpin/ylw-pushpin.png` | `ff0d0eff` | `1.0` |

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
