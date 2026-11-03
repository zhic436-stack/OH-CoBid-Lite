# 常用任务的快捷入口。命令本身都在 tools/ 里，这里只是缩短输入。
#
# 没有 make 也能跑：直接执行 `python tools/<脚本>.py`，与下面每一行等价。

PY ?= python

.PHONY: help check test gates demo replay lint clean

help:
	@echo "make check    提交前全量闸门（49 项，约 3 分钟，零 API）"
	@echo "make gates    只跑静态闸门，不含全量测试（约 20 秒）"
	@echo "make test     全量离线测试（889 项）"
	@echo "make demo     一条异议的生命周期，离线"
	@echo "make replay   端侧自证重放，零凭据"
	@echo "make lint     仓库体检：死链 / 数字一致性 / 格式预算"

check:
	$(PY) tools/presubmit.py

gates:
	$(PY) tools/preflight.py --strict
	$(PY) tools/check_links.py
	$(PY) tools/check_gate_count.py --strict
	$(PY) tools/verify_headline_numbers.py
	$(PY) tools/check_metric_uniformity.py --strict
	$(PY) tools/readme_style_check.py
	$(PY) tools/apply_deck_text.py --check

test:
	$(PY) -m pytest tests/ -q

demo:
	$(PY) tools/demo_vdr.py

replay:
	$(PY) tools/replay_self_prove.py

lint:
	$(PY) tools/check_links.py
	$(PY) tools/check_number_consistency.py
	$(PY) tools/readme_style_check.py

clean:
	rm -rf .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
