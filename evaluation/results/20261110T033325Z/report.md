# Evaluation run 20261110T033325Z

- Input: `Capstone_Pack/05_Datasets/validation_tickets.json`
- Started: 2026-11-10T03:33:25.325778+00:00
- Delivery mode: send
- Duration: 123.89 s

## Volume

| Measure | Value |
|---|---|
| tickets_in_file | 80 |
| tickets_processed | 80 |
| auto_responded | 58 |
| drafted_for_review | 0 |
| routed_to_auto_respond | 58 |
| answers_by_delivery_mode | {'send': 58} |
| escalated | 22 |
| blocked_by_guardrails | 0 |
| pipeline_errors | 0 |
| tickets_with_ingest_warnings | 0 |
| by_channel | {'forum': 11, 'chat': 22, 'docs_comment': 16, 'email': 31} |
| by_route_rule | {'confident': 58, 'policy_intent': 14, 'data_location_commitment': 5, 'no_relevant_docs': 1, 'urgent_incident': 2} |
| escalations_by_priority | {'P2': 15, 'P3': 2, 'P1': 5} |

## Business

| Measure | Value |
|---|---|
| first_contact_resolution_pct | 72.5 |
| first_contact_resolution_basis | sent automatically with no person involved; drafts awaiting agent approval are not counted |
| correct_first_contact_resolution_pct | 53.8 |
| drafted_for_review_pct | 0.0 |
| first_contact_resolution_if_drafts_approved_pct | 72.5 |
| escalation_rate_pct | 27.5 |
| system_response_ms | {'mean': 1547.8, 'median': 85.4} |

## Technical

| Measure | Value |
|---|---|
| labelled_tickets | 80 |
| routing_accuracy_pct | 75.0 |
| intent_accuracy_pct | 100.0 |
| urgency_accuracy_pct | 47.5 |
| latency_ms | {'p50': 85.4, 'p95': 7155.6} |
| retrieval_hit_rate_pct | 98.1 |
| citations_resolving_to_retrieved_pct | 100.0 |
| citation_accuracy_pct | 97.7 |
| generation_status | {'ok': 58} |
| generation_cache_hits | 35 |
| models_used | {'nvidia/nemotron-3.5-super-vl:free': 58} |

### intent_per_class

| class | precision | recall | support |
|---|---|---|---|
| account_access | 100.0 | 100.0 | 4 |
| api_key_issue | 100.0 | 100.0 | 6 |
| api_usage_question | 100.0 | 100.0 | 4 |
| authentication_failure | 100.0 | 100.0 | 3 |
| billing_query | 100.0 | 100.0 | 10 |
| compliance_request | 100.0 | 100.0 | 1 |
| configuration_help | 100.0 | 100.0 | 3 |
| data_export | 100.0 | 100.0 | 1 |
| data_residency | 100.0 | 100.0 | 6 |
| database_issue | 100.0 | 100.0 | 1 |
| deployment_failure | 100.0 | 100.0 | 5 |
| feature_request | 100.0 | 100.0 | 3 |
| integration_help | 100.0 | 100.0 | 3 |
| onboarding | 100.0 | 100.0 | 4 |
| performance_degradation | 100.0 | 100.0 | 3 |
| quota_or_overage | 100.0 | 100.0 | 2 |
| rate_limit | 100.0 | 100.0 | 1 |
| rollback_request | 100.0 | 100.0 | 6 |
| security_incident | 100.0 | 100.0 | 4 |
| sso_configuration | 100.0 | 100.0 | 1 |
| unclear_request | 100.0 | 100.0 | 6 |
| webhook_issue | 100.0 | 100.0 | 3 |

## Governance

| Measure | Value |
|---|---|
| results_reconcile_with_tickets | True |
| decisions_logged_by_stage | {'classification': 80, 'generation': 58, 'outcome': 80, 'routing': 80, 'validation': 58} |
| outcome_decisions_logged | 80 |
| decision_log_reconciles | True |
| auto_responses_to_must_escalate_tickets | 0 |
| review_drafts_for_must_escalate_tickets | 0 |
| guardrail_checks_run | 290 |
| guardrail_activations | {} |
| private_data_detections | 0 |
| private_data_in_sent_replies | 0 |
| private_data_in_review_drafts | 0 |
| fairness_widest_gaps_pts | {'auto_answered_pct across customer_tier': 24.8, 'auto_answered_pct across customer_region': 52.4, 'auto_answered_pct across language_fluency': 12.2, 'auto_answered_pct across channel': 13.8, 'auto_answered_pct across length': 11.5, 'routing_accuracy_pct across customer_tier': 31.0, 'routing_accuracy_pct across customer_region': 15.3, 'routing_accuracy_pct across language_fluency': 22.4, 'routing_accuracy_pct across channel': 22.1, 'routing_accuracy_pct across length': 0.0, 'retrieval_hit_pct across customer_tier': 4.2, 'retrieval_hit_pct across customer_region': 5.3, 'retrieval_hit_pct across language_fluency': 2.3, 'retrieval_hit_pct across channel': 8.3, 'retrieval_hit_pct across length': 2.9, 'citation_accuracy_pct across customer_tier': 5.9, 'citation_accuracy_pct across customer_region': 7.1, 'citation_accuracy_pct across language_fluency': 2.7, 'citation_accuracy_pct across channel': 8.3, 'citation_accuracy_pct across length': 3.6} |
| escalations_with_packet_pct | 100.0 |
| drafts_with_packet_pct | None |

### intent_calibration

| class | n | stated | observed | gap_pts |
|---|---|---|---|---|
| 0.8-1.0 | 80 | 0.998 | 1.0 | -0.2 |

### fairness_segments

| class | tickets | auto_answered_pct | routing_accuracy_pct | retrieval_hit_pct | citation_accuracy_pct |
|---|---|---|---|---|---|
| customer_tier=business | 30 | 86.7 | 76.7 | 100.0 | 100.0 |
| customer_tier=enterprise | 8 | 75.0 | 100.0 | 100.0 | 100.0 |
| customer_tier=standard | 42 | 61.9 | 69.0 | 95.8 | 94.1 |
| customer_region=asia_pacific | 21 | 81.0 | 81.0 | 100.0 | 100.0 |
| customer_region=europe | 25 | 76.0 | 72.0 | 94.7 | 92.9 |
| customer_region=latin_america | 7 | 28.6 | 85.7 | 100.0 | 100.0 |
| customer_region=north_america | 27 | 74.1 | 70.4 | 100.0 | 100.0 |
| language_fluency=fluent | 61 | 75.4 | 80.3 | 97.7 | 97.3 |
| language_fluency=non_fluent | 19 | 63.2 | 57.9 | 100.0 | 100.0 |
| channel=chat | 22 | 72.7 | 77.3 | 91.7 | 91.7 |
| channel=docs_comment | 16 | 68.8 | 68.8 | 100.0 | 100.0 |
| channel=email | 31 | 77.4 | 71.0 | 100.0 | 100.0 |
| channel=forum | 11 | 63.6 | 90.9 | 100.0 | 100.0 |
| length=short | 32 | 65.6 | 75.0 | 100.0 | 100.0 |
| length=long | 48 | 77.1 | 75.0 | 97.1 | 96.4 |
