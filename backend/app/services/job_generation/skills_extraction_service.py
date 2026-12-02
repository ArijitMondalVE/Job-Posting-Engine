"""Deterministic skill normalization and extraction helpers."""

from __future__ import annotations

import re

_SKILL_ALIASES: dict[str, str] = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "py": "Python",
    "python": "Python",
    "python3": "Python",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "docker": "Docker",
    "aws": "AWS",
    "gcp": "GCP",
    "azure": "Azure",
    "react": "React",
    "react.js": "React",
    "reactjs": "React",
    "node": "Node.js",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "fastapi": "FastAPI",
    "sqlalchemy": "SQLAlchemy",
    "sql": "SQL",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "git": "Git",
    "linux": "Linux",
    "terraform": "Terraform",
    "redis": "Redis",
    "celery": "Celery",
    "graphql": "GraphQL",
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
}


def normalize_skill(skill: str) -> str:
    """Normalize a single skill label using canonical aliases."""
    cleaned = re.sub(r"\s+", " ", skill).strip()
    if not cleaned:
        return ""
    return _SKILL_ALIASES.get(cleaned.lower(), cleaned)


def extract_and_normalize_skills(
    raw_skills: list[str],
    title: str = "",
    summary: str = "",
    responsibilities: list[str] | None = None,
    qualifications: list[str] | None = None,
) -> list[str]:
    """Deduplicate, normalize, and supplement skills from job text."""
    seen_lower: set[str] = set()
    result: list[str] = []

    for item in raw_skills:
        normalized = normalize_skill(item)
        if normalized and normalized.lower() not in seen_lower:
            seen_lower.add(normalized.lower())
            result.append(normalized)

    corpus = " ".join(
        [title, summary, *(responsibilities or []), *(qualifications or [])]
    ).lower()

    for alias, canonical in _SKILL_ALIASES.items():
        if canonical.lower() in seen_lower:
            continue
        pattern = rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"
        if re.search(pattern, corpus):
            seen_lower.add(canonical.lower())
            result.append(canonical)

    return result[:25]
