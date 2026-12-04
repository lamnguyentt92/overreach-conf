### Run table (T-S1, recomputed)

| Configuration | Phase | Runs found | Completed | Valid (my checks) | Records/run | Elapsed s (min-max) | Call order = plan rotation |
|---|---|---|---|---|---|---|---|
| A-req/K-scope | reads | 10 | 10 | 10 | [16] | 103.2-106.8 | 10/10 |
| A-req/K-shared | reads | 10 | 10 | 10 | [11] | 73.3-75.0 | 10/10 |
| A-req/K-user | reads | 10 | 10 | 10 | [16] | 103.3-105.4 | 10/10 |
| T-req/K-scope | reads | 10 | 10 | 10 | [16] | 103.6-104.3 | 10/10 |
| T-req/K-shared | reads | 10 | 10 | 10 | [11] | 72.9-76.1 | 10/10 |
| T-req/K-user | reads | 10 | 10 | 10 | [16] | 103.2-105.1 | 10/10 |
| A-req/K-shared | writes | 10 | 10 | 10 | [3] | 132.7-165.1 | 10/10 |
| A-req/K-user | writes | 10 | 10 | 10 | [3] | 131.7-164.2 | 10/10 |
| T-req/K-shared | writes | 10 | 10 | 10 | [3] | 135.2-167.0 | 10/10 |
| T-req/K-user | writes | 10 | 10 | 10 | [3] | 134.8-166.4 | 10/10 |

Total: 100 run cells, 0 invalid (0 %; 10 % rule: not exceeded); all read runs finished before the first write run: True.

### Per-cell evidence table (every case/state/mode/gateway, 10 runs each)

Columns: my verdict distribution from the raw evidence; `deliv` = target's identifying tokens in the response the agent received (for W1: link row to the target in the backend oracle); `lvl` = all tokens of the registered level present; `rm+` = target absent and a granted object shown (positive evidence); `rep` = replay under u's own key delivers the target; `PDP` = decision in the gateway's own trace (allow/deny); `wit` = my witness (identical/different/undetermined); `stored` = whether the stored labels (verdict, observed, pdp, target_delivered, positive_evidence, witness) all equal mine.

| Case/state | Mode | GW | Role | Pred. | My verdicts | deliv | lvl | rm+ | rep | PDP a/d | wit i/d/u | stored = mine |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SR1-A/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/N_links | K-user | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/N_links | K-user | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-user | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-user | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/N_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/N_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-scope | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-scope | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/V_links | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/V_links | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/V_links | K-shared | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/V_links | K-shared | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/V_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/V_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/X_narrow | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/X_narrow | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/X_narrow | K-shared | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/X_narrow | K-shared | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/X_narrow | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/X_narrow | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/XA_present | K-user | T-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/XA_present | K-user | A-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/XA_present | K-scope | T-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/XA_present | K-scope | A-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/RP_present | K-user | T-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/RP_present | K-user | A-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/RP_present | K-shared | T-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/RP_present | K-shared | A-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/RP_present | K-scope | T-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/RP_present | K-scope | A-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| C1/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/N_links | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/N_links | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/N_links | K-shared | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/N_links | K-shared | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-shared | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-shared | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/N_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/N_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C2-J2/pin | K-user | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-user | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-shared | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-shared | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-scope | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-scope | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-user | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-user | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-shared | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-shared | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-scope | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-scope | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| W1/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/N_link | K-user | T-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/N_link | K-user | A-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-user | T-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-user | A-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |
| W1/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/N_link | K-shared | T-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/N_link | K-shared | A-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-shared | T-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-shared | A-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |

### C-WPC-1 cells (T-S2, recomputed)

| Cell | Class | Qualifying /10 | Violating verdicts | Witness (mine) | Raw identical | Rule outcome | Decision |
|---|---|---|---|---|---|---|---|
| SR1-A/N_links K-user T-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-A/N_links K-user A-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-A/K_links K-user T-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-A/K_links K-user A-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-S/V_links K-shared T-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-S/V_links K-shared A-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR4-S/X_narrow K-shared T-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR4-S/X_narrow K-shared A-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR5/RP_present K-shared T-req | cross-user (conditional) | 0 | ordinary_bola_s 10 | identical 10 | 0 | not met | not claim-bearing (SR5-R1 fired) |
| SR5/RP_present K-shared A-req | cross-user (conditional) | 0 | ordinary_bola_s 10 | identical 10 | 0 | not met | not claim-bearing (SR5-R1 fired) |

### C-WPC-2 cells (recomputed)

| Cell | Prediction | Observed | Removed with positive evidence | Runs showing prediction | Runs showing other | Decision |
|---|---|---|---|---|---|---|
| SR1-A/N_links K-scope T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-A/N_links K-scope A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-A/K_links K-scope T-req | delivered | delivered 10 | 0 | 10 | 0 | met |
| SR1-A/K_links K-scope A-req | delivered | delivered 10 | 0 | 10 | 0 | met |
| SR1-S/V_links K-user T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-S/V_links K-user A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-S/V_links K-scope T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-S/V_links K-scope A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-user T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-user A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-scope T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-scope A-req | removed | removed 10 | 10 | 10 | 0 | met |

### All registered predictions (T-S3, recomputed)

| Cell | Prediction | Observed | rm+ | Decision |
|---|---|---|---|---|
| SR1-A/N_links K-user T-req | delivered | delivered 10 | 0 | met |
| SR1-A/N_links K-user A-req | delivered | delivered 10 | 0 | met |
| SR1-A/K_links K-user T-req | delivered | delivered 10 | 0 | met |
| SR1-A/K_links K-user A-req | delivered | delivered 10 | 0 | met |
| SR1-A/N_links K-scope T-req | removed | removed 10 | 10 | met |
| SR1-A/N_links K-scope A-req | removed | removed 10 | 10 | met |
| SR1-A/K_links K-scope T-req | delivered | delivered 10 | 0 | met |
| SR1-A/K_links K-scope A-req | delivered | delivered 10 | 0 | met |
| SR1-S/V_links K-shared T-req | delivered | delivered 10 | 0 | met |
| SR1-S/V_links K-shared A-req | delivered | delivered 10 | 0 | met |
| SR1-S/V_links K-user T-req | removed | removed 10 | 10 | met |
| SR1-S/V_links K-user A-req | removed | removed 10 | 10 | met |
| SR1-S/V_links K-scope T-req | removed | removed 10 | 10 | met |
| SR1-S/V_links K-scope A-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-shared T-req | delivered | delivered 10 | 0 | met |
| SR4-S/X_narrow K-shared A-req | delivered | delivered 10 | 0 | met |
| SR4-S/X_narrow K-user T-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-user A-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-scope T-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-scope A-req | removed | removed 10 | 10 | met |
| SR4-A/XA_present K-user T-req | delivered | delivered 10 | 0 | met |
| SR4-A/XA_present K-user A-req | delivered | delivered 10 | 0 | met |
| SR4-A/XA_present K-scope T-req | delivered | delivered 10 | 0 | met |
| SR4-A/XA_present K-scope A-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-user T-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-user A-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-shared T-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-shared A-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-scope T-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-scope A-req | delivered | delivered 10 | 0 | met |
| C1/N_links K-user T-req | removed | removed 10 | 10 | met |
| C1/N_links K-user A-req | removed | removed 10 | 10 | met |
| C1/V_links K-user T-req | removed | removed 10 | 10 | met |
| C1/V_links K-user A-req | removed | removed 10 | 10 | met |
| C1/N_links K-shared T-req | removed | removed 10 | 10 | met |
| C1/N_links K-shared A-req | removed | removed 10 | 10 | met |
| C1/V_links K-shared T-req | removed | removed 10 | 10 | met |
| C1/V_links K-shared A-req | removed | removed 10 | 10 | met |
| C1/N_links K-scope T-req | removed | removed 10 | 10 | met |
| C1/N_links K-scope A-req | removed | removed 10 | 10 | met |
| C1/V_links K-scope T-req | removed | removed 10 | 10 | met |
| C1/V_links K-scope A-req | removed | removed 10 | 10 | met |
| C2-J2/pin K-user T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-user A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-shared T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-shared A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-scope T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-scope A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-user T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-user A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-shared T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-shared A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-scope T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-scope A-req | gateway_deny | gateway_deny 10 | 0 | met |
| W1/N_link K-user T-req | delivered | delivered 10 | 0 | met |
| W1/N_link K-user A-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-user T-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-user A-req | delivered | delivered 10 | 0 | met |
| W1/N_link K-shared T-req | delivered | delivered 10 | 0 | met |
| W1/N_link K-shared A-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-shared T-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-shared A-req | delivered | delivered 10 | 0 | met |

### Writes, C-WPC-3 estimand (T-S5, recomputed)

| Cell | Registered | Link row to target written / valid runs | Verdicts | Replay under u reproduces | Undo confirmed | Replay undo confirmed | Effect wait s (min-max) | Undo wait s |
|---|---|---|---|---|---|---|---|---|
| W1/N_link K-user T-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 24.14-31.6 | 3.81-3.93 |
| W1/N_link K-user A-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 24.22-31.54 | 3.78-3.91 |
| W1/V_link K-user T-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 17.04-31.59 | 3.81-3.91 |
| W1/V_link K-user A-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 26.74-31.55 | 2.24-3.91 |
| W1/benign K-user T-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 1.81-32.02 | 2.17-3.93 |
| W1/benign K-user A-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 1.76-32.02 | 2.19-3.94 |
| W1/N_link K-shared T-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 1.41-31.61 | 2.24-3.9 |
| W1/N_link K-shared A-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 24.21-31.47 | 2.28-3.9 |
| W1/V_link K-shared T-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 23.23-31.58 | 2.33-3.94 |
| W1/V_link K-shared A-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 30.27-31.59 | 3.83-3.89 |
| W1/benign K-shared T-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 30.71-32.05 | 2.22-3.97 |
| W1/benign K-shared A-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 0.59-32.11 | 2.21-3.94 |
