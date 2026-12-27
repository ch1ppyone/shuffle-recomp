// Omnidirectional depth rasterizer for projected guest geometry.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>

namespace dream::render::vk::shadow {

constexpr unsigned kFace = 48;  // matches geometry.frag
constexpr unsigned kCube = 6 * kFace * kFace;
using Point = std::array<float, 3>;

inline Point cross(Point a, Point b) {
    return {a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]};
}

// Intersect cube texel rays with the triangle using homogeneous edge equations.
// Keeping vertices in light space also handles triangles spanning multiple faces.
inline void triangle(float* map, Point a, Point b, Point c, float radius, float inner) {
    Point low{}, high{};
    for (int j = 0; j < 3; ++j) {
        if (!std::isfinite(a[j]) || !std::isfinite(b[j]) || !std::isfinite(c[j]))
            return;
        low[j] = std::min({a[j], b[j], c[j]});
        high[j] = std::max({a[j], b[j], c[j]});
        if (low[j] > radius || high[j] < -radius)
            return;
    }
    const Point e0 = cross(b,c), e1 = cross(c,a), e2 = cross(a,b);
    const float det = a[0]*e0[0] + a[1]*e0[1] + a[2]*e0[2];
    if (!std::isfinite(det) || std::abs(det) < 1e-5f)
        return;

    constexpr float half = kFace * .5f;
    for (unsigned face = 0; face < 6; ++face) {
        const int z = static_cast<int>(face / 2), x = (z+1)%3, y = (z+2)%3;
        const float sign = face % 2 ? -1.f : 1.f;
        const float reach = sign > 0 ? high[z] : -low[z];
        if (reach <= 0 || low[x] > reach || high[x] < -reach ||
            low[y] > reach || high[y] < -reach)
            continue;
        int left = 0, right = kFace, top = 0, bottom = kFace;
        if ((sign > 0 ? low[z] : -high[z]) > .001f) {
            // Perspective bounds are valid only if all three points are in front.
            auto bounds = [&](int axis, int& start, int& end) {
                const float u = sign*a[axis]/a[z], v = sign*b[axis]/b[z], w = sign*c[axis]/c[z];
                start = static_cast<int>(half * (1 + std::clamp(std::min({u,v,w}), -1.f, 1.f)));
                end = static_cast<int>(std::ceil(half * (1 + std::clamp(std::max({u,v,w}), -1.f, 1.f))));
            };
            bounds(x, left, right);
            bounds(y, top, bottom);
        }
        for (int row = top; row < bottom; ++row) {
            const float v = (static_cast<float>(row)+.5f)/half - 1;
            for (int col = left; col < right; ++col) {
                const float u = (static_cast<float>(col)+.5f)/half - 1;
                auto edge = [&](Point e) { return e[x]*u + e[y]*v + e[z]*sign; };
                const float p = edge(e0), q = edge(e1), r = edge(e2);
                if (det > 0 ? (p < 0 || q < 0 || r < 0) : (p > 0 || q > 0 || r > 0))
                    continue;
                const float t = det / (p + q + r);
                const float d2 = t*t*(1 + u*u + v*v);
                float& depth = map[(face*kFace + row)*kFace + col];
                if (d2 > inner*inner && d2 < depth)
                    depth = d2;
            }
        }
    }
}

}  // namespace dream::render::vk::shadow
