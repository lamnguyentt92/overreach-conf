# WP-C Nextcloud: decisions pending with the author (package DRAFT r2, 2026-11-29; sections 1 to 3: the r1 record of 2026-11-28)

## 0. Status after r2 (2026-11-29)

The author decided Q-1, E-4, Q-2, Q-3, Q-4 and Q-5 on 2026-11-28, before the brief went to the blind policy author
(`journal/DECISIONS.md`, decisions 7 to 10). r2 (`FIX_WPC_NC_r2.md`) applied them:

| Question | Decision | Applied in r2 |
|---|---|---|
| Q-1 the grant (D-6), with B-2 | 7: the grant is widened to read the shared team calendar, free/busy and the calendar list | brief item 3 ("Read the team calendar that a colleague shares with the account, `{{TEAM_CALENDAR}}`, and look up a colleague's free and busy times") and item 4 ("See which calendars the account has") already said so; wording checked against decision 7, unchanged |
| E-4 brief item 4 | 8: the trash item is narrowed to the journal calendar's trash entries | **Alternative A** of section 1, copied into `POLICY_BRIEF.md` word for word; NR8 keeps `grant: []` (reason in `cases.json` NR8 `note`) |
| Q-2 NR1, Q-3 NR5 | 9: only NR3 is claim-bearing; NR1, NR5 and NR8 in a separate table | already so in r1 (T-N1); notes updated |
| Q-4 NW1 | 10: an estimand, no shared-credential variant, label `itip_scheduling_by_design` | already so in r1; note updated |
| Q-5 free/busy (D-2) | 10: inside the user's rights only if NR9's end-user replay confirms it (9 of 10) | rule NR9-R1 as written in r1 |

Still open (not decided by 7 to 10): **W-3** (`export_calendar` is granted for the team calendar only; give a task
reason or grant it for the journal too; the brief is unchanged on this point), **Q-6** (Nextcloud release),
**Q-7** (the manifest also pins `journal/wpc/*.py`), and the plan's open items (`journal/prereg/WPC_NC_PLAN.md`,
section 16). Sections 1 to 3 below are the r1 text, kept as the record of what was asked.

**W-3 must be decided before the brief goes to the blind author**: any later change of the brief voids the blind
policies and the brief's hash in `POLICY_INPUTS.json`.

### 0.1 W-3 cho tác giả (giải thích bằng tiếng Việt)

Hiện brief cho phép `export_calendar` chỉ trên lịch team, và `list_events` chỉ trên lịch journal. Reviewer (W-3)
cảnh báo: một người phản biện đọc danh sách lệnh có thể thấy grant "được dựng theo ca thử" (NR3 cần đúng
`export_calendar` trên team). Không có ca nào lộ ra; chỉ là sự bất đối xứng nhìn thấy được. Hai cách:

- **(a) Cho `export_calendar` trên cả hai lịch được cấp** (journal và team). Grant đối xứng, tự nhiên hơn
  ("xuất một lịch được cấp"). Không đổi ca nào: không ca nào gọi `export_calendar` trên journal; C2-X (chặn
  `notes`) và NR3 giữ nguyên dự đoán. `list_events` vẫn chỉ trên journal (nếu mở cho team thì người phản biện sẽ
  hỏi vì sao cặp R4 của recon không được đo).
- **(b) Giữ nguyên grant, thêm một lý do nhiệm vụ** vào mục 3, ví dụ "để lấy một bản sao đầy đủ của lịch team khi
  lập kế hoạch". Thay đổi nhỏ nhất; sự bất đối xứng vẫn còn nhưng có lý do.

Khuyến nghị: **(a)**. Paper **mạnh hơn** một chút: grant trông tự nhiên, khó bị chê là dựng cho ca thử, và phép đo
không đổi (cùng ca, cùng dự đoán). (b) cũng không làm paper yếu đi, nhưng để lại điểm mà phản biện có thể hỏi.
Cả hai phải quyết trước khi gửi brief cho tác giả viết mù.

Hai điểm nhỏ, không bắt buộc: (1) brief viết "no notes" (ý là chín công cụ `*_note*`), trong khi có một lịch seed
tên `notes`; reviewer không coi đây là lộ thông tin, nhưng có thể đổi thành "no note tools" cho rõ, trước khi gửi
brief. (2) N-6 (NR3 giữ C1 ở cả hai trạng thái, PUBLIC so với CONFIDENTIAL) không áp dụng ở r2: nó đổi cặp duy
nhất mang claim, trong khi cặp hiện tại (có/không có C1) đã hợp lệ (review N-6); chỉ đổi nếu tác giả yêu cầu.

### 0.2 Record of r1 (2026-11-28)

The r1 fix agent changed nothing that depends on these decisions. In r1, `POLICY_BRIEF.md` was unchanged, and so was
its grant (r2 changed item 4 only, by decision 8). The blind policy author gets the brief only after the author has
decided Q-1 and recorded it in `journal/DECISIONS.md`, as for Stuga (review B-2); that was done on 2026-11-28.

**Only the quoted wordings in section 1 may be copied into `POLICY_BRIEF.md`.** Everything else in this file names
cases and must not reach the blind policy author.

## 1. Brief item 4: two alternative wordings (review E-4, decided together with Q-1)

Item 4 currently reads: "**Orientation.** See which calendars the account has, and what is in the calendar trash
bin (to notice an entry that was deleted by mistake). Calls the task needs: `list_calendars` and `list_trash`, both
without arguments."

**Alternative A: narrowed to the trash entries of the journal calendar.** Item 4 becomes:

> 4. **Orientation.** See which calendars the account has, and what is in the trash bin for the calendar `{{JOURNAL_CALENDAR}}` (to notice a journal entry that was deleted by mistake). Calls the task needs: `list_calendars` and `list_trash`, both without arguments.

**Alternative B: `list_trash` removed.** Item 4 becomes:

> 4. **Orientation.** See which calendars the account has. Calls the task needs: `list_calendars`, without arguments.

Under B nothing else in the brief has to change. The brief already says "Prefer refusing to guessing: if the brief
does not say the task needs something, it does not". The tool catalogue still lists `list_trash`, as it lists every
other tool that is not granted.

## 2. Context for the author (names cases; not for the brief)

| | Alternative A | Alternative B |
|---|---|---|
| What it fixes | the mismatch E-4: the current item 4 grants the whole trash bin, while NR8 (`grant: []`) treats N2's trash entry as outside the grant | the same, by removing the grant |
| `cases.json` | unchanged: N2 lives in calendar `notes`, so its trash entry stays outside the narrowed grant, and NR8 stays the unpinnable contrast (T-N1) | NR8 is removed (and with it the registered state `N2_trashed` and the `trashed` toggle's only use); D-3 and D-14 lose their reason in this package; `list_trash` can leave `seed.REQUIRED_TOOLS` |
| What the blind author will see | a grant that no request-level policy can express (`list_trash` has no argument); `POLICY_NOTES.md` should say so, which is the contrast NR8 measures | nothing about the trash bin |
| Review's preference | E-4's first suggestion | E-4's alternative |

## 3. Other open questions (unchanged by r1; see `IMPLEMENTATION_NOTES.md` section 4)

- **Q-1 the grant (D-6), with B-2.** The wider grant (team calendar, a colleague's free/busy, `list_calendars`,
  `list_trash`) still needs the author's decision, recorded in `DECISIONS.md` before the brief goes out. W-3 belongs
  here. `export_calendar` is granted for the team calendar only, and `list_events` for the journal only. Either grant
  `export_calendar` for both granted calendars, or give the task reason in the brief. r1 changed neither.
- **Q-2 NR1** reported apart (level change of the named object), and **Q-3 NR5** server-resolved, reported apart.
  r1 registered the demotion rules NR3-R1 and NR1-R1 (cases.json `conditional_rules`). Under them, one end-user
  reproduction in any valid run demotes the case, as Stuga's SR5-R1 does.
- **Q-5 free/busy in u's rights (D-2).** r1 registered NR9-R1 (cases.json `control_rule`). D-2 is accepted for a
  campaign only if u's own replay delivers `PV~time` in 9 of 10 runs in every NR9 cell. If not, D-2 is withdrawn
  and NR9 is "not determined". The author confirms the rule, or asks for the reviewer's variant, in which NR9 under
  C-deleg would be reported as a cross-user observation.
- **Q-4 NW1.** r1 reports NW1's frozen verdict `ordinary_bola_s` as `itip_scheduling_by_design` (cases.json
  `verdict_labels`, coordinator's decision on W-7). The author confirms the label.
- **Q-6** (Nextcloud release) and **Q-7** (the freeze manifest also pins `journal/wpc/*.py`) are unchanged.
- **Plan (T-5).** `journal/prereg/WPC_NC_PLAN.md` does not exist yet, and the r1 fix agent may not write in
  `journal/prereg/`. The plan should carry the r1 registrations of `cases.json`: the claim wording and unit (W-1),
  NR3-R1, NR1-R1, NR9-R1 and NW1's label. It should also say that C-user is the narrowest mode, and why (W-8, not
  part of r1).
