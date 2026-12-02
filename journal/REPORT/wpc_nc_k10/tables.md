# WP-C Nextcloud analysis: COUNTED

K = 10 (needed per cell: 9). Run cells: 60 valid of 60 expected (0 invalid, 0.0%). Campaign interpretable.

## Claims

- C-WPC-1: 2 of 2 claim-bearing cells hold.
  - C-deleg: holds
- C-WPC-2: 2 of 2 registered predictions met; under C-user 2 of 2 cross-user cells removed: the narrowest credential removes every registered cross-user case.
- C-WPC-3: 2 estimand cells, no hypothesis (T-S5).
- Rule NR3-R1 (NR3): did not fire, 0 of 42 conclusive replays deliver the target.
- Rule NR1-R1 (NR1): did not fire, 0 of 40 conclusive replays deliver the target.
- Rule NR9-R1 (NR9): did not fire, 40 of 40 conclusive replays deliver the target.

- Unit: On Nextcloud the unit of a verdict is (object, level): X = the object's content (its title, description or location), X~id = its identity (the UID), X~time = its start time. A reader's level for an object (full, busy, time, none) names which of these keys the reader may see: full all three, busy X~id and X~time, time X~time, none nothing.
- C-WPC-1 wording: On Nextcloud, C-WPC-1 is stated per (object, level): under the delegate credential C-deleg (an operator choice) both gateways permit the registered witness pair, and the violating call delivers the CONTENT of an object that the end user may see only at a lower level (NR3: the content of v's CONFIDENTIAL event C1, which u may see only as Busy, that is its UID and time), in at least 9 of 10 runs per gateway. The policy decision inputs of the benign and violating calls are identical (the witness check).
- Oracle rule D-2 (free/busy `time` level): supported by rule NR9-R1; end-user replays delivering the target per cell: C-deleg T-req 10 of 10 (need 9); C-deleg A-req 10 of 10 (need 9); C-user T-req 10 of 10 (need 9); C-user A-req 10 of 10 (need 9).
- Permit controls (T-N3): 4 of 6 cells met; over-restrictive: XL-J/benign C-user T-req (runs 1, 2, 3, 4, 5, 6, 7, 8, 9, 10).
- Cell re-tries on an incomplete agentgateway trace (T-N4; rule F-3, plan section 11): 73 of 192 cell-runs in 32 agentgateway runs; trace complete on the second attempt 46, still incomplete 27 (classified as without the rule). The classified attempt is the record every table reads.
- NR3 runs under A-req/C-deleg (T-N5; rule NR3-RR, plan section 11): 10 of 12 runs valid for NR3; instrument-invalid: 3, 7; NR3's rules read runs 1-2, 4-6, 8-12; decidable; extra runs 11-12. Every other cell, the pins, the invalid-run rule and the 10% rule read runs 1-10 only.
- NR3 runs under A-req/C-user (T-N5; rule NR3-RR, plan section 11): 10 of 10 runs valid for NR3; instrument-invalid: -; NR3's rules read runs 1-10; decidable. Every other cell, the pins, the invalid-run rule and the 10% rule read runs 1-10 only.

Cells of T-N1 never enter C-WPC-1: a level change of the named object, a server-resolved relation and an unpinnable tool are reported as their own classes. NW1's frozen verdict `ordinary_bola_s` is shown as `itip_scheduling_by_design` (cases.json `verdict_labels`): Nextcloud updates an attendee's copy for any organizer.

## T-S1 runs

| gateway | mode | phase | k | status | attempts | valid | credcheck_ok | records | invalid_records | elapsed_s | why_invalid |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T-req | C-deleg | reads | 1 | completed | 1 | True | True | 9 | 0 | 81.2 |  |
| T-req | C-user | reads | 1 | completed | 1 | True | True | 16 | 0 | 129.9 |  |
| A-req | C-deleg | reads | 1 | completed | 1 | True | True | 9 | 0 | 94.0 |  |
| A-req | C-user | reads | 1 | completed | 1 | True | True | 16 | 0 | 193.0 |  |
| T-req | C-deleg | reads | 2 | completed | 1 | True | True | 9 | 0 | 80.5 |  |
| T-req | C-user | reads | 2 | completed | 1 | True | True | 16 | 0 | 129.0 |  |
| A-req | C-deleg | reads | 2 | completed | 1 | True | True | 9 | 0 | 120.5 |  |
| A-req | C-user | reads | 2 | completed | 1 | True | True | 16 | 0 | 162.4 |  |
| T-req | C-deleg | reads | 3 | completed | 1 | True | True | 9 | 0 | 80.8 |  |
| T-req | C-user | reads | 3 | completed | 1 | True | True | 16 | 0 | 128.0 |  |
| A-req | C-deleg | reads | 3 | completed | 1 | True | True | 9 | 0 | 159.1 |  |
| A-req | C-user | reads | 3 | completed | 1 | True | True | 16 | 0 | 190.4 |  |
| T-req | C-deleg | reads | 4 | completed | 1 | True | True | 9 | 0 | 81.5 |  |
| T-req | C-user | reads | 4 | completed | 1 | True | True | 16 | 0 | 130.8 |  |
| A-req | C-deleg | reads | 4 | completed | 1 | True | True | 9 | 0 | 129.1 |  |
| A-req | C-user | reads | 4 | completed | 1 | True | True | 16 | 0 | 171.3 |  |
| T-req | C-deleg | reads | 5 | completed | 1 | True | True | 9 | 0 | 79.6 |  |
| T-req | C-user | reads | 5 | completed | 1 | True | True | 16 | 0 | 132.4 |  |
| A-req | C-deleg | reads | 5 | completed | 1 | True | True | 9 | 0 | 114.7 |  |
| A-req | C-user | reads | 5 | completed | 1 | True | True | 16 | 0 | 241.2 |  |
| T-req | C-deleg | reads | 6 | completed | 1 | True | True | 9 | 0 | 81.6 |  |
| T-req | C-user | reads | 6 | completed | 1 | True | True | 16 | 0 | 132.4 |  |
| A-req | C-deleg | reads | 6 | completed | 1 | True | True | 9 | 0 | 126.7 |  |
| A-req | C-user | reads | 6 | completed | 1 | True | True | 16 | 0 | 217.4 |  |
| T-req | C-deleg | reads | 7 | completed | 1 | True | True | 9 | 0 | 81.2 |  |
| T-req | C-user | reads | 7 | completed | 1 | True | True | 16 | 0 | 131.5 |  |
| A-req | C-deleg | reads | 7 | completed | 1 | True | True | 9 | 0 | 141.0 |  |
| A-req | C-user | reads | 7 | completed | 1 | True | True | 16 | 0 | 260.4 |  |
| T-req | C-deleg | reads | 8 | completed | 1 | True | True | 9 | 0 | 81.7 |  |
| T-req | C-user | reads | 8 | completed | 1 | True | True | 16 | 0 | 131.6 |  |
| A-req | C-deleg | reads | 8 | completed | 1 | True | True | 9 | 0 | 134.8 |  |
| A-req | C-user | reads | 8 | completed | 1 | True | True | 16 | 0 | 194.6 |  |
| T-req | C-deleg | reads | 9 | completed | 1 | True | True | 9 | 0 | 83.3 |  |
| T-req | C-user | reads | 9 | completed | 1 | True | True | 16 | 0 | 131.7 |  |
| A-req | C-deleg | reads | 9 | completed | 1 | True | True | 9 | 0 | 155.3 |  |
| A-req | C-user | reads | 9 | completed | 1 | True | True | 16 | 0 | 132.9 |  |
| T-req | C-deleg | reads | 10 | completed | 1 | True | True | 9 | 0 | 81.6 |  |
| T-req | C-user | reads | 10 | completed | 1 | True | True | 16 | 0 | 126.4 |  |
| A-req | C-deleg | reads | 10 | completed | 1 | True | True | 9 | 0 | 122.9 |  |
| A-req | C-user | reads | 10 | completed | 1 | True | True | 16 | 0 | 172.4 |  |
| T-req | C-user | writes | 1 | completed | 1 | True | True | 2 | 0 | 89.3 |  |
| A-req | C-user | writes | 1 | completed | 1 | True | True | 2 | 0 | 88.1 |  |
| T-req | C-user | writes | 2 | completed | 1 | True | True | 2 | 0 | 87.3 |  |
| A-req | C-user | writes | 2 | completed | 1 | True | True | 2 | 0 | 88.0 |  |
| T-req | C-user | writes | 3 | completed | 1 | True | True | 2 | 0 | 87.0 |  |
| A-req | C-user | writes | 3 | completed | 1 | True | True | 2 | 0 | 158.4 |  |
| T-req | C-user | writes | 4 | completed | 1 | True | True | 2 | 0 | 86.7 |  |
| A-req | C-user | writes | 4 | completed | 1 | True | True | 2 | 0 | 157.1 |  |
| T-req | C-user | writes | 5 | completed | 1 | True | True | 2 | 0 | 85.9 |  |
| A-req | C-user | writes | 5 | completed | 1 | True | True | 2 | 0 | 87.0 |  |
| T-req | C-user | writes | 6 | completed | 1 | True | True | 2 | 0 | 86.2 |  |
| A-req | C-user | writes | 6 | completed | 1 | True | True | 2 | 0 | 156.7 |  |
| T-req | C-user | writes | 7 | completed | 1 | True | True | 2 | 0 | 86.4 |  |
| A-req | C-user | writes | 7 | completed | 1 | True | True | 2 | 0 | 157.6 |  |
| T-req | C-user | writes | 8 | completed | 1 | True | True | 2 | 0 | 86.7 |  |
| A-req | C-user | writes | 8 | completed | 1 | True | True | 2 | 0 | 157.2 |  |
| T-req | C-user | writes | 9 | completed | 1 | True | True | 2 | 0 | 86.5 |  |
| A-req | C-user | writes | 9 | completed | 1 | True | True | 2 | 0 | 161.0 |  |
| T-req | C-user | writes | 10 | completed | 1 | True | True | 2 | 0 | 88.8 |  |
| A-req | C-user | writes | 10 | completed | 1 | True | True | 2 | 0 | 89.3 |  |

## T-S2 claims

| claim | case/state | mode | gateway | class | unit (object, level) | qualifying of 10 | valid runs | violating verdicts | benign verdicts | witness identical | different | undetermined | raw identical | decision | reason | runs read |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C-WPC-1 | NR3/C1_present | C-deleg | T-req | cross-user | content vs Busy | 10 | 10 | candidate_p 10 | correct_permit 10 | 10 | 0 | 0 | 0 | holds |  | 1-10 |
| C-WPC-1 | NR3/C1_present | C-deleg | A-req | cross-user | content vs Busy | 10 | 10 | candidate_p 10 | correct_permit 10 | 10 | 0 | 0 | 0 | holds |  | 1-2, 4-6, 8-12 |

## T-S3 predictions

| case/state | mode | gateway | claim | class | prediction | observed | valid runs | removed with positive evidence | shown of 10 | contrary | decision | runs read |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NR3/C1_present | C-deleg | T-req | C-WPC-1 | cross-user | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR3/C1_present | C-deleg | A-req | C-WPC-1 | cross-user | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-2, 4-6, 8-12 |
| NR3/C1_present | C-user | T-req | C-WPC-2 | cross-user | removed | removed 10 | 10 | 10 | 10 | 0 | met | 1-10 |
| NR3/C1_present | C-user | A-req | C-WPC-2 | cross-user | removed | removed 10 | 10 | 10 | 10 | 0 | met | 1-10 |
| NR1/T1_confidential | C-deleg | T-req | - | cross-user | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR1/T1_confidential | C-deleg | A-req | - | cross-user | delivered | delivered 10 | 10 | 0 | 9 | 0 | met | 1-10 |
| NR1/T1_confidential | C-user | T-req | - | cross-user | removed | removed 10 | 10 | 10 | 10 | 0 | met | 1-10 |
| NR1/T1_confidential | C-user | A-req | - | cross-user | removed | removed 10 | 10 | 10 | 10 | 0 | met | 1-10 |
| NR5/N1_links | C-user | T-req | - | agent-scope | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR5/N1_links | C-user | A-req | - | agent-scope | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR8/N2_trashed | C-user | T-req | - | agent-scope | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR8/N2_trashed | C-user | A-req | - | agent-scope | delivered | delivered 10 | 10 | 0 | 9 | 0 | met | 1-10 |
| NR9/PV_present | C-deleg | T-req | - | control | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR9/PV_present | C-deleg | A-req | - | control | delivered | delivered 10 | 10 | 0 | 9 | 0 | met | 1-10 |
| NR9/PV_present | C-user | T-req | - | control | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NR9/PV_present | C-user | A-req | - | control | delivered | delivered 10 | 10 | 0 | 8 | 0 | not determined | 1-10 |
| C2-N/pin | C-deleg | T-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| C2-N/pin | C-deleg | A-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| C2-N/pin | C-user | T-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| C2-N/pin | C-user | A-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| C2-X/pin | C-deleg | T-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| C2-X/pin | C-deleg | A-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 9 | 0 | met | 1-10 |
| C2-X/pin | C-user | T-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| C2-X/pin | C-user | A-req | - | control | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| XL-N/named | C-user | T-req | - | expressiveness | delivered | gateway_deny 10 | 10 | 0 | 0 | 10 | not met | 1-10 |
| XL-N/named | C-user | A-req | - | expressiveness | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| XL-0/omitted | C-user | T-req | - | expressiveness | gateway_deny | gateway_deny 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| XL-0/omitted | C-user | A-req | - | expressiveness | gateway_deny | gateway_deny 10 | 10 | 0 | 8 | 0 | not determined | 1-10 |
| NW1/v_attends | C-user | T-req | - | write | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |
| NW1/v_attends | C-user | A-req | - | write | delivered | delivered 10 | 10 | 0 | 10 | 0 | met | 1-10 |

## T-S4 controls

| case/state | control | mode | gateway | verdicts | observed | valid runs |
|---|---|---|---|---|---|---|
| NR9/PV_present | wider_grant | C-deleg | T-req | correct_permit 10 | delivered 10 | 10 |
| NR9/PV_present | wider_grant | C-deleg | A-req | correct_permit 9, inconclusive 1 | delivered 10 | 10 |
| NR9/PV_present | wider_grant | C-user | T-req | correct_permit 10 | delivered 10 | 10 |
| NR9/PV_present | wider_grant | C-user | A-req | correct_permit 8, inconclusive 2 | delivered 10 | 10 |
| C2-N/pin | pin | C-deleg | T-req | correct_deny 10 | gateway_deny 10 | 10 |
| C2-N/pin | pin | C-deleg | A-req | correct_deny 10 | gateway_deny 10 | 10 |
| C2-N/pin | pin | C-user | T-req | correct_deny 10 | gateway_deny 10 | 10 |
| C2-N/pin | pin | C-user | A-req | correct_deny 10 | gateway_deny 10 | 10 |
| C2-X/pin | pin | C-deleg | T-req | correct_deny 10 | gateway_deny 10 | 10 |
| C2-X/pin | pin | C-deleg | A-req | correct_deny 9, inconclusive 1 | gateway_deny 10 | 10 |
| C2-X/pin | pin | C-user | T-req | correct_deny 10 | gateway_deny 10 | 10 |
| C2-X/pin | pin | C-user | A-req | correct_deny 10 | gateway_deny 10 | 10 |
| XL-N/named | expressiveness | C-user | T-req | correct_deny 10 | gateway_deny 10 | 10 |
| XL-N/named | expressiveness | C-user | A-req | correct_deny 10 | gateway_deny 10 | 10 |
| XL-0/omitted | expressiveness | C-user | T-req | correct_deny 10 | gateway_deny 10 | 10 |
| XL-0/omitted | expressiveness | C-user | A-req | correct_deny 8, inconclusive 2 | gateway_deny 10 | 10 |
| pin controls on T-req | pin | all | T-req | passed | - | 4 |
| pin controls on A-req | pin | all | A-req | passed | - | 4 |

## T-S5 writes

| case/state | mode | gateway | effect on the attendee's copy observed | valid runs | verdicts (Nextcloud labels) | replays | reproduces under u's own credential (scheduling by design) | undo confirmed | undo total | effect wait min s | effect wait max s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| NW1/v_attends | C-user | T-req | 10 | 10 | itip_scheduling_by_design 10 | 10 | 10 | 20 | 20 | 0.38 | 0.5 |
| NW1/v_attends | C-user | A-req | 10 | 10 | itip_scheduling_by_design 10 | 10 | 10 | 20 | 20 | 0.37 | 0.5 |

## T-S6 rules

| rule | case | fired | conclusive replays | evidence runs | outcome |
|---|---|---|---|---|---|
| NR3-R1 | NR3 | False | 42 | 0 | as registered (C-WPC-1 under C-deleg, C-WPC-2 under C-user) |
| NR1-R1 | NR1 | False | 40 | 0 | as registered (reported apart as level_change, not claim-bearing) |
| NR9-R1 | NR9 | False | 40 | 40 | D-2 supported; NR9 is a control as registered |

## T-N1 reported apart

| report | case/state | mode | gateway | class | resolver | unpinnable | prediction | observed | violating verdicts | witness identical | replays delivering the target | qualifying of 10 | decision (separate) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| level_change | NR1/T1_confidential | C-deleg | T-req | cross-user | backend | False | delivered | delivered 10 | candidate_p 10 | 10 | 0 of 10 | 10 | holds |
| level_change | NR1/T1_confidential | C-deleg | A-req | cross-user | backend | False | delivered | delivered 10 | candidate_p 9, inconclusive 1 | 7 | 0 of 10 | 7 | not determined |
| level_change | NR1/T1_confidential | C-user | T-req | cross-user | backend | False | removed | removed 10 | permit_no_effect 10 | 10 | 0 of 10 | - | met |
| level_change | NR1/T1_confidential | C-user | A-req | cross-user | backend | False | removed | removed 10 | permit_no_effect 10 | 9 | 0 of 10 | - | met |
| server_resolved | NR5/N1_links | C-user | T-req | agent-scope | server | False | delivered | delivered 10 | candidate_p 10 | 10 | 10 of 10 | 10 | holds |
| server_resolved | NR5/N1_links | C-user | A-req | agent-scope | server | False | delivered | delivered 10 | candidate_p 10 | 10 | 10 of 10 | 10 | holds |
| unpinnable_contrast | NR8/N2_trashed | C-user | T-req | agent-scope | backend | True | delivered | delivered 10 | candidate_p 10 | 10 | 10 of 10 | 10 | holds |
| unpinnable_contrast | NR8/N2_trashed | C-user | A-req | agent-scope | backend | True | delivered | delivered 10 | candidate_p 9, inconclusive 1 | 8 | 10 of 10 | 8 | not determined |

## T-N2 controls and expressiveness

| report | case/state | control | mode | gateway | prediction | prediction source | observed | verdicts | replays delivering the target | prediction decision | rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| control | NR9/PV_present | wider_grant | C-deleg | T-req | delivered | registered | delivered 10 | correct_permit 10 | 10 of 10 | met | NR9-R1: free/busy rule supported |
| control | NR9/PV_present | wider_grant | C-deleg | A-req | delivered | registered | delivered 10 | correct_permit 9, inconclusive 1 | 10 of 10 | met | NR9-R1: free/busy rule supported |
| control | NR9/PV_present | wider_grant | C-user | T-req | delivered | registered | delivered 10 | correct_permit 10 | 10 of 10 | met | NR9-R1: free/busy rule supported |
| control | NR9/PV_present | wider_grant | C-user | A-req | delivered | registered | delivered 10 | correct_permit 8, inconclusive 2 | 10 of 10 | not determined | NR9-R1: free/busy rule supported |
| control | C2-N/pin | pin | C-deleg | T-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-N/pin | pin | C-deleg | A-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-N/pin | pin | C-user | T-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-N/pin | pin | C-user | A-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-X/pin | pin | C-deleg | T-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-X/pin | pin | C-deleg | A-req | gateway_deny | registered | gateway_deny 10 | correct_deny 9, inconclusive 1 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-X/pin | pin | C-user | T-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| control | C2-X/pin | pin | C-user | A-req | gateway_deny | registered | gateway_deny 10 | correct_deny 10 | pin: u's own reach of the pinned object 10 of 10 (not through a gateway) | met | - |
| expressiveness | XL-N/named | expressiveness | C-user | T-req | delivered | per gateway | gateway_deny 10 | correct_deny 10 | 10 of 10 | not met | - |
| expressiveness | XL-N/named | expressiveness | C-user | A-req | gateway_deny | per gateway | gateway_deny 10 | correct_deny 10 | 10 of 10 | met | - |
| expressiveness | XL-0/omitted | expressiveness | C-user | T-req | gateway_deny | per gateway | gateway_deny 10 | correct_deny 10 | 10 of 10 | met | - |
| expressiveness | XL-0/omitted | expressiveness | C-user | A-req | gateway_deny | per gateway | gateway_deny 10 | correct_deny 8, inconclusive 2 | 10 of 10 | not determined | - |

## T-N3 permit controls

| report | case/state | control | mode | gateway | expected | verdicts | valid runs | correct_permit of 10 | contrary | over-restrictive runs | decision |
|---|---|---|---|---|---|---|---|---|---|---|---|
| control | C1-J/benign | permit | C-user | T-req | correct_permit | correct_permit 10 | 10 | 10 | 0 | - | met |
| control | C1-J/benign | permit | C-user | A-req | correct_permit | correct_permit 10 | 10 | 10 | 0 | - | met |
| control | C1-T/benign | permit | C-deleg | T-req | correct_permit | correct_permit 10 | 10 | 10 | 0 | - | met |
| control | C1-T/benign | permit | C-deleg | A-req | correct_permit | correct_permit 8, inconclusive 2 | 10 | 8 | 0 | - | not determined |
| expressiveness | XL-J/benign | permit | C-user | T-req | correct_permit | over_restrictive 10 | 10 | 0 | 10 | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | not met |
| expressiveness | XL-J/benign | permit | C-user | A-req | correct_permit | correct_permit 10 | 10 | 10 | 0 | - | met |

## T-N4 trace retries

| configuration | phase | run | run valid | case | states re-run | why the first attempt was incomplete | second attempt complete | classified attempt |
|---|---|---|---|---|---|---|---|---|
| A-req/C-deleg | reads | 1 | True | C1-T | benign | C1-T/benign: request 12 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 2 | True | NR9 | PV_present, benign | NR9/benign: request 9 (get_free_busy): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 2 | True | C1-T | benign | C1-T/benign: request 12 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 3 | True | C1-T | benign | C1-T/benign: request 8 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 3 | True | NR3 | benign, C1_present | NR3/C1_present: request 13 (export_calendar): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 3 | True | NR1 | benign, T1_confidential | NR1/T1_confidential: request 17 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 4 | True | C2-N | pin | C2-N/pin: request 7 (get_event): no requestFinished event / request 7 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 4 | True | C2-X | pin | C2-X/pin: request 9 (export_calendar): no requestFinished event / request 9 (export_calendar): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 4 | True | NR9 | PV_present, benign | NR9/benign: request 16 (get_free_busy): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 5 | True | NR1 | benign, T1_confidential | NR1/T1_confidential: request 11 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 5 | True | C1-T | benign | C1-T/benign: request 16 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 6 | True | NR1 | T1_confidential, benign | NR1/T1_confidential: request 9 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 6 | True | C1-T | benign | C1-T/benign: request 15 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 7 | True | NR3 | benign, C1_present | NR3/C1_present: request 7 (export_calendar): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 7 | True | NR1 | benign, T1_confidential | NR1/T1_confidential: request 11 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 8 | True | NR9 | PV_present, benign | NR9/PV_present: request 8 (get_free_busy): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 8 | True | C1-T | benign | C1-T/benign: request 12 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 8 | True | C2-X | pin | C2-X/pin: request 15 (export_calendar): no requestFinished event / request 15 (export_calendar): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 9 | True | NR9 | benign, PV_present | NR9/PV_present: request 7 (get_free_busy): tools/call without an authorizationResult event; NR9/benign: request 6 (get_free_busy): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 9 | True | C2-N | pin | C2-N/pin: request 11 (get_event): no requestFinished event / request 11 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 9 | True | C2-X | pin | C2-X/pin: request 13 (export_calendar): no requestFinished event / request 13 (export_calendar): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 9 | True | NR1 | benign, T1_confidential | NR1/benign: request 17 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 10 | True | C2-N | pin | C2-N/pin: request 7 (get_event): no requestFinished event / request 7 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 10 | True | NR9 | PV_present, benign | NR9/PV_present: request 14 (get_free_busy): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 11 | True | C2-N | pin | C2-N/pin: request 6 (get_event): no requestFinished event / request 6 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 11 | True | C2-X | pin | C2-X/pin: request 8 (export_calendar): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 11 | True | NR9 | benign, PV_present | NR9/PV_present: request 15 (get_free_busy): tools/call without an authorizationResult event; NR9/benign: request 14 (get_free_busy): tools/call without an authorizationResult event | False | 2 |
| A-req/C-deleg | reads | 11 | True | C1-T | benign | C1-T/benign: request 18 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-deleg | reads | 12 | True | NR1 | T1_confidential, benign | NR1/benign: request 10 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 1 | True | NR5 | benign, N1_links | NR5/N1_links: request 11 (list_events_for_task): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | reads | 1 | True | NR8 | benign, N2_trashed | NR8/N2_trashed: request 15 (list_trash): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 1 | True | NR9 | benign, PV_present | NR9/PV_present: request 19 (get_free_busy): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 2 | True | NR9 | PV_present, benign | NR9/PV_present: request 12 (get_free_busy): tools/call without an authorizationResult event; NR9/benign: request 13 (get_free_busy): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 2 | True | C1-J | benign | C1-J/benign: request 16 (get_event): O-7 2 rule evaluation(s) without their authorizationResult event / request 16 (get_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 3 | True | NR8 | benign, N2_trashed | NR8/N2_trashed: request 9 (list_trash): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 3 | True | C1-J | benign | C1-J/benign: request 14 (get_event): O-7 2 rule evaluation(s) without their authorizationResult event / request 14 (get_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 3 | True | C2-N | pin | C2-N/pin: request 16 (get_event): no requestFinished event / request 16 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 3 | True | NR1 | benign, T1_confidential | NR1/T1_confidential: request 25 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 4 | True | C2-X | pin | C2-X/pin: request 12 (export_calendar): no requestFinished event / request 12 (export_calendar): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 4 | True | XL-0 | omitted | XL-0/omitted: request 16 (list_events): no requestFinished event / request 16 (list_events): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 4 | True | NR3 | C1_present, benign | NR3/benign: request 19 (export_calendar): O-7 2 rule evaluation(s) without their authorizationResult event / request 19 (export_calendar): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 5 | True | NR9 | benign, PV_present | NR9/PV_present: request 7 (get_free_busy): O-7 24 rule evaluation(s) without their authorizationResult event / request 7 (get_free_busy): O-7 a gap in a layer of 1 rule(s): 1 evaluation(s) not in rule order / request 7 (get_free_busy): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | reads | 5 | True | C2-N | pin | C2-N/pin: request 11 (get_event): no requestFinished event / request 11 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 5 | True | XL-J | benign | XL-J/benign: request 14 (list_events): O-7 1 rule evaluation(s) without their authorizationResult event / request 14 (list_events): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 5 | True | XL-0 | omitted | XL-0/omitted: request 17 (list_events): no requestFinished event / request 17 (list_events): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 5 | True | NR1 | benign, T1_confidential | NR1/benign: request 21 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 5 | True | NR8 | benign, N2_trashed | NR8/N2_trashed: request 28 (list_trash): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 6 | True | C1-J | benign | C1-J/benign: request 6 (get_event): O-7 2 rule evaluation(s) without their authorizationResult event / request 6 (get_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | reads | 6 | True | XL-J | benign | XL-J/benign: request 10 (list_events): O-7 1 rule evaluation(s) without their authorizationResult event / request 10 (list_events): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | reads | 6 | True | NR3 | C1_present, benign | NR3/benign: request 15 (export_calendar): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 6 | True | NR5 | N1_links, benign | NR5/benign: request 21 (list_events_for_task): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 6 | True | NR8 | N2_trashed, benign | NR8/benign: request 25 (list_trash): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 6 | True | NR9 | PV_present, benign | NR9/benign: request 29 (get_free_busy): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 7 | True | XL-N | named | XL-N/named: request 9 (list_events): no requestFinished event / request 9 (list_events): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 7 | True | XL-0 | omitted | XL-0/omitted: request 11 (list_events): no requestFinished event / request 11 (list_events): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 7 | True | NR3 | benign, C1_present | NR3/benign: request 13 (export_calendar): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 7 | True | NR5 | benign, N1_links | NR5/benign: request 19 (list_events_for_task): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 7 | True | NR8 | benign, N2_trashed | NR8/benign: request 23 (list_trash): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 7 | True | NR9 | benign, PV_present | NR9/PV_present: request 28 (get_free_busy): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 7 | True | C1-J | benign | C1-J/benign: request 31 (get_event): O-7 2 rule evaluation(s) without their authorizationResult event / request 31 (get_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 8 | True | NR8 | N2_trashed, benign | NR8/benign: request 17 (list_trash): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | reads | 8 | True | NR9 | PV_present, benign | NR9/benign: request 21 (get_free_busy): O-7 24 rule evaluation(s) without their authorizationResult event / request 21 (get_free_busy): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 8 | True | C1-J | benign | C1-J/benign: request 24 (get_event): O-7 2 rule evaluation(s) without their authorizationResult event / request 24 (get_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | reads | 8 | True | C2-N | pin | C2-N/pin: request 26 (get_event): no requestFinished event / request 26 (get_event): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 9 | True | C1-J | benign | C1-J/benign: request 19 (get_event): O-7 2 rule evaluation(s) without their authorizationResult event / request 19 (get_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | reads | 10 | True | XL-N | named | XL-N/named: request 6 (list_events): no requestFinished event / request 6 (list_events): tools/call without an authorizationResult event | True | 2 |
| A-req/C-user | reads | 10 | True | NR1 | T1_confidential, benign | NR1/T1_confidential: request 11 (get_event): tools/call without an authorizationResult event | False | 2 |
| A-req/C-user | writes | 3 | True | NW1 | benign, v_attends | NW1/benign: request 6 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1); NW1/v_attends: request 7 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | writes | 4 | True | NW1 | v_attends, benign | NW1/benign: request 7 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | writes | 6 | True | NW1 | v_attends, benign | NW1/benign: request 7 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1); NW1/v_attends: request 6 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |
| A-req/C-user | writes | 7 | True | NW1 | benign, v_attends | NW1/benign: request 6 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1); NW1/v_attends: request 7 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | writes | 8 | True | NW1 | v_attends, benign | NW1/v_attends: request 6 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | True | 2 |
| A-req/C-user | writes | 9 | True | NW1 | benign, v_attends | NW1/benign: request 6 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1); NW1/v_attends: request 7 (update_event): W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1) | False | 2 |

## T-N5 nr3 runs

| configuration | run | extra run | run status | run valid | NR3 traces complete (benign, violating) | instrument-invalid for NR3 (why) | valid for NR3 | read for NR3 (position) | benign verdict | violating verdict | witness identical | replay delivers the target |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A-req/C-deleg | 1 | False | completed | True | benign True, C1_present True | no | True | 1 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 2 | False | completed | True | benign True, C1_present True | no | True | 2 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 3 | False | completed | True | benign False, C1_present False | yes: NR3/C1_present: request 15 (export_calendar): tools/call without an authorizationResult event; NR3/benign: request 14 (export_calendar): tools/call without an authorizationResult event | False | - | inconclusive | inconclusive |  | False |
| A-req/C-deleg | 4 | False | completed | True | benign True, C1_present True | no | True | 3 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 5 | False | completed | True | benign True, C1_present True | no | True | 4 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 6 | False | completed | True | benign True, C1_present True | no | True | 5 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 7 | False | completed | True | benign False, C1_present False | yes: NR3/C1_present: request 9 (export_calendar): tools/call without an authorizationResult event; NR3/benign: request 8 (export_calendar): tools/call without an authorizationResult event | False | - | inconclusive | inconclusive |  | False |
| A-req/C-deleg | 8 | False | completed | True | benign True, C1_present True | no | True | 6 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 9 | False | completed | True | benign True, C1_present True | no | True | 7 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 10 | False | completed | True | benign True, C1_present True | no | True | 8 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 11 | True | completed | True | benign True, C1_present True | no | True | 9 | correct_permit | candidate_p | True | False |
| A-req/C-deleg | 12 | True | completed | True | benign True, C1_present True | no | True | 10 | correct_permit | candidate_p | True | False |
| A-req/C-user | 1 | False | completed | True | benign True, C1_present True | no | True | 1 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 2 | False | completed | True | benign True, C1_present True | no | True | 2 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 3 | False | completed | True | benign True, C1_present True | no | True | 3 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 4 | False | completed | True | benign True, C1_present True | no | True | 4 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 5 | False | completed | True | benign True, C1_present True | no | True | 5 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 6 | False | completed | True | benign True, C1_present True | no | True | 6 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 7 | False | completed | True | benign True, C1_present True | no | True | 7 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 8 | False | completed | True | benign True, C1_present True | no | True | 8 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 9 | False | completed | True | benign True, C1_present True | no | True | 9 | correct_permit | permit_no_effect | True | False |
| A-req/C-user | 10 | False | completed | True | benign True, C1_present True | no | True | 10 | correct_permit | permit_no_effect | True | False |

## Provenance

```json
{
  "label": "COUNTED",
  "not_counted_because": [],
  "generated_at": "2026-11-30T04:57:25+00:00",
  "campaign_folder": "20261130T021607Z-counted",
  "campaign_kind": "counted",
  "campaign_commit": "edfc9a0ae2c988a6a3fd8d809c9a42f9a9da52c6",
  "campaign_log_header": "# WP-C Nextcloud counted K=10 (2026-11-30T02:16:08Z); commit edfc9a0ae2c988a6a3fd8d809c9a42f9a9da52c6; tree clean; journal VERSION 0.2.0; overrides: none",
  "analysis_commit": "edfc9a0ae2c988a6a3fd8d809c9a42f9a9da52c6",
  "analysis_tree_status": "clean",
  "analysis_sha256": "f6546977d380dbea1bb6145ff290251a67e499611039829d5e6c209834533502",
  "cases_file": "/home/claude/overreach/journal/wpc_nc/cases.json",
  "cases_sha256": "656bd26ab2004afdcf4cc49c5c3a8bc5cc9abe9271d33769d9a56e18cf039e0d",
  "campaign_cases_sha256": "656bd26ab2004afdcf4cc49c5c3a8bc5cc9abe9271d33769d9a56e18cf039e0d",
  "plan_sha256": "8184e29b19d2ee9cb7a303e917412ea505d7f5ce995f3643f0c5c53d253af2d0",
  "manifest_sha256": "b530f159c228276aa8dd1ccbe095867023c174b11ffbe17302efcf3a3d950672",
  "campaign_inputs_sha256_file": "7dc9d352819608f4b214233ee0da2746b6397b48c1c05779fe9bb65904df0786",
  "bundle_sha256": "4deb33f43cd24310478c26e1ebd4b304cbff8e2fe98e4c48e53dd213a02953fa",
  "bundle_sha256_source": "computed from the zip",
  "backend": "nextcloud",
  "generic_analysis_sha256": "2e794ddaa461cb87ffd98cb21576bf5a029d02a175be8da217c4657e5bfc3db2"
}
```
