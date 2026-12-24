#pragma once
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
// Return 0 on success; 1 invalid input; 2 hole outside; 3 overlapping holes.
// holes_xyz is a packed [x_mm,y_mm,diameter_mm] array, count <= 200.
int sw_profile_volume(int shape, double width, double height, double diameter,
                      double depth, const double* holes_xyz, size_t count, double* volume);
// Pairs [x,y] in caller-owned buffer of count*2 doubles.
int sw_bolt_centers(double pcd_mm, size_t count, double* xy);
#ifdef __cplusplus
}
#endif
