#version 300 es
in vec4 a_position;
in vec3 a_normal;
in vec4 a_color;
in vec2 a_texcoord;
// 0 = ground (no texture), 1 = water (textured)
in float a_surface;

uniform mat4 u_world;
uniform mat4 u_worldInverseTransform;
uniform mat4 u_worldViewProjection;

out vec4 v_color;
out vec2 v_texcoord;
out float v_surface;
out vec3 v_normal;
out vec3 v_worldPosition;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_worldPosition = (u_world * a_position).xyz;
    v_normal = mat3(u_worldInverseTransform) * a_normal;
    v_color = a_color;
    v_texcoord = a_texcoord;
    v_surface = a_surface;
}