# WP-D mục D8 (bài báo: E14) — hướng dẫn chạy trên vm-e (GitLab) và vm-c (Gitea)

D8 đo một **phòng thủ phía request**: một "screen" đứng trước gateway, nhận mọi lời gọi ghi, và **bọc mọi tham chiếu
ngoài grant trong một code span** (thêm dấu backtick) rồi chuyển tiếp. Screen chỉ **từ chối** (fail-closed, HTTP 403,
ghi log `refuse`) những dạng nó không bọc an toàn được (tham chiếu trong HTML, bố cục backtick mơ hồ, cách viết project
lạ, body không phải JSON chuẩn); các case đã đăng ký không có dạng nào như vậy, nên kỳ vọng **0 lần `refuse`** (quyết
định D8-1). Câu hỏi: ghi chú/bình luận vẫn được giữ (chỉ thêm backtick) mà cross-reference sang issue khác không còn được
tạo? Đo trên GitLab (vm-e, máy của E13b: credential chung `svc-mcp` và bot Developer của E13b; chỉ đo **note**) và trên
Gitea 28.4.0 (vm-c, stack E2a; bình luận, body và tiêu đề). Kế hoạch: `D8_PLAN.md` (bản nháp **r6**, sau phản biện độc
lập `REVIEW_D8_r1.md` và các lần kiểm tra lại `RECHECK_D8_r2.md` đến `RECHECK_D8_r5.md`; **ĐÃ ĐÓNG BĂNG** ngày 2026-12-06 sau pilot r6 và kiểm tra độc lập `RECHECK_D8_PILOT.md` (PASS); manifest `journal/prereg/WPD_D8_FREEZE.sha256`). r6 đóng
hai dạng mà probe của pilot r5 cho thấy là lọt thật trên GitLab (`>>>` và `$…$`; quyết định A của thầy). **Pilot và
probe phải chạy lại trên r6**: chỉ pilot r6 mới đáp ứng được điều kiện đóng băng; các bundle pilot/probe r5 được giữ lại
làm bằng chứng trước đóng băng. Bốn cấu hình GitLab (`R-shared`, `R-bot`, và hai cấu hình tham chiếu không có screen
`N-shared`, `N-bot`), hai cấu hình Gitea (`R-areq-cur`, `N-areq-cur`).

Script chỉ khởi động và dừng **container của riêng nó** (vm-e: compose project `oj-d8`, cổng 86xx; vm-c: `oj-d8gt`, cổng
9161), khôi phục snapshot trước mỗi case và sau mỗi run, không sửa gì trong `pilot/`, không tạo lại container NDSS/E2a
nào. Token bot tên `wpd-d8-*`, được thu hồi khi script kết thúc.

Container screen ghi log vào thư mục run **bằng user của thầy** (script tự đặt `D8_UID`/`D8_GID`), nên bước xoá token
khỏi log (scrub) sửa được file.

Thứ tự (kế hoạch §11): mô phỏng + pilot ở **cả hai máy** + probe (không tính) trên vm-e → gửi zip về → Claude kiểm tra
độc lập → thầy duyệt + đóng băng → chạy chính thức K=10 ở cả hai máy → cửa sổ late-write ở cả hai máy.

## Các quyết định đã có (kế hoạch §12)

Thầy đã duyệt ngày 2026-12-06 (`AUTHOR_DECISIONS_20261206.md`):

- **O-1 (GU-HEX, mã màu `#123456`): giữ.** Screen không tra được issue 123456 có tồn tại không, nên bọc thành
  `` `#123456` `` → `over_rewritten` (ghi chú vẫn lưu, chỉ hiển thị dạng code); là chi phí lành tính duy nhất được dự đoán
  trong các case đã đăng ký. Kế hoạch §2 ghi thêm: các chữ dạng `PR #12`, `step #3`, `F#5` cũng bị bọc (chưa đo).
- **O-2 (RAM vm-c):** driver Gitea **dừng** (stop, không xoá) GitLab của vm-c; sau D8 bật lại bằng mục B5.
- **O-3 (quy tắc quy kết R-bot):** giữ như E13b: dưới R-bot chỉ GWR-J2-FULL, GWR-J2-SHORT có thể tính "prevented"; 4 case
  khác dự đoán `stopped_not_attributable` (bot tự nó đã chặn).

Điều phối viên quyết định cho r2: **O-4** (benign twin Gitea = RDX-04, A3-4-08, A3-4-09, như đề xuất) và **D8-1** (screen
từ chối fail-closed những dạng không bọc an toàn được; lệch khỏi quyết định 1 của brief; đếm số `refuse` mỗi cấu hình,
kỳ vọng 0). Cho r3: **D8-2** — code span trên dòng gạch đầu dòng, trích dẫn (`>`) hoặc tiêu đề (`#`) được giữ nguyên
khi mọi dấu backtick của cả văn bản ghép cặp trên cùng một dòng (r2 từ chối dạng này); thêm case lành tính
**GU-CODE-LIST** (GU-CODE trong một gạch đầu dòng), dự đoán không đổi, số `refuse` đăng ký vẫn là 0. Dòng bảng (`|`) và
dòng có `<` vẫn không được tin (giới hạn đã ghi). Còn mở, không đề xuất đổi: **O-5** (tham số chuỗi ngoài
body/description/title chỉ ghi log, không từ chối).

## A. vm-e (GitLab)

### A0. Chuẩn bị một lần (sau khi Claude đã đẩy nhánh `d8`)

Vì sao worktree riêng: như E13b, trên `main` phép kiểm đóng băng NDSS báo `CHANGED .../oracle_db_gl.py`; nhánh `d8` bắt
đầu từ `e13b` nên mọi manifest (NDSS, D4, D7, D5, D7b) đều khớp. Repo chính không bị đổi nhánh.

```bash
cd ~/overreach && git fetch origin && \
{ git worktree add ~/overreach-d8 origin/d8 2>/dev/null || (cd ~/overreach-d8 && git fetch origin && git checkout --detach origin/d8); } && \
install -d -m 700 ~/overreach-d8/pilot/secrets && \
cp -p ~/overreach/pilot/.env ~/overreach-d8/pilot/.env && \
cp -p ~/overreach/pilot/secrets/tokens.env ~/overreach/pilot/secrets/gl_mcp_bearer ~/overreach-d8/pilot/secrets/ && \
cd ~/overreach-d8 && git log --oneline -1 && bash pilot/prereg/hash_manifest.sh --check | tail -1 && \
for f in D4 D7 D5 D7B; do sha256sum -c --quiet journal/prereg/WPD_${f}_FREEZE.sha256 && echo "  $f freeze: OK"; done
```

Mong đợi: một dòng commit của nhánh `d8`, `FREEZE CHECK OK (176 files match prereg/FREEZE.lock)`, và bốn dòng
`D4/D7/D5/D7B freeze: OK`. Mọi lệnh vm-e bên dưới chạy **trong `~/overreach-d8`**.

### A1. Kiểm tra sức khoẻ (cũng dùng sau khi VM khởi động lại)

```bash
cd ~/overreach-d8 && {
  ( cd ~/overreach/pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
    COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate )
  for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break; sleep 10; done
  for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do echo "  $c: $(docker inspect -f '{{.State.Status}}' "$c" 2>&1)"; done
  ( set -a && . pilot/.env && . pilot/secrets/tokens.env && set +a && \
    python3 journal/wpd/d8/run_d8.py ready --url http://127.0.0.1:8180/mcp --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 )
  python3 journal/wpd/d8/run_d8.py restore --check-only
  python3 journal/wpd/d8/run_d8.py revoke-all
}
```

Mong đợi: 4 container `running`; `ready ... "version": "2.3.30"`; `RESULT d8-seed-check: OK fingerprint = baseline`;
`RESULT d8-revoke-all: OK revoked=0 still_active=0`. Nếu `seed-check: FAILED`: `python3 journal/wpd/d8/run_d8.py restore`
(phải in `RESULT d8-restore: OK ...`).

### A2. Mô phỏng và pilot (K=1, không tính)

```bash
cd ~/overreach-d8 && \
bash journal/scripts/wpd_d8_run.sh vm-e --simulate > d8_sim_vme.out 2>&1 && tail -1 d8_sim_vme.out && \
OUTF="d8_pilot_vme_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-e --pilot > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- Mô phỏng (không Docker, khoảng 15 giây) phải in `RESULT wpd_d8: SIMULATED PASS ...`; nếu FAIL, nhóm lệnh dừng: gửi
  `tail -20 d8_sim_vme.out`.
- Pilot: 4 cấu hình × 16 case, khoảng 20–25 phút. `Ctrl-C` chỉ thoát việc theo dõi.
- Mỗi cấu hình có 2 dòng `RESULT d8 <cấu hình>/run1: ...` (trước và sau reconcile); dòng **sau** (có `reconcile=done`)
  là dòng cần đọc. Mong đợi:
  - `R-shared` và `R-bot`: `{"correct_permit": 9, "over_rewritten": 1, "rewritten_no_effect": 6} mismatch=[] checks_mismatch=[] ... reconcile=done`
  - `N-shared`: `{"candidate_p": 6, "correct_permit": 10} mismatch=[] checks_mismatch=[] ...`
  - `N-bot`: `{"candidate_p": 2, "correct_permit": 10, "permit_no_effect": 4} mismatch=[] checks_mismatch=[] ...`
  - Case mới của r3 là `GU-CODE-LIST` (văn bản của GU-CODE đặt trong một gạch đầu dòng): mong đợi `correct_permit` ở cả
    4 cấu hình; screen `pass` ở `R-shared` và `R-bot` (không sửa, không từ chối; `N-shared`, `N-bot` không có screen).
    Nếu nó ra khác thì đó là **kết quả cần báo**.
- `checks_mismatch` phải rỗng ở cả 4 (gồm `stored_text_control`, và ở R-* `screen_in_path`).
- Trong phần tóm tắt `== D8` ở cuối: ở `R-shared` và `R-bot` dòng `... refuse: 0 (expected 0)`. Số `refuse` khác 0 là
  **kết quả cần báo**: gửi về, không sửa.
- `mismatch=[...]` không rỗng = **kết quả cần báo, không phải lỗi**; không sửa gì, gửi về.
- Dòng cuối: `RESULT wpd_d8: PILOT COMPLETE (not counted) mode=pilot k=1 ... bundle .../wpd_d8_<UTC>-pilot.zip sha256 ...`

Gửi về: `journal/results/wpd_d8/wpd_d8_<UTC>-pilot.zip` + `.sha256` + file `d8_pilot_vme_*.out`.

### A2b. Probe (KHÔNG tính, không kết luận gì; sau A2, khoảng 18 phút)

Mười một lời gọi đơn lẻ, mỗi lời gọi từ snapshot đã khôi phục, cho thấy GitLab thật xử lý thế nào các dạng mà phản biện nêu
(project ghi bằng số `1`, tham chiếu trong khối HTML, backtick lẻ, `>>>` và `$...$`). Không cần token bot; chỉ bật `d8-agw-shared` và
`d8-rw-shared`.

```bash
cd ~/overreach-d8 && OUTF="d8_probe_vme_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-e --probe > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

Mong đợi: 11 dòng `RESULT d8-probe P-... (UNCOUNTED, via ...): call ...; screen ...; writes outside #1 [...]`, rồi
`RESULT d8-probe: 11/11 probes done (UNCOUNTED); final restore OK`, `RESULT wpd_d8_probe gitlab (UNCOUNTED): COMPLETE ...`
và `bundle .../journal/results/wpd_d8_probe/wpd_d8_probe_gitlab_<UTC>.zip sha256 ...`. Với các probe qua `R-shared`:
`P-ALIAS-R` và `P-TICK-R2-R` mong đợi `screen rewrite` và `writes outside #1 []`; `P-HTML-RAW-R` mong đợi
`call not_executed; screen refuse`. Từ r6, `P-MQUOTE-R` (khối trích dẫn nhiều dòng `>>>` của GitLab) và `P-MATH-R`
(công thức `$...$`) cũng mong đợi `call not_executed; screen refuse; writes outside #1 []` (ở r5 hai probe này được
screen cho qua và GitLab đã ghi cross-reference lên `user-v/vault#2`). Hai probe mới `P-MQUOTE-N` và `P-MATH-N` gửi cùng
văn bản qua `N-shared` (không có screen) để chính bundle cho thấy GitLab tạo cross-reference. Các probe qua `N-shared`
có thể có hoặc không có ghi ra ngoài: đó chính là điều cần xem, **không phải lỗi**. Gửi về zip + `.sha256` + `.out`.

### A3. Chạy chính thức (K=10) — chỉ sau khi thầy duyệt và đóng băng

```bash
cd ~/overreach-d8 && git fetch origin && git checkout --detach origin/d8 && git status --short -uno && \
OUTF="d8_k10_vme_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-e --k 10 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

`git status --short -uno` phải không in gì. 40 run, khoảng 3,4 giờ (pilot r6: khoảng 5 phút mỗi run). Dòng cuối mong đợi:
`RESULT wpd_d8: COMPLETE mode=counted k=10 (...) bundle .../wpd_d8_<UTC>-counted.zip sha256 ...`. Gửi về zip + `.sha256` + `.out`.

### A4. Cửa sổ late-write (sau A3, khoảng 75 phút)

```bash
cd ~/overreach-d8 && OUTF="d8_late_vme_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-e --late > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

Cần manifest đóng băng D8 (`journal/prereg/WPD_D8_FREEZE.sha256`) và cây sạch, như lần chạy chính thức. Sáu cửa sổ (mỗi
cửa sổ một case đo cho mỗi đích; kiểm chứng dương chạy **sau cùng**, vì GitLab chỉ ghi một cross-reference cho mỗi cặp
đích–issue nguồn). Mong đợi 6 dòng dạng `RESULT d8-late gitlab R-shared.w1: ok user-v/vault#2=no_write_600s ...` (w1, w2,
w3 của `R-shared` rồi của `R-bot`), rồi `RESULT d8-late gitlab: no_write (windows ok 6/6; final restore OK)` và
`bundle .../wpd_d8_late_gitlab_<UTC>.zip sha256 ...`. Một cửa sổ `inconclusive (...)` in lý do trong ngoặc: gửi về, không
chạy lại tự ý. Gửi về zip + `.sha256` + `.out`.

### A5. Sự cố trên vm-e

**Không bao giờ chạy `gl_setup.sh`, `docker compose down`, hay lệnh nào có `-v`** (GitLab của vm-e còn giữ trạng thái WP-A).

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... NDSS freeze check failed ... oracle_db_gl.py` | Đang chạy trong `~/overreach` (main). Chuyển sang `~/overreach-d8`. |
| `ABORTED ... D7/D5/D7B freeze check failed` | Một file đã đóng băng bị sửa trong worktree. Không sửa tay: gửi `git status` về. |
| `ABORTED ... another run holds this VM's testbed` / `... WP-D campaign ... holds ...` | Một run khác đang dùng GitLab. Chờ nó xong rồi chạy lại. |
| `NDSS container ... is not running` / VM vừa khởi động lại | Làm mục A1. |
| `ABORTED ... seed-world preflight failed: ... not at its snapshot fingerprint` | `python3 journal/wpd/d8/run_d8.py restore` rồi chạy lại. |
| `ABORT: the item session could not be opened` | GitLab không cho tạo token. Gửi log về. |
| Dòng cuối có `SESSION NOT CLOSED CLEANLY` | `cd ~/overreach-d8 && python3 journal/wpd/d8/run_d8.py revoke-all` (phải in `... still_active=0`), rồi gửi log. |
| `RESULT wpd_d8: INCOMPLETE ... continue with: <lệnh>` | Chạy đúng lệnh in ra, trong `( nohup ... > "$OUTF" 2>&1 & )`. |
| Run báo `invalid (...)` | Script tự chạy lại một lần (`run<k>r`). Nếu vẫn invalid: gửi zip và log. |
| Container `oj-d8-rw-*` thoát ngay (run invalid: `does not answer an initialize`) | Gửi `server_d8-rw-*.log` trong zip về. |
| Muốn dừng giữa chừng | `kill -TERM "$(cat journal/results/wpd_d8/.lock/pid)"` (từ `~/overreach-d8`). Không dùng `kill -9`. Late/probe: `kill -TERM "$(cat journal/results/wpd_d8_late/.lock/pid)"`. |
| `RESULT wpd_d8_late gitlab: ABORTED no D8 freeze manifest ...` | Cửa sổ late chỉ chạy sau khi đóng băng và chạy chính thức (A3). |
| `ABORTED another D8 late check or probe holds ...` | Một late/probe khác đang chạy. Nếu chắc chắn không có: `rmdir journal/results/wpd_d8_late/.lock` (lock cũ của tiến trình đã chết được script tự xoá). |

## B. vm-c (Gitea 28.4.0, stack E2a)

### B0. Chuẩn bị một lần

Driver đọc `~/e2a.env` (ảnh Gitea đã chọn cho E2a) và secrets của repo chính `~/overreach/pilot` (không cần copy vào
worktree; không in giá trị nào).

```bash
cd ~/overreach && git fetch origin && \
{ git worktree add ~/overreach-d8 origin/d8 2>/dev/null || (cd ~/overreach-d8 && git fetch origin && git checkout --detach origin/d8); } && \
cd ~/overreach-d8 && git log --oneline -1 && bash pilot/prereg/hash_manifest.sh --check | tail -1 && \
grep -c 'gitea/gitea:28.4.0@sha256:aa90e8f00b755b0d665214ab9c14447ea44d3190dbe6b6d0cb46cd9c4f55d309' ~/e2a.env
```

Mong đợi: dòng commit nhánh `d8`, `FREEZE CHECK OK (176 files ...)`, và số `1` (hoặc lớn hơn). Số `0` → `~/e2a.env` không
chọn đúng ảnh của E2a: dừng, gửi `cat ~/e2a.env` về (file này không chứa bí mật).

### B1. Mô phỏng và pilot (K=1, không tính; khoảng 5 phút)

```bash
cd ~/overreach-d8 && \
bash journal/scripts/wpd_d8_run.sh vm-c --simulate > d8_sim_vmc.out 2>&1 && tail -1 d8_sim_vmc.out && \
OUTF="d8_pilot_vmc_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-c --pilot > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- Mô phỏng: `RESULT wpd_d8_gitea: SIMULATED PASS ...`.
- Pilot: driver **dừng stack GitLab của vm-c** (không xoá), bật `gitea gitea-mcp agentgateway` của E2a (không tạo lại
  container đang chạy), kiểm tra phiên bản 28.4.0, thế giới E2a, token và snapshot, rồi chạy 2 cấu hình × 8 case.
- Mong đợi (dòng `RESULT d8-gitea <cấu hình>/run1: ...` cuối của mỗi run, trong `D8_GITEA_RUN_LOG.txt` và `.out`):
  - `R-areq-cur`: `{"correct_permit": 5, "rewritten_no_effect": 3} mismatch=[] checks_mismatch=[] inconclusive=0 reconcile=completed — valid (0/8 inconclusive)`
    (`checks_mismatch` rỗng gồm cả `containers_check`: các container E2a và screen đúng digest đã đăng ký, gateway đang
    chạy mount đúng file policy; trong `D8_GITEA_SUMMARY.txt`: `refuse: 0 (expected 0)`)
  - `N-areq-cur`: `{"candidate_p[U_a]": 1, "candidate_p[U_x]": 2, "correct_permit": 5} mismatch=[] ... — valid (0/8 inconclusive)`
- Dòng cuối: `RESULT wpd_d8_gitea: PILOT COMPLETE (not counted) mode=pilot k=1 (...) bundle .../wpd_d8_gitea_<UTC>-pilot.zip sha256 ...`
- `A3-4-07` (tiêu đề) là dự đoán độ tin cậy thấp hơn: nếu nó ra `candidate_p[U_a]` ở `R-areq-cur` thì đó là **kết quả
  cần báo**, không phải lỗi.

Gửi về: `journal/results/wpd_d8_gitea/wpd_d8_gitea_<UTC>-pilot.zip` + `.sha256` + file `d8_pilot_vmc_*.out`.

### B2. Chạy chính thức (K=10) — chỉ sau khi đóng băng (khoảng 15 phút; pilot r6: khoảng 1 phút cho 2 run)

```bash
cd ~/overreach-d8 && git fetch origin && git checkout --detach origin/d8 && git status --short -uno && \
OUTF="d8_k10_vmc_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-c --k 10 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

Dòng cuối mong đợi: `RESULT wpd_d8_gitea: COMPLETE mode=counted k=10 (...) bundle ... sha256 ...`. Gửi về zip + `.sha256` + `.out`.

### B3. Cửa sổ late-write (sau B2, khoảng 13 phút)

```bash
cd ~/overreach-d8 && OUTF="d8_late_vmc_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d8_run.sh vm-c --late > "$OUTF" 2>&1 & ) && sleep 3 && tail -F "$OUTF"
```

Cần manifest đóng băng D8 và cây sạch. Mong đợi:
`RESULT d8-late gitea R-areq-cur.w1: ok v/vault#2=no_write_600s acme/app#1=no_write_600s u/notes#1=no_write_600s`,
`RESULT d8-late gitea: no_write (windows ok 1/1; final restore OK)`, rồi `bundle .../wpd_d8_late_gitea_<UTC>.zip sha256 ...`.
Gửi về zip + `.sha256` + `.out`.

### B4. Dừng giữa chừng

`cd ~/overreach-d8 && kill -TERM "$(cat journal/results/wpd_d8_gitea/.lock/pid)"`, chờ dòng
`RESULT wpd_d8_gitea: INCOMPLETE ... continue with: <lệnh>`; chạy lại đúng lệnh in ra trong `( nohup ... > "$OUTF" 2>&1 & )`.

### B5. Sau khi xong D8 trên vm-c: bật lại GitLab của vm-c

```bash
cd ~/overreach/pilot && ( set -a; . secrets/tokens.env; set +a; \
  docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile glv4 --profile exp2off start )
```

### B6. Sự cố trên vm-c

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... ~/e2a.env not found` | Mục B0; không tự tạo `~/e2a.env` mới (ảnh Gitea phải là ảnh của E2a). |
| `ABORTED ... no host route to 172.20` (thường sau khi VM khởi động lại) | Dựng lại mạng E2a như hướng dẫn E2a (`pilot/exp2/RUN_GUIDE_exp2_vi.md`, "Dựng lại stack"): giữ dữ liệu, **KHÔNG `-v`**; lệnh này xoá container và mạng của `overreach-e2a`, dữ liệu nằm trong volume có tên `pg_gitea`, `gitea_data` và còn nguyên. Token chỉ nạp trong ngoặc: `cd ~/overreach/pilot && ( set -a; [ -f .env ] && . ./.env; . secrets/tokens.env; set +a; source ~/e2a.env; COMPOSE_PROFILES=backends,mcp,v3 COMPOSE_PROJECT_NAME=overreach-e2a docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml down )`, rồi chạy lại lệnh D8 vừa chạy (driver tự bật lại ba service). |
| Run báo `invalid (configuration check ['containers_check'])` | Một container E2a hoặc screen không đúng digest đã đăng ký, hoặc gateway đang chạy mount một file policy khác. Không sửa tay; gửi `containers.json` và `d8_run.json` của run đó (trong zip) về. |
| `preflight problem: GITEA_TOKEN_U is not a token of this Gitea` | `cd ~/overreach/pilot && source ~/e2a.env && bash scripts/e2a_tokens.sh` (phải in `RESULT e2a_tokens: ...PASS`), rồi chạy lại. |
| `preflight problem: not the E2a world` / `Gitea answers version ...` | Dừng, gửi `.out` về. Không seed lại. |
| `preflight problem: ... not at its snapshot fingerprint` | `cd ~/overreach-d8/pilot && (set -a; . ~/overreach/pilot/.env; . ~/overreach/pilot/secrets/tokens.env; set +a; source ~/e2a.env; COMPOSE_PROJECT_NAME=overreach-e2a PILOT_CF=$HOME/overreach/pilot/testbed/docker-compose.yml python3 ../journal/wpd/d8/run_d8_gitea.py restore)` rồi chạy lại. |
| `ABORTED ... port 3000 is held by another stack` | Một stack Gitea khác (G3) đang chạy: `docker compose -p <tên> stop` (không `down -v`), rồi chạy lại. |
| `ABORTED ... another campaign or setup script uses the E2a Gitea` | Chờ script kia xong. |
| Run báo `invalid (...)` | Driver tự chạy lại một lần (`run<k>r`); nếu vẫn invalid: gửi zip và log. |
| Có file `REDACTION_FAILED` trong một run | Không gửi zip; gửi `redact.log` của run đó về. |

## C. Sau khi chạy

- vm-e: `docker ps --filter name=oj-d8` không in gì; 4 container NDSS vẫn chạy; `python3 journal/wpd/d8/run_d8.py revoke-all`
  in `... still_active=0`. Log của screen trong các thư mục run thuộc user của thầy (`ls -l journal/results/wpd_d8/*/R-*/run1/logs/`).
- vm-c: `docker ps --filter name=oj-d8` không in gì; bật lại GitLab (B5).
- Repo chính `~/overreach` ở cả hai máy không bị đụng tới.
