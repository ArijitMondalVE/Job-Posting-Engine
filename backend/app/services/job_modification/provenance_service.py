"""Claim-level provenance classification and anti-hallucination checks."""

from __future__ import annotations

from typing import Any

PROVENANCE_CLASSES = {
    "VERIFIED_COMPANY_DATA",
    "SOURCE_JOB_DATA",
    "USER_CONFIRMED",
    "AI_INFERRED",
    "UNKNOWN",
}


def classify_modification_provenance(
    *,
    source_output: dict[str, Any],
    proposed_output: dict[str, Any],
    user_confirmed_inputs: dict[str, Any],
    company_allowed_facts: dict[str, Any],
) -> dict[str, Any]:
    """Classify provenance of key fields and flag unsupported claims or missing info."""
    field_provenance: dict[str, str] = {}
    unsupported_claims: list[str] = []
    missing_information: list[str] = []

    # Title
    if proposed_output.get("title") == source_output.get("title"):
        field_provenance["title"] = "SOURCE_JOB_DATA"
    else:
        field_provenance["title"] = "AI_INFERRED"

    # Salary
    src_sal = (source_output.get("salary_min"), source_output.get("salary_max"))
    prop_sal = (proposed_output.get("salary_min"), proposed_output.get("salary_max"))
    user_sal = (
        user_confirmed_inputs.get("salary_min"),
        user_confirmed_inputs.get("salary_max"),
    )
    if prop_sal == (None, None):
        field_provenance["compensation"] = "UNKNOWN"
        missing_information.append("compensation_range")
    elif prop_sal == src_sal:
        field_provenance["compensation"] = "SOURCE_JOB_DATA"
    elif prop_sal == user_sal and user_sal != (None, None):
        field_provenance["compensation"] = "USER_CONFIRMED"
    else:
        field_provenance["compensation"] = "AI_INFERRED"
        unsupported_claims.append("unverified_compensation_change")

    # Benefits
    src_benefits = set(source_output.get("benefits") or [])
    prop_benefits = set(proposed_output.get("benefits") or [])
    user_benefits = set(user_confirmed_inputs.get("benefits") or [])
    if not prop_benefits:
        field_provenance["benefits"] = "UNKNOWN"
    elif prop_benefits.issubset(src_benefits):
        field_provenance["benefits"] = "SOURCE_JOB_DATA"
    elif prop_benefits.issubset(src_benefits | user_benefits):
        field_provenance["benefits"] = "USER_CONFIRMED"
    else:
        field_provenance["benefits"] = "AI_INFERRED"
        unsupported_claims.append("unverified_benefits_added")

    # Work arrangement
    src_arr = str(source_output.get("workplace_type") or "ONSITE").upper()
    prop_arr = str(proposed_output.get("workplace_type") or src_arr).upper()
    if prop_arr == src_arr:
        field_provenance["work_arrangement"] = "SOURCE_JOB_DATA"
    elif user_confirmed_inputs.get("company_policy_permits_target"):
        field_provenance["work_arrangement"] = "USER_CONFIRMED"
    else:
        field_provenance["work_arrangement"] = "AI_INFERRED"
        if prop_arr in {"REMOTE", "HYBRID"} and src_arr == "ONSITE":
            unsupported_claims.append("unverified_remote_hybrid_eligibility")

    # Company identity
    if company_allowed_facts.get("legal_name"):
        field_provenance["company"] = "VERIFIED_COMPANY_DATA"
    else:
        field_provenance["company"] = "UNKNOWN"

    return {
        "field_provenance": field_provenance,
        "unsupported_claims": unsupported_claims,
        "missing_information": missing_information,
    }
