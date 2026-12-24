#include "kernel.h"
#include <cassert>
#include <cmath>
#include <iostream>
int main() {
    double volume=0;
    const double holes[]={-40,-20,6,40,-20,6,-40,20,6,40,20,6};
    assert(sw_profile_volume(0,100,60,0,5,holes,4,&volume)==0);
    assert(std::abs(volume-(6000-36*std::acos(-1.0))*5)<1e-8);
    const double bad[]={50,0,6};
    assert(sw_profile_volume(0,100,60,0,5,bad,1,&volume)==2);
    const double overlap[]={0,0,6,3,0,6};
    assert(sw_profile_volume(1,0,0,100,5,overlap,2,&volume)==3);
    double xy[12];
    assert(sw_bolt_centers(75,6,xy)==0);
    assert(std::abs(xy[0]-37.5)<1e-12);
    assert(sw_bolt_centers(-1,6,xy)==1);
    std::cout<<"Native kernel checks passed\n";
}
