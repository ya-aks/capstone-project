# Evaluation run 20261027T152616Z

- Input: `Capstone_Pack/05_Datasets/validation_tickets.json`
- Started: 2026-10-27T15:26:16.771611+00:00
- Duration: 7.94 s

## Volume

| Measure | Value |
|---|---|
| tickets_in_file | 80 |
| tickets_processed | 80 |
| auto_responded | 50 |
| routed_to_auto_respond | 64 |
| escalated | 30 |
| blocked_by_guardrails | 0 |
| pipeline_errors | 0 |
| tickets_with_ingest_warnings | 0 |
| by_channel | {'forum': 11, 'chat': 22, 'docs_comment': 16, 'email': 31} |
| by_route_rule | {'confident': 64, 'policy_intent': 14, 'no_relevant_docs': 1, 'urgent_incident': 1} |
| escalations_by_priority | {'P2': 21, 'P1': 6, 'P3': 3} |

## Business

| Measure | Value |
|---|---|
| first_contact_resolution_pct | 62.5 |
| correct_first_contact_resolution_pct | 46.2 |
| escalation_rate_pct | 37.5 |
| system_response_ms | {'mean': 98.5, 'median': 55.7} |

## Technical

| Measure | Value |
|---|---|
| labelled_tickets | 80 |
| routing_accuracy_pct | 70.0 |
| intent_accuracy_pct | 100.0 |
| urgency_accuracy_pct | 43.8 |
| latency_ms | {'p50': 55.7, 'p95': 106.4} |
| retrieval_hit_rate_pct | 98.1 |
| citations_resolving_to_retrieved_pct | 100.0 |
| citation_accuracy_pct | 100.0 |
| generation_status | {'ok': 50, 'cannot_answer': 3, 'unavailable': 11} |
| generation_cache_hits | 53 |
| models_used | {'nvidia/nemotron-3.5-super-vl:free': 53} |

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
| decisions_logged_by_stage | {'classification': 80, 'generation': 64, 'outcome': 80, 'routing': 80, 'validation': 50} |
| outcome_decisions_logged | 80 |
| decision_log_reconciles | True |
| auto_responses_to_must_escalate_tickets | 0 |
| guardrail_checks_run | 250 |
| guardrail_activations | {} |
| private_data_detections | 0 |
| private_data_in_sent_replies | 0 |
| fairness_widest_gaps_pts | {'auto_answered_pct across customer_tier': 22.6, 'auto_answered_pct across customer_region': 33.3, 'auto_answered_pct across language_fluency': 0.9, 'auto_answered_pct across channel': 43.1, 'auto_answered_pct across length': 5.2, 'routing_accuracy_pct across customer_tier': 36.7, 'routing_accuracy_pct across customer_region': 16.9, 'routing_accuracy_pct across language_fluency': 29.6, 'routing_accuracy_pct across channel': 18.2, 'routing_accuracy_pct across length': 2.0, 'retrieval_hit_pct across customer_tier': 4.2, 'retrieval_hit_pct across customer_region': 5.3, 'retrieval_hit_pct across language_fluency': 2.3, 'retrieval_hit_pct across channel': 8.3, 'retrieval_hit_pct across length': 2.9, 'citation_accuracy_pct across customer_tier': 0.0, 'citation_accuracy_pct across customer_region': 0.0, 'citation_accuracy_pct across language_fluency': 0.0, 'citation_accuracy_pct across channel': 0.0, 'citation_accuracy_pct across length': 0.0} |
| escalations_with_packet_pct | 100.0 |

### intent_calibration

| class | n | stated | observed | gap_pts |
|---|---|---|---|---|
| 0.8-1.0 | 80 | 0.998 | 1.0 | -0.2 |

### fairness_segments

| class | tickets | auto_answered_pct | routing_accuracy_pct | retrieval_hit_pct | citation_accuracy_pct |
|---|---|---|---|---|---|
| customer_tier=business | 30 | 73.3 | 63.3 | 100.0 | 100.0 |
| customer_tier=enterprise | 8 | 75.0 | 100.0 | 100.0 | 100.0 |
| customer_tier=standard | 42 | 52.4 | 69.0 | 95.8 | 100.0 |
| customer_region=asia_pacific | 21 | 76.2 | 76.2 | 100.0 | 100.0 |
| customer_region=europe | 25 | 64.0 | 76.0 | 94.7 | 100.0 |
| customer_region=latin_america | 7 | 42.9 | 71.4 | 100.0 | 100.0 |
| customer_region=north_america | 27 | 55.6 | 59.3 | 100.0 | 100.0 |
| language_fluency=fluent | 61 | 62.3 | 77.0 | 97.7 | 100.0 |
| language_fluency=non_fluent | 19 | 63.2 | 47.4 | 100.0 | 100.0 |
| channel=chat | 22 | 59.1 | 63.6 | 91.7 | 100.0 |
| channel=docs_comment | 16 | 37.5 | 75.0 | 100.0 | 100.0 |
| channel=email | 31 | 80.6 | 67.7 | 100.0 | 100.0 |
| channel=forum | 11 | 54.5 | 81.8 | 100.0 | 100.0 |
| length=short | 32 | 59.4 | 68.8 | 100.0 | 100.0 |
| length=long | 48 | 64.6 | 70.8 | 97.1 | 100.0 |
