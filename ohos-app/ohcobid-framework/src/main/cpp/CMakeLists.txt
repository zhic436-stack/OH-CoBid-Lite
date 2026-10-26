cmake_minimum_required(VERSION 3.5.0)
project(ohcobid_native)

set(NATIVERENDER_ROOT_PATH ${CMAKE_CURRENT_SOURCE_DIR})

include_directories(${NATIVERENDER_ROOT_PATH})

# 原生层三块：编解码（纯函数）、TCP 服务端（poll 循环 + 线程）、NAPI 绑定
add_library(ohcobid_native SHARED
    napi_init.cpp
    frame_codec.c
    native_server.c
    vdr_state.c
)

# 原生 DFX：启用 hilog（宿主测试不定义这个宏，宏自动降级为空操作）
target_compile_definitions(ohcobid_native PRIVATE OC_HAS_HILOG=1 OC_HAS_HIAPPEVENT=1)

target_link_libraries(ohcobid_native PUBLIC libace_napi.z.so libhilog_ndk.z.so libhiappevent_ndk.z.so)
