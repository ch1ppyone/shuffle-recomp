#include "dream/render/interpolate.h"
#include "doctest.h"

using namespace dream::render;

namespace {
Frame scene(float x) {
    Frame f;
    f.vertices = {{x, 40, 1}, {x + 12, 40, 2}, {x, 52, 1},
                  {x, 40, 1}, {x + 1, 41, 2}, {x + 1, 42, 1},
                  {x, 40, 4}, {x + 12, 40, 4}, {x, 52, 4}};
    for (unsigned first : {0u, 3u, 6u}) {
        Polygon p{};
        p.first = first;
        p.count = 3;
        p.tcw = first;
        f.lists[2].push_back(p);
    }
    return f;
}
}  // namespace

TEST_CASE("smooth60 keeps outlines joined and leaves the HUD and guest data intact") {
    auto before = scene(100);
    auto after = scene(108);
    before.lists[2][1].tcw = 88;  // outline has no direct match
    Frame mid;
    BlendOptions options;
    options.coherent = true;
    std::vector<StripPair> pairs;
    BlendStats stats;
    REQUIRE(blend_frames(before, after, options, pairs, mid, stats));
    CHECK(mid.vertices[0].x == doctest::Approx(104));
    CHECK(mid.vertices[3].x == mid.vertices[0].x);
    CHECK(mid.vertices[6].x == 108);
    CHECK(after.vertices[0].x == 108);
    CHECK_FALSE(blend_frames(before, scene(250), options, pairs, mid, stats));
    CHECK(stats.cut);
}
