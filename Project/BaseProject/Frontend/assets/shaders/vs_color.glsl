#version 300 es
in vec4 a_position;
in vec4 a_color;
// 1 for the vertices that emit light (the lamps), 0 for the rest.
// Objects without this attribute get 0.
in float a_emission;

uniform mat4 u_worldViewProjection;

out vec4 v_color;
out float v_emission;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_color = a_color;
    v_emission = a_emission;
}
