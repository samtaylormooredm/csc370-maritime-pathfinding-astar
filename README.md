# Maritime Pathfinding with A*

CSC 370 final project by Samantha Taylormoore and Rafae Kamran. This project explores port-to-port pathfinding in the Aegean Sea using an H3 water graph. The goal is to find short routes that avoid mapped land and compare how many cells A* and uniform-cost search expand.

## Setup

From the repository root, create a virtual environment and install the dependencies. Use Python 3.12.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Download the Natural Earth land and minor-island layers. Keep both files as ZIPs.

```bash
mkdir -p data/raw

curl -fL https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_land.zip \
  -o data/raw/ne_10m_land.zip

curl -fL https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_minor_islands.zip \
  -o data/raw/ne_10m_minor_islands.zip
```

## Run the seeded map

```bash
python -m maritime.seeded_map
```

Open [the map on localhost](http://127.0.0.1:8002/). Enter an integer seed and click **Generate** to select two islands, place a synthetic port on each coastline, and show the H3 water cells inside a padded rectangle around both islands. The same seed reproduces the same pair with the same data.

The map starts at seed `42`. By default, it compares the A* route distances at H3 resolutions 6 and 7 and shows the shorter route. If only one resolution finds a route, the map shows that one. Equal distances or two unsuccessful searches default to resolution 6.

Use the **Grid** control to switch resolutions for the current seed. With the default startup command, **Generate** compares both resolutions again. To use a fixed default resolution, pass `--resolution 6` or `--resolution 7`.
