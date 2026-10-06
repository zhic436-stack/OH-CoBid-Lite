# Phase 3B-R1 真实异构模型 E2E Canary —— 尸检报告

R1 exact run: 20261001-142558-adba50b3
execution_freeze_digest: 5eaae4c329581b4d1ec00a94cd1d37edca0a7bd7bb2d2bedc86864e6bf792c53

## 机械事实
{
  "lock_state": "LOCK_RESOLVED",
  "execution_allowed": true,
  "dispatch_status": "DISPATCH_READY",
  "dispatch_reason": "全部机械校验通过",
  "worker_runtime_invocations": 1,
  "worker_events": {
    "T1": [
      "0001-task_started.json",
      "0002-model_call.json",
      "0003-list_dir.json",
      "0004-observation.json",
      "0005-pair_pushed.json",
      "0006-model_call.json",
      "0007-denied.json",
      "0008-observation.json",
      "0009-pair_pushed.json",
      "0010-model_call.json",
      "0011-denied.json",
      "0012-observation.json",
      "0013-pair_pushed.json",
      "0014-model_call.json",
      "0015-denied.json",
      "0016-observation.json",
      "0017-pair_pushed.json",
      "0018-model_call.json",
      "0019-denied.json",
      "0020-observation.json",
      "0021-pair_pushed.json",
      "0022-model_call.json",
      "0023-denied.json",
      "0024-observation.json",
      "0025-pair_pushed.json",
      "0026-error.json",
      "0027-task_finished.json"
    ]
  },
  "review_logs": [],
  "journal_steps": [
    "0001-vdc_checked.json",
    "0002-dispatch_intent.json",
    "0003-dispatch_committed.json",
    "0004-admission_intent.json",
    "0005-admission_committed.json",
    "0006-worker_intent-T1.json",
    "0007-worker_returned-T1.json",
    "0008-locks_released_after_blocked-T1.json",
    "0009-run_terminal_committed.json"
  ],
  "task_final_states": {
    "T1": "BLOCKED",
    "T2": "READY",
    "T3": "READY",
    "T4": "READY"
  },
  "task_histories": {
    "T1": [
      {
        "at": 1790836095.2016091,
        "state": "READY",
        "owner": "deepseek-chat",
        "event": "CLAIM"
      },
      {
        "at": 1790836095.2035182,
        "state": "RUNNING",
        "owner": "deepseek-chat",
        "event": "TRANSITION",
        "reason": ""
      },
      {
        "at": 1790836101.6373882,
        "state": "BLOCKED",
        "owner": "deepseek-chat",
        "event": "TRANSITION",
        "reason": "步数用尽（6 步）仍未通过完成契约"
      }
    ],
    "T2": [],
    "T3": [],
    "T4": []
  },
  "planner_raw": [
    {
      "f": "planner-raw-orchestration-001-79c44c6a8a87.json",
      "bytes": 3889
    }
  ]
}
