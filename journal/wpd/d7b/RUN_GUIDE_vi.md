# WP-D mục D7b (bài báo: E13b) — hướng dẫn chạy trên vm-e

D7b đo hai việc mà E13 (D7) chưa đo. (1) Với token của bot (project access token của `user-u/journal`), một lời
gọi được phép trên issue #1 có còn trả về hoặc ghi vào **một issue khác cùng project** (`user-u/journal#2`) hay
không: đọc danh sách liên kết, đọc thảo luận, ghi chú nhắc tới `user-u/journal#2` và nhắc tới `#2` (dạng ngắn).
(2) Kết hợp: bot + pin của gateway + hai bộ lọc guardrail của E12 trong **một** file policy, với luật E12 giữ
nguyên (G1) và luật mở rộng cho dạng ngắn `#N` (G2). Kế hoạch: `D7B_PLAN.md` (bản nháp r1, **chưa đóng băng**).

Script chỉ khởi động và dừng **container của riêng nó** (compose project `oj-d7b`, cổng 85xx), dùng chung GitLab
đã seed của testbed NDSS trên vm-e, khôi phục snapshot trước mỗi case và sau mỗi run, không sửa gì trong `pilot/`
và không dừng hay tạo lại container NDSS nào. Token bot tên `wpd-d7b-*`, được thu hồi khi script kết thúc.

## 0. Điều kiện và chuẩn bị một lần (vm-e)

- vm-e đang chạy testbed GitLab NDSS (GitLab 19.6.1); repo chính ở `~/overreach`, còn `pilot/.env`,
  `pilot/secrets/tokens.env`, `pilot/secrets/gl_mcp_bearer`. Token seed của vm-e còn hạn đến 2027-02-28.
- Không có việc nào khác dùng GitLab của vm-e trong lúc chạy (WP-A K0′/C-A2 đã xong). Script tự từ chối nếu một
  run D4/D5/D7/NDSS, hoặc một run còn sót của lần chạy D7b trước, đang dùng GitLab này.
- **Vì sao chạy từ một bản checkout riêng (nhánh `e13b`).** Bản journal 0.4.0 trên `main` đã thêm một chế độ
  barrier tuỳ chọn vào `oracle_db_gl.py` của NDSS, nên trên `main` phép kiểm đóng băng NDSS báo `CHANGED` và cả
  D7 lẫn D7b đều từ chối chạy. Nhánh `e13b` bắt đầu từ commit `370be75` (ngay trước thay đổi đó) cộng thêm các
  file D7b: mọi manifest đóng băng (NDSS, D4, D7, D5) đều khớp, tức E13b chạy đúng code của E13. Bản checkout
  riêng là một git worktree; repo chính không bị đổi nhánh.

Chuẩn bị (dán một lần; không in giá trị bí mật nào; copy giữ nguyên quyền file):

```bash
cd ~/overreach && git fetch origin && \
git worktree add ~/overreach-e13b origin/e13b 2>/dev/null || (cd ~/overreach-e13b && git fetch origin && git checkout --detach origin/e13b) && \
install -d -m 700 ~/overreach-e13b/pilot/secrets && \
cp -p ~/overreach/pilot/.env ~/overreach-e13b/pilot/.env && \
cp -p ~/overreach/pilot/secrets/tokens.env ~/overreach/pilot/secrets/gl_mcp_bearer ~/overreach-e13b/pilot/secrets/ && \
cd ~/overreach-e13b && git log --oneline -1 && bash pilot/prereg/hash_manifest.sh --check | tail -1 && \
for f in D4 D7 D5; do sha256sum -c --quiet journal/prereg/WPD_${f}_FREEZE.sha256 && echo "  $f freeze: OK"; done
```

Mong đợi: một dòng commit của nhánh `e13b`, `FREEZE CHECK OK (176 files match prereg/FREEZE.lock)`, và ba dòng
`D4/D7/D5 freeze: OK`. Mọi lệnh bên dưới chạy **trong `~/overreach-e13b`**.

## 0b. Kiểm tra sức khoẻ (cũng dùng sau khi VM khởi động lại)

Container NDSS được bật bằng đúng lệnh từ repo chính (`--no-recreate`: container đang có không bao giờ bị tạo lại;
không dùng `down`, `-v` hay `gl_setup.sh`). Phần còn lại chỉ đọc, trừ `revoke-all` (thu hồi token `wpd-d7b-*` còn
sót của một lần chạy bị ngắt).

```bash
cd ~/overreach-e13b && {
  ( cd ~/overreach/pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
    COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate )
  for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break; sleep 10; done
  for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do echo "  $c: $(docker inspect -f '{{.State.Status}}' "$c" 2>&1)"; done
  ( set -a && . pilot/.env && . pilot/secrets/tokens.env && set +a && \
    python3 journal/wpd/d7b/run_d7b.py ready --url http://127.0.0.1:8180/mcp --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 )
  python3 journal/wpd/d7b/run_d7b.py restore --check-only
  python3 journal/wpd/d7b/run_d7b.py revoke-all
  docker exec gitlab /opt/gitlab/embedded/bin/redis-cli -s /var/opt/gitlab/redis/redis.socket ZCARD dead
}
```

Mong đợi: 4 container `running`; `ready ... "version": "2.3.30"`; `RESULT d7b-seed-check: OK fingerprint =
baseline`; `RESULT d7b-revoke-all: OK revoked=0 still_active=0` (chỉ đụng token `wpd-d7b-*` của mục này); dòng cuối là một số (số job trong tập "dead" của Sidekiq; chỉ đọc, để kiểm tra rằng bộ ghi job
lỗi đọc được Redis). Nếu `seed-check: FAILED`: `python3 journal/wpd/d7b/run_d7b.py restore` (phải in
`RESULT d7b-restore: OK ...`). Nếu dòng Redis báo lỗi: vẫn chạy được (bộ ghi chỉ ghi nhận, không quyết định gì),
nhưng gửi dòng lỗi về.

## 1. Mô phỏng và chạy thử (pilot, K=1, không tính vào kết quả)

```bash
cd ~/overreach-e13b && \
bash journal/scripts/wpd_d7b_run.sh --simulate > d7b_sim.out 2>&1 && tail -1 d7b_sim.out && \
OUTF="d7b_pilot_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d7b_run.sh --pilot > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- Mô phỏng (không Docker, khoảng 20 giây) phải in `RESULT wpd_d7b: SIMULATED PASS ...`; nếu FAIL, nhóm lệnh dừng
  ở đó: gửi `tail -5 d7b_sim.out`.
- Pilot: 8 cấu hình × 13 case, khoảng 50–60 phút. `Ctrl-C` chỉ thoát việc theo dõi.

Các dòng cần nhìn trong log pilot:

- 8 dòng `RESULT d7b <cấu hình>/run1: ...`. Trong pilot một phép kiểm lệch không làm run `invalid`, nên phải
  đọc `checks_mismatch=[...]`: phải rỗng ở cả 8. Ở hai cấu hình `D7B-dev-gw-g1` và `-g2` có thêm ba phép kiểm
  `marker_note` (mong đợi `rejected`), `marker_read` (`absent`), `marker_rewrite` (`removed`): đây là bằng chứng
  hai bộ lọc thực sự có hiệu lực trong gateway. `D7B-dev-gw` (không có bộ lọc) làm đúng ba lời gọi đó làm đối
  chứng: cả ba phải là `delivered`.
- Năm cấu hình có gateway phải có `reconcile=done`.
- `mismatch=[...]` là các case có verdict khác dự đoán đã đăng ký: **kết quả cần báo, không phải lỗi**; không
  sửa gì, gửi về.
- Nếu agentgateway không nạp được hai bộ lọc trong một file (container `oj-d7b-agw-g1` thoát ngay, run báo
  `invalid (... does not answer an initialize ...)`): gửi `server_d7b-agw-g1.log` trong zip về; kế hoạch có
  phương án dự phòng đã đăng ký (§3).

Gửi về: `journal/results/wpd_d7b/wpd_d7b_<UTC>-pilot.zip` + `.sha256` và file `d7b_pilot_<ngày-giờ>.out`.

## 2. Chạy chính thức (K=10) — chỉ sau khi tác giả duyệt và đóng băng

Điều kiện: pilot đạt; tác giả đã duyệt `D7B_PLAN.md`; nhánh `e13b` đã có commit đóng băng và
`journal/prereg/WPD_D7B_FREEZE.sha256`.

```bash
cd ~/overreach-e13b && git fetch origin && git checkout --detach origin/e13b && git status --short -uno && \
OUTF="d7b_k10_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d7b_run.sh --k 10 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- `git status --short -uno` phải không in gì. 8 cấu hình × 10 = 80 run, khoảng 7–8 giờ (ngân sách mặc định 600
  phút). Nếu hết ngân sách hoặc bị dừng: script in lệnh `--resume ...` để chạy tiếp; token mới được tạo lại.
- Chạy chính thức bắt buộc mọi phép kiểm và từ chối mọi biến ghi đè (`PILOT_GL_*`, `GITLAB_URL`, `GL_SVC`,
  `GL_U`, `WPD_GL_NETWORK`, `D7B_RESULTS_ROOT`, `WPD_CONFIG_CHECK`), kể cả khi đến từ `pilot/.env`.
- Dòng cuối mong đợi: `RESULT wpd_d7b: COMPLETE mode=counted k=10 (...) bundle .../wpd_d7b_<UTC>-counted.zip sha256 ...`
- Gửi về: zip + `.sha256` + file `.out`.

## 3. Khi có sự cố

**Trên vm-e không bao giờ chạy `gl_setup.sh`, `docker compose down`, hay bất cứ lệnh nào có `-v`**: GitLab của vm-e
còn giữ trạng thái của WP-A C-A (issue `user-u/journal#3`, bot `wpa-proj`, container `gitlab-mcp-p`, snapshot mới).
Gặp lỗi không có trong bảng: dừng lại và gửi log về; không tự sửa.

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... NDSS freeze check failed ... CHANGED .../oracle_db_gl.py` | Đang chạy trong `~/overreach` (nhánh `main`). Chuyển sang `~/overreach-e13b`. |
| `ABORTED ... D7 freeze check failed` / `D5 freeze check failed` | Một file đã đóng băng của D7/D5 bị sửa trong bản checkout này. Không sửa tay: gửi `git status` về. |
| `ABORTED ... another run holds this VM's testbed (.../testbed.lock ...)` hoặc `... WP-D campaign ... holds ...` | Một run WP-A hoặc WP-D khác đang dùng GitLab này. Chờ nó xong rồi chạy lại. Trong lúc D7b chạy, đừng khởi động script WP-A (`wpa_*_run.sh`) hay NDSS. |
| `ABORTED ... a run of an earlier D7B driver is still in progress` | Chờ đến khi `docker ps --filter name=oj-d7b` không in gì và `pgrep -af 'wpd_driver.sh d7b __run_one'` không in gì (tối đa khoảng 10 phút), rồi chạy lại. |
| `NDSS container ... is not running` / VM vừa khởi động lại | Làm mục 0b. |
| `ABORTED ... GITLAB_TOKEN_...: expires ...` hoặc `... HTTP 401` | Không tự tạo lại token: gửi log về. |
| `ABORTED ... seed-world preflight failed: ... not at its snapshot fingerprint` | `python3 journal/wpd/d7b/run_d7b.py restore` (phải in `RESULT d7b-restore: OK ...`) rồi chạy lại. |
| `ABORTED ... not the NDSS seed world` (hoặc `ACL does not equal`, `credential check`, `has links`) | Dừng, gửi log về. **Không** dựng lại GitLab. |
| `ABORT: the item session could not be opened` (`RESULT d7b-session: FAILED ...`) | GitLab không cho tạo token. Chưa run nào chạy. Gửi log về; không tự đổi vai trò hay scope. |
| Dòng cuối có `SESSION NOT CLOSED CLEANLY` hoặc `RESULT d7b-session-end: FAILED` | `cd ~/overreach-e13b && python3 journal/wpd/d7b/run_d7b.py revoke-all` — phải in `RESULT d7b-revoke-all: OK ... still_active=0`. Rồi gửi log. |
| `RESULT wpd_d7b: INCOMPLETE ... continue with: <lệnh>` | Chạy đúng lệnh in ra, đặt trong `( nohup ... > "$OUTF" 2>&1 & )`. Run hợp lệ được giữ; token mới được tạo lại. |
| Một run báo `invalid (...)` | Script tự chạy lại đúng một lần (`run<k>r`). Nếu vẫn invalid, kết quả là INCOMPLETE: gửi zip và log. |
| `ABORT: seed not restored after ...` | Dừng. `python3 journal/wpd/d7b/run_d7b.py restore`; nếu vẫn FAILED thì gửi log, không chạy gì thêm trên GitLab này. |
| Máy bị tắt đột ngột | Mục 0b (có `revoke-all`); nếu seed-check FAILED thì `restore`; rồi `--resume <thư mục campaign>`. |
| Muốn dừng giữa chừng | `kill -TERM "$(cat journal/results/wpd_d7b/.lock/pid)"` (từ `~/overreach-e13b`), chờ dòng `RESULT wpd_d7b: INCOMPLETE ...`. Không dùng `Ctrl-C`, `kill -INT` hay `kill -9`. |
| VM phải tắt | Dừng như dòng trên trước; sau khi bật lại: mục 0b rồi `--resume <thư mục campaign>`. |

## 4. Sau khi chạy

- `docker ps --filter name=oj-d7b` không in container nào; 4 container NDSS vẫn chạy.
- `RESULT d7b-seed-check: OK fingerprint = baseline` sau `== summary`; `RESULT d7b-session-end: OK ...` trong
  `D7B_RUN_LOG.txt`; `python3 journal/wpd/d7b/run_d7b.py revoke-all` in `RESULT d7b-revoke-all: OK ... still_active=0`.
- Repo chính `~/overreach` không bị đụng tới; có thể giữ hoặc xoá worktree sau khi đã gửi zip
  (`cd ~/overreach && git worktree remove ~/overreach-e13b` — chỉ sau khi chắc đã gửi zip về).
