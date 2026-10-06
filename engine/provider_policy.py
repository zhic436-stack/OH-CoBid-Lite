"""provider_policy：转发 shim（权威实现位于 provider 边界 `gateway.py`，避免分层违规）。"""

from gateway import (TRANSIENT_MARKERS, PERMANENT_MARKERS, MAX_TRANSIENT_RETRIES,  # noqa: F401
                     RETRY_BACKOFF_S, classify_provider_failure,
                     record_provider_attempt, call_with_bounded_retry)
