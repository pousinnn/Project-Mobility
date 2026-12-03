/*
 * Drawing multiple objects to represent the agents from the Python server
 * Using the custom Object3D class.
 *
 * The scene shows a ruined city flooded by a river: a rat on a paper boat for
 * each agent, one of 5 ruined building models for each obstacle, and water
 * on the roads.
 *
 * Requires running the server from the TC2008B repo:
 * TC2008B/BaseProject/Backend/agents_server.py
 *
 * Gilberto Echeverria
 * 2026-09-04
 */


'use strict';

import * as twgl from 'twgl-base.js';
import GUI from 'lil-gui';
import { M4, V3, type Mat4, type Vec3 } from '../libs/3d-lib';
import { Scene } from '../libs/scene_multi_shader.js';
import { randomColor } from '../libs/color.ts';
import { Object3DProgram } from '../libs/object3d_multi_shader.ts';
import { Camera3D } from '../libs/camera3d.ts';
import { cubeFaceColors } from '../libs/shapes.ts';
import { loadObj } from '../libs/obj_loader.ts';
import { loadSkyboxObj, loadTexture } from '../libs/skybox_loader.ts';
import { Light3D } from '../libs/light3d.ts';

// Functions and arrays for the communication with the API
import { agents, obstacles, initAgentsModel,
         update, getAgents, getObstacles, getTerrain,
         trafficLights, getTrafficLights, lastAgentsUpdate, simulationRunning } from '../libs/api_connection.js';

// Define the shader code, using GLSL 3.00
import vsColorGLSL from '../assets/shaders/vs_color.glsl?raw';
import fsColorGLSL from '../assets/shaders/fs_color.glsl?raw';
import vsSkyboxGLSL from '../assets/shaders/vs_skybox.glsl?raw';
import fsSkyboxGLSL from '../assets/shaders/fs_skybox.glsl?raw';
import vsTexturedGLSL from '../assets/shaders/vs_textured.glsl?raw';
import fsTexturedGLSL from '../assets/shaders/fs_textured.glsl?raw';
import phongGLSL from '../assets/shaders/phong.glsl?raw';

// The lighting code is shared by the fragment shaders that light the objects
const withPhong = (fs: string) => fs.replace('// #include "phong.glsl"', phongGLSL);

// Center of the map (36 x 37 cells): the light source moves around it
const MAP_CENTER = { x: 17.5, z: 18 };

// The lamps of the traffic lights also light their surroundings.
// Maximum number of lamps sent to the shaders (the same as MAX_LAMPS in
// phong.glsl). Every pixel loops over them, so a larger number is slower.
// Only the lamps that can light something on the screen are sent, the
// closest to the camera first.
const MAX_LAMPS = 16;
// Height of the lamp in the model of the traffic light, and the vertical shift
// used when the traffic lights are drawn (see renderTrafficLights)
const LAMP_HEIGHT = 1.097;
const TRAFFIC_LIGHT_Y_OFFSET = -0.5;
// Color of the light of each model
const LAMP_GREEN = [0.15, 1.0, 0.35];
const LAMP_RED = [1.0, 0.12, 0.08];

// Planes of the view frustum (left, right, bottom, top, near, far) as
// [a, b, c, d] with a normalized normal, from a view-projection matrix
function frustumPlanes(m: Mat4): number[][] {
    const row = (r: number) => [m[r], m[4 + r], m[8 + r], m[12 + r]];
    const [r0, r1, r2, r3] = [row(0), row(1), row(2), row(3)];
    const combos = [
        r3.map((v, i) => v + r0[i]), r3.map((v, i) => v - r0[i]),
        r3.map((v, i) => v + r1[i]), r3.map((v, i) => v - r1[i]),
        r3.map((v, i) => v + r2[i]), r3.map((v, i) => v - r2[i]),
    ];
    return combos.map((p) => {
        const l = Math.hypot(p[0], p[1], p[2]) || 1;
        return [p[0] / l, p[1] / l, p[2] / l, p[3] / l];
    });
}

// True if a sphere is at least partly inside the frustum
function sphereInFrustum(planes: number[][], x: number, y: number, z: number, r: number): boolean {
    return planes.every((p) => p[0] * x + p[1] * y + p[2] * z + p[3] >= -r);
}

// Arrays for the lamps, reused in every frame
const lampPositions = new Float32Array(MAX_LAMPS * 3);
const lampColors = new Float32Array(MAX_LAMPS * 3);

// A color multiplied by a number, as the 3 components that the shaders use
function scaleColor(color: number[], k: number): number[] {
    return [color[0] * k, color[1] * k, color[2] * k];
}

// Fraction of each step that the agents use to turn towards the new direction
const TURN_FRACTION = 0.4;

// Interpolate between two angles (radians), taking the shortest way around
function lerpAngle(from: number, to: number, t: number): number {
    const twoPi = Math.PI * 2;
    const delta = (((to - from + Math.PI) % twoPi) + twoPi) % twoPi - Math.PI;
    return from + delta * t;
}

// The texture of the water and how many times it repeats per unit
interface WaterTexture {
    texture: WebGLTexture;
    tiling: number;
}

class APIConnectionScene extends Scene {

    // Variable for the scene settings
    settings = {
        // Speed in degrees
        rotationSpeed: {
            x: 10,
            y: 10,
            z: 10,
        },
        updateDelay: 1000,
        // Intensity of the light of the lighthouses (1 = normal)
        lightIntensity: 1,
        // How much the texture of the water shows (0 = none)
        textureStrength: 1,
        // The light source of the scene (a point light around the map)
        sun: {
            // Position: angle around the center of the map (degrees),
            // distance to the center and height
            angle: 56,
            radius: 18,
            height: 25,
            // Brightness of the light (0 = night: only the lamps are visible)
            intensity: 1,
        },
        // The light that the lamps of the traffic lights give to the scene
        lamps: {
            // How bright it is (it also depends on the lightIntensity of the lamps)
            strength: 1.5,
            // Distance (in cells) where the light of a lamp fades out
            range: 7,
        },
    };

    // Duration of the animation in milliseconds
    camera: Camera3D;
    object: Object3DProgram;
    // True while waiting for the server to answer the update
    updating: boolean = false;
    // How long the last update took to bring the positions (ms). The next
    // request is made that much earlier, so the movement does not stop
    latency: number = 0;
    // The floor of the map: the river and the ground under the buildings
    terrain: Object3DProgram | null = null;
    // The sky: a cube that always surrounds the camera
    skybox: Object3DProgram | null = null;
    skyboxTexture: WebGLTexture | null = null;
    // Texture of the water (the roads of the terrain)
    waterTex: WaterTexture | null = null;

    constructor(gl: WebGL2RenderingContext) {
        super(gl, {
            color: {vs: vsColorGLSL, fs: withPhong(fsColorGLSL)},
            skybox: {vs: vsSkyboxGLSL, fs: fsSkyboxGLSL},
            textured: {vs: vsTexturedGLSL, fs: withPhong(fsTexturedGLSL)},
        });

        // The light source of the scene. Its position is set every frame from
        // the settings. The colors are the ones of the light at full intensity.
        this.addLight('sun', new Light3D(
            0,
            [0, 0, 0],
            [0.45, 0.47, 0.52, 1],   // ambient: cool, soft
            [0.60, 0.57, 0.50, 1],   // diffuse: warm
            [1.00, 1.00, 1.00, 1],   // specular: white
        ));

        // Configure the camera for this scene
        this.camera = new Camera3D(
            0,              // ID
            10,             // Distance to target
            4,              // Azimut
            0.8,              // Elevation
            [0, 0, 10],
            [0, 0, 0]);
        // Place the camera in a different position, where it can view the scene
        this.camera.panOffset = [0, 8, 0];
        // Make the camera respond to keyboard events
        this.camera.setupControls();

        // Create a base cube object to be replicated in the scene
        this.object = this.addObject('cube', 'color', cubeFaceColors(0.5), randomColor());
    }

    // Add the 3D model (rat on a paper boat) that represents the moving agents.
    // The copies of the agents will be made from this object.
    addAgentModel(arrays: twgl.Arrays): void {
        const model = this.addObject('rat', 'color', arrays, randomColor());
        // The model is about 3.5 units long, scale it to fit in one grid cell
        model.transforms.s = { x: 0.28, y: 0.28, z: 0.28 };
    }

    // Add the skybox: the cube geometry with its UVs and the texture
    addSkybox(arrays: twgl.Arrays, texture: WebGLTexture): void {
        this.skybox = this.addObject('skybox', 'skybox', arrays, randomColor());
        this.skyboxTexture = texture;
    }

    // Draw the sky first, centered on the camera, without writing depth
    drawSkybox(viewProjectionMatrix: Mat4): void {
        if (!this.skybox || !this.skyboxTexture) return;
        const { gl } = this;

        gl.disable(gl.CULL_FACE);
        gl.depthMask(false);   // the sky never hides anything

        // Center the cube on the camera so it always surrounds it
        const wvp = M4.multiply(viewProjectionMatrix, M4.translation(this.camera.posArray));
        this.drawObject('skybox', {
            u_worldViewProjection: wvp,
            u_texture: this.skyboxTexture,
            // The sky gets darker when the light source dims
            u_brightness: 0.2 + 0.8 * Math.min(this.settings.sun.intensity, 1),
        });

        gl.depthMask(true);
        gl.enable(gl.CULL_FACE);
    }

    // Place the light source around the map, from the settings
    updateSun(): Light3D {
        const s = this.settings.sun;
        const angle = s.angle * Math.PI / 180;
        const sun = this.getLight('sun');
        sun.position = {
            x: MAP_CENTER.x + s.radius * Math.cos(angle),
            y: s.height,
            z: MAP_CENTER.z + s.radius * Math.sin(angle),
        };
        return sun;
    }

    // Positions and colors of the lamps of the traffic lights, as the flat
    // arrays that the shaders use. The color follows the state of each light
    // (green or red) and the intensity of the lamps.
    // Only the lamps whose light can reach the screen are used (the frustum
    // test), and if there are more than MAX_LAMPS, the closest to the camera.
    getLamps(viewProjectionMatrix: Mat4): { count: number, positions: Float32Array, colors: Float32Array } {
        const planes = frustumPlanes(viewProjectionMatrix);
        const range = this.settings.lamps.range;
        const cam = this.camera.posArray;
        const k = this.settings.lamps.strength * this.settings.lightIntensity;

        const visible: { pos: number[], color: number[], dist2: number }[] = [];
        for (const light of trafficLights) {
            const [x, y, z] = light.posArray;
            const lampY = y + TRAFFIC_LIGHT_Y_OFFSET + LAMP_HEIGHT;
            if (!sphereInFrustum(planes, x, lampY, z, range)) continue;
            const dx = x - cam[0], dy = lampY - cam[1], dz = z - cam[2];
            visible.push({
                pos: [x, lampY, z],
                color: light.meshName === 'light_green' ? LAMP_GREEN : LAMP_RED,
                dist2: dx * dx + dy * dy + dz * dz,
            });
        }
        visible.sort((a, b) => a.dist2 - b.dist2);

        const count = Math.min(visible.length, MAX_LAMPS);
        lampPositions.fill(0);
        lampColors.fill(0);
        for (let i = 0; i < count; i++) {
            lampPositions.set(visible[i].pos, i * 3);
            lampColors.set(scaleColor(visible[i].color, k), i * 3);
        }
        return { count, positions: lampPositions, colors: lampColors };
    }

    // Tell the user that the simulation is over
    showStopMessage(): void {
        const banner = document.createElement('div');
        banner.textContent = 'Simulation stopped: no more cars can be added';
        Object.assign(banner.style, {
            position: 'fixed', top: '12px', left: '50%',
            transform: 'translateX(-50%)', padding: '8px 16px',
            background: 'rgba(0, 0, 0, 0.7)', color: '#fff',
            fontFamily: 'sans-serif', borderRadius: '6px',
        });
        document.body.appendChild(banner);
    }

    // Set the texture of the water. The terrain has UVs, and only the
    // cells of water (a_surface = 1) show the texture
    setWaterTexture(texture: WebGLTexture): void {
        this.waterTex = { texture, tiling: 0.5 };
    }

    // Add the floor of the map, built from the cells sent by the server
    addTerrain(arrays: twgl.Arrays): void {
        this.terrain = this.addObject('terrain', 'textured', arrays, randomColor());
    }

    // Add the two models of a traffic light, a lighthouse with a green or a red light.
    // The traffic lights will be copies of these, and swap between them.
    addTrafficLightModels(green: twgl.Arrays, red: twgl.Arrays): { green: string, red: string } {
        this.addObject('light_green', 'color', green, randomColor());
        this.addObject('light_red', 'color', red, randomColor());
        return { green: 'light_green', red: 'light_red' };
    }

    // Add the building models. The obstacles will be copies of these.
    addBuildingModels(models: twgl.Arrays[]): string[] {
        return models.map((arrays, i) => {
            const name = 'building' + i;
            this.addObject(name, 'color', arrays, randomColor());
            return name;
        });
    }

    // meshName: the name of the geometry to draw for this object
    // yOffset: vertical shift, because the rat model starts at y = 0
    // while the cube is centered at its position
    prepareObject(
        object: Object3DProgram,
        viewProjectionMatrix: Mat4,
        meshName: string = 'cube',
        yOffset: number = 0,
        tex: WaterTexture | null = null,
        // Position and rotation to draw the object with, instead of its own.
        // Used to draw the agents between two cells.
        pose: { position: Vec3, rotationY: number } | null = null
    ): void {
        // Get the WebGL context and program info

        // Prepare the vector for translation and scale
        const v3_tra: Vec3 = pose ? pose.position : object.posArray;
        v3_tra[1] += yOffset;
        const v3_sca: Vec3 = object.scaArray;

        // Create the individual transform matrices
        const scaMat: Mat4 = M4.scale(v3_sca);
        const rotXMat: Mat4 = M4.rotationX(object.transforms.rr.x);
        const rotYMat: Mat4 = M4.rotationY(pose ? pose.rotationY : object.transforms.rr.y);
        const rotZMat: Mat4 = M4.rotationZ(object.transforms.rr.z);
        const traMat: Mat4 = M4.translation(v3_tra);

        // Create the composite matrix with all transformations
        let transforms: Mat4 = M4.identity();
        transforms = M4.multiply(scaMat, transforms);
        transforms = M4.multiply(rotXMat, transforms);
        transforms = M4.multiply(rotYMat, transforms);
        transforms = M4.multiply(rotZMat, transforms);
        transforms = M4.multiply(traMat, transforms);

        // Apply the projection to the final matrix for the
        // World-View-Projection
        const wvpMat: Mat4 = M4.multiply(viewProjectionMatrix, transforms);

        // The matrix to be used for normal transformations
        const normalMat = M4.transpose(M4.inverse(transforms));

        let uniforms = {
            u_world: transforms,
            u_worldViewProjection: wvpMat,
            u_worldInverseTransform: normalMat,
            u_ambientColor: object.color,
            u_diffuseColor: object.color,
            u_specularColor: object.color,
            u_shininess: object.shininess,
            u_lightIntensity: this.settings.lightIntensity,
            // Only used by the terrain, drawn with the 'textured' program
            ...(tex ? {
                u_texture: tex.texture,
                u_tiling: tex.tiling,
                u_texStrength: this.settings.textureStrength,
            } : {}),
        }

        this.drawObject(meshName, uniforms);
    }

    // Function to do the actual display of the scene
    async render(deltaTime: number): Promise<number> {
        const { gl } = this;

        // Clear the canvas
        gl.clearColor(0.10, 0.13, 0.14, 1);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

        // Tell webgl to cull faces
        gl.enable(gl.CULL_FACE);
        gl.enable(gl.DEPTH_TEST);

        // Check for camera keys and update the camera position
        this.camera.checkKeys();
        const viewProjectionMatrix = this.camera.setupViewProjection(gl);

        // Move the light source and send it, with the camera, to all the programs
        const sun = this.updateSun();
        const intensity = this.settings.sun.intensity;
        const lamps = this.getLamps(viewProjectionMatrix);
        const globalUniforms = {
            u_viewWorldPosition: this.camera.posArray,
            u_lightPosition: sun.posArray,
            u_ambientLight: scaleColor(sun.ambient, intensity),
            u_diffuseLight: scaleColor(sun.diffuse, intensity),
            u_specularLight: scaleColor(sun.specular, intensity),
            u_lampCount: lamps.count,
            u_lampPositions: lamps.positions,
            u_lampColors: lamps.colors,
            u_lampRange: this.settings.lamps.range,
        }
        for (const [_name, program] of this.programs) {
            gl.useProgram(program.program);
            twgl.setUniforms(program, globalUniforms);
        }

        // The sky goes first, everything else is drawn over it
        this.drawSkybox(viewProjectionMatrix);

        if (this.terrain) {
            this.prepareObject(this.terrain, viewProjectionMatrix, 'terrain', 0, this.waterTex);
        }
        this.renderObstacles(viewProjectionMatrix, deltaTime);
        this.renderTrafficLights(viewProjectionMatrix);
        this.renderAgents(viewProjectionMatrix, deltaTime);

        // Ask the server for the next step so that the positions arrive just
        // when the agents finish moving towards the current ones
        const sinceUpdate = performance.now() - lastAgentsUpdate;
        if (simulationRunning && !this.updating
                && sinceUpdate >= this.settings.updateDelay - this.latency) {
            this.updating = true;
            const requestedAt = performance.now();
            try {
                await update(this, 'rat');
                // Time from the request until the new positions were applied
                if (lastAgentsUpdate >= requestedAt) {
                    this.latency = Math.min(lastAgentsUpdate - requestedAt,
                                            this.settings.updateDelay / 2);
                }
            } finally {
                this.updating = false;
            }
            // The server stopped the simulation: no more cars can be added
            if (!simulationRunning) {
                this.showStopMessage();
            }
        }

        return 0;
    }

    renderObstacles(
        viewProjectionMatrix: Mat4,
        deltaTime: number
    ): void {
        for (const object of obstacles) {
                this.prepareObject(object, viewProjectionMatrix, object.meshName, -0.5);
        }

    }

    // The post of each light stands on the water, like the agents
    renderTrafficLights(viewProjectionMatrix: Mat4): void {
        for (const light of trafficLights) {
            this.prepareObject(light, viewProjectionMatrix, light.meshName, -0.5);
        }
    }

    renderAgents(
        viewProjectionMatrix: Mat4,
        deltaTime: number
    ): void {
        // How far along the step the agents are: 0 = previous cell, 1 = current cell
        const delay = this.settings.updateDelay;
        const t = delay > 0
            ? Math.min((performance.now() - lastAgentsUpdate) / delay, 1)
            : 1;
        // The turn happens at the beginning of the step
        const tTurn = Math.min(t / TURN_FRACTION, 1);

        for (const object of agents) {
            const from = object.oldPosArray as unknown as Vec3;
            const to = object.posArray;
            const position: Vec3 = V3.create(
                from[0] + (to[0] - from[0]) * t,
                from[1] + (to[1] - from[1]) * t,
                from[2] + (to[2] - from[2]) * t,
            );
            const rotationY = lerpAngle(object.oldRotY, object.transforms.rr.y, tTurn);

            this.prepareObject(object, viewProjectionMatrix, 'rat', -0.5, null,
                               { position, rotationY });
        }

    }

    // Setup UI controls to transform the object
    setupUI() {
        const gui = new GUI();

        const animFolder = gui.addFolder('Animation:')

        animFolder.add( this.settings, 'updateDelay', 0, 2000)

        const lightFolder = gui.addFolder('Lights:')

        lightFolder.add( this.settings, 'lightIntensity', 0, 2, 0.05)
        lightFolder.add( this.settings.lamps, 'strength', 0, 4, 0.1)
        lightFolder.add( this.settings.lamps, 'range', 1, 20, 0.5)

        const textureFolder = gui.addFolder('Water:')

        textureFolder.add( this.settings, 'textureStrength', 0, 1, 0.05)

        const sunFolder = gui.addFolder('Light source:')

        sunFolder.add( this.settings.sun, 'intensity', 0, 2, 0.05)
        sunFolder.add( this.settings.sun, 'angle', 0, 360, 1)
        sunFolder.add( this.settings.sun, 'height', 2, 60, 1)
        sunFolder.add( this.settings.sun, 'radius', 0, 60, 1)
    }
}

/*
 * Main function to initialize the WebGL context, create the scene, and set up the UI.
 */
async function main(): Promise<number> {
    const canvas = document.querySelector('canvas');
    if (!canvas) {
        throw new Error('No canvas element found in the document');
    }

    const gl = canvas.getContext('webgl2');
    if (!gl) {
        throw new Error('WebGL2 is not supported by this browser');
    }

    const scene = new APIConnectionScene(gl);

    // Initialize the agents model
    await initAgentsModel();

    // Load the model for the agents (rat on a paper boat)
    scene.addAgentModel(await loadObj('/models/rata_barco.obj', '/models/rata_barco.mtl'));

    // Load the 5 building models, to use as the obstacles of the map
    const buildingFiles = [1, 2, 3, 4, 5].map((i) =>
        loadObj(`/models/edificio${i}.obj`, '/models/edificios.mtl'));
    const buildingNames = scene.addBuildingModels(await Promise.all(buildingFiles));

    // Texture of the water (it tiles, so it uses the repeat mode)
    scene.setWaterTexture(await loadTexture(gl, '/textures/water.png', true));

    // Skybox: the cube model and the cross-shaped texture
    scene.addSkybox(
        await loadSkyboxObj('/models/skybox.obj'),
        await loadTexture(gl, '/textures/skybox.png'));

    // Floor of the map: the roads are the river
    const terrainArrays = await getTerrain();
    if (terrainArrays) {
        scene.addTerrain(terrainArrays);
    }

    // The traffic lights (they only exist in the traffic server)
    const lightNames = scene.addTrafficLightModels(
        await loadObj('/models/faro_verde.obj', '/models/faros.mtl'),
        await loadObj('/models/faro_rojo.obj', '/models/faros.mtl'));

    // Get the agents and obstacles
    await getAgents(scene, 'rat');
    await getTrafficLights(scene, lightNames);
    await getObstacles(scene, buildingNames);
    // Only the traffic server has destinations (they are also buildings).
    // With the random agents server this request just gets ignored.
    await getObstacles(scene, buildingNames, 'getDestinations');

    scene.setupUI();
    scene.draw(0);

    return 0;
}

main()