#version 300 es
in vec4 a_position;
in vec4 a_color;
in vec2 a_texcoord;
// 0 = ground (no texture), 1 = water (textured)
in float a_surface;

uniform mat4 u_worldViewProjection;

out vec4 v_color;
out vec2 v_texcoord;
out float v_surface;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_color = a_color;
    v_texcoord = a_texcoord;
    v_surface = a_surface;
}