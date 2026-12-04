# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Python flask server to interact with webGL.
# Octavio Navarro. 2024

import os
from flask import Flask, request, jsonify
from flask_cors import CORS, cross_origin
from traffic_base.agent import *
from traffic_base.model import CityModel

# Size of the board:
width = 28
height = 28
# The model exists from the start, so the server answers even if the page
# did not call /init (for example, after the server was restarted).
# /init creates a new one every time the page is loaded.
cityModel = CityModel()
currentStep = 0

# This application will be used to interact with WebGL
app = Flask("Traffic example")
cors = CORS(app, origins=["http://localhost"])


def getPositions(agentType, extra=None):
    """
    Returns a list with the id and position of every agent of the given type.
    The y coordinate is set to 1, since the agents are in a 3D world. The z
    coordinate corresponds to the row (y coordinate) of the grid in mesa.
    The extra function can add more fields to each agent.
    """
    positions = []
    for agent in cityModel.agents:
        if isinstance(agent, agentType) and agent.cell is not None:
            x, y = agent.cell.coordinate
            item = {"id": str(agent.unique_id), "x": x, "y": 1, "z": y}
            if extra is not None:
                item.update(extra(agent))
            positions.append(item)
    return positions


# This route will be used to send the parameters of the simulation to the server.
# The servers expects a POST request with the parameters in a.json.
@app.route("/init", methods=["GET", "POST"])
@cross_origin()
def initModel():
    global currentStep, cityModel, width, height

    if request.method == "POST":
        try:
            width = int(request.json.get("width"))
            height = int(request.json.get("height"))

        except Exception as e:
            print(e)
            return jsonify({"message": "Error initializing the model"}), 500

    currentStep = 0
    print(f"Model parameters:{width, height}")

    # Create the model. The cars are added by the model: at the starting
    # points when it starts and then every few steps.
    cityModel = CityModel()

    # Return a message to saying that the model was created successfully.
    # It also tells the current number of steps between new cars, so the
    # slider of the frontend starts with the right value.
    return jsonify(
        {
            "message": f"Parameters recieved, model initiated.\nSize: {width}x{height}",
            "spawnInterval": cityModel.SPAWN_INTERVAL,
        }
    )


# This route changes how many steps pass between the arrival of new cars.
# It expects a POST request with {"interval": <number of steps, 1 or more>}.
@app.route("/setSpawnInterval", methods=["POST"])
@cross_origin()
def setSpawnInterval():
    if cityModel is None:
        return jsonify({"message": "The model has not been initialized"}), 400
    try:
        interval = int(request.json.get("interval"))
        if interval < 1:
            raise ValueError("The interval must be 1 or more")
    except Exception as e:
        print(e)
        return jsonify({"message": "Invalid interval"}), 400

    # Setting it on the model hides the default value of the class
    cityModel.SPAWN_INTERVAL = interval
    return jsonify(
        {"message": f"New cars every {interval} steps.", "spawnInterval": interval}
    )


# This route will be used to get the positions of the cars
@app.route("/getAgents", methods=["GET"])
@cross_origin()
def getAgents():
    try:
        return jsonify(
            {"positions": getPositions(Car, lambda a: {"direction": a.direction})}
        )
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the agent positions"}), 500


# This route will be used to get the positions and state of the traffic lights.
# "state" is true when the light is green.
@app.route("/getTrafficLights", methods=["GET"])
@cross_origin()
def getTrafficLights():
    try:
        return jsonify(
            {
                "positions": getPositions(
                    Traffic_Light,
                    lambda a: {"state": a.state, "direction": a.direction},
                )
            }
        )
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the traffic light positions"}), 500


# This route will be used to get the positions of the destinations
@app.route("/getDestinations", methods=["GET"])
@cross_origin()
def getDestinations():
    try:
        return jsonify({"positions": getPositions(Destination)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the destination positions"}), 500


# This route will be used to get the positions of the roads and their direction
@app.route("/getRoads", methods=["GET"])
@cross_origin()
def getRoads():
    try:
        return jsonify(
            {"positions": getPositions(Road, lambda a: {"direction": a.direction})}
        )
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the road positions"}), 500


# This route will be used to get the positions of the obstacles (the buildings)
@app.route("/getObstacles", methods=["GET"])
@cross_origin()
def getObstacles():
    try:
        return jsonify({"positions": getPositions(Obstacle)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with obstacle positions"}), 500


# This route will be used to update the model
@app.route("/update", methods=["GET"])
@cross_origin()
def updateModel():
    global currentStep, cityModel
    try:
        # Update the model and return a message to WebGL saying that the model was updated successfully
        # Once the simulation has stopped the model does not advance anymore
        if cityModel.running:
            cityModel.step()
            currentStep += 1
        return jsonify(
            {
                "message": f"Model updated to step {currentStep}.",
                "currentStep": currentStep,
                "arrived": cityModel.arrived,
                "carsAdded": cityModel.cars_added,
                # false when no more cars can be added: the simulation is over
                "running": cityModel.running,
            }
        )
    except Exception as e:
        print(e)
        return jsonify({"message": "Error during step."}), 500


if __name__ == "__main__":
    # Run the flask server in port 8585
    host = os.environ.get("FLASK_HOST", "localhost")
    port = int(os.environ.get("FLASK_PORT", "8585"))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() in (
        "1",
        "true",
        "yes",
    )
    app.run(host=host, port=port, debug=debug)