#version 300 es
precision highp float;

in vec4 v_color;
in vec2 v_texcoord;
in float v_surface;
in vec3 v_normal;
in vec3 v_worldPosition;

uniform sampler2D u_texture;    // texture of the water
uniform float u_tiling;         // how many times the texture repeats per unit
uniform float u_texStrength;    // 0 = no texture, 1 = full texture

// #include "phong.glsl"

out vec4 outColor;

void main() {
    vec3 tex = texture(u_texture, v_texcoord * u_tiling).rgb;

    // The texture works as a detail: a mid gray (0.5) leaves the color as it
    // is, darker or lighter grays darken or lighten it.
    // Only the water (v_surface = 1) gets the texture, the ground does not.
    float detail = dot(tex, vec3(0.299, 0.587, 0.114));
    float k = mix(1.0, detail * 2.0, u_texStrength * v_surface);
    vec3 material = v_color.rgb * k;

    // The light source also lights the floor. The water reflects it (highlight)
    // and the ground does not.
    vec3 lit = phong(material, v_normal, v_worldPosition, 60.0, 0.6 * v_surface);

    outColor = vec4(lit, v_color.a);
}