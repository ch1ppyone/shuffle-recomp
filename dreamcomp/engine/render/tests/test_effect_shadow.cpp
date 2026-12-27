#include "../src/vk/effect_shadow.h"

#include "doctest.h"

namespace {
using namespace dream::render::vk::shadow;
constexpr int middle = kFace / 2;
constexpr unsigned center = middle * kFace + middle;

TEST_CASE("Each point light face stores radial depth and keeps the nearest blocker") {
    std::array<float, kCube> map;
    map.fill(10000.f);
    for (unsigned face = 0; face < 6; ++face) {
        const auto axis = face / 2;
        auto point = [=](float u, float v, float d) {
            Point p{};
            p[axis] = face % 2 ? -d : d;
            p[(axis + 1) % 3] = u;
            p[(axis + 2) % 3] = v;
            return p;
        };
        for (float d : {10.f, 20.f, 1.f})
            triangle(map.data(), point(-5,-5,d), point(5,-5,d), point(0,5,d), 100, 8);
        const auto pixel = face * kFace * kFace + center;
        CHECK(map[pixel] == doctest::Approx(100.f * (1.f + 2.f / (kFace * kFace))));
        CHECK(map[face * kFace * kFace] == 10000.f);
    }
}

TEST_CASE("A triangle across a cube edge covers both faces in either winding") {
    std::array<float, kCube> map{};
    const Point a{10, 4, -5}, b{4, 10, -5}, c{7, 7, 6};
    for (bool reverse : {true, false}) {
        map.fill(10000.f);
        triangle(map.data(), a, reverse ? c : b, reverse ? b : c, 100, 1);
        CHECK(map[middle * kFace + kFace - 1] < 110.f);
        CHECK(map[2 * kFace * kFace + (kFace - 1) * kFace + middle] < 110.f);
        CHECK(map[center] == 10000.f);
    }
}
}  // namespace
