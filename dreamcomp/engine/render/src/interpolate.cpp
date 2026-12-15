#include "dream/render/interpolate.h"

#include <algorithm>
#include <cmath>

namespace dream::render {

namespace {

bool same(const Polygon& a, const Polygon& b) {
    return a.count == b.count && a.pcw == b.pcw && a.isp == b.isp && a.tsp == b.tsp &&
           a.tcw == b.tcw && a.tsp1 == b.tsp1 && a.tcw1 == b.tcw1;
}

}  // namespace

MatchStats match_frames(const Frame& older, const Frame& newer, unsigned window,
                        std::vector<StripPair>& out) {
    out.clear();
    MatchStats st;
    for (std::uint32_t l = 0; l < newer.lists.size(); ++l) {
        const auto& A = older.lists[l];
        const auto& B = newer.lists[l];
        st.strips_a += static_cast<std::uint32_t>(A.size());
        st.strips_b += static_cast<std::uint32_t>(B.size());
        for (const auto& p : B) st.vertices_b += p.count;
        std::size_t i = 0, j = 0;
        while (i < A.size() && j < B.size()) {
            if (same(A[i], B[j])) {
                out.push_back({l, static_cast<std::uint32_t>(i), static_cast<std::uint32_t>(j)});
                ++st.matched;
                st.matched_vertices += B[j].count;
                ++i;
                ++j;
                continue;
            }
            // The nearest resynchronisation: older has extra strips, or newer has new ones.
            std::size_t skip_a = 0, skip_b = 0;
            for (unsigned d = 1; d <= window; ++d) {
                if (i + d < A.size() && same(A[i + d], B[j])) {
                    skip_a = d;
                    break;
                }
                if (j + d < B.size() && same(A[i], B[j + d])) {
                    skip_b = d;
                    break;
                }
            }
            if (skip_a)
                i += skip_a;
            else if (skip_b)
                j += skip_b;
            else {
                ++i;
                ++j;
            }
        }
    }
    return st;
}

// Shuffle submits faces and their outlines in separate strips. Submission order
// changes with visibility, so animating each strip independently tears the mesh.
// Estimate a continuous displacement from pairs whose UVs and local shape agree.
// Preserve the new frame's depth, texture coordinates and flat HUD layers.
static bool coherent_blend(const Frame& older, const Frame& newer, const BlendOptions& opt,
                           const std::vector<StripPair>& pairs, Frame& out, BlendStats& stats) {
    constexpr int cols = 60, rows = 36;
    struct Motion { float x = 0, y = 0, weight = 0; };
    std::array<Motion, cols * rows> grid{};
    const auto visit = [](const Vertex& v, auto fn) {
        const float x = v.x / 16 + 10, y = v.y / 16 + 3;
        if (!(x >= 0 && x < cols - 1 && y >= 0 && y < rows - 1))
            return;
        const int i = static_cast<int>(x), j = static_cast<int>(y);
        const float u = x - static_cast<float>(i), w = y - static_cast<float>(j);
        const int n = j * cols + i;
        fn(n, (1-u)*(1-w));
        fn(n+1, u*(1-w));
        fn(n+cols, (1-u)*w);
        fn(n+cols+1, u*w);
    };
    const auto spatial = [](const Frame& f, const Polygon& p) {
        for (unsigned i = 1; i < p.count; ++i)
            if (f.vertices[p.first+i].z != f.vertices[p.first].z)
                return true;
        return false;
    };
    for (const auto& pair : pairs) {
        const auto& a = older.lists[pair.list][pair.a];
        const auto& b = newer.lists[pair.list][pair.b];
        if (!spatial(newer, b))
            continue;
        const auto* va = older.vertices.data() + a.first;
        const auto* vb = newer.vertices.data() + b.first;
        const float dx = va->x - vb->x, dy = va->y - vb->y;
        bool good = std::abs(dx) < 32 && std::abs(dy) < 32;
        for (unsigned k = 0; good && k < b.count; ++k) {
            good = std::abs(va[k].x - vb[k].x - dx) <= 4 &&
                   std::abs(va[k].y - vb[k].y - dy) <= 4 &&
                   (!(b.pcw & 8u) || (va[k].u == vb[k].u && va[k].v == vb[k].v));
        }
        if (!good) {
            ++stats.jumped_strips;
            continue;
        }
        ++stats.blended_strips;
        for (unsigned k = 0; k < b.count; ++k) {
            visit(vb[k], [&](int n, float weight) {
                grid[n].x += weight * (va[k].x - vb[k].x);
                grid[n].y += weight * (va[k].y - vb[k].y);
                grid[n].weight += weight;
            });
        }
    }
    if (!stats.blended_strips)
        return false;
    for (auto& m : grid) {
        const float scale = m.weight > 0 ? (1 - opt.t) / m.weight : 0;
        m.x *= scale;
        m.y *= scale;
    }
    for (const auto& list : newer.lists) {
        for (const auto& p : list) {
            if (!spatial(newer, p))
                continue;
            for (unsigned k = 0; k < p.count; ++k) {
                const auto& src = newer.vertices[p.first+k];
                auto& v = out.vertices[p.first+k];
                v = src;
                visit(src, [&](int n, float weight) {
                    v.x += grid[n].x * weight;
                    v.y += grid[n].y * weight;
                });
            }
        }
    }
    return true;
}

bool blend_frames(const Frame& older, const Frame& newer, const BlendOptions& opt,
                  std::vector<StripPair>& pairs, Frame& out, BlendStats& stats) {
    out = newer;
    stats = BlendStats{};
    stats.match = match_frames(older, newer, opt.window, pairs);
    // Camera cut test: the median movement of paired, on-screen first vertices.
    std::vector<float> motion;
    motion.reserve(pairs.size());
    for (const auto& p : pairs) {
        const Vertex& va = older.vertices[older.lists[p.list][p.a].first];
        const Vertex& vb = newer.vertices[newer.lists[p.list][p.b].first];
        if (vb.x >= 0.0f && vb.x <= 640.0f && vb.y >= 0.0f && vb.y <= 480.0f)
            motion.push_back(std::hypot(vb.x - va.x, vb.y - va.y));
    }
    if (!motion.empty()) {
        std::nth_element(motion.begin(), motion.begin() + motion.size() / 2, motion.end());
        stats.median_motion = motion[motion.size() / 2];
    }
    if (stats.median_motion > opt.cut_median) {
        stats.cut = true;
        return false;
    }
    if (opt.coherent)
        return coherent_blend(older, newer, opt, pairs, out, stats);
    const float t = opt.t;
    for (const auto& p : pairs) {
        const Polygon& pa = older.lists[p.list][p.a];
        const Polygon& pb = out.lists[p.list][p.b];
        bool ok = true;
        for (std::uint32_t k = 0; k < pb.count && ok; ++k) {
            const Vertex& va = older.vertices[pa.first + k];
            const Vertex& vb = out.vertices[pb.first + k];
            ok = std::isfinite(va.x) && std::isfinite(va.y) && std::isfinite(va.z) &&
                 std::isfinite(vb.x) && std::isfinite(vb.y) && std::isfinite(vb.z) &&
                 std::abs(vb.x - va.x) <= opt.max_jump && std::abs(vb.y - va.y) <= opt.max_jump;
        }
        if (!ok) {
            ++stats.jumped_strips;
            continue;
        }
        for (std::uint32_t k = 0; k < pb.count; ++k) {
            const Vertex& va = older.vertices[pa.first + k];
            Vertex& vb = out.vertices[pb.first + k];
            vb.x = va.x + (vb.x - va.x) * t;
            vb.y = va.y + (vb.y - va.y) * t;
            vb.z = va.z + (vb.z - va.z) * t;
        }
        ++stats.blended_strips;
    }
    // Blended depths lie between the two frames': keep the projection range covering both.
    out.min_z = std::min(older.min_z, newer.min_z);
    out.max_z = std::max(older.max_z, newer.max_z);
    return true;
}

}  // namespace dream::render
