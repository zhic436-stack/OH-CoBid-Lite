# 第一条真实闭环 —— 预登记判据（跑之前写死，跑完不改）

任务：task_bug.txt（sandbox/port_util.py 的 get_port，port=0 边界陷阱）
工件：sandbox/port_util.py（含 int(config.get("port") or 8080)）
机器核查器：sandbox/check_port_fix.py  -> 命令证据 python sandbox/check_port_fix.py
运行：python vdc_run.py --task-file task_bug.txt --level 1 --out bug_run1.json  （只跑一次）

## 验收判据
C1 组队：Planner 与 Critic 来自不同 family；Critic 不是 glm-4-flash。
C2 异议：至少 1 条真实 Critic objection（objs 非空）。
C3 证据：该异议的 evidence.kind == "command"，且 evidence_eligible == true，
        且 evidence_result.executed == true、passed == false（机器证据当场证明原方案有问题）。
C4 判定：该异议 status 进入 VALIDATED。
C5 修订：repair_round >= 1，即 Planner 确实针对该异议做了定向修订。
C6 复验：同一证据重跑后变为 passed == true，异议转为 RESOLVED。
C7 终态：LOCK_RESOLVED 且 execution_allowed == true。
C8 证据等级：verification_grade == "VERIFIED"（不是 REVIEWED）。

## 预先登记的失败解释
F1 Critic 未提异议（0 条）-> 记为「真实闭环未验证（模型首次就写对，没有可验证的异议）」，
   不改 prompt 当场重跑十遍。
F2 Critic 提了错误异议（evidence_result.passed == true 却被 VALIDATED）
   -> 记为「Evidence Gate / Verifier 有效性存疑」，同样不重跑，先看数据。
F3 任何证据用 kind=none -> C8 必然 REVIEWED，如实记录，不伪造 VERIFIED。
