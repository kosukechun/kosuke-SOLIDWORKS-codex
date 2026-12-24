#include "kernel.h"
#include <cmath>
namespace {
constexpr double pi=3.1415926535897932384626433832795;
bool valid(double x) { return std::isfinite(x) && x>0 && x<=100000; }
}
extern "C" int sw_profile_volume(int shape, double width, double height, double diameter, double depth,
                                  const double* h, size_t count, double* out) {
    if (!out || count>200 || (count && !h) || !valid(depth)) return 1;
    double area;
    if (shape==0 && valid(width)&&valid(height)) area=width*height;
    else if (shape==1 && valid(diameter)) area=pi*diameter*diameter/4;
    else return 1;
    for (size_t i=0; i<count; ++i) {
        double x=h[3*i],y=h[3*i+1],d=h[3*i+2],r=d/2;
        if (!std::isfinite(x)||!std::isfinite(y)||!valid(d)) return 1;
        if (shape==0 ? (std::abs(x)+r>=width/2 || std::abs(y)+r>=height/2) :
                        (std::hypot(x,y)+r>=diameter/2)) return 2;
        for (size_t j=0;j<i;++j) {
            if (std::hypot(x-h[3*j],y-h[3*j+1])<=r+h[3*j+2]/2) return 3;
        }
        area-=pi*r*r;
    }
    *out=area*depth;
    return std::isfinite(*out)&&*out>0?0:1;
}
extern "C" int sw_bolt_centers(double pcd,size_t count,double* xy) {
    if (!valid(pcd)||!count||count>200||!xy) return 1;
    for(size_t i=0;i<count;++i){
        const double angle=2*pi*static_cast<double>(i)/static_cast<double>(count);
        xy[2*i]=pcd/2*std::cos(angle); xy[2*i+1]=pcd/2*std::sin(angle);
    }
    return 0;
}
