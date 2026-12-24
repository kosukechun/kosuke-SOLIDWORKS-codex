"""Build the optional Cython C++ extension in-place; use approved compiler/toolchain."""
from pathlib import Path
from setuptools import Extension, setup
from Cython.Build import cythonize
import sys
root=Path(__file__).resolve().parent
# Use checkout-relative paths so setuptools can build wheels as well as in-place.
setup(name="kosuke-solidworks-native",ext_modules=cythonize([
    Extension("swbridge._native",["bindings/kernel.pyx","native/kernel.cpp"],
              include_dirs=["native"],language="c++",
              extra_compile_args=["/O2","/std:c++17"] if sys.platform=="win32" else ["-O3","-std=c++17"])
],compiler_directives={"language_level":3}))
