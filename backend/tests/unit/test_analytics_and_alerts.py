import uuid

from app.analytics.aggregations.metrics_service import _safe_rate
from app.analytics.alerts.alert_service import compute_alert_fingerprint


def test_safe_rate_denominators() -> None:
    assert _safe_rate(0, 0) is None
    assert _safe_rate(3, 4) == 0.75
    assert _safe_rate(1, 3) == 0.3333


def test_alert_fingerprinting_is_stable_and_scoped() -> None:
    cid = uuid.uuid4()
    fp1 = compute_alert_fingerprint("PUBLISHING_RECONCILIATION_BACKLOG", cid, "s1")
    fp2 = compute_alert_fingerprint("PUBLISHING_RECONCILIATION_BACKLOG", cid, "s1")
    fp3 = compute_alert_fingerprint("PUBLISHING_RECONCILIATION_BACKLOG", None, "s1")
    assert fp1 == fp2
    assert fp1 != fp3
