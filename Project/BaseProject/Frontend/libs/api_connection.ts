/*
 * Functions to connect to an external API to get the coordinates of agents
 *
 * Gilberto Echeverria
 * 2026-09-04
 */


'use strict';

import type { Arrays } from 'twgl-base.js';
import { randomColor } from '../libs/color.ts';
import { Object3DProgram } from './object3d_multi_shader';
import { Scene } from '../libs/scene_multi_shader.js';

// Define the agent server URI
const agent_server_uri = "http://localhost:8585/";

// Initialize arrays to store agents and obstacles
export const agents: Object3DProgram[] = [];
export const obstacles: Object3DProgram[] = [];
export const trafficLights: Object3DProgram[] = [];

// False when the server says that no more cars can be added: the simulation
// is over and the scene stops asking for new steps.
export let simulationRunning = true;

// Moment (performance.now) when the last positions of the agents were applied.
// The scene uses it to know how far the agents are between two cells.
export let lastAgentsUpdate = 0;

// Numbers of the simulation, as reported by the server after each step.
// inMap is the cars that were added and have not arrived yet.
export const stats = { step: 0, spawned: 0, arrived: 0, inMap: 0 };

// Steps between the arrival of new cars, as set in the server. It is read when
// the model is initialized, and the scene uses it as the start of its slider.
export let spawnInterval = 10;

// Names of the models of a traffic light in green and in red.
// They are set the first time the traffic lights are requested.
let lightModels = { green: '', red: '' };

// Direction of the traffic -> (x, z) it moves towards. The z axis of the scene
// is the y axis of the grid in the server.
const FORWARD: { [direction: string]: [number, number] } = {
    Up: [0, 1], Down: [0, -1], Left: [-1, 0], Right: [1, 0],
};

// Largest distance (in cells) that an agent moves in one step: a diagonal
// is about 1.41. If an agent moves farther than this, it reappeared somewhere
// else (arrived at its destination, or was moved), so it must not slide there.
const MAX_STEP = 1.5;

// Define the data object to send to the server
const initData = {
    width: 28,
    height: 28
};


/* FUNCTIONS FOR THE INTERACTION WITH THE MESA SERVER */

/*
 * Initializes the agents model by sending a POST request to the agent server.
 */
export async function initAgentsModel() {
    simulationRunning = true;
    try {
        // Send a POST request to the agent server to initialize the model
        let response = await fetch(agent_server_uri + "init", {
            method: 'POST',
            headers: { 'Content-Type':'application/json' },
            body: JSON.stringify(initData)
        });

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON and log the message
            let result = await response.json();
            console.log(result.message);
            if (typeof result.spawnInterval === 'number') {
                spawnInterval = result.spawnInterval;
            }
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Changes how many steps pass between the arrival of new cars.
 * Only the traffic server has this route; the others answer with an error.
 */
export async function setSpawnInterval(interval: number) {
    try {
        let response = await fetch(agent_server_uri + "setSpawnInterval", {
            method: 'POST',
            headers: { 'Content-Type':'application/json' },
            body: JSON.stringify({ interval: Math.max(1, Math.round(interval)) })
        });

        if (response.ok) {
            let result = await response.json();
            console.log(result.message);
        }
    } catch (error) {
        console.log(error);
    }
}

/*
 * Retrieves the current positions of all agents from the agent server.
 */
export async function getAgents(
    scene: Scene,
    name: string,
) {
    try {
        // Send a GET request to the agent server to retrieve the agent positions
        let response = await fetch(agent_server_uri + "getAgents");

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON
            let result = await response.json();

            // Log the agent positions
            //console.log("getAgents positions: ", result.positions)

            // The cars that are no longer in the server reached their
            // destination: take them out of the scene
            for (let i = agents.length - 1; i >= 0; i--) {
                if (!result.positions.some((a: { id: string }) => a.id == agents[i].id)) {
                    scene.removeObject(name + agents[i].id);
                    agents.splice(i, 1);
                }
            }

            for (const agent of result.positions) {
                const current_agent = agents.find((object3d) => object3d.id == agent.id);

                if (current_agent == undefined) {
                    // A new car entered the environment: create it where it is,
                    // looking towards the direction of its road
                    const newAgent = scene.duplicateObject(name + agent.id, name, randomColor());
                    newAgent.id = agent.id;
                    newAgent.setPosition(agent.x, agent.y, agent.z);
                    const [fx, fz] = FORWARD[agent.direction] ?? FORWARD.Right;
                    newAgent.transforms.rr.y = Math.atan2(-fz, fx);
                    // Store the initial position and rotation
                    newAgent['oldPosArray'] = newAgent.posArray;
                    newAgent.oldRotY = newAgent.transforms.rr.y;
                    agents.push(newAgent);
                } else {
                    // Update the agent's position
                    const oldPos = current_agent.posArray;
                    current_agent.oldPosArray = oldPos;
                    current_agent.oldRotY = current_agent.transforms.rr.y;
                    current_agent.setPosition(agent.x, agent.y, agent.z);

                    // Turn the agent towards the direction it moved
                    // (the model looks towards +X when the rotation is 0)
                    const dx = agent.x - oldPos[0];
                    const dz = agent.z - oldPos[2];
                    if (Math.hypot(dx, dz) > MAX_STEP) {
                        // It reappeared somewhere else: show it there directly,
                        // without moving across the map or turning
                        current_agent.oldPosArray = current_agent.posArray;
                    } else if (dx != 0 || dz != 0) {
                        current_agent.transforms.rr.y = Math.atan2(-dz, dx);
                    }
                }
            }

            // The new positions are in place (this runs in the same task,
            // so no frame is drawn between the positions and this mark)
            lastAgentsUpdate = performance.now();
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

// Choose which building model (and which rotation) goes in each cell.
// It depends only on the coordinates, so the same cell always gets the
// same building.
function pickBuilding(x: number, z: number, count: number) {
    const h = (Math.imul(x, 73856093) ^ Math.imul(z, 19349663)) >>> 0;
    return { index: h % count, quarterTurns: (h >>> 8) % 4 };
}

/*
 * Retrieves the positions of the static objects from the agent server
 * (obstacles by default) and places a building in each one.
 * The building models are the ones in 'names', picked by cell.
 * The endpoint can also be 'getDestinations' for the traffic server.
 */
export async function getObstacles(
    scene: Scene,
    names: string[],
    endpoint: string = "getObstacles",
) {
    try {
        // Send a GET request to the agent server to retrieve the positions
        let response = await fetch(agent_server_uri + endpoint);

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON
            let result = await response.json();

            // Create new obstacles and add them to the obstacles array
            for (const obstacle of result.positions) {
                const { index, quarterTurns } = pickBuilding(obstacle.x, obstacle.z, names.length);
                const newObstacle = scene.duplicateObject(
                    `${endpoint}_${obstacle.id}`, names[index], randomColor());
                newObstacle.id = obstacle.id;
                newObstacle.meshName = names[index];
                newObstacle.setPosition(obstacle.x, obstacle.y, obstacle.z);
                newObstacle.transforms.rr.y = quarterTurns * Math.PI / 2;
                obstacles.push(newObstacle);
            }
            // Log the obstacles array
            //console.log("Obstacles:", obstacles);
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Retrieves the traffic lights from the agent server and places a model of a
 * traffic light in each one. It is called again after each step, to change
 * the model between green and red when the light changes.
 * The server must have the traffic lights (only the traffic server has).
 */
export async function getTrafficLights(
    scene: Scene,
    models: { green: string, red: string },
) {
    lightModels = models;
    // How far the lighthouse is from the center of the cell, so the boats can pass
    const SIDE = 0.40;
    try {
        let response = await fetch(agent_server_uri + "getTrafficLights");
        if (!response.ok) return;
        const result = await response.json();

        for (const light of result.positions) {
            const mesh = light.state ? models.green : models.red;
            const existing = trafficLights.find((l) => l.id == light.id);

            if (existing) {
                // Only the color of the light changes
                existing.meshName = mesh;
            } else {
                const [fx, fz] = FORWARD[light.direction] ?? FORWARD.Right;
                const newLight = scene.duplicateObject(`light_${light.id}`, mesh, randomColor());
                newLight.id = light.id;
                newLight.meshName = mesh;
                // The lighthouse stands on the side of the road, and its
                // windows face the cars that are arriving
                newLight.setPosition(light.x - fz * SIDE, light.y, light.z + fx * SIDE);
                newLight.transforms.rr.y = Math.atan2(fz, -fx);
                trafficLights.push(newLight);
            }
        }
    } catch (error) {
        console.log(error);
    }
}

/*
 * Builds the floor of the map as a single mesh:
 * - the roads (and the cells with traffic lights) are the river
 * - the cells with buildings get a floor of dirt
 * Returns null if the server did not give any cells.
 */
export async function getTerrain(): Promise<Arrays | null> {
    // Height of the floor under the buildings, and of the water surface.
    // The agents and the buildings stand on y = 0.5
    const GROUND_Y = 0.5;
    const WATER_Y = 0.56;

    const position: number[] = [];
    const normal: number[] = [];
    const color: number[] = [];
    // UVs follow the world coordinates, so the texture continues from one cell to the next
    const texcoord: number[] = [];
    // 0 = ground, 1 = water: tells the shader which texture to use
    const surface: number[] = [];

    // Add a flat square, 1 x 1, centered in (x, z)
    function addTile(
        x: number, z: number, y: number,
        c: [number, number, number], surfaceId: number
    ) {
        const corners = [
            [x - 0.5, z - 0.5], [x - 0.5, z + 0.5],
            [x + 0.5, z + 0.5], [x + 0.5, z - 0.5],
        ];
        for (const k of [0, 1, 2, 0, 2, 3]) {
            position.push(corners[k][0], y, corners[k][1]);
            normal.push(0, 1, 0);
            color.push(c[0], c[1], c[2], 1);
            texcoord.push(corners[k][0], corners[k][1]);
            surface.push(surfaceId);
        }
    }

    // Ask for the cells of one type. Servers without that endpoint are ignored.
    async function cellsOf(endpoint: string): Promise<{ x: number, z: number }[]> {
        try {
            const response = await fetch(agent_server_uri + endpoint);
            if (!response.ok) return [];
            return (await response.json()).positions ?? [];
        } catch (error) {
            console.log(error);
            return [];
        }
    }

    for (const endpoint of ["getObstacles", "getDestinations"]) {
        for (const cell of await cellsOf(endpoint)) {
            addTile(cell.x, cell.z, GROUND_Y, [0.30, 0.26, 0.22], 0);
        }
    }
    for (const endpoint of ["getRoads", "getTrafficLights"]) {
        for (const cell of await cellsOf(endpoint)) {
            // Two similar tones, in a checkerboard, so the water is not flat
            const light = (cell.x + cell.z) % 2 == 0;
            addTile(cell.x, cell.z, WATER_Y, light ? [0.16, 0.40, 0.44] : [0.19, 0.45, 0.49], 1);
        }
    }

    if (position.length == 0) return null;
    return {
        a_position: { numComponents: 3, data: position },
        a_normal: { numComponents: 3, data: normal },
        a_color: { numComponents: 4, data: color },
        a_texcoord: { numComponents: 2, data: texcoord },
        a_surface: { numComponents: 1, data: surface },
    };
}

/*
 * Updates the agent positions by sending a request to the agent server.
 */
export async function update(
    scene: Scene,
    name: string,
) {
    try {
        // Send a request to the agent server to update the agent positions
        let response = await fetch(agent_server_uri + "update");

        // Check if the response was successful
        if (response.ok) {
            // The server says when no more cars can be added
            const result = await response.json();
            if (result.running === false) {
                simulationRunning = false;
            }
            stats.step = result.currentStep ?? stats.step;
            stats.spawned = result.carsAdded ?? stats.spawned;
            stats.arrived = result.arrived ?? stats.arrived;
            stats.inMap = stats.spawned - stats.arrived;
            // Retrieve the updated agent positions
            await getAgents(scene, name);
            // Change the traffic lights that switched color
            if (lightModels.red !== '') {
                await getTrafficLights(scene, lightModels);
            }
            // Log a message indicating that the agents have been updated
            //console.log("Updated agents");
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}