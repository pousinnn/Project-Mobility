# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Python flask server to interact with webGL.
# Octavio Navarro. 2024

import os
from flask import Flask, request, jsonify
from flask_cors import CORS, cross_origin
from traffic_base.agent import *
from traffic_base.model import CityModel

# Size of the board:
number_agents = 10
number_pedestrians = 3
width = 28
height = 28
cityModel = None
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
    global currentStep, cityModel, number_agents, number_pedestrians, width, height

    if request.method == "POST":
        try:
            number_agents = int(request.json.get("NAgents"))
            number_pedestrians = int(
                request.json.get("NPedestrians", number_pedestrians)
            )
            width = int(request.json.get("width"))
            height = int(request.json.get("height"))
            currentStep = 0

        except Exception as e:
            print(e)
            return jsonify({"message": "Error initializing the model"}), 500

    print(f"Model parameters:{number_agents, number_pedestrians, width, height}")

    # Create the model using the parameters sent by the application
    cityModel = CityModel(number_agents, num_pedestrians=number_pedestrians)

    # Return a message to saying that the model was created successfully
    return jsonify(
        {"message": f"Parameters recieved, model initiated.\nSize: {width}x{height}"}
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


# This route will be used to get the positions of the pedestrians
@app.route("/getPedestrians", methods=["GET"])
@cross_origin()
def getPedestrians():
    try:
        return jsonify({"positions": getPositions(Pedestrian)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the pedestrian positions"}), 500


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
        cityModel.step()
        currentStep += 1
        return jsonify(
            {
                "message": f"Model updated to step {currentStep}.",
                "currentStep": currentStep,
                "arrived": cityModel.arrived,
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