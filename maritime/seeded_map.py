"""Serve a seeded H3 water graph for two Aegean islands."""

import argparse
from functools import lru_cache
from pathlib import Path
from random import Random

import folium
import geopandas as gpd
import h3
from branca.element import Element, MacroElement, Template
from flask import Flask, render_template_string, request
from shapely import box, buffer, get_parts, union_all
from shapely.ops import nearest_points

from .routing import astar, ucs
from .visualize_water_graph import (
    add_cells,
    add_ports,
    build_water_graph,
    read_land,
    snap_ports,
)

# Geographic bounds are west, south, east, north.
AEGEAN_BOUNDS = (22.0, 34.5, 29.0, 39.7)
PADDING_DEGREES = 0.25
EXPANSION_DEGREES = 0.25
MAX_EXPANSIONS = 12
LAND_PATHS = (
    Path("data/raw/ne_10m_land.zip"),
    Path("data/raw/ne_10m_minor_islands.zip"),
)

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Maritime Pathfinding with A*</title>
  <style>
    body { margin: 0; font: 16px system-ui, sans-serif; }
    header { padding: 1rem; background: #edf4f8; }
    h1 { margin: 0 0 .6rem; font-size: 1.25rem; }
    input, button { padding: .4rem; font: inherit; }
    p { margin: .6rem 0 0; }
    iframe { display: block; width: 100%; height: 82vh; border: 0; }
  </style>
</head>
<body>
  <header>
    <h1>Maritime Pathfinding with A*</h1>
    <form method="get">
      <input type="hidden" name="resolution" value="{{ resolution }}">
      <label for="seed">Seed</label>
      <input id="seed" name="seed" type="number" step="1"
             value="{{ seed }}" required>
      <button type="submit">Generate</button>
    </form>
    <p>{{ summary }}</p>
  </header>
  {% if map_html %}
    <iframe title="H3 grid around the two selected islands"
            srcdoc="{{ map_html }}"></iframe>
  {% endif %}
</body>
</html>
"""


@lru_cache(maxsize=1)
def load_islands():
    """Load complete island polygons before clipping land to a grid box."""
    region = box(*AEGEAN_BOUNDS)
    land_parts = []
    for path in LAND_PATHS:
        layer = gpd.read_file(path, bbox=AEGEAN_BOUNDS).to_crs("EPSG:4326")
        land_parts.extend(buffer(layer.geometry.to_numpy(), 0))

    # Merge any overlap between the two datasets before counting islands.
    islands = [
        part
        for part in get_parts(union_all(land_parts))
        if part.geom_type == "Polygon" and region.covers(part)
    ]
    # Stable ordering makes the same seed reproducible with the same data.
    return tuple(sorted(islands, key=lambda island: (*island.bounds, island.wkb)))


def select_pair(islands, seed):
    if len(islands) < 2:
        raise ValueError("The study area needs at least two mapped islands.")

    first_id, second_id = Random(seed).sample(range(len(islands)), k=2)
    first, second = islands[first_id], islands[second_id]
    west1, south1, east1, north1 = first.bounds
    west2, south2, east2, north2 = second.bounds
    bounds = (
        min(west1, west2) - PADDING_DEGREES,
        min(south1, south2) - PADDING_DEGREES,
        max(east1, east2) + PADDING_DEGREES,
        max(north1, north2) + PADDING_DEGREES,
    )

    # Place the synthetic ports on the two shorelines facing each other.
    first_port, second_port = nearest_points(first.exterior, second.exterior)
    ports = (
        (f"Island {first_id + 1} · Start", first_port.y, first_port.x),
        (f"Island {second_id + 1} · Goal", second_port.y, second_port.x),
    )
    return bounds, ports
def expand_bounds(bounds):
    west, south, east, north = bounds

    return (
        west - EXPANSION_DEGREES,
        south - EXPANSION_DEGREES,
        east + EXPANSION_DEGREES,
        north + EXPANSION_DEGREES,
    )


def find_route(bounds, ports, resolution):
    for attempt in range(MAX_EXPANSIONS + 1):

        land = read_land(LAND_PATHS, bounds)

        water, centers, edges = build_water_graph(
            bounds, resolution, land
        )

        if centers:
            start, goal = snap_ports(ports, centers)

            def distance_km(cell, other):
                return h3.great_circle_distance(
                    centers[cell],
                    centers[other],
                    unit="km",
                )

            def neighbors(cell):
                for neighbor in sorted(edges[cell]):
                    yield neighbor, distance_km(cell, neighbor)

            result = astar(
                start, goal, neighbors, distance_km
            )

            if result.path is not None:
                print(f"Route found after {attempt} expansions")

                return bounds, land, water, centers, edges, attempt

        if attempt < MAX_EXPANSIONS:
            print("No route found. Expanding bounding box.")
            bounds = expand_bounds(bounds)

    print("No route found after maximum expansions.")

    return bounds, land, water, centers, edges, attempt

def add_search_animation(map_, result, route_line):
    animation = MacroElement()

    animation.polygons = [
        list(h3.cell_to_boundary(cell))
        for cell in result.expansion_order
    ]

    animation.route_name = (
        route_line.get_name()
        if route_line is not None
        else "null"
    )

    animation.found = result.path is not None

    animation._template = Template("""
    {% macro script(this, kwargs) %}

    (function() {
        const map = {{ this._parent.get_name() }};
        const polygons = {{ this.polygons | tojson }};
        const route = {{ this.route_name }};
        const found = {{ this.found | tojson }};

        const searchLayer = L.layerGroup().addTo(map);
        let timer = null;

        const control = L.control({
            position: 'bottomleft'
        });

        control.onAdd = function() {
            const div = L.DomUtil.create('div');

            div.style.background = 'white';
            div.style.padding = '12px';
            div.style.borderRadius = '8px';
            div.style.boxShadow = '0 1px 6px #0004';

            const button = document.createElement('button');
            button.textContent = 'Replay A* Search';

            const counter = document.createElement('div');
            counter.textContent = 'Ready';

            div.appendChild(button);
            div.appendChild(counter);

            L.DomEvent.disableClickPropagation(div);

            button.onclick = function() {
                clearInterval(timer);
                searchLayer.clearLayers();

                if (route) {
                    map.removeLayer(route);
                }

                let i = 0;

                counter.textContent = 'Searching...';

                timer = setInterval(function() {

                    for (
                        let j = 0;
                        j < 5 && i < polygons.length;
                        j++
                    ) {
                        L.polygon(polygons[i], {
                            color: '#d97706',
                            weight: 1,
                            fillColor: '#facc15',
                            fillOpacity: 0.65
                        }).addTo(searchLayer);

                        i++;
                    }

                    counter.textContent =
                        'Expanded: ' + i +
                        ' / ' + polygons.length;

                    if (i >= polygons.length) {
                        clearInterval(timer);

                        if (route) {
                            route.addTo(map);
                            route.bringToFront();
                        }

                        counter.textContent =
                            (found ? 'Route found! ' :
                                     'No route found. ') +
                            i + ' cells expanded';
                    }

                }, 30);
            };

            return div;
        };

        control.addTo(map);
    })();

    {% endmacro %}
    """)

    map_.add_child(animation)

def make_map(seed, resolution):
    islands = load_islands()
    bounds, ports = select_pair(islands, seed)

    bounds, land, water, centers, edges, expansions = find_route(
        bounds, ports, resolution
    )

    west, south, east, north = bounds
    corners = [(south, west), (north, east)]

    map_ = folium.Map(tiles="OpenStreetMap", prefer_canvas=True)
    map_.fit_bounds(corners)

    if not land.empty:
        folium.GeoJson(
            land,
            name="Mapped land inside the box",
            style_function=lambda _: {
                "color": "#555b62", "weight": 1, "fillOpacity": 0.35
            },
        ).add_to(map_)

    add_cells(map_, "H3 water cells", water, "#2869a5")
    folium.Rectangle(corners, color="#163e61", weight=2, fill=False).add_to(map_)

    if centers:
        snapped = add_ports(map_, ports, water, centers, edges)
        start, goal = snapped

        def distance_km(cell, other):
            return h3.great_circle_distance(
                centers[cell], centers[other], unit="km"
            )

        def neighbors(cell):
            for neighbor in sorted(edges[cell]):
                yield neighbor, distance_km(cell, neighbor)

        result = astar(start, goal, neighbors, distance_km)
        baseline = ucs(start, goal, neighbors)
        astar_distance = (
            f"{result.distance_km:,.2f} km"
            if result.distance_km is not None
            else "No route"
        )
        ucs_distance = (
            f"{baseline.distance_km:,.2f} km"
            if baseline.distance_km is not None
            else "No route"
        )

        stats_box = Element(f"""
            <div style="
                position: fixed; bottom: 28px; right: 16px; z-index: 1000;
                background: white; padding: 10px 14px; border-radius: 8px;
                box-shadow: 0 1px 6px #0004; font: 14px/1.5 sans-serif;
            ">
                <strong>Search results</strong><br>
                A* &nbsp; {astar_distance} · {result.expanded:,} cells expanded<br>
                UCS &nbsp; {ucs_distance} · {baseline.expanded:,} cells expanded
            </div>
        """)
        map_.get_root().html.add_child(stats_box)

        route_line = None

        if result.path and len(result.path) > 1:
            route_coordinates = [centers[cell] for cell in result.path]
            route_line = folium.PolyLine(
                route_coordinates,
                color="#d73027",
                weight=5,
                smooth_factor=0,
                tooltip=f"A* route · {result.distance_km:.2f} km",
            ).add_to(map_)
        add_search_animation(map_, result, route_line)
    else:
        for name, lat, lon in ports:
            folium.Marker((lat, lon), tooltip=name).add_to(map_)

    summary = (
        f"{ports[0][0]} → {ports[1][0]} · "
        f"{len(islands):,} candidates · "
        f"H3 resolution {resolution} · "
        f"{len(water):,} navigable cells · "
        f"Search area expanded {expansions} times"
    )
    return map_, summary


def create_app(default_seed, resolution):
    app = Flask(__name__)

    @app.get("/")
    def index():
        selected = request.args.get("resolution", type=int)
        active_resolution = selected if selected in (6, 7) else resolution

        try:
            seed = int(request.args.get("seed", default_seed))
        except ValueError:
            return render_template_string(
                PAGE,
                seed=default_seed,
                resolution=active_resolution,
                summary="Enter an integer seed.",
            ), 400

        map_, summary = make_map(seed, active_resolution)

        checked_6 = "checked" if active_resolution == 6 else ""
        checked_7 = "checked" if active_resolution == 7 else ""
        grid_selector = Element(f"""
            <form method="get" action="/" target="_top"
                  style="position: fixed; top: 12px; right: 12px; z-index: 1000;
                         background: white; padding: 10px 14px; border-radius: 8px;
                         box-shadow: 0 1px 6px #0004; font: 14px/1.6 sans-serif;">
                <strong>Grid</strong>
                <input type="hidden" name="seed" value="{seed}">
                <label style="display: block">
                    <input type="radio" name="resolution" value="6"
                           onchange="this.form.submit()" {checked_6}>
                    H3 (bigger cells)
                </label>
                <label style="display: block">
                    <input type="radio" name="resolution" value="7"
                           onchange="this.form.submit()" {checked_7}>
                    H3 (smaller cells)
                </label>
                <label style="display: block">
                    <input type="radio" name="resolution" disabled>
                    S2
                </label>
            </form>
        """)
        map_.get_root().html.add_child(grid_selector)

        return render_template_string(
            PAGE,
            seed=seed,
            resolution=active_resolution,
            summary=summary,
            map_html=map_.get_root().render(),
        )
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--resolution", type=int, choices=range(8), default=6)
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--output", type=Path, help="Save one map as HTML.")
    args = parser.parse_args()

    for path in LAND_PATHS:
        if not path.is_file():
            parser.error(f"Missing land data: {path}")

    if args.output:
        map_, summary = make_map(args.seed, args.resolution)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        map_.save(str(args.output))
        print(summary)
        print(f"Saved {args.output}")
    else:
        create_app(args.seed, args.resolution).run(
            host="127.0.0.1", port=args.port
        )


if __name__ == "__main__":
    main()
