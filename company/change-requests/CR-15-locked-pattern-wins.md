# CR-15: a locked pattern wins when two share an id

_Status: APPROVED (CEO, 2026-12-21)_

**Surface:** `brandos/projects/policy.py` (`exception_problem`), `tests/test_p2_waist.py` (one new test).

**Why:** `exception_problem` built `{id: pattern}` keeping the last entry. Given a locked brand pattern and a flexible
pattern with the same id (a sub-brand chain or a list a caller built badly; `merge_patterns` itself refuses a
project/brand clash), the result depended on order: the lane B audit's attack showed an exception applied in one order
and refused in the other (WORRIES 11). Exceptions must fail closed.

**Change:** a locked pattern wins over any other with the same id, in either order. No other behaviour changes.
