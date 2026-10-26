#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""结构化就绪校验：不编译也能证明工程"像不像一个能编的 DevEco 工程"。"""
import io, json, os, re, sys

APP = os.path.dirname(os.path.abspath(__file__))


def load_json5(p):
    t = io.open(p, encoding="utf-8").read()
    t = re.sub(r"//[^\n]*", "", t)                 # 去行注释
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)   # 去块注释
    t = re.sub(r",(\s*[}\]])", r"\1", t)          # 去尾逗号
    return json.loads(t)


def main():
    out = {"checks": [], "ok": True}

    def chk(name, ok, detail=""):
        out["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            out["ok"] = False

    need = ["build-profile.json5", "oh-package.json5", "hvigorfile.ts",
            "hvigor/hvigor-config.json5", "AppScope/app.json5",
            "AppScope/resources/base/media/app_icon.png",
            "entry/build-profile.json5", "entry/oh-package.json5", "entry/hvigorfile.ts",
            "entry/src/main/module.json5",
            "entry/src/main/ets/entryability/EntryAbility.ets",
            "entry/src/main/ets/pages/Index.ets",
            "entry/src/main/resources/base/profile/main_pages.json",
            "entry/src/main/resources/base/media/icon.png",
            "entry/src/ohosTest/module.json5",
            "entry/src/ohosTest/ets/test/List.test.ets",
            "entry/src/ohosTest/ets/test/Ability.test.ets",
            "entry/src/main/resources/rawfile/overview-snapshot.json",
            "entry/src/main/resources/rawfile/cost-snapshot.json",
            "entry/src/main/resources/rawfile/tasks-snapshot.json"]
    for rel in need:
        chk("file:" + rel, os.path.exists(os.path.join(APP, rel.replace("/", os.sep))))

    parsed = {}
    for rel in ["build-profile.json5", "oh-package.json5", "hvigor/hvigor-config.json5",
                "AppScope/app.json5", "entry/build-profile.json5", "entry/oh-package.json5",
                "entry/src/main/module.json5", "entry/src/main/resources/base/profile/main_pages.json"]:
        p = os.path.join(APP, rel.replace("/", os.sep))
        try:
            parsed[rel] = load_json5(p)
            chk("json5-parse:" + rel, True)
        except Exception as e:                                        # noqa: BLE001
            chk("json5-parse:" + rel, False, str(e)[:80])

    app = parsed.get("AppScope/app.json5", {}).get("app", {})
    for k in ("bundleName", "versionCode", "versionName", "icon", "label"):
        chk("app.json5." + k, bool(app.get(k)), str(app.get(k)))

    mod = parsed.get("entry/src/main/module.json5", {}).get("module", {})
    chk("module.type==entry", mod.get("type") == "entry", str(mod.get("type")))
    chk("module.deviceTypes 含 tablet", "tablet" in (mod.get("deviceTypes") or []), str(mod.get("deviceTypes")))
    chk("module.pages 指向 $profile", mod.get("pages") == "$profile:main_pages", str(mod.get("pages")))
    perms = [p.get("name") for p in (mod.get("requestPermissions") or [])]
    chk("权限含 INTERNET", "ohos.permission.INTERNET" in perms, str(perms))
    abilities = mod.get("abilities") or []
    chk("有 EntryAbility", any(a.get("name") == "EntryAbility" for a in abilities), str(len(abilities)))
    chk("srcEntry 指向文件存在",
        all(os.path.exists(os.path.join(APP, "entry/src/main/ets/entryability/EntryAbility.ets"))
            for a in abilities if a.get("name") == "EntryAbility"))

    pages = parsed.get("entry/src/main/resources/base/profile/main_pages.json", {}).get("src", [])
    for pg in pages:
        chk("page 存在:" + pg, os.path.exists(os.path.join(APP, "entry/src/main/ets", pg + ".ets")))

    prog = parsed.get("build-profile.json5", {})
    chk("build-profile 有 products", bool((prog.get("app") or {}).get("products")))
    chk("build-profile 有 modules", bool(prog.get("modules")))

    idx = io.open(os.path.join(APP, "entry/src/main/ets/pages/Index.ets"), encoding="utf-8").read()
    chk("Index.ets 用原生 http（未用 Web 组件）", ("@ohos.net.http" in idx) and ("Web(" not in idx))
    chk("Index.ets 声明组件", "@Entry" in idx and "@Component" in idx)



    # ---- ArkTS 静态检查（没有编译器时，至少把"能不能编译"的前置条件查一遍）----
    ets_dir = os.path.join(APP, "entry", "src", "main", "ets")
    ets_files = []
    for base, _d, names in os.walk(ets_dir):
        ets_files += [os.path.join(base, n) for n in names if n.endswith(".ets")]
    ets_dir2 = os.path.join(APP, "entry", "src", "ohosTest", "ets")
    for base, _d, names in os.walk(ets_dir2):
        ets_files += [os.path.join(base, n) for n in names if n.endswith(".ets")]

    chk("ArkTS 文件数 >= 3", len(ets_files) >= 3, str(len(ets_files)))
    for f in ets_files:
        rel = os.path.relpath(f, APP).replace(os.sep, "/")
        src = io.open(f, encoding="utf-8").read()
        for pair in (("{}", "{", "}"), ("()", "(", ")"), ("[]", "[", "]")):
            chk("括号配平 %s: %s" % (pair[0], rel), src.count(pair[1]) == src.count(pair[2]),
                "%d/%d" % (src.count(pair[1]), src.count(pair[2])))
        imports = re.findall(r"import\s+\w+\s+from\s+'([^']+)'", src)
        bad = [i for i in imports if not (i.startswith("@ohos.") or i.startswith("./") or i.startswith("../"))]
        chk("import 只用 @ohos.* 或相对路径: %s" % rel, not bad, str(bad))
    idx = io.open(os.path.join(ets_dir, "pages", "Index.ets"), encoding="utf-8").read()
    chk("Index.ets 无 Web 组件", "Web(" not in idx)
    for deco in ("@Entry", "@Component"):
        chk("Index.ets 含 %s" % deco, deco in idx)
    for b in ("card(", "bars(", "loadOffline(", "loadOfflineData(", "refresh(", "runOnce("):
        chk("Index.ets 定义/使用 %s" % b, b in idx)

    # ---- HAR 共享包检查（框架层交付物）----
    har = os.path.join(APP, "ohcobid-framework")
    chk("har_module_dir", os.path.isdir(har), "ohcobid-framework/ 目录存在")
    chk("har_package_manifest", os.path.isfile(os.path.join(har, "oh-package.json5")), "oh-package.json5 存在")
    chk("har_module_manifest", os.path.isfile(os.path.join(har, "src", "main", "module.json5")), "module.json5 存在")
    chk("har_index_export", os.path.isfile(os.path.join(har, "src", "main", "ets", "index.ets")), "index.ets 存在")
    chk("har_gateway_impl", os.path.isfile(os.path.join(har, "src", "main", "ets", "DSoftBusGateway.ets")), "网关实现在库内")
    chk("har_docs", os.path.isfile(os.path.join(har, "README.md")), "库的使用说明存在")
    bp = os.path.join(APP, "build-profile.json5")
    chk("har_registered", os.path.isfile(bp) and "ohcobid-framework" in io.open(bp, encoding="utf-8").read(), "已在 build-profile 登记")
    ix = os.path.join(har, "src", "main", "ets", "index.ets")
    if os.path.isfile(ix):
        s = io.open(ix, encoding="utf-8").read()
        chk("har_exports_api", all(k in s for k in ("BridgeServer", "DeviceRoster", "FrameReader", "SessionHub", "encodeFrame")), "导出五个符号")
    mj = os.path.join(har, "src", "main", "module.json5")
    if os.path.isfile(mj):
        chk("har_type", '"type": "har"' in io.open(mj, encoding="utf-8").read(), "模块类型为 har")

    # ── @Builder 不许用「标量参数」（2026-10-26 加）────────────────────
    #
    # 为什么：ArkUI 的 @Builder 用**值参数**时，父组件 @State 变化**不会**重新
    # 执行 builder。实测过的真实事故：`@Builder card(title: string, body: string)`
    # 配合 `this.card('状态', this.status)`，refresh() 把 this.status 改成
    # 「已连接 · 469 字节」（console 日志亲眼看到字段变了），而界面一直停在
    # 「未连接」。这是 gemini 第 3 条报的那个 bug。
    #
    # 正确写法：参数传对象（@Builder card(params: CardParams) + this.card({...})），
    # 或者不传参直接读 this.*。
    idx_page = os.path.join(APP, "entry", "src", "main", "ets", "pages", "Index.ets")
    if os.path.exists(idx_page):
        src_page = io.open(idx_page, encoding="utf-8").read()
        bad_builders = []
        for m in re.finditer(r"@Builder\s*\n\s*(\w+)\(([^)]*)\)", src_page):
            name, params = m.group(1), m.group(2).strip()
            if not params:
                continue  # 无参 builder 读 this.* 是安全的
            for part in params.split(","):
                if ":" not in part:
                    continue
                typ = part.split(":", 1)[1].strip()
                if re.match(r"^(string|number|boolean)(\[\])?$", typ):
                    bad_builders.append(name + ":" + typ)
        chk("builder_no_scalar_params", not bad_builders,
            ("这些 @Builder 用了标量值参数，状态变化不会重绘：" + ", ".join(bad_builders))
            if bad_builders else "")

    dst = os.path.join(APP, "STRUCTURE-CHECK.json")
    io.open(dst, "w", encoding="utf-8", newline="\n").write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    print("checks=%d failed=%d -> %s" % (len(out["checks"]), sum(1 for c in out["checks"] if not c["ok"]), dst))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
