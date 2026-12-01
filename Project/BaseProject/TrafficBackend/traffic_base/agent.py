from mesa.discrete_space import CellAgent, FixedAgent

# Direction names (as in mapDictionary.json) -> (dx, dy) in grid coordinates.
# The grid origin is the bottom-left corner, so "Up" increases y.
DIRECTIONS = {"Up": (0, 1), "Down": (0, -1), "Left": (-1, 0), "Right": (1, 0)}
OPPOSITE = {"Up": "Down", "Down": "Up", "Left": "Right", "Right": "Left"}


class Car(CellAgent):
    """
    Car. Drives along the roads towards a destination. It follows the
    direction of the roads (the route comes from the model's road graph) and
    waits for red lights, other cars and pedestrians.
    """

    # Steps a car waits behind another car before looking for another route
    PATIENCE = 5

    def __init__(self, model, cell):
        """
        Creates a new car.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.direction = model.road_dir.get(cell.coordinate, "Right")
        self.destination = None
        self.path = []
        self.blocked_steps = 0
        self.trips = 0
        self.new_trip()

    def new_trip(self):
        """
        Picks a random destination that can be reached from the current cell
        and plans the route. Returns False if no destination is reachable.
        """
        destinations = list(self.model.destinations)
        self.model.random.shuffle(destinations)
        for destination in destinations:
            path = self.model.find_path(
                self.cell.coordinate, destination.cell.coordinate
            )
            if path:
                self.destination = destination
                self.path = path[1:]
                self.blocked_steps = 0
                return True
        self.destination = None
        self.path = []
        return False

    def blocker(self, cell):
        """
        Returns what prevents the car from entering the cell
        ("car", "pedestrian", "light") or None if it is free.
        """
        reason = None
        for agent in cell.agents:
            if isinstance(agent, Car):
                return "car"
            # Pedestrians waiting at a destination are not on the road, so
            # they do not stop a car that arrives there
            if isinstance(agent, Pedestrian) and cell.coordinate in self.model.road_dir:
                reason = "pedestrian"
            elif isinstance(agent, Traffic_Light) and not agent.state:
                reason = reason or "light"
        return reason

    def step(self):
        """
        Moves one cell along the planned route if the next cell is free.
        """
        if self.destination is None and not self.new_trip():
            return

        # Arrived: count the trip and start a new one somewhere else.
        # (The same agent is reused so the ids seen by the client stay fixed.)
        if self.cell.coordinate == self.destination.cell.coordinate:
            self.trips += 1
            self.model.arrived += 1
            self.model.respawn(self)
            return

        if not self.path and not self.new_trip():
            return

        next_cell = self.model.cell_at(self.path[0])
        reason = self.blocker(next_cell)

        if reason is None:
            self.cell = next_cell
            self.path.pop(0)
            self.direction = self.model.road_dir.get(
                next_cell.coordinate, self.direction
            )
            self.blocked_steps = 0
            return

        self.blocked_steps += 1
        # Stuck behind another car for too long: try a route that avoids it
        if reason == "car" and self.blocked_steps >= self.PATIENCE:
            path = self.model.find_path(
                self.cell.coordinate,
                self.destination.cell.coordinate,
                avoid={next_cell.coordinate},
            )
            if path:
                self.path = path[1:]
                self.blocked_steps = 0


class Pedestrian(CellAgent):
    """
    Pedestrian. Walks between destination points. The map has no sidewalks, so
    it walks over roads and destination cells (never through buildings), in
    any direction. It only steps onto a cell with no car and with no car about
    to enter it; cars in turn wait for pedestrians.
    """

    SLOWDOWN = 2  # moves once every SLOWDOWN steps (slower than a car)
    MAX_WALK = 10  # preferred maximum length of a walk, in cells
    PATIENCE = 6  # steps waiting before choosing another place to go

    def __init__(self, model, cell):
        """
        Creates a new pedestrian.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.path = []
        self.rest = 0
        self.waiting = 0
        self.new_goal()

    def new_goal(self):
        """
        Picks a destination point to walk to, preferring short walks.
        """
        goals = [d for d in self.model.destinations if d.cell is not self.cell]
        self.model.random.shuffle(goals)
        best = None
        for goal in goals:
            path = self.model.find_walk_path(
                self.cell.coordinate, goal.cell.coordinate
            )
            if not path:
                continue
            if best is None or len(path) < len(best):
                best = path
            if len(path) - 1 <= self.MAX_WALK:
                break
        self.path = best[1:] if best else []
        self.waiting = 0

    def is_safe(self, cell):
        """
        A cell is safe if it has no car and no car is about to drive into it.
        """
        if any(isinstance(a, Car) for a in cell.agents):
            return False
        x, y = cell.coordinate
        for name, (dx, dy) in DIRECTIONS.items():
            behind = self.model.cell_or_none((x - dx, y - dy))
            if behind is None:
                continue
            for agent in behind.agents:
                if isinstance(agent, Car) and agent.direction == name:
                    return False
        return True

    def make_way(self, blocked_cell):
        """
        The cars in the way may be waiting for this pedestrian, so neither
        could move. Step aside to a neighbor cell without cars (preferably a
        safe one that is off the road), rest a moment and plan the walk again.
        If it is boxed in by cars, it goes to a random destination point
        (like entering a building).
        """
        x, y = self.cell.coordinate
        options = []
        for dx, dy in DIRECTIONS.values():
            cell = self.model.cell_or_none((x + dx, y + dy))
            if (
                cell is not None
                and cell is not blocked_cell
                and cell.coordinate in self.model.walk_graph
                and not any(isinstance(a, Car) for a in cell.agents)
            ):
                options.append(cell)

        safe = [c for c in options if self.is_safe(c)]
        off_road = [c for c in safe if c.coordinate not in self.model.road_dir]
        if off_road or safe or options:
            self.cell = self.model.random.choice(off_road or safe or options)
        else:
            self.cell = self.model.random.choice(self.model.destinations).cell
        self.path = []
        self.waiting = 0

    def step(self):
        """
        Walks one cell towards the goal, rests a bit when it arrives.
        """
        if self.model.steps % self.SLOWDOWN != 0:
            return

        if self.rest > 0:
            self.rest -= 1
            return

        if not self.path:
            self.rest = self.random.randint(3, 8)
            self.new_goal()
            return

        next_cell = self.model.cell_at(self.path[0])
        if self.is_safe(next_cell):
            self.cell = next_cell
            self.path.pop(0)
            self.waiting = 0
        else:
            self.waiting += 1
            if self.waiting >= self.PATIENCE:
                self.make_way(next_cell)


class Traffic_Light(FixedAgent):
    """
    Traffic light. Where the traffic lights are in the grid.
    """

    def __init__(self, model, cell, state=False, timeToChange=10):
        """
        Creates a new Traffic light.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: Whether the traffic light is green (True) or red (False)
            timeToChange: After how many step should the traffic light change color
        """
        super().__init__(model)
        self.cell = cell
        self.state = state
        self.timeToChange = timeToChange
        # Direction of the road it controls, set by the model from the map
        self.direction = None

    def step(self):
        """
        To change the state (green or red) of the traffic light in case you consider the time to change of each traffic light.
        """
        if self.model.steps % self.timeToChange == 0:
            self.state = not self.state


class Destination(FixedAgent):
    """
    Destination agent. Where each car should go.
    """

    def __init__(self, model, cell):
        """
        Creates a new destination agent
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell


class Obstacle(FixedAgent):
    """
    Obstacle agent. These are the buildings: cars and pedestrians cannot enter them.
    """

    def __init__(self, model, cell):
        """
        Creates a new obstacle.

        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell


class Road(FixedAgent):
    """
    Road agent. Determines where the cars can move, and in which direction.
    """

    def __init__(self, model, cell, direction="Left"):
        """
        Creates a new road.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            direction: Direction of the traffic on this cell
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction
