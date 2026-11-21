# wsim._core: Jolt v5.6.0(커밋 e77f175595e6, 고정) + 접촉 충격량 패치 + pybind11 (ARCHITECTURE 9.2·9.3절)
cmake_minimum_required(VERSION 3.24)
project(wsim_core CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
foreach(t TARGET_UNIT_TESTS TARGET_HELLO_WORLD TARGET_PERFORMANCE_TEST TARGET_SAMPLES TARGET_VIEWER ENABLE_ALL_WARNINGS
          FLOATING_POINT_EXCEPTIONS_ENABLED CROSS_PLATFORM_DETERMINISTIC DOUBLE_PRECISION ENABLE_INSTALL)
  set(${t} OFF CACHE BOOL "" FORCE)
endforeach()
set(CPP_RTTI_ENABLED ON CACHE BOOL "" FORCE)
include(FetchContent)
FetchContent_Declare(jolt
  URL https://github.com/jrouwe/JoltPhysics/archive/e77f175595e64cb44218cc9d9d56fc365ad0e36a.tar.gz
  URL_HASH SHA256=1f32328fb763135de10a244568d6ccb2ed9b1e6593fafe6dc6db5b2719d330bd
  PATCH_COMMAND patch -p1 -i ${CMAKE_CURRENT_SOURCE_DIR}/../stage2/jolt/patches/contact_impulses.patch
  SOURCE_SUBDIR Build)
FetchContent_MakeAvailable(jolt)
set(PYBIND11_FINDPYTHON ON)
find_package(Python COMPONENTS Interpreter Development.Module REQUIRED)
execute_process(COMMAND ${Python_EXECUTABLE} -m pybind11 --cmakedir OUTPUT_VARIABLE pybind11_DIR OUTPUT_STRIP_TRAILING_WHITESPACE)
find_package(pybind11 CONFIG REQUIRED)
pybind11_add_module(_core world.cpp hooks.cpp snapshot.cpp bind.cpp water.cpp)
target_link_libraries(_core PRIVATE Jolt)
target_include_directories(_core PRIVATE ${jolt_SOURCE_DIR})
set_target_properties(_core PROPERTIES LIBRARY_OUTPUT_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/../src/wsim)
