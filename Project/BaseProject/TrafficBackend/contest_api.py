# Client for the contest API (POST /api/validate_attempt).
# Runs the simulation and sends its result as the attempt.
# Usage (from TrafficBackend): python contest_client.py [steps] [seed]

import os
import sys
import json
import requests
from traffic_base.agent import Car
from traffic_base.model import CityModel

# Contest URL (CONTEST_API_URL changes it without touching the code)
url = os.environ.get("CONTEST_API_URL", "http://localhost:5000/api/")
endpoint = "validate_attempt"

steps = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 42

# Run the simulation
model = CityModel(seed=seed)
while model.running and model.steps < steps:
    model.step()

current_cars = sum(1 for a in model.agents if isinstance(a, Car))
print(f"Step {model.steps}: {current_cars} cars, {model.arrived} arrived, {model.cars_added} added")

data = {
    "year" : 2026,
    "classroom" : 321,
    "name" : "Equipo 8",
    "current_cars": current_cars,
    "total_arrived": model.arrived,
    "total_spawned": model.cars_added
}

headers = {
    "Content-Type": "application/json"
}

print("Sending:", data)
try:
    response = requests.post(url+endpoint, data=json.dumps(data), headers=headers, timeout=10)
except requests.exceptions.ConnectionError:
    sys.exit(f"Could not connect to {url}. Check the URL (CONTEST_API_URL) and that the contest server is on.")

print("Request " + ("successful" if response.status_code == 200 else "failed"), "Status code:", response.status_code)
print("Response:", response.json())