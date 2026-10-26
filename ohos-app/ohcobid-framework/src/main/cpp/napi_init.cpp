/*
 * OH-CoBid 原生层 · NAPI 模块注册
 *
 * P1 阶段只导出 hello()，目的是把「ArkTS → NAPI → C」这条链路先打通：
 * 管线不通，后面移植编解码、传输内核全是白搭。
 *
 * 模块名 ohcobid_native 必须与 ArkTS 侧 napi.loadLibrary('ohcobid_native') 一致。
 */
#include "napi/native_api.h"

static napi_value Hello(napi_env env, napi_callback_info info) {
    (void)info;
    napi_value result = nullptr;
    napi_create_string_utf8(env, "ohcobid-native-ok", NAPI_AUTO_LENGTH, &result);
    return result;
}

/* 返回整数，用来确认跨语言数值转换也没问题（字符串对了不等于数值对了）。 */
static napi_value Add(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value argv[2] = {nullptr, nullptr};
    napi_get_cb_info(env, info, &argc, argv, nullptr, nullptr);

    int32_t a = 0;
    int32_t b = 0;
    napi_get_value_int32(env, argv[0], &a);
    napi_get_value_int32(env, argv[1], &b);

    napi_value result = nullptr;
    napi_create_int32(env, a + b, &result);
    return result;
}

EXTERN_C_START
static napi_value Init(napi_env env, napi_value exports) {
    napi_property_descriptor desc[] = {
        {"hello", nullptr, Hello, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"add", nullptr, Add, nullptr, nullptr, nullptr, napi_default, nullptr},
    };
    napi_define_properties(env, exports, sizeof(desc) / sizeof(desc[0]), desc);
    return exports;
}
EXTERN_C_END

static napi_module ohcobidModule = {
    .nm_version = 1,
    .nm_flags = 0,
    .nm_filename = nullptr,
    .nm_register_func = Init,
    .nm_modname = "ohcobid_native",
    .nm_priv = nullptr,
    .reserved = {0},
};

/*
 * 模块自注册：动态库被加载时由构造器注册到 NAPI。
 * 注意它是 extern "C" —— 名字被 C++ 改名之后 NAPI 找不到入口。
 */
extern "C" __attribute__((constructor)) void RegisterOhcobidModule(void) {
    napi_module_register(&ohcobidModule);
}
