#version 300 es
precision highp float;

in vec4 v_color;
in float v_emission;

// Intensity of the lights: 1 is the color of the material, less than 1 dims
// it and more than 1 makes it brighter, towards white
uniform float u_lightIntensity;

out vec4 outColor;

void main() {
    vec3 base = v_color.rgb;
    vec3 lit = u_lightIntensity <= 1.0
        ? base * u_lightIntensity
        : base + (u_lightIntensity - 1.0) * 0.6 * (vec3(1.0) - base);
    // Only the emissive vertices change with the intensity
    outColor = vec4(mix(base, lit, v_emission), v_color.a);
}
