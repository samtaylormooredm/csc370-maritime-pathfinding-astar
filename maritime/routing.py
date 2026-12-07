import heapq
from itertools import count

"""Shared interface for the search algorithm and water graph."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

Cell = str
Neighbors = Callable[[Cell], Iterable[tuple[Cell, float]]]
Heuristic = Callable[[Cell, Cell], float]


@dataclass(frozen=True)
class SearchResult:
    """Search outcome, including expansions even when no route exists."""

    path: tuple[Cell, ...] | None
    distance_km: float | None
    expanded: int
    expansion_order: tuple[Cell, ...] = ()



def astar(
    start: Cell,
    goal: Cell,
    neighbors: Neighbors,
    heuristic: Heuristic,
) -> SearchResult:

    frontier = []
    tie_breaker = count()

    heapq.heappush(
        frontier,
        (heuristic(start, goal), next(tie_breaker), 0.0, start)
    )

    best_cost = {start: 0.0}
    came_from = {}
    expanded = 0
    expansion_order = []

    while frontier:
        _, _, current_cost, current = heapq.heappop(frontier)

        # Skip
        if current_cost > best_cost[current]:
            continue

        # Checking
        if current == goal:
            path = [current]

            while current in came_from:
                current = came_from[current]
                path.append(current)

            path.reverse()

            return SearchResult(
                path=tuple(path),
                distance_km=current_cost,
                expanded=expanded,
                expansion_order=tuple(expansion_order),
            )

        expanded += 1
        expansion_order.append(current)

        # neighboring cells
        for neighbor, distance in neighbors(current):
            new_cost = current_cost + distance

            if new_cost < best_cost.get(neighbor, float("inf")):
                best_cost[neighbor] = new_cost
                came_from[neighbor] = current

                priority = new_cost + heuristic(neighbor, goal)

                heapq.heappush(
                    frontier,
                    (priority, next(tie_breaker), new_cost, neighbor)
                )

    return SearchResult(
        path=None,
        distance_km=None,
        expanded=expanded,
        expansion_order=tuple(expansion_order),
    )

def ucs(
    start: Cell,
    goal: Cell,
    neighbors: Neighbors,
) -> SearchResult:
    return astar(
        start,
        goal,
        neighbors,
        lambda cell, goal: 0.0,
    )
