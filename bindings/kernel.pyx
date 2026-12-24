# distutils: language = c++
# cython: language_level=3
from libc.stddef cimport size_t
from libcpp.vector cimport vector
cdef extern from "kernel.h":
    int sw_profile_volume(int shape, double width, double height, double diameter,
                          double depth, const double* holes_xyz, size_t count, double* volume) noexcept nogil
    int sw_bolt_centers(double pcd_mm, size_t count, double* xy) noexcept nogil

def profile_volume(int shape, double width, double height, double diameter, double depth, holes):
    cdef vector[double] flat
    cdef double result=0
    cdef size_t count=len(holes)
    cdef const double* ptr=NULL
    cdef int code
    if count>200: raise ValueError("Maximum 200 holes")
    for x,y,d in holes:
        flat.push_back(float(x))
        flat.push_back(float(y))
        flat.push_back(float(d))
    if count: ptr=&flat[0]
    with nogil:
        code=sw_profile_volume(shape,width,height,diameter,depth,ptr,count,&result)
    if code==2: raise ValueError("hole touches/exceeds outer profile")
    if code==3: raise ValueError("holes overlap or touch")
    if code!=0: raise ValueError("invalid geometry")
    return result

def bolt_centers(double pcd, size_t count):
    cdef vector[double] xy
    cdef int code
    cdef size_t i
    if not 1<=count<=200: raise ValueError("bolt count must be 1..200")
    xy.resize(2*count)
    with nogil:
        code=sw_bolt_centers(pcd,count,&xy[0])
    if code!=0: raise ValueError("invalid bolt circle")
    return [(xy[2*i],xy[2*i+1]) for i in range(count)]
