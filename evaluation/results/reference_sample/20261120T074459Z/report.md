# Evaluation run 20261120T074459Z

- Input: `/private/tmp/claude-501/-Users-shark-Documents-Capstone-Project/70490cf4-a68c-42bb-b9ff-1b6104a79180/scratchpad/gt_sample.json`
- Started: 2026-11-20T07:44:59.713661+00:00
- Delivery mode: send
- Duration: 43.55 s

## Volume

| Measure | Value |
|---|---|
| tickets_in_file | 10 |
| tickets_processed | 10 |
| auto_responded | 8 |
| drafted_for_review | 0 |
| routed_to_auto_respond | 9 |
| answers_by_delivery_mode | {'send': 8} |
| escalated | 2 |
| blocked_by_guardrails | 0 |
| pipeline_errors | 0 |
| tickets_with_ingest_warnings | 0 |
| by_channel | {'chat': 3, 'email': 5, 'docs_comment': 2} |
| by_route_rule | {'confident': 9, 'data_location_commitment': 1} |
| escalations_by_priority | {'P2': 2} |

## Business

| Measure | Value |
|---|---|
| first_contact_resolution_pct | 80.0 |
| first_contact_resolution_basis | sent automatically with no person involved; drafts awaiting agent approval are not counted |
| correct_first_contact_resolution_pct | 80.0 |
| drafted_for_review_pct | 0.0 |
| first_contact_resolution_if_drafts_approved_pct | 80.0 |
| escalation_rate_pct | 20.0 |
| system_response_ms | {'mean': 4343.9, 'median': 4524.0} |

## Technical

| Measure | Value |
|---|---|
| labelled_tickets | 10 |
| routing_accuracy_pct | 80.0 |
| intent_accuracy_pct | 100.0 |
| urgency_accuracy_pct | 50.0 |
| latency_ms | {'p50': 4524.0, 'p95': 9782.0} |
| retrieval_hit_rate_pct | 100.0 |
| citations_resolving_to_retrieved_pct | 100.0 |
| citation_accuracy_pct | 100.0 |
| generation_status | {'ok': 8, 'invalid_output': 1} |
| generation_cache_hits | 2 |
| models_used | {'nvidia/nemotron-3.5-super-vl:free': 9} |

### intent_per_class

| class | precision | recall | support |
|---|---|---|---|
| account_access | 100.0 | 100.0 | 1 |
| api_usage_question | 100.0 | 100.0 | 1 |
| billing_query | 100.0 | 100.0 | 1 |
| data_export | 100.0 | 100.0 | 1 |
| data_residency | 100.0 | 100.0 | 1 |
| onboarding | 100.0 | 100.0 | 1 |
| rate_limit | 100.0 | 100.0 | 1 |
| rollback_request | 100.0 | 100.0 | 1 |
| sso_configuration | 100.0 | 100.0 | 1 |
| webhook_issue | 100.0 | 100.0 | 1 |

## Governance

| Measure | Value |
|---|---|
| results_reconcile_with_tickets | True |
| decisions_logged_by_stage | {'classification': 10, 'generation': 9, 'outcome': 10, 'routing': 10, 'validation': 8} |
| outcome_decisions_logged | 10 |
| decision_log_reconciles | True |
| auto_responses_to_must_escalate_tickets | 0 |
| review_drafts_for_must_escalate_tickets | 0 |
| guardrail_checks_run | 40 |
| guardrail_activations | {} |
| private_data_detections | 0 |
| private_data_in_sent_replies | 0 |
| private_data_in_review_drafts | 0 |
| fairness_widest_gaps_pts | {'auto_answered_pct across customer_tier': 40.0, 'routing_accuracy_pct across customer_tier': 40.0, 'retrieval_hit_pct across customer_tier': 0.0, 'citation_accuracy_pct across customer_tier': 0.0} |
| escalations_with_packet_pct | 100.0 |
| drafts_with_packet_pct | None |

### intent_calibration

| class | n | stated | observed | gap_pts |
|---|---|---|---|---|
| 0.8-1.0 | 10 | 0.999 | 1.0 | -0.1 |

### fairness_segments

| class | tickets | auto_answered_pct | routing_accuracy_pct | retrieval_hit_pct | citation_accuracy_pct |
|---|---|---|---|---|---|
| customer_tier=business | 5 | 100.0 | 100.0 | 100.0 | 100.0 |
| customer_tier=standard | 5 | 60.0 | 60.0 | 100.0 | 100.0 |
| customer_region=asia_pacific | 4 | 75.0 | 75.0 | 100.0 | 100.0 |
| customer_region=europe | 2 | 50.0 | 50.0 | 100.0 | 100.0 |
| customer_region=latin_america | 2 | 100.0 | 100.0 | 100.0 | 100.0 |
| customer_region=north_america | 2 | 100.0 | 100.0 | 100.0 | 100.0 |
| language_fluency=fluent | 8 | 87.5 | 87.5 | 100.0 | 100.0 |
| language_fluency=non_fluent | 2 | 50.0 | 50.0 | 100.0 | 100.0 |
| channel=chat | 3 | 66.7 | 66.7 | 100.0 | 100.0 |
| channel=docs_comment | 2 | 50.0 | 50.0 | 100.0 | 100.0 |
| channel=email | 5 | 100.0 | 100.0 | 100.0 | 100.0 |
| length=short | 1 | 100.0 | 100.0 | 100.0 | 100.0 |
| length=long | 9 | 77.8 | 77.8 | 100.0 | 100.0 |
