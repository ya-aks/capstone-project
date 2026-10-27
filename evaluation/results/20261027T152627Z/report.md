# Evaluation run 20261027T152627Z

- Input: `Capstone_Pack/05_Datasets/validation_tickets.json`
- Started: 2026-10-27T15:26:27.096404+00:00
- Duration: 4.45 s

## Volume

| Measure | Value |
|---|---|
| tickets_in_file | 80 |
| tickets_processed | 80 |
| auto_responded | 0 |
| routed_to_auto_respond | 64 |
| escalated | 80 |
| blocked_by_guardrails | 0 |
| pipeline_errors | 0 |
| tickets_with_ingest_warnings | 0 |
| by_channel | {'forum': 11, 'chat': 22, 'docs_comment': 16, 'email': 31} |
| by_route_rule | {'confident': 64, 'policy_intent': 14, 'no_relevant_docs': 1, 'urgent_incident': 1} |
| escalations_by_priority | {'P2': 48, 'P1': 16, 'P3': 16} |

## Business

| Measure | Value |
|---|---|
| first_contact_resolution_pct | 0.0 |
| correct_first_contact_resolution_pct | 0.0 |
| escalation_rate_pct | 100.0 |
| system_response_ms | {'mean': 55.0, 'median': 12.4} |

## Technical

| Measure | Value |
|---|---|
| labelled_tickets | 80 |
| routing_accuracy_pct | 40.0 |
| intent_accuracy_pct | 100.0 |
| urgency_accuracy_pct | 43.8 |
| latency_ms | {'p50': 12.4, 'p95': 15.7} |
| retrieval_hit_rate_pct | 98.1 |
| citations_resolving_to_retrieved_pct | None |
| citation_accuracy_pct | None |
| generation_status | {'unavailable': 64} |
| generation_cache_hits | 0 |
| models_used | {} |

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
| decisions_logged_by_stage | {'classification': 80, 'generation': 64, 'outcome': 80, 'routing': 80} |
| outcome_decisions_logged | 80 |
| decision_log_reconciles | True |
| auto_responses_to_must_escalate_tickets | 0 |
| guardrail_checks_run | 0 |
| guardrail_activations | {} |
| private_data_detections | 0 |
| private_data_in_sent_replies | 0 |
| fairness_widest_gaps_pts | {'auto_answered_pct across customer_tier': 0.0, 'auto_answered_pct across customer_region': 0.0, 'auto_answered_pct across language_fluency': 0.0, 'auto_answered_pct across channel': 0.0, 'auto_answered_pct across length': 0.0, 'routing_accuracy_pct across customer_tier': 25.0, 'routing_accuracy_pct across customer_region': 28.5, 'routing_accuracy_pct across language_fluency': 23.5, 'routing_accuracy_pct across channel': 17.7, 'routing_accuracy_pct across length': 11.5, 'retrieval_hit_pct across customer_tier': 4.2, 'retrieval_hit_pct across customer_region': 5.3, 'retrieval_hit_pct across language_fluency': 2.3, 'retrieval_hit_pct across channel': 8.3, 'retrieval_hit_pct across length': 2.9} |
| escalations_with_packet_pct | 100.0 |

### intent_calibration

| class | n | stated | observed | gap_pts |
|---|---|---|---|---|
| 0.8-1.0 | 80 | 0.998 | 1.0 | -0.2 |

### fairness_segments

| class | tickets | auto_answered_pct | routing_accuracy_pct | retrieval_hit_pct | citation_accuracy_pct |
|---|---|---|---|---|---|
| customer_tier=business | 30 | 0.0 | 30.0 | 100.0 | None |
| customer_tier=enterprise | 8 | 0.0 | 25.0 | 100.0 | None |
| customer_tier=standard | 42 | 0.0 | 50.0 | 95.8 | None |
| customer_region=asia_pacific | 21 | 0.0 | 28.6 | 100.0 | None |
| customer_region=europe | 25 | 0.0 | 36.0 | 94.7 | None |
| customer_region=latin_america | 7 | 0.0 | 57.1 | 100.0 | None |
| customer_region=north_america | 27 | 0.0 | 48.1 | 100.0 | None |
| language_fluency=fluent | 61 | 0.0 | 34.4 | 97.7 | None |
| language_fluency=non_fluent | 19 | 0.0 | 57.9 | 100.0 | None |
| channel=chat | 22 | 0.0 | 40.9 | 91.7 | None |
| channel=docs_comment | 16 | 0.0 | 50.0 | 100.0 | None |
| channel=email | 31 | 0.0 | 32.3 | 100.0 | None |
| channel=forum | 11 | 0.0 | 45.5 | 100.0 | None |
| length=short | 32 | 0.0 | 46.9 | 100.0 | None |
| length=long | 48 | 0.0 | 35.4 | 97.1 | None |
