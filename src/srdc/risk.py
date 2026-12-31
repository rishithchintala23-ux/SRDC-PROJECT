"""Explainable advisory severity derived from reputation statistics."""

from .threat_intelligence import IntelligenceResult

POLICY_VERSION = "srdc.reputation.v1"


def assess(result: IntelligenceResult):
    severity = "indeterminate"
    reasons = []
    if result.simulated:
        reasons.append("simulation_not_security_evidence")
    elif result.status == "unavailable":
        reasons.append("reputation_unavailable")
    elif result.status in ("clean_report", "unknown", "malicious_report"):
        if result.malicious >= 3:
            severity = "high"
            reasons.append("three_or_more_malicious_engine_votes")
        elif result.malicious or result.suspicious:
            severity = "elevated"
            if result.malicious:
                reasons.append("one_or_two_malicious_engine_votes")
            if result.suspicious:
                reasons.append("suspicious_engine_votes")
        elif result.status == "clean_report":
            severity = "informational"
            reasons.append("report_has_harmless_votes_and_no_adverse_votes")
        else:
            reasons.append("no_decisive_reputation_evidence")
    else:
        reasons.append("no_decisive_reputation_evidence")
    return {"policy": POLICY_VERSION, "severity": severity, "reasons": reasons,
            "ai_inference": "unavailable_unvalidated", "simulated_ai_used": False,
            "proves_safety": False, "advisory_only": True}
