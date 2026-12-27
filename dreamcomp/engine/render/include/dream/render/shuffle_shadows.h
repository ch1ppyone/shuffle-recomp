#pragma once
#include "dream/render/display_list.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>

namespace dream::render::shuffle::shadows {

// The game supplies a ground quad even while a player is airborne. Its
// reciprocal depth is affine in screen space, including on tilted boards.
struct Ground {
    size_t index;
    float x, y, z, width, height, zx, zy, opacity;
    std::vector<Polygon> pose;
    float bottom = -1e5f;
};

inline bool same_view(const Polygon& a, const Polygon& b) {
    return a.tile_clip == b.tile_clip && (!a.tile_clip ||
        (a.clip_x0 == b.clip_x0 && a.clip_x1 == b.clip_x1 &&
         a.clip_y0 == b.clip_y0 && a.clip_y1 == b.clip_y1));
}

// Each cel outline uses the same unused texture word across its strips.
// Match a whole mesh at once so a swinging limb cannot switch players.
struct Mesh {
    uint32_t key;
    std::vector<Polygon> strips;
    float left=1e5f, right=-1e5f, top=1e5f, bottom=-1e5f, sum=0;
};

constexpr int W=37, H=27;
using Mask = std::array<std::array<float,W>,H>;
struct Point { float x,y; };

inline void triangle(Mask& m, Point a, Point b, Point c) {
    if (a.y>b.y) std::swap(a,b);
    if (b.y>c.y) std::swap(b,c);
    if (a.y>b.y) std::swap(a,b);
    auto edge=[](Point p, Point q, float y) {
        return p.x+(q.x-p.x)*((y-p.y)/(q.y-p.y));
    };
    for(int y=std::max(1,int(std::ceil(a.y))); y<H-1 && float(y)<c.y; ++y) {
        const float row=float(y);
        float l=edge(a,c,row), r=row<b.y ? edge(a,b,row) : edge(b,c,row);
        if(l>r) std::swap(l,r);
        for(int x=std::max(1,int(std::ceil(l))); x<W-1 && float(x)<=r; ++x)
            m[y][x]=1;
    }
}

inline void cast(Frame& frame, const Ground& g, Polygon p, std::vector<Polygon>& out) {
    // Orthographic key light in camera space. Blend depth and image Y
    // according to foreshortening, avoiding division by a near-flat plane.
    const float flat=std::clamp(g.height/g.width,0.06f,1.f);
    const float lift=std::clamp((g.y-g.bottom)/g.width,0.f,1.f);
    const float shift=0.36f*lift;
    auto project=[&](const Vertex& v) {
        float u=(v.x-g.x)/g.width, dy=(v.y-g.y)/g.height;
        float dz=(v.z-g.z-g.zx*(v.x-g.x))/g.z;
        float slope=g.zy*g.height/g.z;
        float depth=dy*flat*flat + dz*slope*(1-flat*flat)/(slope*slope+0.0001f);
        float h=std::clamp((depth-dy)*flat,0.f,2.4f);
        return Point{std::clamp(12+14*(u+.48f*h-shift),-128.f,128.f),
                     std::clamp(10+12*(depth+.24f*h),-128.f,128.f)};
    };
    Mask mask{}, tmp{};
    for(const auto& strip:g.pose) {
        auto v=frame.vertices.data()+strip.first;
        Point a=project(v[0]), b=project(v[1]);
        for(unsigned i=2;i<strip.count;++i) {
            Point c=project(v[i]);
            triangle(mask,a,b,c);
            a=b; b=c;
        }
    }
    for(int pass=0;pass<2+int(lift*4);++pass) {
        for(int y=1;y<H-1;++y)
            for(int x=1;x<W-1;++x)
                tmp[y][x]=(mask[y][x-1]+2*mask[y][x]+mask[y][x+1])*.25f;
        for(int y=1;y<H-1;++y)
            for(int x=1;x<W-1;++x)
                mask[y][x]=(tmp[y-1][x]+2*tmp[y][x]+tmp[y+1][x])*.25f;
    }
    // Smooth vertex alpha keeps these strips in the native depth, clipping
    // and translucency passes. No separate texture upload or second shadow.
    p.pcw &= ~8u;
    p.isp |= 0x04000000u; // disable depth writes
    constexpr int step=2;
    p.count=2*((W-1)/step+1);
    for(int row=0;row<H-1;row+=step) {
        p.first=static_cast<uint32_t>(frame.vertices.size());
        for(int x=0;x<W;x+=step) for(int y=row;y<=row+step;y+=step) {
            float u=float(x-12)/14.f+shift, v=float(y-10)/12.f;
            float dx=u*g.width, dy=v*g.height;
            float contact=.49f*std::exp(-11*(u*u+v*v)-5*lift);
            float alpha=g.opacity*(contact+.58f*mask[y][x]*(1-.55f*lift));
            Vertex vert{};
            vert.x=g.x+dx; vert.y=g.y+dy;
            vert.z=std::max(.01f*g.z,g.z+g.zx*dx+g.zy*dy);
            vert.base=(uint32_t(255*std::min(alpha,1.f)+.5f)<<24)|0x070918u;
            frame.vertices.push_back(vert);
        }
        out.push_back(p);
    }
}

inline void apply(Frame& frame) {
    const bool original=std::getenv("SS_ORIGINAL_SHADOWS")!=nullptr;
    if(original) return;
    auto& list=frame.lists[static_cast<unsigned>(ListType::Translucent)];
    std::vector<Ground> grounds;
    for(size_t i=0;i<list.size();++i) {
        const auto& p=list[i];
        if(p.pcw!=0x8282000a || p.tcw!=0x10069600 || p.count!=4) continue;
        auto v=frame.vertices.data()+p.first;
        if(std::abs(v[0].u-.9382f)>.0001f || v[0].v!=0 ||
           std::abs(v[3].v-.0585f)>.0001f) continue;
        float ax=v[2].x-v[0].x, ay=v[2].y-v[0].y, az=v[2].z-v[0].z;
        float bx=v[1].x-v[0].x, by=v[1].y-v[0].y, bz=v[1].z-v[0].z;
        float det=ax*by-ay*bx;
        // UV axes can rotate freely as the camera orbits the board.
        float w=std::hypot(ax,bx);
        if (!(w>6 && w<460)) continue;
        float h=std::abs(det)/w;
        if(!(h>1 && h<w*1.6f)) continue;
        float x=0,y=0,z=0;
        for(int j=0;j<4;++j) { x+=v[j].x; y+=v[j].y; z+=v[j].z; }
        if(!(z>0 && std::isfinite(z) && std::isfinite(x) && std::isfinite(y))) continue;
        grounds.push_back({i,x/4,y/4,z/4,w,h,(az*by-ay*bz)/det,
                           (ax*bz-az*bx)/det,static_cast<float>(v->base>>24)/255.f,{}});
    }
    if(grounds.empty()) return;
    std::vector<Mesh> meshes;
    for(const auto& p:list) {
        if(p.pcw!=0x82820002 || p.count<3 || p.tcw<0x38000000 || p.tcw>=0x40000000) continue;
        auto v=frame.vertices.data()+p.first;
        if(v->base!=0xff000000) continue;
        if (!std::all_of(v,v+p.count,[](const Vertex& t) {
            return std::abs(t.x)<1e5f && std::abs(t.y)<1e5f && t.z>0 && t.z<1e4f;
        })) continue;
        auto it=std::find_if(meshes.begin(),meshes.end(),[&](const Mesh& m) {
            return p.tcw==m.key && same_view(p,m.strips.front());
        });
        if(it==meshes.end()) { meshes.push_back({p.tcw,{}}); it=meshes.end()-1; }
        it->strips.push_back(p);
        it->sum+=v->z;
        for(unsigned j=0;j<p.count;++j) {
            it->left=std::min(it->left,v[j].x); it->right=std::max(it->right,v[j].x);
            it->top=std::min(it->top,v[j].y); it->bottom=std::max(it->bottom,v[j].y);
        }
    }
    for(auto& m:meshes) {
        if(m.strips.size()<48) continue;
        Ground* best=nullptr;
        float score=1.5f;
        for(auto& g:grounds) {
            if(!same_view(list[g.index],m.strips.front())) continue;
            float dx=((m.left+m.right)/2-g.x)/g.width, dy=(g.y-m.bottom)/g.width;
            float dz=m.sum/float(m.strips.size())/g.z-1;
            float size=std::max(m.right-m.left,m.bottom-m.top)/g.width;
            if(size<.32f || size>3 || dy<-.86f || dy>2.7f || std::abs(dx)>.84f) continue;
            float cost=dx*dx+.15f*dy*dy+16*dz*dz;
            if(cost<score) { best=&g; score=cost; }
        }
        if(best) {
            best->bottom=std::max(best->bottom,m.bottom);
            best->pose.insert(best->pose.end(),m.strips.begin(),m.strips.end());
        }
    }
    std::vector<Polygon> out;
    size_t start=0;
    for(const auto& g:grounds) {
        if(g.pose.size()<100) continue;
        out.insert(out.end(),list.begin()+start,list.begin()+g.index);
        cast(frame,g,list[g.index],out);
        start=g.index+1;
    }
    if(start) {
        out.insert(out.end(),list.begin()+start,list.end());
        list.swap(out);
    }
}
} // namespace dream::render::shuffle::shadows
