"""Deterministic mock AI provider for offline development and testing."""

from __future__ import annotations

import time
from typing import Any

from app.integrations.ai.base import AIProvider
from app.integrations.ai.schemas import (
    AIGeneratedJobOutput,
    AIJobGenerationInput,
    AIProviderResponse,
)


class MockAIProvider(AIProvider):
    """Deterministic provider that produces structured job postings without external calls."""

    def __init__(self, model_name: str = "mock-job-writer-v1") -> None:
        self._model_name = model_name

    @property
    def provider_name(self) -> str:
        return "mock"

    async def generate_job(
        self,
        prompt_payload: dict[str, Any],
        generation_input: AIJobGenerationInput,
    ) -> AIProviderResponse:
        start = time.perf_counter()
        company = generation_input.company_context
        role = generation_input.role_title.strip()
        seniority = (generation_input.seniority_level or "").strip()
        department = (generation_input.department or "Engineering").strip()

        location_parts = [
            part for part in [company.city, company.state, company.country] if part
        ]
        resolved_location = generation_input.location or (
            ", ".join(location_parts) if location_parts else "On-site at company office"
        )

        company_intro = (
            f"{company.company_name} is seeking a {role}"
            + (f" ({seniority})" if seniority else "")
            + f" to join our {department} team"
            + (f" in {resolved_location}" if resolved_location else "")
            + "."
        )
        if company.description:
            company_intro = f"{company_intro} {company.description.strip()}"
        elif company.industry:
            company_intro = (
                f"{company_intro} We operate in the {company.industry} sector "
                f"and focus on building reliable, high-impact solutions."
            )

        summary = (
            f"{company_intro} In this role, you will partner across teams to deliver "
            f"measurable outcomes, maintain high operational standards, and contribute "
            f"directly to core {department.lower()} initiatives."
        )

        responsibilities = list(generation_input.responsibilities_seed)
        if len(responsibilities) < 4:
            defaults = [
                f"Design, build, and maintain core deliverables for the {role} function.",
                f"Collaborate with cross-functional stakeholders across {department} to align on priorities and timelines.",
                "Document processes, technical decisions, and operational runbooks clearly.",
                "Participate in peer reviews, quality assurance, and continuous improvement initiatives.",
                "Monitor key metrics and proactively resolve bottlenecks or quality issues.",
            ]
            for item in defaults:
                if item not in responsibilities:
                    responsibilities.append(item)
                if len(responsibilities) >= 5:
                    break

        required_qualifications = list(generation_input.qualifications_seed)
        if len(required_qualifications) < 3:
            defaults_req = [
                f"Proven experience in a {role} or closely related role.",
                "Strong written and verbal communication skills with a collaborative mindset.",
                "Demonstrated ability to break down ambiguous problems and deliver structured solutions.",
            ]
            for item in defaults_req:
                if item not in required_qualifications:
                    required_qualifications.append(item)
                if len(required_qualifications) >= 4:
                    break

        preferred_qualifications = [
            f"Experience working within {company.industry} environments."
            if company.industry
            else "Experience mentoring peers or leading cross-team initiatives.",
            "Familiarity with modern observability, testing, and documentation practices.",
        ]

        skills = list(
            dict.fromkeys(
                [s.strip() for s in generation_input.skills if s.strip()]
                or [
                    "Problem Solving",
                    "Cross-Functional Collaboration",
                    "Technical Documentation",
                    "Quality Assurance",
                ]
            )
        )

        # Strict provenance: never invent salary or benefits not provided in input
        benefits = [b.strip() for b in generation_input.benefits if b.strip()]
        salary_min = generation_input.salary_min
        salary_max = generation_input.salary_max
        salary_currency = (
            generation_input.salary_currency
            if (salary_min is not None or salary_max is not None)
            else None
        )

        source_facts_used = [f"company_name:{company.company_name}"]
        if company.verified_domain:
            source_facts_used.append(f"verified_domain:{company.verified_domain}")
        if company.industry:
            source_facts_used.append(f"industry:{company.industry}")
        if salary_min is not None or salary_max is not None:
            source_facts_used.append("salary:user_provided")
        if benefits:
            source_facts_used.append("benefits:user_provided")

        output = AIGeneratedJobOutput(
            title=role,
            summary=summary,
            responsibilities=responsibilities,
            required_qualifications=required_qualifications,
            preferred_qualifications=preferred_qualifications,
            skills=skills,
            employment_type=generation_input.employment_type,
            workplace_type=generation_input.workplace_type,
            location=resolved_location,
            salary_min=salary_min,
            salary_max=salary_max,
            salary_currency=salary_currency,
            benefits=benefits,
            application_instructions=(
                f"Please submit your resume and a brief note highlighting relevant experience for the {role} position at {company.company_name}."
            ),
            disclaimer=(
                f"{company.company_name} is an equal opportunity employer. All qualified applicants will receive consideration for employment."
            ),
            source_facts_used=source_facts_used,
        )

        prompt_chars = len(str(prompt_payload))
        input_tokens = max(50, prompt_chars // 4)
        output_tokens = max(80, len(output.model_dump_json()) // 4)
        elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))

        return AIProviderResponse(
            output=output,
            provider_name=self.provider_name,
            model_name=self._model_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            latency_ms=elapsed_ms,
            raw_metadata={"mode": "deterministic_mock"},
        )
