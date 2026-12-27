#!/usr/bin/env python3
"""
Reusable CLI toolkit for the offroad-route-planner skill.
Standard library only (Python 3.9+).

Subcommands:
  audit          Audit real OSM unpaved track continuity & longest continuous path in a bbox.
  fetch-graph    Download drivable + unpaved OSM road/track graph for a bbox to JSON.
  analyze-ovkml  Analyze an existing .ovkml/.kml track (distance, DEM grades, OSM surface/sand/water).
  build          Build native OMapQT hidden-label .ovkml + .gpx from a JSON route spec + OSM graph.
"""

import argparse
import collections
import heapq
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

USER_AGENT = "AntigravityOffroadRouteToolkit/1.0"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OPEN_METEO_ELEV_URL = "https://api.open-meteo.com/v1/elevation"

ICON_MAP = {
    "start":    ("63",  "ff00cc33", "http://maps.google.com/mapfiles/kml/shapes/horsebackriding.png", "0.8"),
    "end":      ("119", "ff00cc33", "http://maps.google.com/mapfiles/kml/shapes/sunny.png", "0.8"),
    "stay":     ("71",  "ff00cc33", "http://maps.google.com/mapfiles/kml/shapes/ranger_station.png", "0.8"),
    "camp":     ("70",  "ff00cc33", "http://maps.google.com/mapfiles/kml/shapes/campfire.png", "0.8"),
    "deflate":  ("72",  "ff00aaff", "http://maps.google.com/mapfiles/kml/shapes/poi.png", "0.8"),
    "dining":   ("76",  "ff00cc33", "http://maps.google.com/mapfiles/kml/shapes/dining.png", "0.8"),
    "tunnel":   ("84",  "ff00ddff", "http://maps.google.com/mapfiles/kml/shapes/subway.png", "0.8"),
    "parking":  ("87",  "ff00cc33", "http://maps.google.com/mapfiles/kml/shapes/parking_lot.png", "0.8"),
    "scenic":   ("88",  "ffffaa00", "http://maps.google.com/mapfiles/kml/shapes/flag.png", "0.8"),
    "info":     ("89",  "ffffaa00", "http://maps.google.com/mapfiles/kml/shapes/info.png", "0.8"),
    "water":    ("93",  "ffffaa00", "http://maps.google.com/mapfiles/kml/shapes/water.png", "0.8"),
    "park":     ("69",  "ffffaa00", "http://maps.google.com/mapfiles/kml/shapes/parks.png", "0.8"),
    "police":   ("102", "ff00aaff", "http://maps.google.com/mapfiles/kml/shapes/police.png", "0.8"),
    "warn":     ("124", "ff00aaff", "http://maps.google.com/mapfiles/kml/shapes/caution.png", "0.8"),
    "junction": ("140", "ffff44cc", "http://maps.google.com/mapfiles/kml/shapes/open-diamond.png", "0.8"),
    "merge":    ("141", "ffff44cc", "http://maps.google.com/mapfiles/kml/shapes/square.png", "0.8"),
    "danger":   ("174", "ff2233ff", "http://maps.google.com/mapfiles/kml/paddle/red-stars.png", "0.9"),
    "city":     ("182", "ff00cc33", "http://maps.google.com/mapfiles/kml/pushpin/ylw-pushpin.png", "0.8"),
    "temple":   ("185", "ffffaa00", "http://maps.google.com/mapfiles/kml/pushpin/ylw-pushpin.png", "0.8"),
    "village":  ("186", "ff00aaff", "http://maps.google.com/mapfiles/kml/pushpin/ylw-pushpin.png", "0.8"),
    "bridge":   ("187", "ff00ddff", "http://maps.google.com/mapfiles/kml/pushpin/ylw-pushpin.png", "0.8"),
    "peak":     ("188", "ff0d0eff", "http://maps.google.com/mapfiles/kml/pushpin/ylw-pushpin.png", "1.0"),
}


def dist_m(p1, p2):
    r = 6371000.0
    la1, lo1 = math.radians(p1[0]), math.radians(p1[1])
    la2, lo2 = math.radians(p2[0]), math.radians(p2[1])
    a = math.sin((la2 - la1) / 2.0) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, a)))


def overpass_query(q, timeout=50):
    req = urllib.request.Request(
        OVERPASS_URL,
        data=("data=" + urllib.parse.quote(q)).encode("utf-8"),
        headers={"User-Agent": USER_AGENT},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2.0)


def resample_coords(pts, step_m=200.0):
    if len(pts) < 2:
        return list(pts)
    out = [pts[0]]
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        seg = dist_m(a, b)
        if seg < 1e-6:
            continue
        pos = step_m - acc
        while pos <= seg:
            f = pos / seg
            out.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
            pos += step_m
        acc = seg - (pos - step_m)
    if dist_m(out[-1], pts[-1]) > 20.0:
        out.append(pts[-1])
    return out


def fetch_dem_stats(coords, step_m=200.0):
    rs = resample_coords(coords, step_m)
    eles = []
    for i in range(0, len(rs), 80):
        ch = rs[i:i + 80]
        lats = ",".join(f"{p[0]:.5f}" for p in ch)
        lons = ",".join(f"{p[1]:.5f}" for p in ch)
        url = f"{OPEN_METEO_ELEV_URL}?latitude={lats}&longitude={lons}"
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=18) as resp:
                    eles.extend(json.loads(resp.read().decode("utf-8"))["elevation"])
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(1.5)
        time.sleep(0.15)

    gain = loss = 0.0
    max_short = (0.0, None)
    max_sust = (0.0, None)
    steep_10_cnt = 0
    for i in range(len(rs) - 1):
        d = dist_m(rs[i], rs[i + 1])
        de = eles[i + 1] - eles[i]
        if de > 0:
            gain += de
        else:
            loss += -de
        if d >= step_m * 0.6:
            g = abs(de) / d * 100.0
            if g >= 10.0:
                steep_10_cnt += 1
            if g > max_short[0]:
                max_short = (g, (round(rs[i + 1][0], 5), round(rs[i + 1][1], 5), round(eles[i]), round(eles[i + 1])))
    for i in range(len(rs) - 2):
        d = dist_m(rs[i], rs[i + 1]) + dist_m(rs[i + 1], rs[i + 2])
        if d >= step_m * 1.4:
            g = abs(eles[i + 2] - eles[i]) / d * 100.0
            if g > max_sust[0]:
                max_sust = (g, (round(rs[i + 2][0], 5), round(rs[i + 2][1], 5), round(eles[i]), round(eles[i + 2])))

    min_i = eles.index(min(eles))
    max_i = eles.index(max(eles))
    return {
        "samples": len(rs),
        "min_m": round(min(eles)),
        "min_loc": (round(rs[min_i][0], 5), round(rs[min_i][1], 5)),
        "max_m": round(max(eles)),
        "max_loc": (round(rs[max_i][0], 5), round(rs[max_i][1], 5)),
        "gain_m": round(gain),
        "loss_m": round(loss),
        "max_sustained_pct": round(max_sust[0], 1),
        "max_sustained_loc": max_sust[1],
        "max_short_pct": round(max_short[0], 1),
        "max_short_loc": max_short[1],
        "steep_10_segments": steep_10_cnt,
    }


def approx_diameter_km(comp_nodes, adj):
    def farthest(start):
        pq = [(0.0, start)]
        best = {start: 0.0}
        far_u, far_d = start, 0.0
        while pq:
            d, u = heapq.heappop(pq)
            if d > best.get(u, 1e18):
                continue
            if d > far_d:
                far_d, far_u = d, u
            for v, w in adj[u]:
                nd = d + w
                if nd < best.get(v, 1e18):
                    best[v] = nd
                    heapq.heappush(pq, (nd, v))
        return far_u, far_d

    s0 = next(iter(comp_nodes))
    u1, _ = farthest(s0)
    u2, diam = farthest(u1)
    return diam / 1000.0, u1, u2


def cmd_audit(args):
    s, w, n, e = [float(x) for x in args.bbox.split(",")]
    q = f"""
    [out:json][timeout:40];
    (
      way["highway"="track"]({s},{w},{n},{e});
      way["surface"~"unpaved|dirt|gravel|sand|ground|earth"]({s},{w},{n},{e});
    );
    (._;>;);
    out body;
    """
    data = overpass_query(q)
    nodes = {el["id"]: (el["lat"], el["lon"]) for el in data["elements"] if el["type"] == "node"}
    ways = [el for el in data["elements"] if el["type"] == "way"]
    adj = collections.defaultdict(list)
    way_lens = []
    tot_km = 0.0
    for wy in ways:
        nds = wy.get("nodes", [])
        if len(nds) < 2:
            continue
        d = 0.0
        for a, b in zip(nds, nds[1:]):
            if a in nodes and b in nodes:
                seg = dist_m(nodes[a], nodes[b])
                d += seg
                adj[a].append((b, seg))
                adj[b].append((a, seg))
        tot_km += d / 1000.0
        p0, p1 = nodes[nds[0]], nodes[nds[-1]]
        way_lens.append((d / 1000.0, wy.get("tags", {}).get("name", ""), p0, p1))

    vis = set()
    comps = []
    for nid in adj:
        if nid in vis:
            continue
        dq = collections.deque([nid])
        vis.add(nid)
        cn = set()
        while dq:
            u = dq.popleft()
            cn.add(u)
            for v, _ in adj[u]:
                if v not in vis:
                    vis.add(v)
                    dq.append(v)
        ckm = sum(seg for u in cn for _, seg in adj[u]) / 2000.0
        comps.append((ckm, cn))

    comps.sort(key=lambda x: x[0], reverse=True)
    way_lens.sort(reverse=True)
    print(f"BBox ({s},{w},{n},{e}): {len(ways)} unpaved/track ways | total {tot_km:.1f} km | {len(comps)} clusters")
    print("Top 5 connected unpaved clusters:")
    for ckm, cnodes in comps[:5]:
        diam, u1, u2 = approx_diameter_km(cnodes, adj)
        p1, p2 = nodes[u1], nodes[u2]
        print(f"  Net {ckm:6.2f} km | Continuous path {diam:5.2f} km | ({p1[0]:.4f},{p1[1]:.4f}) -> ({p2[0]:.4f},{p2[1]:.4f})")
    print("Top 5 longest single ways:")
    for d, nm, p0, p1 in way_lens[:5]:
        print(f"  {d:5.2f} km | '{nm}' | ({p0[0]:.4f},{p0[1]:.4f}) -> ({p1[0]:.4f},{p1[1]:.4f})")


def cmd_fetch_graph(args):
    s, w, n, e = [float(x) for x in args.bbox.split(",")]
    q = f"""
    [out:json][timeout:45];
    (
      way["highway"~"^(track|unclassified|tertiary|secondary|primary|trunk|residential|service|road)$"]({s},{w},{n},{e});
    );
    (._;>;);
    out body;
    """
    data = overpass_query(q, timeout=55)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f)
    n_nodes = sum(1 for el in data["elements"] if el["type"] == "node")
    n_ways = sum(1 for el in data["elements"] if el["type"] == "way")
    print(f"Saved OSM graph to {args.out}: {n_nodes} nodes, {n_ways} ways")


def point_in_poly(lat, lon, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def cmd_analyze_ovkml(args):
    root = ET.parse(args.input).getroot()
    tracks = []
    for pm in root.iter():
        if pm.tag.split("}")[-1] != "Placemark":
            continue
        name = ""
        pts = []
        for c in pm.iter():
            t = c.tag.split("}")[-1]
            if t == "name" and not name:
                name = (c.text or "").strip()
            elif t == "LineString":
                for sc in c.iter():
                    if sc.tag.split("}")[-1] == "coordinates" and sc.text:
                        for tok in sc.text.strip().split():
                            p = tok.split(",")
                            pts.append((float(p[1]), float(p[0])))
        if pts:
            tracks.append((name or os.path.basename(args.input), pts))

    if not tracks:
        print("No LineString tracks found.", file=sys.stderr)
        sys.exit(1)

    for tname, pts in tracks:
        tot_km = sum(dist_m(a, b) for a, b in zip(pts, pts[1:])) / 1000.0
        gap_m = dist_m(pts[0], pts[-1])
        print(f"\n=== Track: {tname} ===")
        print(f"  Raw pts: {len(pts)} | Total distance: {tot_km:.2f} km | Start->End gap: {gap_m:.0f} m")
        print(f"  Start: ({pts[0][0]:.5f}, {pts[0][1]:.5f}) | End: ({pts[-1][0]:.5f}, {pts[-1][1]:.5f})")
        if not args.skip_dem:
            dm = fetch_dem_stats(pts, step_m=args.step)
            print(
                f"  DEM ({dm['samples']} pts @{args.step:.0f}m): {dm['min_m']}–{dm['max_m']}m | "
                f"+{dm['gain_m']}m / -{dm['loss_m']}m | sustained max {dm['max_sustained_pct']}% @ {dm['max_sustained_loc']} | "
                f"short max {dm['max_short_pct']}% @ {dm['max_short_loc']} | >=10% segs: {dm['steep_10_segments']}"
            )
        if args.with_osm:
            lats = [p[0] for p in pts]
            lons = [p[1] for p in pts]
            s, n = min(lats) - 0.02, max(lats) + 0.02
            w, e = min(lons) - 0.02, max(lons) + 0.02
            q = f"""
            [out:json][timeout:35];
            (
              way["highway"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});
              way["waterway"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});
              way["natural"~"sand|dune|wood|water|wetland"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});
            );
            (._;>;);
            out body;
            """
            osm = overpass_query(q)
            onodes = {el["id"]: (el["lat"], el["lon"]) for el in osm["elements"] if el["type"] == "node"}
            paved, track_n, water_n, sand_polys = [], [], [], []
            for el in osm["elements"]:
                if el["type"] != "way":
                    continue
                t = el.get("tags", {})
                nds = [onodes[x] for x in el.get("nodes", []) if x in onodes]
                if not nds:
                    continue
                hw = t.get("highway")
                if hw in ("trunk", "primary", "secondary", "tertiary", "residential"):
                    paved.extend(nds)
                elif hw in ("track", "unclassified", "service", "path"):
                    track_n.extend(nds)
                if t.get("waterway") or t.get("natural") in ("water", "wetland"):
                    water_n.extend(nds)
                if t.get("natural") in ("sand", "dune") and len(nds) >= 4 and nds[0] == nds[-1]:
                    bb = (min(x[0] for x in nds), max(x[0] for x in nds), min(x[1] for x in nds), max(x[1] for x in nds))
                    sand_polys.append((bb, nds))

            def near_any(p, pool, thr):
                la, lo = p
                for qpt in pool:
                    if abs(qpt[0] - la) < 0.006 and abs(qpt[1] - lo) < 0.008:
                        if dist_m(p, qpt) < thr:
                            return True
                return False

            rs = resample_coords(pts, args.step)
            c_paved = c_trk = c_wild = c_sand = c_water = 0
            for p in rs:
                if near_any(p, paved, 50):
                    c_paved += 1
                elif near_any(p, track_n, 80):
                    c_trk += 1
                else:
                    c_wild += 1
                if any(b[0] <= p[0] <= b[1] and b[2] <= p[1] <= b[3] and point_in_poly(p[0], p[1], poly) for b, poly in sand_polys):
                    c_sand += 1
                if near_any(p, water_n, 60):
                    c_water += 1
            tot_n = len(rs)
            print(
                f"  OSM Surface: paved {100*c_paved/tot_n:.1f}% | osm_track {100*c_trk/tot_n:.1f}% | "
                f"wild_off_osm {100*c_wild/tot_n:.1f}% | sand {100*c_sand/tot_n:.1f}% | near_water_pts {c_water}"
            )


def render_line_pm(name, desc, color, width, coords):
    cstr = " ".join(f"{lon:.6f},{lat:.6f},0" for lat, lon in coords)
    return f"""        <Placemark>
          <name>{escape(name)}</name>
          <description>{escape(desc)}</description>
          <Style>
            <LineStyle><color>{color}</color><width>{width}</width></LineStyle>
          </Style>
          <OvStyle>
            <TrackStyle><type>0</type><width>{width}</width><LineType>0</LineType></TrackStyle>
          </OvStyle>
          <OvCoordType>CGCS2000</OvCoordType>
          <LineString>
            <tessellate>1</tessellate>
            <coordinates>{cstr}</coordinates>
          </LineString>
        </Placemark>"""


def render_point_pm(name, lat, lon, desc, kind):
    ov_id, ic, ih, sc = ICON_MAP.get(kind, ICON_MAP["scenic"])
    return f"""        <Placemark>
          <name>{escape(name)}</name>
          <description>{escape(desc)}</description>
          <OvAttr>
            <OvIcon>{ov_id}</OvIcon>
            <OvIconNum>0</OvIconNum>
          </OvAttr>
          <Style>
            <IconStyle>
              <Icon><href>{ih}</href></Icon>
              <hotSpot x="0.5" y="0.0" xunits="fraction" yunits="fraction" />
              <color>{ic}</color>
              <scale>{sc}</scale>
            </IconStyle>
            <LabelStyle>
              <color>00ffffff</color>
            </LabelStyle>
          </Style>
          <OvCoordType>CGCS2000</OvCoordType>
          <Point>
            <coordinates>{lon:.6f},{lat:.6f},0</coordinates>
          </Point>
        </Placemark>"""


def cmd_build(args):
    with open(args.spec, "r", encoding="utf-8") as f:
        spec = json.load(f)
    with open(args.graph, "r", encoding="utf-8") as f:
        gdata = json.load(f)

    nodes = {e["id"]: (e["lat"], e["lon"]) for e in gdata["elements"] if e["type"] == "node"}
    ways = [e for e in gdata["elements"] if e["type"] == "way"]
    adj = collections.defaultdict(list)
    t_nodes = set()
    a_nodes = set()
    for w in ways:
        t = w.get("tags", {})
        hw = t.get("highway", "unclassified")
        surf = t.get("surface", "")
        is_trk = (hw == "track") or (surf in ("unpaved", "dirt", "gravel", "sand", "ground", "earth"))
        mult = 1.0 if is_trk else (1.5 if hw == "unclassified" else (2.2 if hw == "service" else 3.5))
        nds = w.get("nodes", [])
        for a, b in zip(nds, nds[1:]):
            if a in nodes and b in nodes:
                d = dist_m(nodes[a], nodes[b])
                adj[a].append((b, d * mult, d, is_trk, hw))
                adj[b].append((a, d * mult, d, is_trk, hw))
                a_nodes.add(a)
                a_nodes.add(b)
                if is_trk:
                    t_nodes.add(a)
                    t_nodes.add(b)

    vis = set()
    best_comp = set()
    for s in a_nodes:
        if s in vis:
            continue
        dq = collections.deque([s])
        vis.add(s)
        comp = set()
        while dq:
            u = dq.popleft()
            comp.add(u)
            for v, *_ in adj[u]:
                if v not in vis:
                    vis.add(v)
                    dq.append(v)
        if len(comp) > len(best_comp):
            best_comp = comp

    def solve_route(waypoints):
        t_pool = t_nodes & best_comp

        def near(lat, lon, pref):
            pool = t_pool if (pref and t_pool) else best_comp
            b = min(pool, key=lambda nid: dist_m((lat, lon), nodes[nid]))
            if pref and t_pool and dist_m((lat, lon), nodes[b]) > 2000:
                b = min(best_comp, key=lambda nid: dist_m((lat, lon), nodes[nid]))
            return b

        def sp(src, dst):
            pq = [(0.0, src)]
            best = {src: 0.0}
            prev = {}
            while pq:
                c, u = heapq.heappop(pq)
                if c > best.get(u, 1e18):
                    continue
                if u == dst:
                    break
                for v, wc, d, is_t, hw in adj[u]:
                    nc = c + wc
                    if nc < best.get(v, 1e18):
                        best[v] = nc
                        prev[v] = (u, d, is_t, hw)
                        heapq.heappush(pq, (nc, v))
            if dst not in prev and src != dst:
                raise RuntimeError(f"No path between nodes {src} and {dst}")
            out = []
            cur = dst
            while cur != src:
                u, d, is_t, hw = prev[cur]
                out.append((u, cur, d, is_t, hw))
                cur = u
            out.reverse()
            return out

        edges = []
        for a, b in zip(waypoints, waypoints[1:]):
            n1 = near(a["lat"], a["lon"], a.get("prefer_track", True))
            n2 = near(b["lat"], b["lon"], b.get("prefer_track", True))
            edges.extend(sp(n1, n2))
        st = []
        for e in edges:
            if st and st[-1][0] == e[1] and st[-1][1] == e[0]:
                st.pop()
            else:
                st.append(e)
        tot = sum(e[2] for e in st) / 1000.0
        trk = sum(e[2] for e in st if e[3]) / 1000.0
        uncl = sum(e[2] for e in st if (not e[3] and e[4] == "unclassified")) / 1000.0
        coords = [nodes[st[0][0]]] + [nodes[e[1]] for e in st]
        eset = [(min(e[0], e[1]), max(e[0], e[1])) for e in st]
        dup = len(eset) - len(set(eset))
        return coords, tot, trk, uncl, dup

    f_xml, gpx_trks, gpx_wpts = [], [], []
    for sub in spec["subfolders"]:
        body = []
        for trk_spec in sub["tracks"]:
            coords, tot, trk, uncl, dup = solve_route(trk_spec["waypoints"])
            desc = trk_spec.get("description", "")
            if args.with_dem:
                dm = fetch_dem_stats(coords, step_m=250.0)
                dem_line = (
                    f"【实测地形(DEM)】海拔{dm['min_m']}–{dm['max_m']}m，"
                    f"累计爬升+{dm['gain_m']}m/下降-{dm['loss_m']}m，"
                    f"500m连续最大坡{dm['max_sustained_pct']}%，250m短陡坡{dm['max_short_pct']}%。"
                )
                desc = (desc + "\n" + dem_line).strip()
            print(f"  Built '{trk_spec['name']}': {tot:.2f}km (track {trk:.2f}km, uncl {uncl:.2f}km, dup={dup})")
            body.append(render_line_pm(trk_spec["name"], desc, trk_spec.get("color", "ff2233ff"), trk_spec.get("width", 4), coords))
            tpts = "\n".join(f'      <trkpt lat="{la:.6f}" lon="{lo:.6f}"/>' for la, lo in coords)
            gpx_trks.append(f'  <trk>\n    <name>{escape(trk_spec["name"])}</name>\n    <desc>{escape(desc)}</desc>\n    <trkseg>\n{tpts}\n    </trkseg>\n  </trk>')
        for pt in sub.get("pins", []):
            body.append(render_point_pm(pt["name"], pt["lat"], pt["lon"], pt.get("description", ""), pt.get("kind", "scenic")))
            gpx_wpts.append(f'  <wpt lat="{pt["lat"]:.6f}" lon="{pt["lon"]:.6f}"><name>{escape(pt["name"])}</name><desc>{escape(pt.get("description", ""))}</desc></wpt>')
        f_xml.append(f'      <Folder>\n        <name>{escape(sub["name"])}</name>\n' + "\n".join(body) + "\n      </Folder>")

    ovkml = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"
  xmlns:atom="http://www.w3.org/2005/Atom"
  xmlns:gx="http://www.google.com/kml/ext/2.2">
  <Document>
    <name>{escape(spec['name'])}</name>
    <description>{escape(spec.get('description', ''))}</description>
    <Folder>
      <name>{escape(spec['name'])}</name>
      <description>{escape(spec.get('description', ''))}</description>
{chr(10).join(f_xml)}
    </Folder>
  </Document>
</kml>
"""
    os.makedirs(args.kml_dir, exist_ok=True)
    os.makedirs(args.gpx_dir, exist_ok=True)
    ov_path = os.path.join(args.kml_dir, f"{spec['filename']}.ovkml")
    gpx_path = os.path.join(args.gpx_dir, f"{spec['filename']}.gpx")
    with open(ov_path, "w", encoding="utf-8") as f:
        f.write(ovkml)

    gpx = f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Antigravity Offroad Route Toolkit" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata><name>{escape(spec['name'])}</name></metadata>
{chr(10).join(gpx_wpts)}
{chr(10).join(gpx_trks)}
</gpx>
"""
    with open(gpx_path, "w", encoding="utf-8") as f:
        f.write(gpx)

    # Strict validation assertions
    r = ET.parse(ov_path).getroot()
    txt = open(ov_path, encoding="utf-8").read()
    assert "OvShowName" not in txt, "OvShowName must not appear in hidden-label .ovkml"
    n_pts = sum(1 for e in r.iter() if e.tag.split("}")[-1] == "Point")
    assert n_pts == txt.count("<color>00ffffff</color>"), "Every Point must have hidden LabelStyle"
    ET.parse(gpx_path)
    print(f"Validated OK:\n  {ov_path}\n  {gpx_path}")


def main():
    ap = argparse.ArgumentParser(description="Off-road route planning & OvitalMap toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_aud = sub.add_parser("audit", help="Audit OSM unpaved track continuity in a bbox")
    p_aud.add_argument("--bbox", required=True, help="south,west,north,east")
    p_aud.set_defaults(func=cmd_audit)

    p_fg = sub.add_parser("fetch-graph", help="Download drivable+track OSM graph to JSON")
    p_fg.add_argument("--bbox", required=True, help="south,west,north,east")
    p_fg.add_argument("--out", required=True, help="Output JSON path")
    p_fg.set_defaults(func=cmd_fetch_graph)

    p_an = sub.add_parser("analyze-ovkml", help="Analyze an existing .ovkml/.kml file")
    p_an.add_argument("--input", required=True, help="Input .ovkml or .kml file")
    p_an.add_argument("--step", type=float, default=150.0, help="Resampling step in meters")
    p_an.add_argument("--skip-dem", action="store_true", help="Skip Open-Meteo DEM lookup")
    p_an.add_argument("--with-osm", action="store_true", help="Cross-check OSM surface/sand/water")
    p_an.set_defaults(func=cmd_analyze_ovkml)

    p_bd = sub.add_parser("build", help="Build native hidden-label .ovkml + .gpx from JSON spec")
    p_bd.add_argument("--spec", required=True, help="Route JSON spec file")
    p_bd.add_argument("--graph", required=True, help="OSM graph JSON file")
    p_bd.add_argument("--kml-dir", default="KML", help="Output directory for .ovkml")
    p_bd.add_argument("--gpx-dir", default="GPX", help="Output directory for .gpx")
    p_bd.add_argument("--with-dem", action="store_true", help="Append live DEM summary to track descriptions")
    p_bd.set_defaults(func=cmd_build)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
