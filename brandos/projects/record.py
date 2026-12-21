"""The review stored with a revision (FR-P2-07, ADR-022): review.review's result as a StoredReview.

Lane C. Pure. Lane C owns review.py too, so the dict and this model change together.
"""
from typing import Any

from ..errors import BrandError
from ..models import StoredReview


def stored_review(result: dict[str, Any]) -> StoredReview:
    """The StoredReview of a review made with a project and a pattern: its basis, pattern id, passed_code_checks,
    code findings (excepted ones included), expired exception ids, judge_now and for_people rule ids, not_checked,
    references and discouraged. BrandError when the review had no project or no pattern."""
    if not result.get("project"):
        raise BrandError("only a review made with a project is stored; review again with the project")
    if not result.get("pattern"):
        raise BrandError("only a review of a named pattern is stored; review again with the pattern")
    people = result["for_people"]
    return StoredReview.model_validate({
        "basis": result["basis"],
        "pattern": result["pattern"]["id"],
        "passed_code_checks": result["passed_code_checks"],
        "code_findings": result["code_findings"],
        "expired_exceptions": result["expired_exceptions"],
        "exceptions_not_applied": result["exceptions_not_applied"],
        "references_withheld": result["references_withheld"],
        "judge_now": [r["id"] for r in result["judge_now"]],
        "for_people": [r["id"] for r in people["first"]] + list(people["also"]),
        "not_checked": result["not_checked"],
        "references": result["references"],
        "discouraged": result["discouraged"],
    })
