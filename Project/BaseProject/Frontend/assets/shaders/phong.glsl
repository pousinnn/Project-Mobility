uniform vec3 u_lightPosition;       // posición de la luz en el mundo
uniform vec3 u_viewWorldPosition;   // posición de la cámara en el mundo
uniform vec3 u_ambientLight;
uniform vec3 u_diffuseLight;
uniform vec3 u_specularLight;

vec3 phong(vec3 baseColor, vec3 normal, vec3 worldPos, float shininess, float specStrength) {
    vec3 N = normalize(normal);
    vec3 L = normalize(u_lightPosition - worldPos);
    vec3 V = normalize(u_viewWorldPosition - worldPos);
    vec3 H = normalize(L + V);

    float diff = max(dot(N, L), 0.0);
    float spec = diff > 0.0 ? pow(max(dot(N, H), 0.0), shininess) : 0.0;

    return baseColor * (u_ambientLight + u_diffuseLight * diff)
         + u_specularLight * specStrength * spec;
}