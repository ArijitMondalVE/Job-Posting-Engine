"""Phase 9 AI Job Modification & Remote/Hybrid Conversion service exports."""

from app.services.job_modification.modification_lifecycle_service import (
    MODIFICATION_TYPES,
    WORK_ARRANGEMENTS,
    InvalidProposalTransitionError,
    transition_proposal_status,
)
from app.services.job_modification.modification_validation_service import (
    ModificationAuthorizationError,
    ensure_modification_authorized,
    validate_modification_proposal,
)
from app.services.job_modification.optimization_service import (
    build_modification_prompt,
    generate_modified_job_output,
)
from app.services.job_modification.proposal_service import (
    ModificationProposalError,
    accept_modification_proposal,
    create_modification_proposal,
    reject_or_cancel_proposal,
)
from app.services.job_modification.provenance_service import (
    PROVENANCE_CLASSES,
    classify_modification_provenance,
)
from app.services.job_modification.remote_eligibility_service import (
    EVALUATOR_VERSION,
    evaluate_remote_eligibility,
)
from app.services.job_modification.version_comparison_service import (
    compare_and_persist_versions,
    compute_structured_comparison,
)

__all__ = [
    "EVALUATOR_VERSION",
    "MODIFICATION_TYPES",
    "PROVENANCE_CLASSES",
    "WORK_ARRANGEMENTS",
    "InvalidProposalTransitionError",
    "ModificationAuthorizationError",
    "ModificationProposalError",
    "accept_modification_proposal",
    "build_modification_prompt",
    "classify_modification_provenance",
    "compare_and_persist_versions",
    "compute_structured_comparison",
    "create_modification_proposal",
    "ensure_modification_authorized",
    "evaluate_remote_eligibility",
    "generate_modified_job_output",
    "reject_or_cancel_proposal",
    "transition_proposal_status",
    "validate_modification_proposal",
]
