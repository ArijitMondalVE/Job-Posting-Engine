import pytest

from app.integrations.ai.schemas import AIGeneratedJobOutput
from app.services.job_modification.modification_lifecycle_service import (
    InvalidProposalTransitionError,
    transition_proposal_status,
)
from app.services.job_modification.modification_validation_service import (
    validate_modification_proposal,
)
from app.services.job_modification.provenance_service import (
    classify_modification_provenance,
)
from app.services.job_modification.version_comparison_service import (
    compute_structured_comparison,
)


def test_provenance_flags_unverified_salary_benefits_and_remote() -> None:
    source = {
        "title": "Warehouse Supervisor",
        "workplace_type": "ONSITE",
        "salary_min": None,
        "salary_max": None,
        "benefits": [],
    }
    proposed = {
        "title": "Warehouse Supervisor",
        "workplace_type": "REMOTE",
        "salary_min": 80000,
        "salary_max": 95000,
        "benefits": ["Unlimited PTO"],
    }
    prov = classify_modification_provenance(
        source_output=source,
        proposed_output=proposed,
        user_confirmed_inputs={},
        company_allowed_facts={"legal_name": "Acme Logistics Ltd"},
    )
    assert prov["field_provenance"]["company"] == "VERIFIED_COMPANY_DATA"
    assert prov["field_provenance"]["compensation"] == "AI_INFERRED"
    assert prov["field_provenance"]["benefits"] == "AI_INFERRED"
    assert prov["field_provenance"]["work_arrangement"] == "AI_INFERRED"
    assert "unverified_compensation_change" in prov["unsupported_claims"]
    assert "unverified_benefits_added" in prov["unsupported_claims"]
    assert "unverified_remote_hybrid_eligibility" in prov["unsupported_claims"]


def test_validator_blocks_silent_removal_of_physical_requirements() -> None:
    source = {
        "summary": "Manage warehouse floor operations and forklift safety.",
        "responsibilities": ["Operate forklift and inspect inventory."],
        "required_qualifications": ["Forklift certification."],
    }
    proposed = AIGeneratedJobOutput(
        title="Operations Specialist",
        summary="Coordinate logistics workflows and digital reporting from anywhere.",
        responsibilities=[
            "Coordinate schedules.",
            "Prepare reports.",
            "Communicate with vendors.",
        ],
        required_qualifications=["Logistics experience.", "Strong communication."],
        location="London, UK",
    )
    val = validate_modification_proposal(
        source_output=source,
        proposed_output=proposed,
        provenance_data={"unsupported_claims": []},
    )
    assert val["is_valid"] is False
    codes = {e["code"] for e in val["errors"]}
    assert "PHYSICAL_REQUIREMENT_REMOVED" in codes


def test_material_change_detection_and_proposal_transitions() -> None:
    src = {
        "title": "Backend Engineer",
        "summary": "Old summary.",
        "workplace_type": "ONSITE",
        "employment_type": "FULL_TIME",
        "location": "London",
        "salary_min": None,
        "salary_max": None,
        "benefits": [],
        "responsibilities": ["Build APIs"],
        "required_qualifications": ["Python"],
        "skills": ["Python"],
    }
    stylistic_target = dict(src, summary="Clearer, well-structured summary.")
    _, sty_summary = compute_structured_comparison(src, stylistic_target)
    assert sty_summary["is_material"] is False
    assert sty_summary["categories"] == ["STYLISTIC"]

    material_target = dict(src, workplace_type="HYBRID", skills=["Python", "PostgreSQL"])
    comp, mat_summary = compute_structured_comparison(src, material_target)
    assert mat_summary["is_material"] is True
    assert "WORK_ARRANGEMENT" in mat_summary["categories"]
    assert comp["skills_added"] == ["PostgreSQL"]

    assert transition_proposal_status("GENERATED", "ACCEPTED_FOR_EDITING") == "ACCEPTED_FOR_EDITING"
    with pytest.raises(InvalidProposalTransitionError):
        transition_proposal_status("CANCELLED", "ACCEPTED_FOR_EDITING")
