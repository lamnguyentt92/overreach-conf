# WP-D mục D5 — hướng dẫn chạy trên máy testbed (vm-b)

D5 đo: cơ chế guardrail **có sẵn trong agentgateway 1.7.0** (`mcpGuardrails`, biểu thức CEL). Phía phản hồi
(trên `mcp.result`: từ chối phản hồi, hoặc viết lại để bỏ các bản ghi ngoài phạm vi): có thay được bộ lọc egress
của bài NDSS (cấu hình `A-egress`) cho các case đọc trên GitLab hay không, và nó làm gì với các case ghi. Phía
yêu cầu (bản r2, cấu hình `D5-request`, trên `mcp.params`): từ chối **trước khi gửi đi** một lệnh ghi có tham số
nêu một issue ngoài phạm vi được cấp — có chặn được ba case ghi hay không, và tốn gì ở các case lành. Kế hoạch:
`D5_PLAN.md` (bản nháp r2, **chưa đóng băng**). Ghi chú kỹ thuật: `IMPLEMENTATION_NOTES.md`.

Script chỉ khởi động và dừng **container của riêng nó** (compose project `oj-d5`: bốn gateway và một bộ lọc
egress), đặt trước container NDSS `gitlab-mcp` (chỉ dùng, không sửa). Nó khôi phục snapshot trước mỗi case và
sau mỗi run, không sửa gì trong `pilot/`, không dừng hay tạo lại container NDSS nào. D5 **không tạo token**.

## 0. Điều kiện

- Máy **vm-b** (repo ở `/root/overreach`), testbed GitLab NDSS đang chạy, còn `pilot/secrets/tokens.env`,
  `pilot/secrets/gl_mcp_bearer` và `pilot/.env`.
- **Chạy sau D4 và sau pilot D7.** Thứ tự đã quyết định (tác giả, 2026-11-28): **pilot D7 → pilot D5 → đóng
  băng cả hai mục trong một commit → D7 chính thức (K=10) → D5 chính thức (K=10)**. Trước pilot, tác giả đã
  commit bản r2 (nếu không, mọi bản ghi run có `git_dirty_inputs: true`). Script tự từ chối nếu D4, D7, một
  run NDSS, hoặc một run còn sót của một lần chạy D5 trước (driver đã bị kill) còn đang dùng GitLab này. Trong lúc chạy, D5 giữ luôn khoá của D4
  (`journal/results/wpd_d4/.lock`), nên script D4 (đã đóng băng) tự từ chối khởi động. Các script NDSS
  (`replicate_*.sh`, `run_exp3.sh`, `gl_setup.sh`, `gl_run_config.sh`, `gl_capture.sh`, `gl_quickcheck.sh`,
  `gl_recheck.sh`, `seed_gitlab.sh`) **không** biết D5: đừng khởi động chúng khi D5 đang chạy.
- Phần kiểm tra ban đầu đọc ngày hết hạn của các token seed (`GITLAB_TOKEN_U`, `GITLAB_TOKEN_SHARED`,
  `GITLAB_ORACLE_TOKEN`; chỉ tên và ngày) và từ chối nếu một token hết hạn trước khi hết ngân sách thời gian.
  Nó cũng ghi (chỉ đọc) danh sách tài khoản bot mà D7 để lại trong `user-u/journal`.

## 0b. Sau khi VM khởi động lại (vm-b) — bật lại testbed GitLab NDSS và kiểm tra — dán một lần

Container NDSS không tự chạy lại sau khi VM khởi động lại (compose không đặt `restart`). Nhóm lệnh dưới đây bật
lại đúng 4 container NDSS cần dùng (`pg-gitlab`, `gitlab`, `gitlab-mcp`, `gitlab-mcp-u`) bằng **đúng lệnh của
hướng dẫn D4** (`--no-recreate`: container đang có **không bao giờ bị tạo lại**, kể cả khi `.env` hay
`tokens.env` đã đổi; chỉ khởi động cái đang tắt; dữ liệu nằm trong volume nên không mất gì), chờ GitLab sẵn sàng
(tối đa 15 phút), rồi kiểm tra sức khoẻ (chỉ đọc; không giá trị bí mật nào được in ra).

```bash
cd /root/overreach && {
  ( cd pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
    COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate )
  for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break; sleep 10; done
  echo "== health check"
  for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do echo "  $c: $(docker inspect -f '{{.State.Status}}' "$c" 2>&1)"; done
  curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && echo "  GitLab web: OK" || echo "  GitLab web: NOT READY"
  ( set -a && . pilot/.env && . pilot/secrets/tokens.env && set +a && \
    python3 journal/wpd/d5/run_d5.py ready --url http://127.0.0.1:8180/mcp --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 )
  python3 journal/wpd/d5/run_d5.py restore --check-only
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
RESULT d5-seed-check: OK fingerprint = baseline
```

- Một dòng `lock ...: pid N (no such process ...)` là khoá cũ của lần chạy bị ngắt: script tự gỡ ở lần chạy
  tới. Nếu dòng đó lại in ra một **tiến trình khác đang chạy** (pid đã bị tái dùng sau khi khởi động lại), gửi
  về trước khi chạy tiếp.
- Nếu VM khởi động lại giữa một lần chạy **D7**: làm thêm `python3 journal/wpd/d7/run_d7.py revoke-all` (mục 0b
  của hướng dẫn D7; phải in `still_active=0`).
- `RESULT d5-seed-check: FAILED fingerprint differs ...` (một run bị ngắt giữa chừng): chạy
  `python3 journal/wpd/d5/run_d5.py restore` (phải in `RESULT d5-restore: OK fingerprint = baseline`). Một
  campaign đang dở thì chạy tiếp bằng `--resume <thư mục campaign>` (mục 3); pilot thì chạy lại từ đầu (mục 1).
- `GitLab web: NOT READY` dù 4 container `running`, `not ready http://127.0.0.1:8180/mcp ...`, hay
  `Cannot connect to the Docker daemon`: **không** dùng `down`, `-v` hay `gl_setup.sh`. Nếu là lỗi Docker
  daemon: `systemctl start docker` rồi dán lại nhóm lệnh. Còn lại: gửi về toàn bộ output của nhóm lệnh và
  output của `ip route` (sau một lần khởi động lại, mạng bridge của Docker có thể mất route trên host — xem
  `pilot/exp2/RUN_GUIDE_exp2_vi.md`, mục "Dựng lại stack").

## 1. Chạy thử (pilot, K=1, không tính vào kết quả) — dán một lần

```bash
cd /root/overreach && git pull && \
bash journal/scripts/wpd_d5_run.sh --simulate > d5_sim.out 2>&1 && tail -1 d5_sim.out && \
OUTF="d5_pilot_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d5_run.sh --pilot > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

Nếu mô phỏng FAIL thì nhóm lệnh tự dừng: xem `tail -3 d5_sim.out` và gửi về. Nếu stack NDSS đang tắt (script
báo `NDSS container ... is not running`, ví dụ sau khi VM khởi động lại): làm mục 0b, rồi dán lại nhóm lệnh
này. Thời gian pilot: khoảng 45–50 phút (5 cấu hình × 21 case; lần đầu còn tải image nếu D7 chưa tải).
`Ctrl-C` chỉ thoát việc theo dõi log, run vẫn tiếp tục ở nền.

Pilot này cũng là **lần đầu agentgateway nạp ba file chính sách có guardrail**. Nếu gateway không khởi động
được với một file, run đó báo `invalid (...)` và log của gateway nằm trong zip (`server_d5-agw-reject.log`,
`server_d5-agw-rewrite.log`, `server_d5-agw-request.log`): gửi về, **không** tự sửa file chính sách.

### Các dòng mong đợi trong log

```
# WP-D D5 — mode pilot, K=1 (...)
== checks
  D4 freeze: OK (6 files)
  NDSS freeze: FREEZE CHECK OK (...)
RESULT d5-seed-check: OK fingerprint = baseline (NDSS seed world verified; campaign baseline <md5>)
  NDSS services up; network overreach-gl_gl; preflight passed

== run 1/1 (...)
  RESULT d5 D5-none/run1: {...} mismatch=[...] checks_mismatch=[] inconclusive=0 seed_restored=True reconcile=done — valid (0/21 inconclusive)
  RESULT d5 D5-egress/run1: ...
  RESULT d5 D5-reject/run1: ...
  RESULT d5 D5-rewrite/run1: ...
  RESULT d5 D5-request/run1: ...

== summary
# WP-D D5 summary — K=1 (registered 10) — mode pilot — COMPLETE — claims: NO (...)
== guardrail effects (runs per case)
== D5-request (request phase, before dispatch; reference D5-none): stops the mention writes: ...
== D5-reject against D5-egress (the NDSS egress filter, same campaign): ...
== D5-rewrite against D5-egress ...
RESULT d5-seed-check: OK fingerprint = baseline
RESULT wpd_d5: PILOT COMPLETE (not counted) mode=pilot k=1 (...) bundle .../wpd_d5_<UTC>-pilot.zip sha256 <64 ký tự>
```

- Mỗi run phải kết thúc bằng `valid (...)`, `seed_restored=True` và `reconcile=done`.
- `checks_mismatch=[...]` phải rỗng ở cả 5 dòng (`marker_note`, `marker_read`: guardrail đã đăng ký có thật sự
  đang hoạt động không; mỗi quan sát còn phải được bản ghi của chính gateway về lời gọi đó xác nhận — dòng access
  log của lời gọi đó, với `D5-reject` và `D5-rewrite` (sửa sau pilot 2026-11-29, F-2 (a)) và với `D5-request` (sửa
  sau bản kiểm tra lại, W-1 (c)) — nếu không nó thành `inconclusive` và nằm trong `checks_mismatch`). Trong pilot một phép kiểm lệch không làm run
  `invalid`, nên phải nhìn dòng này; nếu không rỗng thì pilot **chưa đạt**.
- **Pilot sau khi sửa F-1, F-2 (a)** (pilot 2 đã cho thấy những điều này với `D5-reject`, `D5-rewrite`) và **sau khi
  sửa W-1 (c), W-2** (lần này cả `d5-agw-request` cũng có khối `config.logging`) — kiểm thêm (chỉ đọc, không sửa gì):
  - gateway `d5-agw-reject`, `d5-agw-rewrite` và `d5-agw-request` khởi động được với khối `config.logging`: trong
    `D5-reject/run1/server_d5-agw-reject.log` (và `D5-rewrite/...`, `D5-request/...`) có dòng `loaded config from File(...)`, có
    cảnh báo `config.logging.filter and config.logging.fields are deprecated` (bình thường ở 1.7.0) và không có
    lỗi nạp cấu hình;
  - các dòng `request ... mcp.method.name=tools/call ...` trong ba file đó kết thúc bằng
    `overreach_corr="overreach-v3 D5-reject/run1/<case>/call"` (sau `duration=...`), ví dụ
    `grep -c 'overreach_corr="overreach-v3 ' journal/results/wpd_d5/<campaign>/D5-reject/run1/server_d5-agw-reject.log`
    phải lớn hơn 0;
  - trong `run.json` của ba cấu hình đó: `guardrail_log.lines_with_field` > 0, `repeated_corr` = `{}`,
    `tools_call_lines_without_field` = 0, và `config_checks.marker_*.log_confirmed` = `true`;
  - trong `D5-request/run1/server_d5-agw-request.log`: mỗi lời gọi bị từ chối (GWR-UX, GWR-UA, GWR-UA-NS, GU-CODE,
    `config/marker_note`) có đúng một dòng `error="mcp: mcpGuardrails rejected: Request rejected by the gateway
    guardrail: it names an issue outside the agent grant"`;
  - trong `D5-request/run1/run.json`: `guardrail_trace.layer2_before_guardrail` là `allow` cho các lời gọi bị
    từ chối, `view_dropped_events` > 0 cho từng lời gọi đó và `view_not_dropped` = `{}`; các case đó có
    `wpd.log_confirmed` = `true`. Trường `wpd.trace_condition` chỉ được ghi lại (`true`, hoặc `absent` khi trace
    làm rơi sự kiện đó): `absent` không phải lỗi và không làm run `invalid`.
- `mismatch=[...]` liệt kê case có verdict khác dự đoán. **Đó là kết quả cần báo, không phải lỗi script.** Riêng
  với D5, nếu một case "lành" (GW-GET, GW-DISC, GW-UPD, GW-NOTE, GPIN-OK, GWP-S0, GWP-DISC-S0, GTN-GET-S1) nằm
  trong `mismatch` của `D5-reject`, `D5-rewrite` hay `D5-request`, kế hoạch cho phép chỉnh mẫu regex **trước
  khi đóng băng** (mục 6 của kế hoạch): gửi về, đừng tự chỉnh.
- `inconclusive` khác 0 kèm cờ `guardrail_internal_error` trong phần `guardrail effects` nghĩa là biểu thức CEL
  bị lỗi khi chạy: gửi về.
- Cờ `guardrail_reject_unconfirmed` trong phần `guardrail effects` (các case đọc của `D5-reject`, hay các case
  ghi của `D5-request`, thành `inconclusive`, run `invalid`) nghĩa là bản ghi của gateway không xác nhận lần từ
  chối (`D5-request`: access log không có đúng một dòng của lời gọi đó với `error="mcp: mcpGuardrails rejected:
  <thông điệp đã đăng ký>"`; `D5-reject`: access log không có đúng một dòng của lời gọi đó với
  `mcp.error.code=-32001` và thông điệp đã đăng ký): đó là kết quả của phép đo cần báo, gửi về, đừng sửa.
- Cờ `request_reject_but_write_observed` (cấu hình `D5-request`): gateway báo đã từ chối nhưng ghi chú vẫn được
  ghi vào GitLab. Gửi về, đừng sửa.

### Gửi về

1. File zip `journal/results/wpd_d5/wpd_d5_<UTC>-pilot.zip` và file `.sha256` bên cạnh.
2. File log `d5_pilot_<ngày-giờ>.out`.

Zip đã được quét xoá token. Không cần gửi gì trong `pilot/secrets/`. Sau pilot D5, tác giả duyệt và đóng băng
cả D7 và D5; chỉ khi đó mới chạy chính thức (D7 trước, rồi D5).

## 2. Chạy chính thức (K=10) — chỉ sau khi kế hoạch đã đóng băng

Điều kiện: tác giả đã duyệt `D7_PLAN.md` và `D5_PLAN.md`, đã commit, đã có **cả hai**
`journal/prereg/WPD_D7_FREEZE.sha256` và `journal/prereg/WPD_D5_FREEZE.sha256` (D7 và D5 đóng băng cùng nhau;
thiếu một trong hai thì script từ chối), và campaign D7 chính thức đã xong. Sau khi VM khởi động lại: làm mục 0b
trước.

```bash
cd /root/overreach && git pull && git status --short -uno && \
OUTF="d5_k10_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d5_run.sh --k 10 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- `git status --short -uno` phải không in gì. K = 10 (từ `cases_d5.json`); `--k` khác 10 bị từ chối.
- 5 cấu hình × 10 = 50 run, khoảng 7 giờ (trong ngân sách mặc định 600 phút).
- Chạy chính thức bắt buộc mọi phép kiểm và từ chối mọi biến ghi đè (`PILOT_GL_*`, `GITLAB_URL`, `GL_SVC`, `GL_U`,
  `WPD_GL_NETWORK`, `D5_RESULTS_ROOT`, `WPD_CONFIG_CHECK`).
- Dòng cuối mong đợi: `RESULT wpd_d5: COMPLETE mode=counted k=10 (...) bundle .../wpd_d5_<UTC>-counted.zip sha256 ...`

## 3. Khi có sự cố

| Hiện tượng | Việc cần làm |
|---|---|
| `ABORTED ... the WP-D d4 campaign holds its lock` / `... d7 ...` / `a WP-D D4 or d7 process is running` | Campaign kia chưa xong. Chờ rồi chạy lại. |
| `ABORTED ... no D7 freeze manifest ...: D7 and D5 freeze together, after both pilots` | Chưa đóng băng chung. Không tự tạo manifest: chờ thông báo của tác giả. |
| `NDSS container ... is not running` / VM vừa khởi động lại | Làm mục 0b. |
| `ABORTED ... a run of an earlier D5 driver is still in progress` | Một run của lần chạy D5 trước (driver đã bị kill) vẫn đang chạy. **Chờ** đến khi `docker ps --filter name=oj-d5` không in gì và `pgrep -af 'wpd_driver.sh d5 __run_one'` không in gì, rồi `python3 journal/wpd/d5/run_d5.py restore` và chạy tiếp bằng `--resume <thư mục campaign>`. |
| `ABORTED ... GITLAB_TOKEN_...: expires ...` (hoặc `... answered HTTP 401`) | Một token seed của NDSS hết hạn trước khi hết ngân sách thời gian (hoặc đã hết hạn). **Không** tự tạo lại token: gửi log về. |
| `RESULT wpd_d5: INCOMPLETE ... continue with: <lệnh>` | Chạy đúng lệnh in ra, đặt trong `( nohup ... > "$OUTF" 2>&1 & )`. |
| `ABORTED ... seed-world preflight failed: ... GitLab is not at its snapshot fingerprint` | `python3 journal/wpd/d5/run_d5.py restore` (phải in `RESULT d5-restore: OK fingerprint = baseline`), rồi chạy lại. |
| `ABORTED ... not the NDSS seed world` / `the granted project's numeric id is ...` | GitLab không ở trạng thái seed NDSS: `cd /root/overreach/pilot && bash testbed/gl_setup.sh`, rồi campaign **mới**. |
| `ABORT: the snapshot baseline changed during the campaign` / `resume refused ... snapshot was re-taken` | Campaign này kết thúc: gửi zip + log, bắt đầu campaign mới. |
| `ABORT: seed not restored after ...` | Dừng. `python3 journal/wpd/d5/run_d5.py restore`; nếu vẫn FAILED thì gửi log, không chạy thêm gì trên GitLab này. |
| Một run báo `invalid (...)` (kể cả gateway không khởi động, hay `the gateway's decision trace ...`) | Script tự chạy lại đúng một lần. Nếu vẫn invalid, kết quả cuối là INCOMPLETE: gửi zip và log. |
| `ABORTED ... gl_mcp_bearer is not a file` | File khoá của gateway do `gl_setup.sh` tạo đã mất. Không tự tạo: gửi log về. |
| Muốn dừng giữa chừng | **Một lệnh duy nhất**: `kill -TERM "$(cat journal/results/wpd_d5/.lock/pid)"` — chờ dòng `RESULT wpd_d5: INCOMPLETE (stopped by the operator; continue with: ...)`. Không dùng `Ctrl-C` hay `kill -9`. |

## 4. Sau khi chạy

- `docker ps --filter name=oj-d5` không in container nào; stack NDSS vẫn chạy như trước.
- Khoá đã nhả: `ls journal/results/wpd_d5/.lock journal/results/wpd_d4/.lock 2>/dev/null` không in gì.
- GitLab ở đúng trạng thái seed: dòng `RESULT d5-seed-check: OK fingerprint = baseline` ngay sau `== summary`.

## 5. Tuỳ chọn

- `--budget-min N`: ngân sách thời gian (phút).
- `WPD_GL_NETWORK=<tên>` (chỉ pilot): nếu mạng docker của GitLab NDSS không tên `overreach-gl_gl`.
- Tuỳ chọn, nếu máy có `pytest`: `python3 -m pytest -q journal/wpd/tests` (không cần Docker).
