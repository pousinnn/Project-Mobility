/*
 * Minimal loader for Wavefront .obj / .mtl files.
 * Builds the arrays that the 'color' shader expects (a_position, a_normal,
 * a_color). The shader has no lighting, so a simple fixed light is baked
 * into the vertex colors using the normals of the model.
 *
 * Each material's Kd color (from the .mtl) becomes the vertex color.
 */

'use strict';

import type { Arrays } from 'twgl-base.js';

type RGB = [number, number, number];

// Fixed direction of the light used to bake the shading
const LIGHT: RGB = normalize([0.4, 1.0, 0.6]);
const AMBIENT = 0.5;

function normalize(v: RGB): RGB {
    const l = Math.hypot(v[0], v[1], v[2]) || 1;
    return [v[0] / l, v[1] / l, v[2] / l];
}

// Read the diffuse color (Kd) of each material in the .mtl text
export function parseMtl(text: string): Map<string, RGB> {
    const materials = new Map<string, RGB>();
    let current = '';
    for (const rawLine of text.split('\n')) {
        const p = rawLine.trim().split(/\s+/);
        if (p[0] === 'newmtl') {
            current = p[1];
            materials.set(current, [0.8, 0.8, 0.8]);
        } else if (p[0] === 'Kd' && current !== '') {
            materials.set(current, [Number(p[1]), Number(p[2]), Number(p[3])]);
        }
    }
    return materials;
}

// Convert the .obj text into arrays ready for twgl (non indexed triangles)
export function parseObj(objText: string, materials: Map<string, RGB>): Arrays {
    const v: RGB[] = [];
    const vn: RGB[] = [];
    const position: number[] = [];
    const normal: number[] = [];
    const color: number[] = [];
    let material: RGB = [0.8, 0.8, 0.8];

    for (const rawLine of objText.split('\n')) {
        const p = rawLine.trim().split(/\s+/);
        switch (p[0]) {
            case 'v':
                v.push([Number(p[1]), Number(p[2]), Number(p[3])]);
                break;
            case 'vn':
                vn.push([Number(p[1]), Number(p[2]), Number(p[3])]);
                break;
            case 'usemtl':
                material = materials.get(p[1]) ?? [0.8, 0.8, 0.8];
                break;
            case 'f': {
                // Each corner is "v", "v//vn" or "v/vt/vn"
                const corners = p.slice(1).map((c) => {
                    const idx = c.split('/');
                    return {
                        v: Number(idx[0]) - 1,
                        vn: idx.length > 2 && idx[2] !== '' ? Number(idx[2]) - 1 : -1,
                    };
                });
                // Triangulate as a fan
                for (let i = 1; i < corners.length - 1; i++) {
                    const tri = [corners[0], corners[i], corners[i + 1]];
                    // Face normal, used when the file has no normals
                    const a = v[tri[0].v], b = v[tri[1].v], c = v[tri[2].v];
                    const e1: RGB = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
                    const e2: RGB = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
                    const faceNormal = normalize([
                        e1[1] * e2[2] - e1[2] * e2[1],
                        e1[2] * e2[0] - e1[0] * e2[2],
                        e1[0] * e2[1] - e1[1] * e2[0],
                    ]);
                    for (const corner of tri) {
                        const n = corner.vn >= 0 ? vn[corner.vn] : faceNormal;
                        const diffuse = Math.max(0, n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2]);
                        const k = AMBIENT + (1 - AMBIENT) * diffuse;
                        position.push(...v[corner.v]);
                        normal.push(...n);
                        color.push(material[0] * k, material[1] * k, material[2] * k, 1);
                    }
                }
                break;
            }
        }
    }

    return {
        a_position: { numComponents: 3, data: position },
        a_normal: { numComponents: 3, data: normal },
        a_color: { numComponents: 4, data: color },
    };
}

// Download the .obj and its .mtl and build the arrays
export async function loadObj(objUrl: string, mtlUrl: string): Promise<Arrays> {
    const [objText, mtlText] = await Promise.all([
        fetch(objUrl).then((r) => r.text()),
        fetch(mtlUrl).then((r) => r.text()),
    ]);
    return parseObj(objText, parseMtl(mtlText));
}
