// Geometry shading (WP2.3 steps 3 to 5).
//
// Depth is written here rather than interpolated, because the hardware's depth is 1/w and Vulkan's
// depth range is not: the logarithm spreads 1/w over the available precision the way the PowerVR
// does. Writing gl_FragDepth costs early-Z, which is the trade Flycast makes too.
//
// How the texture and the vertex colour combine is the TSP word's shading instruction. The four
// modes are the hardware's: "decal" means the texture replaces the colour, "modulate" means it
// multiplies it, and the two "alpha" variants also use the vertex colour's alpha.
#version 450

layout(push_constant) uniform Push {
    vec2 scale;
    vec2 offset;
    int mode;         // bit 0-1 shading instruction, 2 textured, 3 ignore texture alpha,
                      // 4 offset colour, 5 alpha test, 6 use alpha
    float alpha_ref;  // punch-through threshold, from the hardware's own register
    vec4 fog_vert;    // FOG_COL_VERT: per-vertex fog blends toward it by the offset alpha
    vec4 fog_ram;     // FOG_COL_RAM: table fog's colour
    vec4 clip;        // mode bit 9: discard inside this rectangle (user tile clip mode 3)
    uvec4 lights[2];
    uvec4 depths;
}
push;
// mode bits 7-8: the TSP fog control (dreamcomp): 0 table, 1 per vertex, 2 none, 3 table alpha.

layout(set = 0, binding = 0) uniform sampler2D tex;

layout(location = 0) in vec4 v_base;
layout(location = 1) in vec4 v_offset;
layout(location = 2) in vec3 v_uv;
layout(location = 3) in float v_fog;
layout(location = 4) in vec2 v_screen;

layout(location = 0) out vec4 o_colour;

layout(std430, set = 1, binding = 0) readonly buffer ShadowMaps {
    float depthSquared[];
} shadows;

// The dominant axis selects the cube face. Compare each tap before filtering so a
// foreground silhouette never interpolates into a fictitious intermediate surface.
float visibility(int light, vec3 ray, float facing, float radius) {
    const int size = 48;
    vec3 a = abs(ray);
    int z = a.x >= a.y && a.x >= a.z ? 0 : (a.y >= a.z ? 1 : 2);
    int face = 2 * z + (ray[z] < 0.0 ? 1 : 0);
    vec2 uv = vec2(ray[(z + 1) % 3], ray[(z + 2) % 3]) / max(a[z], .001);
    vec2 pixel = (uv + 1.0) * (size * .5) - .5;
    ivec2 mid = ivec2(floor(pixel + .5));
    float dist = length(ray);
    float bias = radius * .012 + dist * (.025 + .08 * (1.0 - facing));
    float blocked = 0.0;
    float weights = 0.0;
    for (int y = -1; y <= 1; ++y) {
        for (int x = -1; x <= 1; ++x) {
            ivec2 tap = mid + ivec2(x, y);
            vec2 tent = max(vec2(0), 1.5 - abs(vec2(tap) - pixel));
            float w = tent.x * tent.y;
            tap = clamp(tap, ivec2(0), ivec2(size-1));
            int idx = ((light * 6 + face) * size + tap.y) * size + tap.x;
            float hit = sqrt(shadows.depthSquared[idx]);
            blocked += w * smoothstep(bias, 2.0 * bias, dist - hit);
            weights += w;
        }
    }
    return 1.0 - .94 * blocked / weights;
}

// Estimate separation along the view axis from reciprocal depth in guest pixel units.
// A soft diffuse term keeps the original painted shading on both sides of thin meshes.
vec3 illuminate(vec3 base, float depth, int mask) {
    vec2 slope = vec2(dFdx(depth), dFdy(depth)) * 560.0 /
                 max(fwidth(v_screen) * depth, vec2(1e-8));
    vec3 normal = normalize(vec3(-slope, 1.0));
    vec3 light = vec3(0);
    while (mask != 0) {
        int i = findLSB(mask);
        mask &= mask - 1;
        uint data = push.lights[i / 4][i % 4];
        float radius = float((data >> 20) & 255u);
        if (radius == 0.0) continue;
        vec2 center = vec2(data & 1023u, (data >> 10) & 1023u) - 192.0;
        float z = uintBitsToFloat((push.depths[i / 2] >> (16 * (i % 2))) << 16);
        vec3 delta = vec3(center - v_screen, 560.0 * (z - depth) / max(depth, z));
        float r2 = dot(delta, delta) / (radius * radius);
        if (r2 >= 1.0) continue;
        float facing = abs(dot(normal, delta)) * inversesqrt(dot(delta, delta) + 1.0);
        uint kind = (data >> 28) & 3u;
        float direct = (data & 0x80000000u) != 0u ? visibility(i, -delta, facing, radius) : 1.0;
        vec3 tint = kind == 1u ? vec3(1.0, .28, .025) :
                    kind == 2u ? vec3(.035, .66, 1.25) : vec3(.55, .08, .95);
        light += tint * direct * (.48 + .52 * facing) * (1.0 - r2) * (1.0 - r2);
    }
    // Preserve painted details in dark materials under overlapping emitters.
    vec3 albedo = clamp(base, 0.0, 1.0);
    float reflectance = .32 + .85 * sqrt(dot(albedo, vec3(.24, .60, .16)));
    return base + (1.0 - albedo) * (1.0 - exp(-light * reflectance));
}

void main() {
    if ((push.mode & 512) != 0 && gl_FragCoord.x >= push.clip.x && gl_FragCoord.x < push.clip.z &&
        gl_FragCoord.y >= push.clip.y && gl_FragCoord.y < push.clip.w)
        discard;
    const float inv_w = v_uv.z;
    vec4 base = v_base / inv_w;
    vec4 offset_colour = v_offset / inv_w;
    // "Use alpha" clear means the surface is opaque however its colours are encoded: the vertex
    // alpha is data for something else and must not reach the blender. Crazy Taxi's title logo is
    // in the translucent list with this clear on every polygon, and honouring the alpha instead
    // blends the whole logo into the background.
    if ((push.mode & 64) == 0)
        base.a = 1.0;
    vec4 colour = base;
    const int fog = (push.mode >> 7) & 3;
    // As Flycast's shader: fog mode 3 replaces the colour with the fog colour and the table's
    // factor as alpha, before the texture is applied.
    if (fog == 3)
        colour = vec4(push.fog_ram.rgb, v_fog);

    if ((push.mode & 4) != 0) {
        vec4 texel = texture(tex, v_uv.xy / inv_w);
        if ((push.mode & 8) != 0)
            texel.a = 1.0;
        const int shading = push.mode & 3;
        if (shading == 0) {  // decal
            colour = vec4(texel.rgb, texel.a);
        } else if (shading == 1) {  // modulate
            colour = vec4(texel.rgb * base.rgb, texel.a);
        } else if (shading == 2) {  // decal, blended by the texture's alpha
            colour = vec4(mix(base.rgb, texel.rgb, texel.a), base.a);
        } else {  // modulate, alphas multiplied
            colour = vec4(texel.rgb * base.rgb, texel.a * base.a);
        }
    }
    if ((push.mode & 16) != 0)
        colour.rgb += offset_colour.rgb;

    if ((push.mode >> 10) != 0)
        colour.rgb = illuminate(colour.rgb, inv_w, push.mode >> 10);

    // Fog after the colour is complete (Flycast shaders.cpp, after colorClamp).
    if (fog == 0)
        colour.rgb = mix(colour.rgb, push.fog_ram.rgb, clamp(v_fog, 0.0, 1.0));
    else if (fog == 1 && (push.mode & 16) != 0)
        colour.rgb = mix(colour.rgb, push.fog_vert.rgb, clamp(offset_colour.a, 0.0, 1.0));

    // Punch-through polygons are opaque geometry with holes in it: the hardware keeps or discards
    // a pixel outright rather than blending, so the list can be drawn with depth writes on and in
    // any order. Anything at or below the threshold is not drawn at all.
    if ((push.mode & 32) != 0) {
        // As Flycast: the test sees the alpha at 8 bits, and what passes is opaque.
        colour.a = round(colour.a * 255.0) / 255.0;
        if (colour.a < push.alpha_ref)
            discard;
        colour.a = 1.0;
    }

    o_colour = clamp(colour, 0.0, 1.0);

    const float w = 100000.0 * inv_w;
    gl_FragDepth = log2(1.0 + max(w, -0.999999)) / 34.0;
}
