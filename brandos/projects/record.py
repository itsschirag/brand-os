"""The review stored with a revision (FR-P2-07, ADR-022): review.review's result as a StoredReview.

Lane C. Pure. Lane C owns review.py too, so the dict and this model change together.
"""
from typing import Any

from ..models import StoredReview


def stored_review(result: dict[str, Any]) -> StoredReview:
    """The StoredReview of a review made with a project and a pattern: its basis, pattern id, passed_code_checks,
    code findings (excepted ones included), expired exception ids, judge_now and for_people rule ids, not_checked,
    references and discouraged. BrandError when the review had no project or no pattern."""
    raise NotImplementedError("lane C: record.stored_review")
