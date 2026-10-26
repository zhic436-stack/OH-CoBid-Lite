cmake_minimum_required(VERSION 3.5.0)
project(ohcobid_native)

set(NATIVERENDER_ROOT_PATH ${CMAKE_CURRENT_SOURCE_DIR})

include_directories(${NATIVERENDER_ROOT_PATH})

# ponytail: P1 只有 napi_init.cpp；P2 起把 frame_codec.c / native_transport.c 加进来
add_library(ohcobid_native SHARED
    napi_init.cpp
    frame_codec.c
)

target_link_libraries(ohcobid_native PUBLIC libace_napi.z.so)
