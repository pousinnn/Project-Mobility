#version 300 es
in vec4 a_position;
in vec3 a_normal;
in vec4 a_color;
in float a_emission;

uniform mat4 u_world;
uniform mat4 u_worldInverseTransform;
uniform mat4 u_worldViewProjection;

out vec4 v_color;
out float v_emission;
out vec3 v_normal;
out vec3 v_worldPosition;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_worldPosition = (u_world * a_position).xyz;
    v_normal = mat3(u_worldInverseTransform) * a_normal;
    v_color = a_color;
    v_emission = a_emission;
}