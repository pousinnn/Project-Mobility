#version 300 es
precision highp float;

in vec2 v_texcoord;
uniform sampler2D u_texture;
// 1 = daylight, lower values darken the sky when the light source dims
uniform float u_brightness;

out vec4 outColor;

void main() {
    outColor = vec4(texture(u_texture, v_texcoord).rgb * u_brightness, 1.0);
}