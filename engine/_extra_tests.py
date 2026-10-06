

# ---------------- 判据 9：原子提交不做降级 ----------------

def test_c11_replace_failure_is_not_downgraded_to_copy(tmp_path, monkeypatch):
    target = str(tmp_path / "x.json")

    def boom(a, b):
        raise OSError(18, "Invalid cross-device link")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(run_store.PersistError):
        run_store.atomic_write_json(target, {"a": 1})
    assert not os.path.exists(target), "失败时不允许留下半成品目标文件"
    assert [n for n in os.listdir(str(tmp_path)) if n.startswith(".tmp-")] == [], "临时文件必须被清理"


def test_c11b_tmp_file_is_created_next_to_the_target(tmp_path, monkeypatch):
    seen = {}
    real_replace = os.replace

    def spy(a, b):
        seen["tmp"] = a
        seen["dst"] = b
        return real_replace(a, b)

    monkeypatch.setattr(os, "replace", spy)
    target = str(tmp_path / "steps" / "0001-x.json")
    run_store.atomic_write_json(target, {"a": 1})
    assert os.path.dirname(os.path.abspath(seen["tmp"])) == os.path.dirname(os.path.abspath(target)), \
        "临时文件必须与目标同目录（否则 os.replace 可能跨卷）"


# ---------------- 判据 10：观察可吞、持久化不可吞 ----------------

def test_c12_persistence_failure_stops_the_run(tmp_path, monkeypatch):
    root = str(tmp_path / "runs")
    real = run_store.atomic_write_json

    def flaky(path, obj):
        if "planner_done" in os.path.basename(path):
            raise run_store.PersistError("模拟磁盘写失败")
        return real(path, obj)

    monkeypatch.setattr(run_store, "atomic_write_json", flaky)
    with pytest.raises(run_store.PersistError):
        offline_run(root)


def test_c13_telemetry_failure_is_swallowed_but_persist_failure_is_not():
    def telemetry_boom(kind, payload):
        raise ValueError("telemetry 坏了")

    vdc_lite._emit(telemetry_boom, "planner_done", {})      # 观察失败：吞掉，不抛

    class Fatal(Exception):
        fatal = True

    def persist_boom(kind, payload):
        raise Fatal("持久化失败")

    with pytest.raises(Fatal):
        vdc_lite._emit(persist_boom, "planner_done", {})
