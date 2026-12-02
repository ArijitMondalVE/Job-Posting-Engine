# Deterministic Job Quality Scoring (Phase 7)

Implemented in `backend/app/services/job_generation/job_quality_service.py`.

Every generated or manually edited job version receives a deterministic 0–100 score across 7 weighted criteria:

| Criterion | Max Points | Evaluation Basis |
|---|---|---|
| `clarity` | 20 | Clear role title length (3–100 chars) and readable summary length (120–1200 chars) |
| `completeness` | 20 | Presence of title, summary, >=4 responsibilities, >=3 required qualifications, location, employment type, workplace type |
| `specificity` | 15 | Action-verb-led responsibilities and presence of preferred qualifications |
| `company_alignment` | 15 | Grounded reference to verified company name and industry context |
| `skills_relevance` | 10 | Number of normalized, deduplicated skills (>=4 earns full points) |
| `compensation_transparency` | 10 | Full salary range provided (10 pts), partial salary/benefits (7 pts), honest omission without fabrication (5 pts) |
| `compliance_readiness` | 10 | Zero validation errors and presence of EEO disclaimer |

Outputs include `overall_score`, `criterion_scores`, `warnings`, and actionable `improvement_suggestions`.
