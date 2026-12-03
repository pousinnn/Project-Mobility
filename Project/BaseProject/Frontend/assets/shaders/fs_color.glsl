#version 300 es
precision highp float;

in vec4 v_color;
in float v_emission;
in vec3 v_normal;
in vec3 v_worldPosition;

// Intensity of the lamps of the traffic lights: 1 is the color of the
// material, less than 1 dims it and more than 1 makes it brighter
uniform float u_lightIntensity;

// #include "phong.glsl"

out vec4 outColor;

void main() {
    vec3 material = v_color.rgb;

    // Every surface is lit by the light source of the scene
    vec3 lit = phong(material, v_normal, v_worldPosition, 24.0, 0.25);

    // The lamps emit their own light: they keep their color whatever the
    // light source does (even at night), and only change with the intensity
    vec3 lamp = u_lightIntensity <= 1.0
        ? material * u_lightIntensity
        : material + (u_lightIntensity - 1.0) * 0.6 * (vec3(1.0) - material);

    outColor = vec4(mix(lit, lamp, v_emission), v_color.a);
}