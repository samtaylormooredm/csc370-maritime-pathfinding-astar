
from maritime.routing import astar, ucs
from maritime.toy_graph import neighbors


def heuristic(cell, goal):
    estimates = {
        "A": 7.0,
        "B": 3.0,
        "D": 0.0,
        "E": 0.0,
    }
    return estimates[cell]


result = astar("A", "D", neighbors, heuristic)
baseline = ucs("A", "D", neighbors)

print("A*:", result)
print("UCS:", baseline)

assert result.path == ("A", "B", "D")
assert result.distance_km == 8.0
assert baseline.distance_km == 8.0

# Start and goal are identical
same = ucs("A", "A", neighbors)
assert same.path == ("A",)
assert same.distance_km == 0.0
assert same.expanded == 0

# Unreachable destination
unreachable = ucs("D", "E", neighbors)
assert unreachable.path is None
assert unreachable.distance_km is None

print("All tests passed!")
