"""What a freelancer or agency may see before logins exist (BR-P2-07). Recorded limits, applied to what list, brief
and the MCP read tools show; not access control (Phase 10).

Lane B. Pure.
"""
from ..models import Company


def visible_projects(company: Company | None, person: str | None, projects: list[str]) -> list[str]:
    """The project ids `person` may see: every one when person is None or in-house (or has no type), only those in
    their `projects:` list when their type is freelance or agency. BrandError for a person not in company.yaml."""
    raise NotImplementedError("lane B: access.visible_projects")
