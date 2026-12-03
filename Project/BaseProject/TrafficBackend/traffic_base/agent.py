from mesa.discrete_space import CellAgent, FixedAgent

# Direction names (as in mapDictionary.json) -> (dx, dy) in grid coordinates.
# The grid origin is the bottom-left corner, so "Up" increases y.
DIRECTIONS = {"Up": (0, 1), "Down": (0, -1), "Left": (-1, 0), "Right": (1, 0)}
OPPOSITE = {"Up": "Down", "Down": "Up", "Left": "Right", "Right": "Left"}


class Car(CellAgent):
    """
    Car. Drives along the roads towards a destination. It follows the
    direction of the roads (the route comes from the model's road graph) and
    waits for red lights and other cars. When it reaches its destination it is
    removed from the environment.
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
        ("car", "light") or None if it is free.
        """
        reason = None
        for agent in cell.agents:
            if isinstance(agent, Car):
                return "car"
            if isinstance(agent, Traffic_Light) and not agent.state:
                reason = "light"
        return reason

    def step(self):
        """
        Moves one cell along the planned route if the next cell is free.
        """
        if self.destination is None and not self.new_trip():
            return

        # Arrived: the car leaves the environment
        if self.cell.coordinate == self.destination.cell.coordinate:
            self.model.arrived += 1
            self.remove()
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
    Obstacle agent. These are the buildings: cars cannot enter them.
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