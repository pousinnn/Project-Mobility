import json

import networkx as nx
from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid

from .agent import (
    DIRECTIONS,
    OPPOSITE,
    Car,
    Destination,
    Obstacle,
    Pedestrian,
    Road,
    Traffic_Light,
)


class CityModel(Model):
    """
    Creates a model based on a city map.

    Args:
        N: Number of cars in the simulation
        seed: Random seed for the model
        num_pedestrians: Number of pedestrians in the simulation
    """

    def __init__(self, N, seed=42, num_pedestrians=3):

        super().__init__(seed=seed)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        dataDictionary = json.load(open("city_files/mapDictionary.json"))

        self.num_agents = N
        self.traffic_lights = []
        self.destinations = []
        self.arrived = 0  # Number of trips completed by all the cars
        self.road_dir = {}  # (x, y) -> direction name of every drivable cell
        self.spawn_cells = []  # Road cells (no lights) where cars can appear

        # Load the map file. The map file is a text file where each character represents an agent.
        with open("city_files/2025_base.txt") as baseFile:
            lines = [line.strip() for line in baseFile.readlines() if line.strip()]
            self.width = len(lines[0])
            self.height = len(lines)

            self.grid = OrthogonalMooreGrid(
                [self.width, self.height], capacity=100, torus=False
            )

            # Goes through each character in the map file and creates the corresponding agent.
            for r, row in enumerate(lines):
                for c, col in enumerate(row):

                    cell = self.grid[(c, self.height - r - 1)]

                    if col in ["v", "^", ">", "<"]:
                        Road(self, cell, dataDictionary[col])
                        self.road_dir[cell.coordinate] = dataDictionary[col]
                        self.spawn_cells.append(cell)

                    elif col in ["S", "s"]:
                        agent = Traffic_Light(
                            self,
                            cell,
                            False if col == "S" else True,
                            int(dataDictionary[col]),
                        )
                        self.traffic_lights.append(agent)

                    elif col == "#":
                        Obstacle(self, cell)

                    elif col == "D":
                        self.destinations.append(Destination(self, cell))

        self._set_light_directions()
        self._build_graphs()

        # Cars and pedestrians
        for _ in range(N):
            self.spawn_car()

        for _ in range(num_pedestrians):
            if self.destinations:
                Pedestrian(self, self.random.choice(self.destinations).cell)

        self.running = True

    # ------------------------------------------------------------------
    # Map helpers
    # ------------------------------------------------------------------
    def cell_or_none(self, coordinate):
        """Returns the cell at the coordinate, or None if it is outside the grid."""
        x, y = coordinate
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.grid[(x, y)]
        return None

    def cell_at(self, coordinate):
        return self.grid[coordinate]

    def _set_light_directions(self):
        """
        A traffic light sits on a road cell, but the map does not say in which
        direction. It is the direction of the neighbor road that drives into
        the light or, failing that, of the neighbor road that the light feeds.
        """
        pending = list(self.traffic_lights)
        while pending:
            unresolved = []
            for light in pending:
                direction = self._infer_direction(light.cell.coordinate)
                if direction is None:
                    unresolved.append(light)
                else:
                    light.direction = direction
                    self.road_dir[light.cell.coordinate] = direction
            if len(unresolved) == len(pending):
                # Not next to any road (stray light in the map): cars never use it
                for light in unresolved:
                    print(f"Warning: traffic light at {light.cell.coordinate} is not on a road")
                break
            pending = unresolved

    def _infer_direction(self, coordinate):
        x, y = coordinate
        # Neighbor that drives into the light
        for name, (dx, dy) in DIRECTIONS.items():
            neighbor = (x - dx, y - dy)
            if self.road_dir.get(neighbor) == name:
                return name
        # Neighbor that the light drives into
        for name, (dx, dy) in DIRECTIONS.items():
            neighbor = (x + dx, y + dy)
            if self.road_dir.get(neighbor) == name:
                return name
        return None

    def _build_graphs(self):
        """
        Builds the graph the cars use to find routes (directed, follows the
        direction of the roads) and the one for pedestrians (undirected).

        A car on a cell can move to a neighbor road cell that is ahead of it
        (straight or diagonal, which allows turns) and does not go the
        opposite way, or sideways to a lane with the same direction. A
        destination can be entered from any orthogonal road cell.
        """
        graph = nx.DiGraph()
        graph.add_nodes_from(self.road_dir)

        for (x, y), name in self.road_dir.items():
            fx, fy = DIRECTIONS[name]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (dx, dy) == (0, 0):
                        continue
                    other = self.road_dir.get((x + dx, y + dy))
                    if other is None or other == OPPOSITE[name]:
                        continue
                    forward = dx * fx + dy * fy
                    if forward > 0:
                        weight = 1.5 if dx != 0 and dy != 0 else 1
                    elif forward == 0 and other == name:
                        weight = 3  # lane change
                    else:
                        continue
                    graph.add_edge((x, y), (x + dx, y + dy), weight=weight)

        for destination in self.destinations:
            x, y = destination.cell.coordinate
            for dx, dy in DIRECTIONS.values():
                if (x + dx, y + dy) in self.road_dir:
                    graph.add_edge((x + dx, y + dy), (x, y), weight=1)

        self.graph = graph

        walkable = set(self.road_dir) | {d.cell.coordinate for d in self.destinations}
        walk = nx.Graph()
        walk.add_nodes_from(walkable)
        for x, y in walkable:
            for dx, dy in ((1, 0), (0, 1)):
                if (x + dx, y + dy) in walkable:
                    walk.add_edge((x, y), (x + dx, y + dy))
        self.walk_graph = walk

    def find_path(self, source, target, avoid=()):
        """
        Cheapest route for a car (A*) as a list of coordinates (source
        included), or None. Cells in avoid are not used.
        """
        graph = self.graph
        blocked = set(avoid) - {source, target}
        if blocked:
            graph = nx.restricted_view(graph, blocked, [])
        try:
            return nx.astar_path(
                graph, source, target, heuristic=self._distance, weight="weight"
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None

    @staticmethod
    def _distance(a, b):
        """
        A* heuristic: Chebyshev distance. It never overestimates the cost,
        since every move changes a coordinate by at most 1 and costs at least 1.
        """
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    def find_walk_path(self, source, target):
        """Shortest walk for a pedestrian as a list of coordinates, or None."""
        try:
            return nx.shortest_path(self.walk_graph, source, target)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None

    # ------------------------------------------------------------------
    # Cars
    # ------------------------------------------------------------------
    def free_road_cell(self):
        """A random road cell with no car or pedestrian on it, or None."""
        free = [
            cell
            for cell in self.spawn_cells
            if not any(isinstance(a, (Car, Pedestrian)) for a in cell.agents)
        ]
        return self.random.choice(free) if free else None

    def spawn_car(self):
        cell = self.free_road_cell()
        if cell is not None:
            return Car(self, cell)
        return None

    def respawn(self, car):
        """Puts a car that arrived at a new free place, with a new destination."""
        cell = self.free_road_cell()
        if cell is not None:
            car.cell = cell
            car.direction = self.road_dir.get(cell.coordinate, car.direction)
        car.new_trip()

    def step(self):
        """Advance the model by one step."""
        # Lights change first so every car sees the same state this step
        for light in self.traffic_lights:
            light.step()
        self.agents.select(lambda a: isinstance(a, (Car, Pedestrian))).shuffle_do("step")