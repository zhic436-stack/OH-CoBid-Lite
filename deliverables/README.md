# Submission readiness

| Competition requirement | Current artifact | Status |
|---|---|---|
| 参赛作品简介 | `作品简介.md` | Draft present |
| 项目文档 | `项目文档.md` | Draft present |
| 项目视频或 PPT | `../docs/assets/ohcobid-demo.mp4`, `视频脚本.md`, `figures/*.svg` | Video committed; `check_submission.py` verifies 1280×720 / 189.4s and full decode |
| 代码与复现说明 | repository `README.md`, `docs/`, `tests/` | Present; test count is verified in CI / local handoff rather than copied here |
| OpenHarmony evidence | `adapters/ohos/` | QEMU compatibility stack: L3 trust, discovery and directed chain; L4 mock-decision G3 artifact verified at `qemu-runs/20260921-223749-l4/` |
| Repository submission | AtomGit / GitCode remote | Configured |

The `OH-CoBid-Lite-答辩草稿-v*.pptx` files are internal sandbox drafts.
They must not be submitted or counted as a completed deliverable; the committed video is the current submission material.

Run `python tools/check_submission.py` before submission.

The current honest claim is:

> The Python collaboration protocol and real-LLM experiment pipeline are
> complete and reproducible. The DSoftBus integration has offline bridge
> coverage plus a passing two-node openEuler Embedded QEMU run: hichain device
> trust is established and one directed message crosses the bus intact. A separate
> L4 mock-decision G3 run also verifies that host-side Python Agents A/B/C exchange
> messages through two QEMU DSoftBus bridges (76 cross-device sends and 76 receives,
> no rejected sends or invalid runtime frames).
> CoAP service discovery also passes in the same run (both nodes see each other's
> UDID), with one caveat: it needs a runtime `LD_PRELOAD` shim because this image
> sends discovery requests to `0.0.0.0`. The end-to-end G3 pipeline is still open, and
> none of this has been proven on OpenHarmony hardware.
