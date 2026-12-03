/*
 * Helpers to load the skybox model and the textures.
 */

import * as twgl from 'twgl-base.js';
import type { Arrays } from 'twgl-base.js';

// Reads positions and UVs from the .obj (non indexed triangles)
export async function loadSkyboxObj(objUrl: string): Promise<Arrays> {
    const text = await fetch(objUrl).then((r) => r.text());
    const v: number[][] = [];
    const vt: number[][] = [];
    const position: number[] = [];
    const texcoord: number[] = [];

    for (const line of text.split('\n')) {
        const p = line.trim().split(/\s+/);
        if (p[0] === 'v') {
            v.push([Number(p[1]), Number(p[2]), Number(p[3])]);
        } else if (p[0] === 'vt') {
            vt.push([Number(p[1]), Number(p[2])]);
        } else if (p[0] === 'f') {
            // each corner is "v/vt/vn"
            const corners = p.slice(1).map((c) => c.split('/').map(Number));
            for (let i = 1; i < corners.length - 1; i++) {
                for (const c of [corners[0], corners[i], corners[i + 1]]) {
                    position.push(...v[c[0] - 1]);
                    const uv = vt[c[1] - 1];
                    // OBJ has v = 0 at the bottom, the image has it at the top
                    texcoord.push(uv[0], 1 - uv[1]);
                }
            }
        }
    }

    return {
        a_position: { numComponents: 3, data: position },
        a_texcoord: { numComponents: 2, data: texcoord },
    };
}

// Load an image as a texture.
// repeat = false: for the skybox (no repetition, no seams at the edges)
// repeat = true:  for textures that tile (the surfaces), with mipmaps
export function loadTexture(
    gl: WebGL2RenderingContext,
    url: string,
    repeat: boolean = false
): Promise<WebGLTexture> {
    return new Promise((resolve, reject) => {
        const options = repeat
            ? { src: url, min: gl.LINEAR_MIPMAP_LINEAR, mag: gl.LINEAR, wrap: gl.REPEAT }
            : { src: url, min: gl.LINEAR, mag: gl.LINEAR, wrap: gl.CLAMP_TO_EDGE };
        const texture = twgl.createTexture(gl, options,
            (err?: unknown) => (err ? reject(err) : resolve(texture)));
    });
}