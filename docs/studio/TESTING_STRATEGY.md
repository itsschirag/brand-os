# Testing strategy

`tests/test_studio.py` drives the engine with scripted fake agents, so every behaviour is tested without calling
a model. Run it with `.venv/bin/python -m pytest tests/test_studio.py`.

| Behaviour | Test |
|---|---|
| Task assignment, dependencies and the routing table | `test_full_run_plans_and_routes_reviews_per_table` |
| Scopes (1, 3, 6 agents) | `test_scopes_bound_cost` |
| Permissions and input validation | `test_unknown_agents_and_permissions` |
| Independent first drafts | `test_same_phase_agents_work_blind` |
| Review isolation | `test_reviewers_do_not_see_each_other` |
| Duplicate submissions, forged tokens | `test_claims_tokens_and_duplicates` |
| Concurrent claims | `test_concurrent_claims_only_one_wins` |
| Timeouts, retries, failure | `test_expired_lease_returns_task_then_fails_after_attempts` |
| Missing and malformed outputs (7 cases) | `test_malformed_deliverables_rejected` |
| Required palette and complete scores | `test_identity_needs_palette_and_evaluator_needs_every_score` |
| Criticisms must target real parts | `test_reviews_must_target_real_parts` |
| Revision tracking | `test_revision_keeps_original_and_traces_it` |
| Every criticism answered | `test_every_criticism_needs_a_reply_and_acceptance_needs_a_revision` |
| Conflict resolution | `test_rejected_high_criticism_becomes_a_tracked_disagreement`, `test_orchestrator_routes_but_cannot_settle` |
| Revising without resolving | `test_repeated_revision_without_resolution_escalates` |
| Contradictory outputs | `test_contradictions_between_agents_are_flagged` |
| Unsupported evidence and agreement without justification | `test_unsupported_claims_and_unjustified_agreement_flagged` |
| Scoring consistency | `test_score_gaps_over_three_points_flagged`, `test_scoring_kept_apart_and_inconsistency_flagged` |
| Locked values, accessibility, culture | `test_locked_values_accessibility_and_culture_flagged` |
| Human approval | `test_studio_proposals_still_need_a_person`, `test_orchestrator_routes_but_cannot_settle` |
| Version history and audit log | `test_records_are_versioned_and_audited` |
| Dashboard and JSON command | `test_dashboard_and_json_cli` |
| Registry completeness and agent files | `test_registry_is_complete` |

## Real briefs

Fake agents prove the engine; they do not prove the brands are good. Real runs use the subagents on real briefs
(children's consumer brand, premium lifestyle, technology startup, mass-market, holistic wellness). Their
outputs are kept in their run folders and judged from the deliverables themselves, not from the documentation.
