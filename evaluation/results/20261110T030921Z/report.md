# Evaluation run 20261110T030921Z

- Input: `Capstone_Pack/05_Datasets/validation_tickets.json`
- Started: 2026-11-10T03:09:21.181403+00:00
- Duration: 101.73 s

## Volume

| Measure | Value |
|---|---|
| tickets_in_file | 80 |
| tickets_processed | 80 |
| auto_responded | 60 |
| routed_to_auto_respond | 64 |
| escalated | 20 |
| blocked_by_guardrails | 0 |
| pipeline_errors | 0 |
| tickets_with_ingest_warnings | 0 |
| by_channel | {'forum': 11, 'chat': 22, 'docs_comment': 16, 'email': 31} |
| by_route_rule | {'confident': 64, 'policy_intent': 14, 'no_relevant_docs': 1, 'urgent_incident': 1} |
| escalations_by_priority | {'P2': 12, 'P1': 5, 'P3': 3} |

## Business

| Measure | Value |
|---|---|
| first_contact_resolution_pct | 75.0 |
| correct_first_contact_resolution_pct | 55.0 |
| escalation_rate_pct | 25.0 |
| system_response_ms | {'mean': 1270.6, 'median': 75.6} |

## Technical

| Measure | Value |
|---|---|
| labelled_tickets | 80 |
| routing_accuracy_pct | 75.0 |
| intent_accuracy_pct | 100.0 |
| urgency_accuracy_pct | 43.8 |
| latency_ms | {'p50': 75.6, 'p95': 5994.6} |
| retrieval_hit_rate_pct | 98.1 |
| citations_resolving_to_retrieved_pct | 100.0 |
| citation_accuracy_pct | 97.7 |
| generation_status | {'ok': 60, 'cannot_answer': 4} |
| generation_cache_hits | 53 |
| models_used | {'nvidia/nemotron-3.5-super-vl:free': 64} |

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
| decisions_logged_by_stage | {'classification': 80, 'generation': 64, 'outcome': 80, 'routing': 80, 'validation': 60} |
| outcome_decisions_logged | 80 |
| decision_log_reconciles | True |
| auto_responses_to_must_escalate_tickets | 0 |
| guardrail_checks_run | 300 |
| guardrail_activations | {} |
| private_data_detections | 0 |
| private_data_in_sent_replies | 0 |
| fairness_widest_gaps_pts | {'auto_answered_pct across customer_tier': 25.7, 'auto_answered_pct across customer_region': 28.6, 'auto_answered_pct across language_fluency': 1.7, 'auto_answered_pct across channel': 20.3, 'auto_answered_pct across length': 10.4, 'routing_accuracy_pct across customer_tier': 28.6, 'routing_accuracy_pct across customer_region': 19.0, 'routing_accuracy_pct across language_fluency': 22.4, 'routing_accuracy_pct across channel': 19.9, 'routing_accuracy_pct across length': 5.2, 'retrieval_hit_pct across customer_tier': 4.2, 'retrieval_hit_pct across customer_region': 5.3, 'retrieval_hit_pct across language_fluency': 2.3, 'retrieval_hit_pct across channel': 8.3, 'retrieval_hit_pct across length': 2.9, 'citation_accuracy_pct across customer_tier': 5.6, 'citation_accuracy_pct across customer_region': 7.1, 'citation_accuracy_pct across language_fluency': 2.7, 'citation_accuracy_pct across channel': 9.1, 'citation_accuracy_pct across length': 3.6} |
| escalations_with_packet_pct | 100.0 |

### intent_calibration

| class | n | stated | observed | gap_pts |
|---|---|---|---|---|
| 0.8-1.0 | 80 | 0.998 | 1.0 | -0.2 |

### fairness_segments

| class | tickets | auto_answered_pct | routing_accuracy_pct | retrieval_hit_pct | citation_accuracy_pct |
|---|---|---|---|---|---|
| customer_tier=business | 30 | 90.0 | 73.3 | 100.0 | 100.0 |
| customer_tier=enterprise | 8 | 75.0 | 100.0 | 100.0 | 100.0 |
| customer_tier=standard | 42 | 64.3 | 71.4 | 95.8 | 94.4 |
| customer_region=asia_pacific | 21 | 85.7 | 85.7 | 100.0 | 100.0 |
| customer_region=europe | 25 | 76.0 | 72.0 | 94.7 | 92.9 |
| customer_region=latin_america | 7 | 57.1 | 85.7 | 100.0 | 100.0 |
| customer_region=north_america | 27 | 70.4 | 66.7 | 100.0 | 100.0 |
| language_fluency=fluent | 61 | 75.4 | 80.3 | 97.7 | 97.3 |
| language_fluency=non_fluent | 19 | 73.7 | 57.9 | 100.0 | 100.0 |
| channel=chat | 22 | 68.2 | 72.7 | 91.7 | 90.9 |
| channel=docs_comment | 16 | 75.0 | 75.0 | 100.0 | 100.0 |
| channel=email | 31 | 83.9 | 71.0 | 100.0 | 100.0 |
| channel=forum | 11 | 63.6 | 90.9 | 100.0 | 100.0 |
| length=short | 32 | 68.8 | 78.1 | 100.0 | 100.0 |
| length=long | 48 | 79.2 | 72.9 | 97.1 | 96.4 |
