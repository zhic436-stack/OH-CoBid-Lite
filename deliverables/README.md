# Submission readiness

| Competition requirement | Current artifact | Status |
|---|---|---|
| 参赛作品简介 | `作品简介.md` | Draft present |
| 项目文档 | `项目文档.md` | Draft present |
| 项目视频或 PPT | `视频脚本.md`, `figures/*.svg` | **Deferred by owner until the project is complete** |
| 代码与复现说明 | repository `README.md`, `docs/`, `tests/` | Present; 260 offline tests pass |
| OpenHarmony evidence | `adapters/ohos/` | L1 bridge + QEMU L2 + **L3 device trust and directed chain** (see `adapters/ohos/evidence/L3-REPORT.md`); L3 CoAP discovery and L4 not executed |
| Repository submission | AtomGit / GitCode remote | Configured |

The `OH-CoBid-Lite-答辩草稿-v*.pptx` files are internal sandbox drafts.
They must not be submitted or counted as a completed deliverable.

Run `python tools/check_submission.py` before submission.

The current honest claim is:

> The Python collaboration protocol and real-LLM experiment pipeline are
> complete and reproducible. The DSoftBus integration has offline bridge
> coverage plus a passing two-node openEuler Embedded QEMU run: hichain device
> trust is established and one directed message crosses the bus intact.
> CoAP service discovery also passes in the same run (both nodes see each other's
> UDID), with one caveat: it needs a runtime `LD_PRELOAD` shim because this image
> sends discovery requests to `0.0.0.0`. The end-to-end G3 pipeline is still open, and
> none of this has been proven on OpenHarmony hardware.
