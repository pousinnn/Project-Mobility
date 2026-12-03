// Phong lighting with one light source (the specular part uses the
// half-vector, as in Blinn-Phong). It is inserted in the fragment shaders
// at the place marked with the include comment for this file.

uniform vec3 u_lightPosition;       // position of the light in the world
uniform vec3 u_viewWorldPosition;   // position of the camera in the world
uniform vec3 u_ambientLight;        // color of the ambient light
uniform vec3 u_diffuseLight;        // color of the diffuse light
uniform vec3 u_specularLight;       // color of the specular light

// baseColor:    color of the material
// normal:       normal of the surface in the world (it does not have to be normalized)
// worldPos:     position of the surface in the world
// shininess:    size of the highlight (higher = smaller)
// specStrength: how much the material reflects the specular light (0 = matte)
vec3 phong(vec3 baseColor, vec3 normal, vec3 worldPos, float shininess, float specStrength) {
    vec3 N = normalize(normal);
    vec3 L = normalize(u_lightPosition - worldPos);
    vec3 V = normalize(u_viewWorldPosition - worldPos);
    vec3 H = normalize(L + V);

    float diff = max(dot(N, L), 0.0);
    // No highlight on the faces that the light does not reach
    float spec = diff > 0.0 ? pow(max(dot(N, H), 0.0), shininess) : 0.0;

    return baseColor * (u_ambientLight + u_diffuseLight * diff)
         + u_specularLight * specStrength * spec;
}