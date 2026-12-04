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
    Road,
    Traffic_Light,
)


class CityModel(Model):
    """
    Creates a model based on a city map.

    A new car is added at each free starting point (the road cells at the
    corners of the map) when the simulation starts and then every
    SPAWN_INTERVAL steps. The cars are removed when they reach their
    destination. The simulation stops (running = False) when a car has to be
    added and none of the starting points is free.

    Args:
        seed: Random seed for the model
    """

    # Steps between the arrival of new cars
    SPAWN_INTERVAL = 10

    def __init__(self, seed=42):

        super().__init__(seed=seed)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        dataDictionary = json.load(open("city_files/mapDictionary.json"))

        self.traffic_lights = []
        self.destinations = []
        self.arrived = 0  # Number of cars that reached their destination
        self.cars_added = 0  # Number of cars added to the environment
        self.road_dir = {}  # (x, y) -> direction name of every drivable cell
        self.spawn_cells = []  # Starting points: road cells (no lights) where cars appear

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

        # The starting points are the road cells at the four corners of the map
        # (this runs before the lights are placed on the roads, so they are not used)
        corners = [
            (0, 0),
            (self.width - 1, 0),
            (0, self.height - 1),
            (self.width - 1, self.height - 1),
        ]
        self.spawn_cells = [self.grid[c] for c in corners if c in self.road_dir]

        self._set_light_directions()
        self._build_graphs()

        # The first cars appear when the simulation starts
        self.running = True
        if self.spawn_cars() == 0:
            self.stop("no car could be added at the starting points")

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
        direction of the roads).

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

    # ------------------------------------------------------------------
    # Cars
    # ------------------------------------------------------------------
    def spawn_cars(self):
        """
        Adds a car at each starting point that is free (without a car).
        A car that has no reachable destination is not added.
        Returns how many cars were added.
        """
        added = 0
        for cell in self.spawn_cells:
            if any(isinstance(agent, Car) for agent in cell.agents):
                continue
            car = Car(self, cell)
            if car.destination is None:
                car.remove()
                continue
            added += 1
        self.cars_added += added
        return added

    def stop(self, reason):
        """Stops the simulation: the model does not advance anymore."""
        self.running = False
        print(f"Simulation stopped at step {self.steps}: {reason}.")

    def step(self):
        """Advance the model by one step."""
        if not self.running:
            return

        # Lights change first so every car sees the same state this step
        for light in self.traffic_lights:
            light.step()
        self.agents.select(lambda a: isinstance(a, Car)).shuffle_do("step")

        # Every SPAWN_INTERVAL steps new cars enter the environment
        if self.steps % self.SPAWN_INTERVAL == 0 and self.spawn_cars() == 0:
            self.stop("no more cars can be added at the starting points")

        print(self.steps)
        if self.steps % 10 == 0:
            import requests
            url = "http://10.49.12.56:5000/api/"
            endpoint = "attempt"

            data = {
                "year" : 2026,
                "classroom" : 321,
                "name" : "Pau y Nico",
                "current_cars": self.cars_added - self.arrived,
                "total_arrived": self.arrived
            }

            headers = {
                "Content-Type": "application/json"
            }


            response = requests.post(url+endpoint, data=json.dumps(data), headers=headers)

            print("Request " + "successful" if response.status_code == 200 else "failed", "Status code:", response.status_code)
            print("Response:", response.json())