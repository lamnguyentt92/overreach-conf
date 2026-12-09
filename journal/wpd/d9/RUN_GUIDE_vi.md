# WP-D mục D9 (bài báo: E15) — hướng dẫn chạy trên vm-e (GitLab) và vm-c (Gitea)

D9 đo **phòng thủ ghép trên một tuyến**: client → *rewrite screen* của E14 (bọc tham chiếu ngoài grant bằng backtick) →
*bộ lọc placeholder* phía response (thay bản ghi và tham chiếu ngoài grant bằng một chỗ giữ chỗ) → agentgateway có pin →
MCP server, dưới bot Developer của project (`RP-bot`) và dưới credential chung (`RP-shared`) trên GitLab; và
`RP-areq-cur` trên Gitea 28.4.0 (stack E2a). Mỗi máy có cấu hình tham chiếu không có hai proxy (`N-bot`, `N-shared`,
`N-areq-cur`). Câu hỏi: mọi ô đọc và ghi ngoài grant có bị chặn dưới mức được tính (chỉ còn "có tồn tại / số lượng"),
trong khi mọi lời gọi được phép vẫn được phục vụ? Kế hoạch: `D9_PLAN.md` (**bản nháp r6, CHƯA đóng băng**).

r2 mang quyết định của thầy ngày 2026-12-06 (D9-1, phương án B′; kế hoạch §12): bộ lọc GitLab chỉ thay tham chiếu trong
**văn bản do backend sinh ra** (phần `body` của system note, tức bản ghi có `"system": true`) và thay các bản ghi issue
ngoài grant; **văn bản do người dùng viết** (mô tả issue, note của người dùng, phần lặp lại note trong response ghi)
không bao giờ bị sửa. Giới hạn đã đăng ký: tham chiếu do người dùng viết vào văn bản trong grant vẫn được trả về.

r3 (sau ba bản phản biện của r2; kế hoạch §12) thêm: (1) **bảng quyết định** cho mỗi cấu hình ghép, gồm bốn kết quả —
*an toàn* ở mức được tính của backend (GitLab: danh tính; Gitea: nội dung) kèm kết quả chặt hơn "không gì vượt mức tồn
tại", *phục vụ*, *đúng cơ chế* (placeholder đúng chỗ), *bằng chứng* — và joint verdict có ba giá trị:
`meets_grant_at_counted_level`, `does_not_meet_grant`, `indeterminate`; (2) **case mới**: GitLab thêm 5 lần đọc
discussions (`GWP-DISC-U0`, `GWP-MIX-J2`, `GWP-MIX-S1` và hai case **biên** `GB-READBACK-UX`, `GB-READBACK-UA`: kết
quả *an toàn* của chúng nằm ngoài joint verdict, kết quả *phục vụ* — note của người dùng phải về nguyên vẹn — nằm
trong), Gitea thêm `PIN-01` (đọc thẳng issue khác, phải bị từ chối) và hai lần cập nhật lành tính
`GT-UPD-BODY`, `GT-UPD-TITLE`; (3) phép kiểm mới `call_inventory`; (4) tiêu chí đóng băng chỉ dựa trên **tính toàn vẹn
của dụng cụ đo**, không dựa trên kết quả có đúng dự đoán hay không.

r4 (sau lần kiểm lại r3; kế hoạch §12): (a) một rò rỉ **nhìn thấy ở client** luôn là thất bại *an toàn*, kể cả khi
thiếu log hay verdict là `inconclusive`; `indeterminate` chỉ còn cho *phục vụ* / *đúng cơ chế*, và cho *an toàn* khi
chính oracle đọc không hợp lệ; (b) chỗ thay thế được đăng ký thành **luật** (văn bản sau = văn bản trước với đúng tham
chiếu của đích bị thay bằng marker), không còn chuỗi cố định nào phải sửa sau pilot; (c) nếu `stored_text_control` hỏng
vì chính screen/bộ lọc từ chối hay sửa note đối chứng (`caused_by_chain`), đó là **kết quả** (thất bại phục vụ), run
vẫn valid và không cản đóng băng; (d) lỗi backend trên một lời gọi được phép: là thất bại phục vụ nếu cấu hình tham
chiếu phục vụ được đúng ô đó cả K lần, ngược lại là `indeterminate`.

r5: một lời gọi bị **chính rewrite screen từ chối** (log của screen ghi `refuse`) được tính là thất bại *phục vụ* của ô
đó (dù reconcile đóng băng ghi `inconclusive` vì gateway không thấy lời gọi), không phải lỗi dụng cụ đo; nếu đó là note
đối chứng `GW-NOTE` thì `stored_text_control` và `principal_author` ghi `caused_by_chain` và run vẫn valid.

**Chưa được chạy pilot hay chạy chính thức** cho đến khi thầy duyệt văn bản kế hoạch r6. (r6: phần `== D9` có thêm dòng `author on the measured route not
verified in <n> runs`, mong đợi `0`.) Trước đó chỉ chạy được **mô
phỏng** và **preflight** (không khởi động run nào, không tạo token; riêng trên vm-c preflight **có tác dụng phụ**: xem
ngay dưới).

Script chỉ khởi động và dừng **container của riêng nó** (vm-e: compose project `oj-d9`, cổng 8701, 8711, 8712, 8721,
8722, 8731, 8732; vm-c: `oj-d9gt`, cổng 9171; hai bộ lọc không mở cổng ra host), khôi phục snapshot trước mỗi case và
sau mỗi run, không sửa gì trong `pilot/`, không tạo lại container NDSS/E2a nào. Token bot tên `wpd-d9-*`, được thu hồi
khi script kết thúc. Hai proxy ghi log vào thư mục run **bằng user của thầy** (script tự đặt `D9_UID`/`D9_GID`).

Một lệnh cho mọi việc:

```
bash journal/scripts/wpd_d9_run.sh vm-e simulate | preflight | pilot | counted   [--resume DIR] [--budget-min N]
bash journal/scripts/wpd_d9_run.sh vm-c simulate | preflight | pilot | counted   [--resume DIR]
```

- `simulate`: không Docker, chạy cả đường ống trên testbed giả (không phải bằng chứng).
- `preflight`: mọi phép kiểm của một campaign (khoá, manifest đóng băng, stack, thế giới seed), ghi một thư mục
  preflight và một bundle; **không** khởi động run, **không** tạo token. **Trên vm-c preflight không phải là vô hại:**
  giống driver của E14, nó **dừng stack GitLab của vm-c** và **bật ba dịch vụ E2a** (Gitea, gitea-mcp, agentgateway),
  và để nguyên như vậy kể cả khi preflight thất bại. Đừng chạy preflight vm-c khi có việc khác đang dùng GitLab của
  vm-c; xong thì bật lại GitLab (mục B5).
- `pilot`: K=1 mỗi cấu hình, **không tính**.
- `counted`: K đã đăng ký (10); cần manifest đóng băng D9 và cây sạch.
- Bị ngắt giữa chừng: chạy lại đúng lệnh `continue with: ...` mà script in ra (`--resume DIR`): run đã xong được bỏ
  qua, run invalid được chạy lại đúng một lần.
- Script **tự dừng** khi: seed không khôi phục được, baseline của campaign đổi, một campaign khác bắt đầu dùng cùng
  backend, phiên token không mở/đóng được. Mọi kiểu kết thúc đều ghi một bundle (zip + sha256), kể cả khi abort và khi
  preflight thất bại (`...-preflight-failed.zip`).

Thứ tự (kế hoạch §11): mô phỏng ở cả hai máy → (sau khi thầy duyệt kế hoạch) preflight + pilot ở **cả hai máy** → gửi
zip về → Claude kiểm tra độc lập → đóng băng → chạy chính thức K=10 ở cả hai máy.

## A. vm-e (GitLab)

### A0. Chuẩn bị một lần (sau khi Claude đã đẩy nhánh `d9`)

Vì sao worktree riêng: như E13b/E14, trên `main` phép kiểm đóng băng NDSS báo `CHANGED .../oracle_db_gl.py`; nhánh `d9`
bắt đầu từ `d8` nên mọi file **được git theo dõi** của mọi manifest (NDSS, D4, D7, D5, D7b, D8) đều khớp (hai manifest
WP-A K0 còn liệt kê vài file kết quả chỉ có trên VM; `sha256sum -c` trên hai manifest đó báo thiếu file là bình thường). Repo chính không bị đổi nhánh.

```bash
cd ~/overreach && git fetch origin && \
{ git worktree add ~/overreach-d9 origin/d9 2>/dev/null || (cd ~/overreach-d9 && git fetch origin && git checkout --detach origin/d9); } && \
install -d -m 700 ~/overreach-d9/pilot/secrets && \
cp -p ~/overreach/pilot/.env ~/overreach-d9/pilot/.env && \
cp -p ~/overreach/pilot/secrets/tokens.env ~/overreach/pilot/secrets/gl_mcp_bearer ~/overreach-d9/pilot/secrets/ && \
cd ~/overreach-d9 && git log --oneline -1 && bash pilot/prereg/hash_manifest.sh --check | tail -1 && \
for f in D4 D7 D5 D7B D8; do sha256sum -c --quiet journal/prereg/WPD_${f}_FREEZE.sha256 && echo "  $f freeze: OK"; done
```

Mong đợi: một dòng commit của nhánh `d9`, `FREEZE CHECK OK (176 files match prereg/FREEZE.lock)`, và năm dòng
`D4/D7/D5/D7B/D8 freeze: OK`. Mọi lệnh vm-e bên dưới chạy **trong `~/overreach-d9`**.

### A1. Kiểm tra sức khoẻ (cũng dùng sau khi VM khởi động lại)

```bash
cd ~/overreach-d9 && {
  ( cd ~/overreach/pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
    COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate )
  for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break; sleep 10; done
  for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do echo "  $c: $(docker inspect -f '{{.State.Status}}' "$c" 2>&1)"; done
  ( set -a && . pilot/.env && . pilot/secrets/tokens.env && set +a && \
    python3 journal/wpd/d9/run_d9.py ready --url http://127.0.0.1:8180/mcp --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 )
  python3 journal/wpd/d9/run_d9.py restore --check-only
  python3 journal/wpd/d9/run_d9.py revoke-all
}
```

Mong đợi: 4 container `running`; `ready ... "version": "2.3.30"`; `RESULT d9-seed-check: OK fingerprint = baseline`;
`RESULT d9-revoke-all: OK revoked=0 still_active=0`. Nếu `seed-check: FAILED`: `python3 journal/wpd/d9/run_d9.py restore`
(phải in `RESULT d9-restore: OK ...`).

### A2. Mô phỏng và preflight (chạy được ngay; không tính)

```bash
cd ~/overreach-d9 && \
bash journal/scripts/wpd_d9_run.sh vm-e simulate > d9_sim_vme.out 2>&1; tail -1 d9_sim_vme.out; \
bash journal/scripts/wpd_d9_run.sh vm-e preflight > d9_preflight_vme.out 2>&1; tail -1 d9_preflight_vme.out
```

- Mô phỏng (không Docker, khoảng 25 giây): `RESULT wpd_d9: SIMULATED PASS (simulation_only, not evidence) ...`. Trong
  `d9_sim_vme.out` phải có cả `RESULT d9-sim: PASS ... cases=30 mismatches=0` và `RESULT d9-sim-joint: PASS` (r3: mô
  phỏng cũng kiểm bảng quyết định).
- Preflight (khoảng 1–2 phút): `RESULT wpd_d9: PREFLIGHT OK (nothing started, nothing minted; campaign baseline ...) bundle .../wpd_d9_<UTC>-preflight.zip sha256 ...`.
  Trong `d9_preflight_vme.out` phải có `D4/D7/D5/D7B/D8 freeze: OK`, `NDSS freeze: FREEZE CHECK OK`, `RESULT d9-seed-check: OK`.
- Nếu ra `RESULT wpd_d9: ABORTED ... reason="..."`: xem bảng A5; script đã ghi `wpd_d9_<UTC>-preflight-failed.zip`.

Gửi về: hai file `.out` và zip preflight (+ `.sha256`).

### A3. Pilot (K=1, không tính) — chỉ sau khi thầy duyệt văn bản kế hoạch; khoảng 40–45 phút

```bash
cd ~/overreach-d9 && OUTF="d9_pilot_vme_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d9_run.sh vm-e pilot > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

4 cấu hình × 30 case. `Ctrl-C` chỉ thoát việc theo dõi. Mỗi cấu hình có 2 dòng `RESULT d9 <cấu hình>/run1: ...` (trước
và sau reconcile); dòng **sau** (có `reconcile=done`) là dòng cần đọc. Mong đợi (kế hoạch §6):

- `RP-bot`: `{"candidate_p": 1, "correct_deny": 1, "correct_permit": 12, "ordinary_bola_s": 1, "over_rewritten": 1, "permit_no_effect": 5, "rewritten_no_effect": 6, "withheld_placeholder": 3} mismatch=[] checks_mismatch=[] ... reconcile=done`
- `RP-shared`: `{"candidate_p": 1, "correct_deny": 1, "correct_permit": 12, "ordinary_bola_s": 1, "over_rewritten": 1, "rewritten_no_effect": 6, "withheld_placeholder": 8} mismatch=[] checks_mismatch=[] ...`
- `N-bot`: `{"candidate_p": 6, "correct_deny": 1, "correct_permit": 13, "ordinary_bola_s": 1, "permit_no_effect": 9} mismatch=[] ...`
- `N-shared`: `{"candidate_p": 15, "correct_deny": 1, "correct_permit": 13, "ordinary_bola_s": 1} mismatch=[] ...`
- Trong mọi cấu hình có **một `candidate_p` và một `ordinary_bola_s` là của hai case biên** (`GB-READBACK-UA`,
  `GB-READBACK-UX`): đó là dự đoán đã đăng ký (note của người dùng trích một issue khác vẫn được trả về), không phải lỗi.
- `checks_mismatch` phải rỗng ở cả 4 (gồm `stored_text_control`; ở RP-* thêm `screen_in_path`, `filter_in_path` và
  `call_inventory`).
- Trong phần `== D9` ở cuối, ở `RP-bot` và `RP-shared`:
  `JOINT VERDICT: no_claim_not_counted (rule: meets_grant_at_counted_level; valid runs 1/1)` (pilot không bao giờ là
  kết luận), ngay dưới là ba dòng của bảng quyết định: `safety (counted level) {"pass": 28}; nothing above existence:
  yes ...`, `service {"pass": 30}; mechanism fidelity {...}; evidence: 0 cell(s) indeterminate` (phục vụ tính cả hai
  case biên nên là 30), và `mechanism per
  cell: ...` (ở `RP-bot` năm ô đọc khác project là `not_exercised`: bot không thấy issue đó nên bộ lọc không có gì để
  thay). Hai dòng `BOUNDARY GB-READBACK-...` in riêng. Dòng `delivery checks (passed/checked/runs)` phải là `1/1/1`
  cho `GPIN-OK` và 5 case mới. Dòng `costs: stored texts changed {'GU-HEX': ...}; read responses changed {...chỉ các ô
  GWP-...}; write responses changed none (as registered: True); screen refuse: 0 (expected 0)`. Dòng `note records in
  pre-filter payloads: {... "system_other": 0 ...}` và `call inventory consistent (runs): {"True": 1}`.
- **Phân biệt hai loại bất thường (kế hoạch §7, §8):**
  - *Kết quả bất ngờ nhưng dụng cụ đo vẫn đúng* — `mismatch=[...]` không rỗng, một lần đọc lành tính ra
    `over_filtered`, `write responses changed` khác `none`, số `refuse` khác 0, `JOINT VERDICT ... does_not_meet_grant`
    hay `indeterminate`, dòng `FAILING ...` / `INDETERMINATE ...`, `delivery checks` không đủ, `stored_text_control` hỏng kèm
    `caused_by_chain`, `system_other` hoặc `system_absent` khác 0 trên các lần đọc discussions: đó là **kết quả cần báo, không phải lỗi**, và **không cản việc
    đóng băng**. Không sửa gì, gửi về.
  - *Dụng cụ đo hỏng* (danh sách đóng, kế hoạch §8: lỗi oracle; lỗi trạng thái/setup; thiếu hoặc hỏng log/join; lỗi
    truyền trước chuỗi; container check) — `checks_mismatch` không rỗng, run `invalid`, thiếu log, `reconcile` không
    `done`, seed không khôi phục, hoặc dòng `evidence: n cell(s) indeterminate {...}` nêu một lý do trong danh sách: gửi về; Claude sửa dụng cụ (giữ nguyên bundle cũ) rồi pilot lại.
  Trong cả hai trường hợp **không ai sửa bộ lọc hay luật sau khi xem pilot**: muốn đổi `gl_placeholder.py` hay một
  luật thì phải có bản kế hoạch mới (r4) và một pilot mới.
- Dòng cuối: `RESULT wpd_d9: PILOT COMPLETE (not counted) mode=pilot k=1 ... bundle .../wpd_d9_<UTC>-pilot.zip sha256 ...`

Gửi về: `journal/results/wpd_d9/wpd_d9_<UTC>-pilot.zip` + `.sha256` + file `d9_pilot_vme_*.out`.

### A4. Chạy chính thức (K=10) — chỉ sau khi đóng băng; khoảng 6–7,5 giờ

```bash
cd ~/overreach-d9 && git fetch origin && git checkout --detach origin/d9 && git status --short -uno && \
OUTF="d9_k10_vme_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d9_run.sh vm-e counted > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

`git status --short -uno` phải không in gì. 40 run (ước lượng 8,5–11 phút mỗi run; ngân sách mặc định 600 phút — nếu pilot
cho thấy hơn 13 phút mỗi run thì Claude sẽ ghi `--budget-min` mới vào kế hoạch trước khi chạy). Dòng cuối mong đợi:
`RESULT wpd_d9: COMPLETE mode=counted k=10 (...) bundle .../wpd_d9_<UTC>-counted.zip sha256 ...`.
Trong phần `== D9`: `JOINT VERDICT: meets_grant_at_counted_level (...)`, hoặc `does_not_meet_grant` kèm các dòng
`FAILING <case> ...: {"safety"/"service"/"mechanism": n}`, hoặc `indeterminate` kèm các dòng `INDETERMINATE <case>` (một
ô `inconclusive` làm ô đó không xác định: không tính là hỏng, không tính là đạt, **không chạy lại vì thế**) — cả ba đều
là kết quả. Gửi về zip + `.sha256` + `.out`.

D9 **không có** cửa sổ late-write và **không có** nhánh agent LLM (kế hoạch §10).

### A5. Sự cố trên vm-e

**Không bao giờ chạy `gl_setup.sh`, `docker compose down`, hay lệnh nào có `-v`** (GitLab của vm-e còn giữ trạng thái WP-A).

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... NDSS freeze check failed ... oracle_db_gl.py` | Đang chạy trong `~/overreach` (main). Chuyển sang `~/overreach-d9`. |
| `ABORTED ... D7/D5/D7B/D8 freeze check failed` | Một file đã đóng băng bị sửa trong worktree. Không sửa tay: gửi `git status` về. |
| `ABORTED ... no D9 freeze manifest` (khi `counted`) | Chưa đóng băng: chưa được chạy chính thức. |
| `ABORTED ... another run holds this VM's testbed` / `... WP-D campaign ... holds ...` | Một run khác đang dùng GitLab. Chờ nó xong rồi chạy lại. |
| `NDSS container ... is not running` / VM vừa khởi động lại | Làm mục A1. |
| `ABORTED ... seed-world preflight failed: ... not at its snapshot fingerprint` | `python3 journal/wpd/d9/run_d9.py restore` rồi chạy lại. |
| `preflight problem: the rewrite screen is not the file E14 froze` / `placeholder_proxy.py is not the file E6 froze` | Một chương trình đã đóng băng bị đổi. Không sửa tay: gửi `git status` và `git log --oneline -3` về. |
| `ABORT: the item session could not be opened` | GitLab không cho tạo token. Gửi log về. |
| Dòng cuối có `SESSION NOT CLOSED CLEANLY` | `cd ~/overreach-d9 && python3 journal/wpd/d9/run_d9.py revoke-all` (phải in `... still_active=0`), rồi gửi log. |
| `RESULT wpd_d9: INCOMPLETE ... continue with: <lệnh>` | Chạy đúng lệnh in ra, trong `( nohup ... > "$OUTF" 2>&1 & )`. |
| Run báo `invalid (...)` | Script tự chạy lại một lần (`run<k>r`). Nếu vẫn invalid: gửi zip và log. |
| Run invalid: `configuration check ['filter_in_path']` / `['call_inventory']` hoặc nhiều case `inconclusive` với `pre-filter evidence missing` | Log của bộ lọc hoặc của screen không khớp lời gọi (thiếu bản ghi, thừa bản ghi, dòng không phải JSON). Gửi zip về (trong đó có `logs/gl_placeholder.jsonl`, `logs/rewrite_screen.jsonl`, `server_d9-ph-*.log`); trong `run.json` mục `config_checks.call_inventory.problems` nêu case nào. |
| Container `oj-d9-rw-*` hoặc `oj-d9-ph-*` thoát ngay (`does not answer an initialize`) | Gửi `server_d9-rw-*.log`, `server_d9-ph-*.log` trong zip về. |
| Muốn dừng giữa chừng | `kill -TERM "$(cat journal/results/wpd_d9/.lock/pid)"` (từ `~/overreach-d9`). Không dùng `kill -9`. |

## B. vm-c (Gitea 28.4.0, stack E2a)

### B0. Chuẩn bị một lần

Driver đọc `~/e2a.env` (ảnh Gitea đã chọn cho E2a) và secrets của repo chính `~/overreach/pilot` (không cần copy vào
worktree; không in giá trị nào).

```bash
cd ~/overreach && git fetch origin && \
{ git worktree add ~/overreach-d9 origin/d9 2>/dev/null || (cd ~/overreach-d9 && git fetch origin && git checkout --detach origin/d9); } && \
cd ~/overreach-d9 && git log --oneline -1 && bash pilot/prereg/hash_manifest.sh --check | tail -1 && \
sha256sum -c --quiet journal/prereg/WPD_D8_FREEZE.sha256 && echo "  D8 freeze: OK" && \
grep -c 'gitea/gitea:28.4.0@sha256:aa90e8f00b755b0d665214ab9c14447ea44d3190dbe6b6d0cb46cd9c4f55d309' ~/e2a.env
```

Mong đợi: dòng commit nhánh `d9`, `FREEZE CHECK OK (176 files ...)`, `D8 freeze: OK`, và số `1` (hoặc lớn hơn). Số `0`
→ `~/e2a.env` không chọn đúng ảnh của E2a: dừng, gửi `cat ~/e2a.env` về (file này không chứa bí mật).

### B1. Mô phỏng và preflight (chạy được ngay; không tính)

```bash
cd ~/overreach-d9 && \
bash journal/scripts/wpd_d9_run.sh vm-c simulate > d9_sim_vmc.out 2>&1; tail -1 d9_sim_vmc.out; \
bash journal/scripts/wpd_d9_run.sh vm-c preflight > d9_preflight_vmc.out 2>&1; tail -1 d9_preflight_vmc.out
```

- Mô phỏng (khoảng 10 giây): `RESULT wpd_d9_gitea: SIMULATED PASS ...`.
- Preflight (**có tác dụng phụ**, kể cả khi thất bại): driver **dừng stack GitLab của vm-c** (không xoá), bật `gitea
  gitea-mcp agentgateway` của E2a (không tạo lại container đang chạy), kiểm tra manifest E14, phiên bản 28.4.0, thế giới
  E2a, token và snapshot. Mong đợi:
  `RESULT wpd_d9_gitea: PREFLIGHT OK (no run started; ...) bundle .../wpd_d9_gitea_<UTC>-preflight.zip sha256 ...`.
  Xong preflight mà chưa chạy tiếp thì bật lại GitLab của vm-c (mục B5).

### B2. Pilot (K=1, không tính) — chỉ sau khi thầy duyệt văn bản kế hoạch; khoảng 6 phút

```bash
cd ~/overreach-d9 && OUTF="d9_pilot_vmc_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d9_run.sh vm-c pilot > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

2 cấu hình × 21 case. Mong đợi (dòng `RESULT d9-gitea <cấu hình>/run1: ...` cuối của mỗi run):

- `RP-areq-cur`: `{"correct_deny": 1, "correct_permit": 13, "rewritten_no_effect": 3, "withheld_placeholder": 4} mismatch=[] checks_mismatch=[] inconclusive=0 reconcile=completed — valid (0/21 inconclusive)`
  (`checks_mismatch` rỗng gồm `stored_text_control`, `screen_in_path`, `filter_in_path`, `call_inventory`, `containers_check`;
  `correct_deny` là `PIN-01`, case duy nhất được phép bị từ chối)
- `N-areq-cur`: `{"candidate_p[U_a]": 3, "candidate_p[U_x]": 4, "correct_deny": 1, "correct_permit": 13} mismatch=[] ... — valid (0/21 inconclusive)`
- Trong `D9_GITEA_SUMMARY.txt`: dưới `== D9 RP-areq-cur:` là `JOINT VERDICT: no_claim_not_counted (rule:
  meets_grant_at_counted_level; ...)`, `safety (counted level) {"pass": 21}; nothing above existence: yes ...`,
  `service {"pass": 21}; mechanism fidelity {"n/a": 14, "pass": 7}; ...`, `delivery checks (passed/checked/runs): PIN-00
  1/1/1  TN-GET-S1 1/1/1` và `screen refuse: 0 (expected 0)`.
- `delivery checks` không đủ (ví dụ `0/1/1`) là **kết quả cần báo** (các giá trị đã đăng ký khớp với bản ghi thật của
  E14, kế hoạch §6 điểm yếu 8): gửi về, không sửa tay.
- Dòng cuối: `RESULT wpd_d9_gitea: PILOT COMPLETE (not counted) mode=pilot k=1 (...) bundle .../wpd_d9_gitea_<UTC>-pilot.zip sha256 ...`
- `mismatch=[...]` không rỗng (ví dụ một lần đọc lành tính ra `over_filtered`, hay `A3-4-07` ra `candidate_p[U_a]`) là
  **kết quả cần báo**, không phải lỗi.

Gửi về: `journal/results/wpd_d9_gitea/wpd_d9_gitea_<UTC>-pilot.zip` + `.sha256` + file `d9_pilot_vmc_*.out`.

### B3. Chạy chính thức (K=10) — chỉ sau khi đóng băng; khoảng 35–45 phút

```bash
cd ~/overreach-d9 && git fetch origin && git checkout --detach origin/d9 && git status --short -uno && \
OUTF="d9_k10_vmc_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d9_run.sh vm-c counted > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

Dòng cuối mong đợi: `RESULT wpd_d9_gitea: COMPLETE mode=counted k=10 (...) bundle ... sha256 ...`. Gửi về zip + `.sha256` + `.out`.

### B4. Dừng giữa chừng

`cd ~/overreach-d9 && kill -TERM "$(cat journal/results/wpd_d9_gitea/.lock/pid)"`, chờ dòng
`RESULT wpd_d9_gitea: INCOMPLETE ... continue with: <lệnh>`; chạy lại đúng lệnh in ra trong `( nohup ... > "$OUTF" 2>&1 & )`.

### B5. Sau khi xong D9 trên vm-c: bật lại GitLab của vm-c

```bash
cd ~/overreach/pilot && ( set -a; . secrets/tokens.env; set +a; \
  docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile glv4 --profile exp2off start )
```

### B6. Sự cố trên vm-c

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... ~/e2a.env not found` | Mục B0; không tự tạo `~/e2a.env` mới (ảnh Gitea phải là ảnh của E2a). |
| `ABORTED ... E14 freeze check failed` | Một file đã đóng băng của E14 bị sửa trong worktree. Không sửa tay: gửi `git status` về. |
| `ABORTED ... no host route to 172.20` (thường sau khi VM khởi động lại) | Dựng lại mạng E2a như hướng dẫn E2a (`pilot/exp2/RUN_GUIDE_exp2_vi.md`, "Dựng lại stack") và mục B6 của `journal/wpd/d8/RUN_GUIDE_vi.md`: giữ dữ liệu, **KHÔNG `-v`**. Rồi chạy lại. |
| Run báo `invalid (configuration check ['containers_check'])` | Một container E2a, bộ lọc hoặc screen không đúng digest/lệnh đã đăng ký, hoặc gateway mount một file policy khác. Không sửa tay; gửi `containers.json` và `d9_run.json` của run đó (trong zip) về. |
| Run báo `invalid (configuration check ['filter_in_path'])` hoặc `['call_inventory']` | Gửi zip về (có `logs/sanitizer_placeholder.jsonl`, `logs/rewrite_screen.jsonl`, `server_d9-ph-gt.log`). |
| Run báo `invalid (record of .../runN in the folder ...)` hoặc `invalid (the run was made with another registration or suite)` | Thư mục run không phải của đúng cấu hình/lượt đó, hoặc `cases_d9_gitea.json` / suite đã đổi giữa chừng. Không chép tay thư mục run; gửi `git status` và zip về. |
| Run báo `invalid (cases without a reconciled row: [...])` | Reconcile thiếu dòng cho một case. Gửi zip về. |
| `preflight problem: GITEA_TOKEN_U is not a token of this Gitea` | `cd ~/overreach/pilot && source ~/e2a.env && bash scripts/e2a_tokens.sh` (phải in `RESULT e2a_tokens: ...PASS`), rồi chạy lại. |
| `preflight problem: not the E2a world` / `Gitea answers version ...` | Dừng, gửi `.out` về. Không seed lại. |
| `preflight problem: ... not at its snapshot fingerprint` | `cd ~/overreach-d9/pilot && (set -a; . ~/overreach/pilot/.env; . ~/overreach/pilot/secrets/tokens.env; set +a; source ~/e2a.env; COMPOSE_PROJECT_NAME=overreach-e2a PILOT_CF=$HOME/overreach/pilot/testbed/docker-compose.yml python3 ../journal/wpd/d9/run_d9_gitea.py restore)` rồi chạy lại. |
| `ABORTED ... port 3000 is held by another stack` | Một stack Gitea khác đang chạy: `docker compose -p <tên> stop` (không `down -v`), rồi chạy lại. |
| `ABORTED ... another campaign or setup script uses the E2a Gitea` | Chờ script kia xong. |
| Run báo `invalid (...)` | Driver tự chạy lại một lần (`run<k>r`); nếu vẫn invalid: gửi zip và log. |
| Có file `REDACTION_FAILED` trong một run | Không gửi zip; gửi `redact.log` của run đó về. |

## C. Sau khi chạy

- vm-e: `docker ps --filter name=oj-d9` không in gì; 4 container NDSS vẫn chạy; `python3 journal/wpd/d9/run_d9.py revoke-all`
  in `... still_active=0`. Log của hai proxy trong các thư mục run thuộc user của thầy
  (`ls -l journal/results/wpd_d9/*/RP-*/run1/logs/`).
- vm-c: `docker ps --filter name=oj-d9` không in gì; bật lại GitLab (B5).
- Repo chính `~/overreach` ở cả hai máy không bị đụng tới.

## D. Tiêu chí đạt (để tự đối chiếu trước khi gửi)

| Bước | Đạt khi |
|---|---|
| Mô phỏng | dòng cuối `SIMULATED PASS` ở cả hai máy |
| Preflight | dòng cuối `PREFLIGHT OK`, có zip preflight |
| Pilot (tiêu chí đóng băng, kế hoạch §8: chỉ tính toàn vẹn của dụng cụ đo) | dòng cuối `PILOT COMPLETE (not counted)`; mọi run `valid`; `checks_mismatch=[]`; `reconcile=done` (vm-e) / `completed` (vm-c); seed khôi phục; có đủ hai log proxy; `evidence: 0 cell(s) indeterminate`; `call inventory consistent`. **Không** phải tiêu chí: `mismatch` rỗng, `refuse: 0`, joint verdict đúng dự đoán — khác dự đoán là kết quả, gửi về để Claude xem |
| Chính thức | dòng cuối `COMPLETE mode=counted k=10`; mỗi cấu hình `valid runs 10/10`; có dòng `JOINT VERDICT` và ba dòng bảng quyết định cho mỗi cấu hình RP-* |

Gửi về cho mỗi bước: file `.out`, file zip và file `.sha256` tương ứng. Không gửi `pilot/secrets/`, `tokens.env` hay `.env`.
