uniform vec3 u_lightPosition;       // posición de la luz en el mundo
uniform vec3 u_viewWorldPosition;   // posición de la cámara en el mundo
uniform vec3 u_ambientLight;
uniform vec3 u_diffuseLight;
uniform vec3 u_specularLight;

// Luces de los semáforos: una luz puntual chica por faro (verde o roja)
#define MAX_LAMPS 64
uniform int u_numLamps;
uniform vec3 u_lampPositions[MAX_LAMPS];
uniform vec3 u_lampColors[MAX_LAMPS];
uniform float u_lampRange;          // hasta dónde llega la luz de un faro

// Luz que reciben de los faros cercanos (los lejanos se saltan, así es rápido)
vec3 lampLight(vec3 N, vec3 worldPos) {
    vec3 sum = vec3(0.0);
    float range2 = u_lampRange * u_lampRange;
    for (int i = 0; i < MAX_LAMPS; i++) {
        if (i >= u_numLamps) break;
        vec3 toLamp = u_lampPositions[i] - worldPos;
        float dist2 = dot(toLamp, toLamp);
        if (dist2 > range2) continue;
        float dist = sqrt(dist2);
        float fade = 1.0 - dist / u_lampRange;
        float diff = max(dot(N, toLamp / max(dist, 0.001)), 0.0);
        sum += u_lampColors[i] * diff * fade * fade;
    }
    return sum;
}

vec3 phong(vec3 baseColor, vec3 normal, vec3 worldPos, float shininess, float specStrength) {
    vec3 N = normalize(normal);
    vec3 L = normalize(u_lightPosition - worldPos);
    vec3 V = normalize(u_viewWorldPosition - worldPos);
    vec3 H = normalize(L + V);

    float diff = max(dot(N, L), 0.0);
    float spec = diff > 0.0 ? pow(max(dot(N, H), 0.0), shininess) : 0.0;

    return baseColor * (u_ambientLight + u_diffuseLight * diff + lampLight(N, worldPos))
         + u_specularLight * specStrength * spec;
}