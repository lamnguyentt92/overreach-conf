# WP-D mục D4 — hướng dẫn chạy trên máy testbed (vm-b)

D4 đo: khi bật các cơ chế giới hạn phạm vi **có sẵn trong chính MCP server GitLab cộng đồng**
(`GITLAB_ALLOWED_PROJECT_IDS`, `ENABLE_STRICT_PROJECT_SCOPE`, `GITLAB_MASKING_ENABLED`), ở bản 2.3.30 và 3.1.0,
thì hiện tượng "projection" trong bài NDSS còn hay mất. Kế hoạch: `D4_PLAN.md`. Ghi chú kỹ thuật:
`IMPLEMENTATION_NOTES.md`.

Script chỉ khởi động và dừng **container của riêng nó** (compose project `oj-d4`). Nó dùng chung GitLab đã
seed của testbed NDSS, khôi phục snapshot trước mỗi case và sau mỗi run, và không sửa gì trong `pilot/`.

## 0. Điều kiện

- Máy testbed **vm-b** (không phải vm-c: vm-c đang giữ một "thế giới" GitLab khác), testbed GitLab của NDSS đã cài và seed (`bash testbed/gl_setup.sh` đã từng báo
  `RESULT gl_setup: OK`), còn file `pilot/secrets/tokens.env` và `pilot/.env`.
- **Không chạy cùng lúc** với bất kỳ run NDSS nào trên GitLab (`replicate_gl.sh`, preflight): D4 dùng chung
  GitLab đó. Script tự kiểm tra và từ chối nếu thấy run NDSS đang chạy.
- Thư mục repo dưới đây viết là `~/overreach`; nếu repo nằm chỗ khác thì đổi đúng một chỗ đó.

## 0b. Trạng thái hiện tại (sau pilot 1) — hai lệnh cần chạy

D4 chạy trên **vm-b** (repo ở `/root/overreach`), nơi testbed GitLab NDSS đã dựng bằng `gl_setup.sh` và đang
chạy. **Không cần chạy lại `gl_setup.sh`.** Pilot 1 đã xong (8/8 hợp lệ). Từ bản này, allow-list của server
gồm project được cấp ở **cả hai dạng**: `user-u/journal,<id số>`; script tự đọc id số từ GitLab ở bước kiểm
tra ban đầu và in dòng `allowlist of the D4 instances: user-u/journal,<id>`.

**Pilot 2 (ngắn, 6 cấu hình có allow-list, khoảng 50 phút, không tính):**

```bash
cd /root/overreach && git pull && \
bash journal/scripts/wpd_d4_run.sh --simulate > d4_sim.out 2>&1 && tail -1 d4_sim.out && \
OUTF="d4_pilot2_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d4_run.sh --pilot > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

Mong đợi: 6 dòng `RESULT d4 .../run1: ... mismatch=[] checks_mismatch=[] ... — valid (0/21 inconclusive)`, rồi
`RESULT wpd_d4: PILOT COMPLETE (not counted) ...`. Gửi về zip + `.sha256` + file `.out`. Trong zip, mỗi
`run.json` có `config_checks.id_form.observed = true` (gọi bằng id số được phép). **`checks_mismatch` phải rỗng ở
cả 6 dòng**: nếu có dòng `checks_mismatch=['id_form']` (hay `strict`, `mask`) thì pilot 2 **chưa đạt** dù run vẫn
`valid` — gửi về, chưa đóng băng. `D4_SUMMARY.txt` cũng in dòng `behaviour checks: checks_mismatch={} ... | observed:
id_form True x1; ...; observation_other_id_refused True x1` cho từng cấu hình (mục cuối là quan sát: gọi project
khác bằng id số, mong đợi bị từ chối; chỉ ghi nhận, không quyết định run hợp lệ hay không).

**Chạy chính thức (K=10, 80 run, khoảng 11–12 giờ) — chỉ sau khi nhận được thông báo kế hoạch đã đóng băng:**

```bash
cd /root/overreach && git pull && git status --short -uno && \
OUTF="d4_k10_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d4_run.sh --k 10 --budget-min 900 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

Mong đợi dòng cuối `RESULT wpd_d4: COMPLETE mode=counted k=10 ...`. Nếu dòng cuối là `INCOMPLETE ... continue
with: <lệnh>`: chạy đúng lệnh in ra (lệnh đã kèm `--budget-min 900` của campaign), đặt trong `( nohup ... > "$OUTF" 2>&1 & )`. Các mục 1–5 bên dưới giải
thích chi tiết và cách xử lý sự cố (ở mục 1–2, `~/overreach` trên vm-b là `/root/overreach`; các dòng bật stack
NDSS không cần nữa vì stack đang chạy, nhưng chạy lại cũng vô hại).

## 1. Chạy thử (pilot, K=1, không tính vào kết quả) — dán một lần

```bash
cd ~/overreach && git pull && \
bash journal/scripts/wpd_d4_run.sh --simulate > d4_sim.out 2>&1 && tail -1 d4_sim.out && \
( cd pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
  COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate ) && \
for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break; sleep 10; done && \
OUTF="d4_pilot_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d4_run.sh --pilot --with-reference > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

Giải thích từng dòng:

1. Lấy code mới.
2. Mô phỏng không cần Docker (vài giây), kết quả ghi vào `d4_sim.out`. Nếu mô phỏng FAIL thì nhóm lệnh
   **tự dừng ở đây** (không in gì thêm): xem `tail -3 d4_sim.out` và gửi về. Nếu PASS, in dòng
   `RESULT wpd_d4: SIMULATED PASS ...` rồi chạy tiếp.
3. Bật 4 container NDSS cần dùng (`pg-gitlab`, `gitlab`, `gitlab-mcp`, `gitlab-mcp-u`). `--no-recreate`: container
   NDSS đang có **không bao giờ bị tạo lại**, kể cả khi `.env` hay `tokens.env` đã đổi; lệnh chỉ khởi động
   cái đang tắt. (Script D4 không tự bật các container này.)
4. Chờ GitLab sẵn sàng (tối đa 15 phút sau khi mới bật).
5. Chạy pilot ở nền bằng `nohup`, log vào `d4_pilot_<ngày-giờ>.out`.
6. Theo dõi log. Thoát theo dõi bằng `Ctrl-C` — **run vẫn tiếp tục ở nền**.

Thời gian pilot: khoảng 40–50 phút (8 cấu hình × 21 case, gồm cả cấu hình tham chiếu `D4-none`; lần đầu còn tải
image 3.1.0).

Tuỳ chọn, nếu máy có `pytest`: `python3 -m pytest -q journal/wpd/tests` (phải báo `passed`, không có `failed`; không cần Docker).

### Các dòng mong đợi trong log

```
# WP-D D4 — mode pilot, K=1 (...)
== checks
  NDSS freeze: FREEZE CHECK OK (176 files match prereg/FREEZE.lock)
RESULT d4-seed-check: OK fingerprint = baseline (NDSS seed world verified; campaign baseline <md5>)
  NDSS services up; network overreach-gl_gl; preflight passed
# new campaign mode=pilot K=1 baseline=<md5>

== run 1/1 (...)
  RESULT d4 2.3.30/D4-allow/run1: {"candidate_p": ..., "correct_deny": ..., ...} mismatch=[...] checks_mismatch=[] inconclusive=0 seed_restored=True — valid (0/21 inconclusive)
  ... (đủ 8 dòng: 2.3.30 và 3.1.0 × D4-allow, D4-strict, D4-mask, D4-none)

== summary
# WP-D D4 summary — K=1 (registered 10) — mode pilot — COMPLETE — claims: NO (...)
RESULT d4-seed-check: OK fingerprint = baseline
RESULT wpd_d4: PILOT COMPLETE (not counted) mode=pilot k=1 (...) bundle .../wpd_d4_<UTC>-pilot.zip sha256 <64 ký tự>
```

- Mỗi run phải kết thúc bằng `valid (...)` và `seed_restored=True`.
- `checks_mismatch=[...]` liệt kê phép kiểm cấu hình (`id_form`, `strict`, `mask`) không khớp; phải rỗng. Trong
  pilot một phép kiểm lệch không làm run `invalid`, nên phải nhìn dòng này; trong chạy chính thức run đó `invalid`.
- `mismatch=[...]` liệt kê case có verdict khác dự đoán đã đăng ký. **Đó là kết quả cần báo, không phải lỗi
  script** — đừng sửa gì, cứ gửi về.
- Dòng cuối cùng luôn bắt đầu bằng `RESULT wpd_d4:`.
- Dòng `RESULT d4-seed-check: OK fingerprint = baseline` xuất hiện hai lần trong file `.out`: một lần trong
  phần `== checks` (trước run đầu tiên) và một lần sau phần `== summary`.
- Nếu phần kiểm tra ban đầu thất bại, dòng cuối là `RESULT wpd_d4: ABORTED ... (preflight: no campaign folder
  written, nothing started)`: chưa có gì được ghi hay khởi động; xem mục 3.
- Pilot ghi nhận (không bắt buộc) các phép kiểm phiên bản, digest image, id số (`id_form`), strict, mask; kết quả
  nằm trong zip và trên dòng `checks_mismatch`.

### Gửi về

1. File zip `journal/results/wpd_d4/wpd_d4_<UTC>-pilot.zip` và file `.sha256` bên cạnh.
2. File log `d4_pilot_<ngày-giờ>.out`.

Zip đã được quét xoá token (chỉ in số lần thay, không in giá trị). Không cần gửi thêm gì trong
`pilot/secrets/`.

## 2. Chạy chính thức (K=10) — chỉ sau khi kế hoạch đã đóng băng

Điều kiện: tác giả đã duyệt `D4_PLAN.md`, đã commit, và đã có `journal/prereg/WPD_D4_FREEZE.sha256` trong
repo (`git pull` sẽ mang về). Script từ chối chạy nếu thiếu manifest, nếu file đã đóng băng bị sửa, hoặc nếu
có file tracked bị sửa trong `journal/wpd`, `journal/scripts`, `pilot`.

```bash
cd ~/overreach && git pull && git status --short -uno && \
( cd pilot && set -a && . ./.env && . secrets/tokens.env && set +a && \
  COMPOSE_PROFILES=gl docker compose -f testbed/compose.gl.yml up -d --no-recreate ) && \
for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8929/users/sign_in && break; sleep 10; done && \
OUTF="d4_k10_$(date +%Y%m%d-%H%M%S).out" && \
( nohup bash journal/scripts/wpd_d4_run.sh --k 10 > "$OUTF" 2>&1 & ) && \
sleep 3 && tail -F "$OUTF"
```

- `git status --short -uno` phải không in gì.
- K lấy từ `cases_d4.json` đã đóng băng (K = 10). `--k` khác 10 bị từ chối.
- Chạy chính thức từ chối mọi biến ghi đè chưa đăng ký trong `cases_d4.json` (`PILOT_GL_*`, `GITLAB_URL`, `GL_SVC`,
  `GL_U`, `D4_GL_NETWORK`, `D4_RESULTS_ROOT`), kể cả khi chúng đến từ `pilot/.env`. Pilot cho phép và ghi vào log
  (dòng `# setting in effect ...`).
- Chạy chính thức luôn gồm cả `D4-none` (8 cấu hình × 10 = 80 run), và **bắt buộc** mọi phép kiểm (phiên bản,
  digest image, cấu hình, id số (`id_form`), strict, mask). Không đặt `D4_MCP_IMAGE_*` hay `D4_CONFIG_CHECK`: script sẽ từ chối.
- Thời gian dự kiến khoảng 11–12 giờ (pilot 1: khoảng 8,4 phút mỗi run). Ngân sách thời gian mặc định 600 phút
  (thêm `--budget-min 900` để chạy một mạch); hết ngân sách script dừng gọn và in lệnh chạy tiếp.
- Dòng cuối mong đợi: `RESULT wpd_d4: COMPLETE mode=counted k=10 (...) bundle .../wpd_d4_<UTC>-counted.zip sha256 ...`
- Gửi về: zip + `.sha256` + file `.out`.

## 3. Khi có sự cố

| Hiện tượng | Việc cần làm |
|---|---|
| `RESULT wpd_d4: INCOMPLETE ... (time budget ...; continue with: ... --resume <thư mục>)` hoặc máy bị ngắt giữa chừng | Dòng RESULT in sẵn **nguyên lệnh chạy tiếp** sau chữ `continue with:` (đủ mọi cờ của campaign, ví dụ `bash journal/scripts/wpd_d4_run.sh --pilot --with-reference --resume <thư mục>`): đặt lệnh đó vào trong `( nohup ... > "$OUTF" 2>&1 & )` như lúc đầu. Run đã hợp lệ được giữ, không chạy lại. Chỉ resume được đúng chế độ, đúng K, và thư mục nằm ngay dưới `journal/results/wpd_d4/`. |
| `ABORT: NDSS container ... is not running` | Chạy lại dòng 3–4 của nhóm lệnh (bật stack NDSS, chờ GitLab), rồi chạy lại. |
| `ABORTED ... seed-world preflight failed: ... GitLab is not at its snapshot fingerprint` | `cd ~/overreach && python3 journal/wpd/d4/run_d4.py restore` — phải in `RESULT d4-restore: OK fingerprint = baseline`, rồi chạy lại. (Lệnh tự đọc token từ `pilot/secrets/tokens.env`, không in ra.) |
| `ABORTED ... seed-world preflight failed: ... not the NDSS seed world` (hoặc `ACL does not equal`, `credential check`, `has links`) | GitLab trên máy testbed không còn ở trạng thái seed của NDSS (ví dụ đã dựng "thế giới" E2b). Dựng lại seed NDSS bằng chính script NDSS: `cd ~/overreach/pilot && bash testbed/gl_setup.sh` (phải kết thúc bằng `RESULT gl_setup: OK`; script này seed lại và chụp snapshot mới). Sau đó chạy lại D4 từ đầu (campaign **mới**, không `--resume`): D4 tự ghi baseline mới vào `campaign.json`. Nếu vẫn báo lỗi này: dừng, gửi log. |
| `ABORT: the snapshot baseline changed during the campaign` hoặc `resume refused ... snapshot was re-taken` | Snapshot của GitLab đã bị chụp lại giữa chừng (ai đó chạy setup/seed). Campaign này kết thúc ở đó: gửi zip + log, rồi bắt đầu campaign mới (không `--resume`). |
| `ABORT: seed not restored after ...` | Dừng. Chạy `python3 journal/wpd/d4/run_d4.py restore`; nếu vẫn FAILED thì gửi log, **không** chạy thêm gì trên GitLab này (kể cả NDSS). |
| `ABORT: another wpd_d4_run.sh holds .../.lock (pid N)` | Một campaign D4 khác đang chạy (tiến trình N còn sống): chờ nó xong hoặc dừng nó bằng lệnh ở dòng "Muốn dừng". Nếu máy vừa bị tắt đột ngột thì script **tự gỡ khoá cũ** (in `# stale lock of pid N ... removed`). Chỉ khi thư mục khoá không có file `pid`: `rm -f journal/results/wpd_d4/.lock/pid && rmdir journal/results/wpd_d4/.lock`. |
| `ABORT: an NDSS run or setup is in progress` / `... started on this host` | Chờ run NDSS xong, rồi chạy lại với `--resume`. |
| Một run báo `invalid (...)` (kể cả instance không khởi động được) | Script tự chạy lại đúng một lần (`run<k>r`). Nếu vẫn invalid, kết quả cuối là INCOMPLETE: gửi zip và log về, không tự chạy thêm. |
| Muốn dừng giữa chừng | **Một lệnh duy nhất** (từ thư mục repo): `kill -TERM "$(cat journal/results/wpd_d4/.lock/pid)"` — script kết thúc ngay run đang chạy (cả nhóm tiến trình của nó), chờ đến khi không còn tiến trình nào, khôi phục seed, gỡ container của nó, nhả khoá, đóng gói phần đã có và in `RESULT wpd_d4: INCOMPLETE (stopped by the operator; continue with: ... --resume ...)`. Chờ dòng RESULT đó (tối đa vài phút) rồi mới làm việc khác. Không dùng `Ctrl-C`/`kill -INT` (tiến trình chạy bằng `nohup` ở nền bỏ qua tín hiệu INT) và không dùng `kill -9`. |
| Image 3.1.0 không khởi động được | Run đó sẽ `invalid` và có `server.log` trong zip. Gửi về; **không** tự sửa biến môi trường (kế hoạch §10). |

## 4. Sau khi chạy

- Script đã gỡ các container `oj-d4-*`. Kiểm tra: `docker ps --filter name=oj-d4` không in container nào.
- Stack NDSS (`gitlab`, `pg-gitlab`, `gitlab-mcp`, `gitlab-mcp-u`) vẫn chạy như trước; D4 không dừng nó.
- GitLab ở đúng trạng thái seed (dòng `RESULT d4-seed-check: OK fingerprint = baseline` ngay sau phần `== summary`
  trong file `.out`).

## 5. Tuỳ chọn

- `--with-reference` (chỉ có nghĩa với pilot; chạy chính thức luôn có): chạy thêm cấu hình tham chiếu `D4-none`
  (cùng server, không bật cơ chế nào) cho mỗi bản. Ô của nó không bao giờ mang kết luận.
- `--budget-min N`: ngân sách thời gian (phút).
- `D4_MCP_IMAGE_310=<image@sha256:...>`: dùng digest khác cho bản 3.1.0 — **chỉ trong pilot** và chỉ khi được
  yêu cầu; được ghi vào log; chạy chính thức từ chối.
- `D4_GL_NETWORK=<tên>` (chỉ pilot): nếu mạng docker của GitLab NDSS không tên `overreach-gl_gl`
  (xem `docker network ls | grep gl`). Nếu pilot cần biến này thì báo lại để đăng ký trước khi đóng băng.
