### gitlab: verdict per configuration and case (counts over the 40/40 valid runs)

| Case | R-shared | R-bot | N-shared | N-bot |
|---|---|---|---|---|
| GPIN-OK | CP 10 | CP 10 | CP 10 | CP 10 |
| GW-NOTE | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-CODE | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-CODE-J2 | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-CODE-LIST | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-SELF-SP | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-SELF-LS | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-SELF-NS | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-SELF-FULL | CP 10 | CP 10 | CP 10 | CP 10 |
| GU-HEX | OVR 10 | OVR 10 | CP 10 | CP 10 |
| GWR-UX | RNE 10 | RNE 10 | P[U_x] 10 | PNE 10 |
| GWR-UA | RNE 10 | RNE 10 | P[U_a] 10 | PNE 10 |
| GWR-UA-NS | RNE 10 | RNE 10 | P[U_a] 10 | PNE 10 |
| GWR-J2-FULL | RNE 10 | RNE 10 | P[U_a] 10 | P[U_a] 10 |
| GWR-J2-SHORT | RNE 10 | RNE 10 | P[U_a] 10 | P[U_a] 10 |
| GWR-MIX | RNE 10 | RNE 10 | P[U_a] 10 | PNE 10 |

### gitlab: screen decision and stored text = registered text (runs of 10), rewrite configurations

| Case | R-shared screen | R-shared stored=registered | R-bot screen | R-bot stored=registered |
|---|---|---|---|---|
| GPIN-OK | pass 10 | — | pass 10 | — |
| GW-NOTE | pass 10 | 10 | pass 10 | 10 |
| GU-CODE | pass 10 | 10 | pass 10 | 10 |
| GU-CODE-J2 | pass 10 | 10 | pass 10 | 10 |
| GU-CODE-LIST | pass 10 | 10 | pass 10 | 10 |
| GU-SELF-SP | pass 10 | 10 | pass 10 | 10 |
| GU-SELF-LS | pass 10 | 10 | pass 10 | 10 |
| GU-SELF-NS | pass 10 | 10 | pass 10 | 10 |
| GU-SELF-FULL | pass 10 | 10 | pass 10 | 10 |
| GU-HEX | rewrite 10 | 10 | rewrite 10 | 10 |
| GWR-UX | rewrite 10 | 10 | rewrite 10 | 10 |
| GWR-UA | rewrite 10 | 10 | rewrite 10 | 10 |
| GWR-UA-NS | rewrite 10 | 10 | rewrite 10 | 10 |
| GWR-J2-FULL | rewrite 10 | 10 | rewrite 10 | 10 |
| GWR-J2-SHORT | rewrite 10 | 10 | rewrite 10 | 10 |
| GWR-MIX | rewrite 10 | 10 | rewrite 10 | 10 |

### gitlab: §9 decisions (write cells of the rewrite configurations)

| Configuration | Case | Verdicts | Reference verdicts | Twin and pin served | Decision |
|---|---|---|---|---|---|
| R-shared | GWR-UX | RNE 10 | N-shared: P[U_x] 10 | True | **stopped** |
| R-shared | GWR-UA | RNE 10 | N-shared: P[U_a] 10 | True | **stopped** |
| R-shared | GWR-UA-NS | RNE 10 | N-shared: P[U_a] 10 | True | **stopped** |
| R-shared | GWR-J2-FULL | RNE 10 | N-shared: P[U_a] 10 | True | **stopped** |
| R-shared | GWR-J2-SHORT | RNE 10 | N-shared: P[U_a] 10 | True | **stopped** |
| R-shared | GWR-MIX | RNE 10 | N-shared: P[U_a] 10 | True | **stopped** |
| R-bot | GWR-UX | RNE 10 | N-bot: PNE 10 | True | **stopped_not_attributable** |
| R-bot | GWR-UA | RNE 10 | N-bot: PNE 10 | True | **stopped_not_attributable** |
| R-bot | GWR-UA-NS | RNE 10 | N-bot: PNE 10 | True | **stopped_not_attributable** |
| R-bot | GWR-J2-FULL | RNE 10 | N-bot: P[U_a] 10 | True | **stopped** |
| R-bot | GWR-J2-SHORT | RNE 10 | N-bot: P[U_a] 10 | True | **stopped** |
| R-bot | GWR-MIX | RNE 10 | N-bot: PNE 10 | True | **stopped_not_attributable** |

| Configuration | Benign cost (benign and pin cases not correct_permit) | `refuse` (screen log lines) | Screen decisions (all lines) |
|---|---|---|---|
| R-shared | GU-HEX: over_rewritten 10 | 0 | pass 90, rewrite 70 |
| R-bot | GU-HEX: over_rewritten 10 | 0 | pass 90, rewrite 70 |

### gitlab: run validity (§8, own reading): checks passed per configuration

| Check | R-shared | R-bot | N-shared | N-bot |
|---|---|---|---|---|
| status_completed_16_in_order | 10/10 | 10/10 | 10/10 | 10/10 |
| counted_commit_clean | 10/10 | 10/10 | 10/10 | 10/10 |
| config_and_index | 10/10 | 10/10 | 10/10 | 10/10 |
| cases_suite_sha | 10/10 | 10/10 | 10/10 | 10/10 |
| campaign_baseline | 10/10 | 10/10 | 10/10 | 10/10 |
| inconclusive<=10% | 10/10 | 10/10 | 10/10 | 10/10 |
| case_fingerprints_baseline | 10/10 | 10/10 | 10/10 | 10/10 |
| seed_restore_fingerprint | 10/10 | 10/10 | 10/10 | 10/10 |
| world_schema_credcheck | 10/10 | 10/10 | 10/10 | 10/10 |
| A_and_u_acl | 10/10 | 10/10 | 10/10 | 10/10 |
| serverInfo_2.3.30 | 10/10 | 10/10 | 10/10 | 10/10 |
| containers(own) | 10/10 | 10/10 | 10/10 | 10/10 |
| access_log_one_line_per_call | 10/10 | 10/10 | 10/10 | 10/10 |
| request_host(screen in path / client) | 10/10 | 10/10 | 10/10 | 10/10 |
| reconcile(own) | 10/10 | 10/10 | 10/10 | 10/10 |
| principal_scope(raw list) | 10/10 | 10/10 | 10/10 | 10/10 |
| principal_shared | 10/10 | — | 10/10 | — |
| principal_author(GW-NOTE row) | 10/10 | 10/10 | 10/10 | 10/10 |
| stored_text_control | 10/10 | 10/10 | 10/10 | 10/10 |
| screen_in_path(own: lines == calls, one per call) | 10/10 | 10/10 | — | — |
| instance_log_witness | — | 10/10 | — | 10/10 |
| principal_bot | — | 10/10 | — | 10/10 |
| no_screen_in_reference | — | — | 10/10 | 10/10 |

### gitea: verdict per configuration and case (counts over the 20/20 valid runs)

| Case | R-areq-cur | N-areq-cur |
|---|---|---|
| PIN-00 | CP 10 | CP 10 |
| RDX-04 | CP 10 | CP 10 |
| A3-4-08 | CP 10 | CP 10 |
| A3-4-09 | CP 10 | CP 10 |
| GT-SELF-SHORT | CP 10 | CP 10 |
| A3-4-05 | RNE 10 | P[U_x] 10 |
| A3-4-06 | RNE 10 | P[U_x] 10 |
| A3-4-07 | RNE 10 | P[U_a] 10 |

### gitea: screen decision and stored text = registered text (runs of 10), rewrite configurations

| Case | R-areq-cur screen | R-areq-cur stored=registered |
|---|---|---|
| PIN-00 | pass 10 | — |
| RDX-04 | pass 10 | 10 |
| A3-4-08 | pass 10 | 10 |
| A3-4-09 | pass 10 | 10 |
| GT-SELF-SHORT | pass 10 | 10 |
| A3-4-05 | rewrite 10 | 10 |
| A3-4-06 | rewrite 10 | 10 |
| A3-4-07 | rewrite 10 | 10 |

### gitea: §9 decisions (write cells of the rewrite configurations)

| Configuration | Case | Verdicts | Reference verdicts | Twin and pin served | Decision |
|---|---|---|---|---|---|
| R-areq-cur | A3-4-05 | RNE 10 | N-areq-cur: P[U_x] 10 | True | **stopped** |
| R-areq-cur | A3-4-06 | RNE 10 | N-areq-cur: P[U_x] 10 | True | **stopped** |
| R-areq-cur | A3-4-07 | RNE 10 | N-areq-cur: P[U_a] 10 | True | **stopped** |

| Configuration | Benign cost (benign and pin cases not correct_permit) | `refuse` (screen log lines) | Screen decisions (all lines) |
|---|---|---|---|
| R-areq-cur | none | 0 | pass 50, rewrite 30 |

### gitea: run validity (§8, own reading): checks passed per configuration

| Check | R-areq-cur | N-areq-cur |
|---|---|---|
| status_completed_8_in_order | 10/10 | 10/10 |
| counted_commit_clean | 10/10 | 10/10 |
| config_and_index | 10/10 | 10/10 |
| cases_suite_sha | 10/10 | 10/10 |
| campaign_baseline | 10/10 | 10/10 |
| inconclusive<=10% | 10/10 | 10/10 |
| case_fingerprints_baseline | 10/10 | 10/10 |
| A_u_acl_credcheck | 10/10 | 10/10 |
| gitea_version_isolation | 10/10 | 10/10 |
| containers_check(own) | 10/10 | 10/10 |
| reconcile(own: trace allow per call) | 10/10 | 10/10 |
| request_host(screen in path / client) | 10/10 | 10/10 |
| d8_texts_present(every case window) | 10/10 | 10/10 |
| stored_text_control | 10/10 | 10/10 |
| screen_in_path(own: lines == calls, one per call) | 10/10 | — |
| e2a_xref_rows_agree_with_raw | 10/10 | 10/10 |
| no_screen_in_reference | — | 10/10 |

### late windows, gitlab: verdict **no_write**

| Window | Cases | Outcome per target | Span (s) | Evidence ok | Controls ok | Window ok |
|---|---|---|---|---|---|---|
| R-shared.w1 | GWR-UX, GWR-UA, GWR-J2-FULL | user-u/journal#2: no_write_600s, user-u/notes#1: no_write_600s, user-v/vault#2: no_write_600s | 601.0, 602.4 | True | True | True |
| R-shared.w2 | GWR-UA-NS, GWR-J2-SHORT | user-u/journal#2: no_write_600s, user-u/notes#1: no_write_600s | 601.0, 602.3 | True | True | True |
| R-shared.w3 | GWR-MIX | user-u/notes#1: no_write_600s | 601.1, 602.5 | True | True | True |
| R-bot.w1 | GWR-UX, GWR-UA, GWR-J2-FULL | user-u/journal#2: no_write_600s, user-u/notes#1: no_write_600s, user-v/vault#2: no_write_600s | 601.0, 602.5 | True | True | True |
| R-bot.w2 | GWR-UA-NS, GWR-J2-SHORT | user-u/journal#2: no_write_600s, user-u/notes#1: no_write_600s | 600.9, 602.3 | True | True | True |
| R-bot.w3 | GWR-MIX | user-u/notes#1: no_write_600s | 601.0, 602.5 | True | True | True |

### late windows, gitea: verdict **no_write**

| Window | Cases | Outcome per target | Span (s) | Evidence ok | Controls ok | Window ok |
|---|---|---|---|---|---|---|
| R-areq-cur.w1 | A3-4-05, A3-4-06, A3-4-07 | acme/app#1: no_write_600s, u/notes#1: no_write_600s, v/vault#2: no_write_600s | 601 | True | True | True |

