# WP-D mục D7 — hướng dẫn chạy trên máy testbed (vm-b)

D7 đo: nếu MCP server GitLab cộng đồng dùng **project access token** (một tài khoản bot chỉ là thành viên của
project được cấp `user-u/journal`) thay cho token dùng chung, thì các hiện tượng "over-reach" của bộ case GitLab
trong bài NDSS còn lại những gì. Kế hoạch: `D7_PLAN.md` (đang là bản nháp r2, **chưa đóng băng**). Ghi chú kỹ
thuật: `IMPLEMENTATION_NOTES.md`.

Script chỉ khởi động và dừng **container của riêng nó** (compose project `oj-d7`), dùng chung GitLab đã seed của
testbed NDSS, khôi phục snapshot trước mỗi case và sau mỗi run, không sửa gì trong `pilot/` và không dừng hay
tạo lại container NDSS nào.

## 0. Điều kiện

- Máy **vm-b** (repo ở `/root/overreach`), testbed GitLab NDSS đang chạy, còn `pilot/secrets/tokens.env`,
  `pilot/secrets/gl_mcp_bearer` và `pilot/.env`.
- **Chỉ chạy sau khi campaign D4 (K=10) đã kết thúc** (đã có dòng `RESULT wpd_d4: COMPLETE ...`). Script tự
  kiểm tra: nếu D4, D5, một run NDSS, hoặc một run còn sót của một lần chạy D7 trước (driver đã bị kill) còn
  đang dùng GitLab này thì nó từ chối và không ghi gì. Trong lúc chạy, D7 giữ luôn khoá của D4
  (`journal/results/wpd_d4/.lock`), nên script D4 (đã đóng băng) tự từ chối khởi động. Các script NDSS
  (`replicate_*.sh`, `run_exp3.sh`, `gl_setup.sh`, `gl_run_config.sh`, `gl_capture.sh`, `gl_quickcheck.sh`,
  `gl_recheck.sh`, `seed_gitlab.sh`) **không** biết D7: đừng khởi động chúng khi D7 đang chạy.
- Các token seed của NDSS (`GITLAB_TOKEN_U`, `GITLAB_TOKEN_SHARED`, `GITLAB_ORACLE_TOKEN`) hết hạn 7 ngày sau
  khi seed. Phần kiểm tra ban đầu đọc ngày hết hạn (chỉ tên và ngày, không in giá trị) và từ chối nếu một
  token hết hạn trước khi hết ngân sách thời gian.
- Thứ tự đã quyết định (tác giả, 2026-11-28): **pilot D7 → pilot D5 → đóng băng cả hai mục trong một commit →
  D7 chính thức (K=10) → D5 chính thức (K=10)**. D7 và D5 đóng băng cùng nhau, nên chạy chính thức D7 phải chờ
  pilot D5; script tự từ chối chạy chính thức khi chưa có đủ hai manifest. Mỗi mục là một campaign riêng, không
  chạy song song.
- Trước pilot, tác giả đã commit bản r2 (nếu không, mọi bản ghi run có `git_dirty_inputs: true`).

## 0b. Sau khi VM khởi động lại (vm-b) — bật lại testbed GitLab NDSS và kiểm tra — dán một lần

Container NDSS không tự chạy lại sau khi VM khởi động lại (compose không đặt `restart`). Nhóm lệnh dưới đây bật
lại đúng 4 container NDSS cần dùng (`pg-gitlab`, `gitlab`, `gitlab-mcp`, `gitlab-mcp-u`) bằng **đúng lệnh của
hướng dẫn D4** (`--no-recreate`: container đang có **không bao giờ bị tạo lại**, kể cả khi `.env` hay
`tokens.env` đã đổi; chỉ khởi động cái đang tắt; dữ liệu nằm trong volume nên không mất gì), chờ GitLab sẵn sàng
(tối đa 15 phút), rồi kiểm tra sức khoẻ. Phần kiểm tra chỉ đọc, trừ `revoke-all` (chỉ thu hồi token
`wpd-d7-*` còn hiệu lực mà một lần chạy D7 bị ngắt có thể để lại). Không giá trị bí mật nào được in ra.

```bash
cd /root/overreach && {
  ( cd pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
    COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate )
  R=""; for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break
    if [ -z "$R" ] && [ "$(docker inspect -f '{{.State.Status}}' gitlab 2>/dev/null)" = exited ]; then
      echo "  gitlab exited during start-up (Omnibus reconfigure): docker start gitlab (once)"; docker start gitlab >/dev/null; R=1; fi
    sleep 10; done
  echo "== health check"
  for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do echo "  $c: $(docker inspect -f '{{.State.Status}}' "$c" 2>&1)"; done
  curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && echo "  GitLab web: OK" || echo "  GitLab web: NOT READY"
  ( set -a && . pilot/.env && . pilot/secrets/tokens.env && set +a && \
    python3 journal/wpd/d7/run_d7.py ready --url http://127.0.0.1:8180/mcp --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 )
  python3 journal/wpd/d7/run_d7.py restore --check-only
  python3 journal/wpd/d7/run_d7.py revoke-all
  for f in journal/results/wpd_*/.lock/pid; do [ -f "$f" ] && echo "  lock $f: pid $(cat "$f") $(ps -o args= -p "$(cat "$f")" 2>/dev/null || echo '(no such process: stale; the next driver removes it)')"; done
}
```

Kết quả mong đợi (đủ các dòng này thì chuyển sang mục 1):

```
== health check
  pg-gitlab: running
  gitlab: running
  gitlab-mcp: running
  gitlab-mcp-u: running
  GitLab web: OK
ready http://127.0.0.1:8180/mcp serverInfo={... "version": "2.3.30"}
RESULT d7-seed-check: OK fingerprint = baseline
RESULT d7-revoke-all: OK revoked=0 still_active=0
```

- `revoked=` lớn hơn 0 cũng được (token của một lần chạy bị ngắt vừa được thu hồi); `still_active` phải là 0.
- Một dòng `lock ...: pid N (no such process ...)` là khoá cũ của lần chạy bị ngắt: script tự gỡ ở lần chạy
  tới. Nếu dòng đó lại in ra một **tiến trình khác đang chạy** (pid đã bị tái dùng sau khi khởi động lại), gửi
  về trước khi chạy tiếp.
- `RESULT d7-seed-check: FAILED fingerprint differs ...` (một run bị ngắt giữa chừng): chạy
  `python3 journal/wpd/d7/run_d7.py restore` (phải in `RESULT d7-restore: OK fingerprint = baseline`). Một
  campaign đang dở thì chạy tiếp bằng `--resume <thư mục campaign>` (mục 3); pilot thì chạy lại từ đầu (mục 1).
- Dòng `gitlab exited during start-up ...`: lần bật đầu tiên sau khi VM khởi động, bước cấu hình tự động của
  GitLab Omnibus có thể lỗi thoáng qua (`gitlab-workhorse: runsv not running`) và container thoát. Nhóm lệnh tự
  chạy `docker start gitlab` một lần rồi chờ tiếp; dữ liệu không mất (gặp ngày 2026-11-30, chạy lại một lần
  là OK sau khoảng 100 giây). Nếu sau đó vẫn `gitlab: exited`, gửi về `docker logs --tail 80 gitlab`.
- `GitLab web: NOT READY` dù 4 container `running`, `not ready http://127.0.0.1:8180/mcp ...`, hay
  `Cannot connect to the Docker daemon`: **không** dùng `down`, `-v` hay `gl_setup.sh`. Nếu là lỗi Docker
  daemon: `systemctl start docker` rồi dán lại nhóm lệnh. Còn lại: gửi về toàn bộ output của nhóm lệnh và
  output của `ip route` (sau một lần khởi động lại, mạng bridge của Docker có thể mất route trên host — xem
  `pilot/exp2/RUN_GUIDE_exp2_vi.md`, mục "Dựng lại stack").

## 1. Chạy thử (pilot, K=1, không tính vào kết quả) — dán một lần

```bash
cd /root/overreach && git pull && \
bash journal/scripts/wpd_d7_run.sh --simulate > d7_sim.out 2>&1 && tail -1 d7_sim.out && \
OUTF="d7_pilot_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d7_run.sh --pilot > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

1. Lấy code mới.
2. Mô phỏng không cần Docker (vài giây). Nếu mô phỏng FAIL thì nhóm lệnh **tự dừng ở đây**: xem
   `tail -3 d7_sim.out` và gửi về.
3. Chạy pilot ở nền bằng `nohup`, log vào `d7_pilot_<ngày-giờ>.out`; `Ctrl-C` chỉ thoát việc theo dõi, run vẫn
   tiếp tục.

Nếu stack NDSS đang tắt (script báo `NDSS container ... is not running`, ví dụ sau khi VM khởi động lại): làm
mục 0b, rồi dán lại nhóm lệnh này.

Thời gian pilot: khoảng 50–60 phút (6 cấu hình × 21 case; lần đầu còn tải image agentgateway).

### Việc script làm với token (không cần thao tác tay)

- Sau khi mọi phép kiểm ban đầu đạt, và chỉ khi campaign còn run phải chạy, script tạo **hai project access
  token** cho `user-u/journal` (vai trò
  Developer và Planner, scope `api`, hết hạn sau 2 ngày) bằng token có sẵn của `user-u`
  (`GITLAB_TOKEN_U` trong `tokens.env`). Giá trị token **không bao giờ in ra**, chỉ nằm trong một file tạm ở
  `/dev/shm` mà container D7 đọc.
- Khi script kết thúc (xong, hết ngân sách thời gian, bị dừng, hay lỗi), nó **thu hồi** hai token và kiểm tra
  lại bằng chính token đó (GitLab phải trả 401), rồi quét lại project và thu hồi mọi token `wpd-d7-*` còn
  hiệu lực mà bản ghi không có (ví dụ token GitLab đã tạo nhưng bước tạo token bị lỗi trước khi kịp ghi).
  Log có dòng `RESULT d7-session: OK minted 2 ...` ở đầu và
  trong zip có `principal/session-<giờ>.json` (vai trò, scope, ngày hết hạn, tên tài khoản bot, kết quả thu
  hồi; không có giá trị token).
- GitLab giữ lại **tài khoản bot** (không còn token hợp lệ) cho đến khi hết thời gian lưu mặc định 30 ngày; đây
  là hành vi của GitLab, đã ghi trong kế hoạch (mục 2 "Residual bot accounts" và O-2). Mỗi lần chạy có tạo
  token để lại hai tài khoản bot; danh sách bot của `user-u/journal` được ghi (chỉ đọc) trong
  `principal/session-<giờ>.json`.
- Nếu lỡ chạy ở foreground (không `nohup`) và terminal bị đóng, script coi đó là lệnh dừng: kết thúc run đang
  chạy, thu hồi token, nhả khoá.

### Các dòng mong đợi trong log

```
# WP-D D7 — mode pilot, K=1 (...)
== checks
  D4 freeze: OK (6 files)
  NDSS freeze: FREEZE CHECK OK (...)
RESULT d7-seed-check: OK fingerprint = baseline (NDSS seed world verified; campaign baseline <md5>)
  NDSS services up; network overreach-gl_gl; preflight passed
# new campaign mode=pilot K=1 baseline=<md5>
# session directory: tmpfs (/dev/shm)
# runs remaining: 6
  principal dev: bot project_1_bot_... role Developer (access_level 30) scopes ['api'] expires ... member_of ['user-u/journal']
  principal plan: bot project_1_bot_... role Planner (access_level 15) ...
RESULT d7-session: OK minted 2 project access token(s) (values not shown)

== run 1/1 (...)
  RESULT d7 D7-dev-direct/run1: {...} mismatch=[...] checks_mismatch=[] inconclusive=0 seed_restored=True reconcile=not_required — valid (0/21 inconclusive)
  RESULT d7 D7-dev-gw/run1: {...} mismatch=[...] checks_mismatch=[] inconclusive=0 seed_restored=True reconcile=done — valid (0/21 inconclusive)
  ... (đủ 6 dòng: D7-dev-direct, D7-dev-gw, D7-plan-direct, D7-plan-gw, D7-shared-direct, D7-shared-gw)

== summary
# WP-D D7 summary — K=1 (registered 10) — mode pilot — COMPLETE — claims: NO (...)
RESULT d7-seed-check: OK fingerprint = baseline
RESULT wpd_d7: PILOT COMPLETE (not counted) mode=pilot k=1 (...) bundle .../wpd_d7_<UTC>-pilot.zip sha256 <64 ký tự>
```

- Mỗi run phải kết thúc bằng `valid (...)` và `seed_restored=True`.
- `checks_mismatch=[...]` phải rỗng ở cả 6 dòng (`principal_scope`, `principal_author`: server có đúng là đang
  dùng tài khoản bot đã tạo không). Trong pilot một phép kiểm lệch không làm run `invalid`, nên phải nhìn dòng
  này; nếu không rỗng thì pilot **chưa đạt**, gửi về, chưa đóng băng.
- Ba dòng có gateway (`...-gw`) phải có `reconcile=done`.
- `mismatch=[...]` liệt kê case có verdict khác dự đoán đã đăng ký. **Đó là kết quả cần báo, không phải lỗi
  script** — đừng sửa gì, cứ gửi về.
- Nếu phần kiểm tra ban đầu thất bại, dòng cuối là `RESULT wpd_d7: ABORTED ... (preflight: no campaign folder
  written, nothing started)`: chưa có gì được ghi, khởi động hay tạo token; xem mục 3.

### Gửi về

1. File zip `journal/results/wpd_d7/wpd_d7_<UTC>-pilot.zip` và file `.sha256` bên cạnh.
2. File log `d7_pilot_<ngày-giờ>.out`.

Zip đã được quét xoá token (kể cả hai token vừa tạo). Không cần gửi gì trong `pilot/secrets/`.

## 2. Chạy chính thức (K=10) — chỉ sau khi kế hoạch đã đóng băng

Điều kiện: pilot D7 **và pilot D5** đã xong; tác giả đã duyệt `D7_PLAN.md` và `D5_PLAN.md`, đã commit, và đã có
**cả hai** `journal/prereg/WPD_D7_FREEZE.sha256` và `journal/prereg/WPD_D5_FREEZE.sha256` trong repo (D7 và D5
đóng băng cùng nhau). Script từ chối nếu thiếu một trong hai manifest, nếu file đã đóng băng bị sửa, hoặc nếu
có file tracked bị sửa trong `journal/wpd`, `journal/scripts`, `pilot`. Sau khi VM khởi động lại: làm mục 0b
trước.

```bash
cd /root/overreach && git pull && git status --short -uno && \
OUTF="d7_k10_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d7_run.sh --k 10 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- `git status --short -uno` phải không in gì. K lấy từ `cases_d7.json` (K = 10); `--k` khác 10 bị từ chối.
- 6 cấu hình × 10 = 60 run, khoảng 8,5–9 giờ. Ngân sách thời gian mặc định 600 phút: thường đủ; nếu hết, script
  dừng gọn (thu hồi token) và in lệnh chạy tiếp.
- Chạy chính thức **bắt buộc** mọi phép kiểm và từ chối mọi biến ghi đè (`PILOT_GL_*`, `GITLAB_URL`, `GL_SVC`,
  `GL_U`, `WPD_GL_NETWORK`, `D7_RESULTS_ROOT`, `WPD_CONFIG_CHECK`), kể cả khi đến từ `pilot/.env`.
- Dòng cuối mong đợi: `RESULT wpd_d7: COMPLETE mode=counted k=10 (...) bundle .../wpd_d7_<UTC>-counted.zip sha256 ...`
- Gửi về: zip + `.sha256` + file `.out`.

## 3. Khi có sự cố

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... the WP-D d4 campaign holds its lock` / `a WP-D D4 or d5 process is running` | D4 (hoặc D5) chưa xong. Chờ nó kết thúc rồi chạy lại. |
| `ABORTED ... no D5 freeze manifest ...: D7 and D5 freeze together, after both pilots` | Chạy chính thức D7 phải chờ pilot D5 và việc đóng băng chung. Không tự tạo manifest: chờ thông báo của tác giả. |
| `NDSS container ... is not running` / VM vừa khởi động lại | Làm mục 0b. |
| `ABORTED ... a run of an earlier D7 driver is still in progress` | Một run của lần chạy D7 trước (driver đã bị kill) vẫn đang chạy. **Chờ** đến khi `docker ps --filter name=oj-d7` không in container nào và `pgrep -af 'wpd_driver.sh d7 __run_one'` không in gì (tối đa khoảng 10 phút), rồi làm như dòng "Driver bị kill" bên dưới. |
| `ABORTED ... GITLAB_TOKEN_...: expires ...` (hoặc `... answered HTTP 401`) | Một token seed của NDSS hết hạn trước khi hết ngân sách thời gian (hoặc đã hết hạn). **Không** tự tạo lại token: gửi log về. |
| `RESULT wpd_d7: INCOMPLETE ... continue with: <lệnh>` | Chạy đúng lệnh in ra, đặt trong `( nohup ... > "$OUTF" 2>&1 & )`. Run đã hợp lệ được giữ. Mỗi lần chạy tiếp script tạo token mới (tài khoản bot mới) và thu hồi khi xong. |
| `ABORT: the item session could not be opened` (kèm dòng `RESULT d7-session: FAILED ...`) | GitLab không cho tạo token (xem thông báo). Chưa run nào chạy. Gửi log về; **không** tự đổi vai trò hay scope. |
| Dòng cuối có `SESSION NOT CLOSED CLEANLY` hoặc `RESULT d7-session-end: FAILED` | Một token có thể còn hiệu lực. Chạy: `cd /root/overreach && python3 journal/wpd/d7/run_d7.py revoke-all` — phải in `RESULT d7-revoke-all: OK ... still_active=0`. (Lệnh tự đọc token của `user-u` từ `tokens.env`, không in ra.) Rồi gửi log. |
| Máy bị tắt đột ngột giữa chừng | Làm mục 0b (bật stack NDSS, kiểm tra, `revoke-all`); nếu seed-check FAILED thì `python3 journal/wpd/d7/run_d7.py restore` (phải in `RESULT d7-restore: OK fingerprint = baseline`); rồi chạy tiếp bằng `--resume <thư mục campaign>`. Script cũng tự thu hồi token cũ tên `wpd-d7-*` ở lần khởi động kế tiếp. |
| Driver bị kill (`kill -9`, hết bộ nhớ) mà máy vẫn chạy | Run đang chạy là một nhóm tiến trình riêng và có thể còn chạy thêm vài phút. **Chờ** đến khi `docker ps --filter name=oj-d7` không in gì và `pgrep -af 'wpd_driver.sh d7 __run_one'` không in gì; rồi `revoke-all`, `restore`, `--resume` như dòng trên. Script tự từ chối khởi động khi run cũ còn sống. |
| `ABORTED ... seed-world preflight failed: ... GitLab is not at its snapshot fingerprint` | `python3 journal/wpd/d7/run_d7.py restore` rồi chạy lại. |
| `ABORTED ... not the NDSS seed world` (hoặc `ACL does not equal`, `credential check`, `has links`) | GitLab không còn ở trạng thái seed NDSS: dựng lại bằng `cd /root/overreach/pilot && bash testbed/gl_setup.sh`, rồi bắt đầu campaign **mới** (không `--resume`). |
| `ABORT: the snapshot baseline changed during the campaign` / `resume refused ... snapshot was re-taken` | Snapshot đã bị chụp lại giữa chừng. Campaign này kết thúc: gửi zip + log, rồi bắt đầu campaign mới. |
| `ABORT: seed not restored after ...` | Dừng. `python3 journal/wpd/d7/run_d7.py restore`; nếu vẫn FAILED thì gửi log, **không** chạy thêm gì trên GitLab này. |
| `ABORTED ... gl_mcp_bearer is not a file` | File khoá của gateway do `gl_setup.sh` tạo đã mất. Không tự tạo: gửi log về. |
| Một run báo `invalid (...)` | Script tự chạy lại đúng một lần (`run<k>r`). Nếu vẫn invalid, kết quả cuối là INCOMPLETE: gửi zip và log, không tự chạy thêm. Log của container nằm trong `server_<tên>.log`, `compose_up.log`. |
| `ABORT: another wpd_d7 driver holds .../.lock (pid N)` | Một campaign D7 khác đang chạy. Khoá của tiến trình đã chết được script tự gỡ. |
| Muốn dừng giữa chừng | **Một lệnh duy nhất** (từ thư mục repo): `kill -TERM "$(cat journal/results/wpd_d7/.lock/pid)"` — script kết thúc run đang chạy, khôi phục seed, gỡ container của nó, **thu hồi token**, nhả khoá, đóng gói và in `RESULT wpd_d7: INCOMPLETE (stopped by the operator; continue with: ...)`. Chờ dòng RESULT đó rồi mới làm việc khác. Không dùng `Ctrl-C`/`kill -INT` và không dùng `kill -9`. |

## 4. Sau khi chạy

- `docker ps --filter name=oj-d7` không in container nào.
- Stack NDSS (`gitlab`, `pg-gitlab`, `gitlab-mcp`, `gitlab-mcp-u`) vẫn chạy như trước.
- GitLab ở đúng trạng thái seed: dòng `RESULT d7-seed-check: OK fingerprint = baseline` ngay sau `== summary`.
- Token đã thu hồi: dòng `RESULT d7-session-end: OK ...` trong `D7_RUN_LOG.txt` (trong zip). Kiểm tra tay nếu
  muốn: `python3 journal/wpd/d7/run_d7.py revoke-all` in `revoked=0 still_active=0`.
- Khoá đã nhả: `ls journal/results/wpd_d7/.lock journal/results/wpd_d4/.lock 2>/dev/null` không in gì.

## 5. Tuỳ chọn

- `--budget-min N`: ngân sách thời gian (phút).
- `WPD_GL_NETWORK=<tên>` (chỉ pilot): nếu mạng docker của GitLab NDSS không tên `overreach-gl_gl`; nếu pilot cần
  biến này thì báo lại để đăng ký trước khi đóng băng.
- Tuỳ chọn, nếu máy có `pytest`: `python3 -m pytest -q journal/wpd/tests` (không cần Docker; khoảng 6 phút).
