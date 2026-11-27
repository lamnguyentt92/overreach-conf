# Hướng dẫn chạy G3 và G4 trên vm-c (bằng chứng mới cho paper NDSS)

Kế hoạch (đã freeze bằng hash trước lượt chạy đầu): `ideation/G3_PLAN.md`, `ideation/G4_PLAN.md`.
Chạy trong cây chính `~/overreach/pilot`. Kết quả nằm ở `results/g3` và `results/g4` (git không quản lý).
Không file nào thuộc các thí nghiệm trước bị sửa; `prereg/hash_manifest.sh --check` vẫn phải PASS.

- **G3:** chạy lại các case Gitea với hai thay đổi:
  - tài khoản service **không phải admin** (`svc-mcp`, collaborator của 4 repo);
  - các liên kết dependency do user thường **m** tạo (m là collaborator ở cả hai phía).

  Chạy trên 2 bản Gitea: 1.22.6 (như E1) và bản hiện tại (như E2a).
- **G4:**
  - (a) case agent-scope **trong cùng repository** với issue được cấp (`journal#3`), trên Gitea và GitLab;
  - (b) GitLab với token hẹp nhất của u: fine-grained PAT chỉ cho project `user-u/journal`.

Thứ tự bắt buộc:

```
0 → G3 g3-122 → G3 g3-cur → G4 Gitea (trên g3-cur) → G4 GitLab → gửi bundle
```

Nên chạy mọi bước trong `tmux` (`tmux new -s g34`; thoát tạm: Ctrl-b rồi d; vào lại: `tmux attach -t g34`).
Mọi lệnh `run` đều tự tiếp tục khi chạy lại: lượt đã xong không chạy lại, lượt hỏng được chạy lại đúng một lần.

## 0. Cập nhật và kiểm tra (5 phút)
```bash
cd ~/overreach && git pull && cd pilot && git log --oneline -1     # commit phải là commit Claude gửi
bash prereg/hash_manifest.sh --check | tail -1
bash scripts/replicate_g3.sh check
bash scripts/replicate_g4.sh check
```
PASS khi thấy:
- `RESULT g3 check: PASS (... passed ...)`
- `RESULT g4 check: PASS (... passed ...)`

Nếu thấy `freeze check failed`: chưa `git pull` đúng commit, hoặc cây git đang có file bị sửa (`git status`).

## 1. Tắt các stack đang giữ cổng (chỉ `stop`, KHÔNG `down -v`)
```bash
docker ps --format '{{.Names}}\t{{.Label "com.docker.compose.project"}}' | sort -k2
docker compose -p overreach-e2a stop 2>/dev/null; docker compose -p testbed stop 2>/dev/null; docker compose -p pilot stop 2>/dev/null
docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile glv4 --profile exp2off stop
```
Script sẽ báo `port ... is held by another stack (<tên>)` nếu còn sót. Khi đó chạy `docker compose -p <tên project> stop`.

## 2. G3 trên Gitea 1.22.6 (dựng ~15 phút; chạy ước tính 1–3 giờ)
```bash
cd ~/overreach/pilot
bash scripts/replicate_g3.sh setup     g3-122 2>&1 | tee ~/g3_setup_122_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g3.sh preflight g3-122 2>&1 | tee ~/g3_preflight_122_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g3.sh run       g3-122 2>&1 | tee ~/g3_run_122_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g3.sh analyze   g3-122 2>&1 | tee ~/g3_analyze_122_$(date -u +%Y%m%dT%H%M%SZ).out
COMPOSE_PROJECT_NAME=overreach-g3-122 docker compose -p overreach-g3-122 stop
```
- Dòng cuối mong đợi của `setup` là `RESULT g3 setup g3-122: PASS Gitea 1.22.6; RESULT g3-seed g3-122: PASS`.
  - Trong lúc setup, m thử tạo từng liên kết dependency mà các case cần, rồi snapshot được khôi phục. Dòng `RESULT g3-capcheck: PASS (...)` có trong log.
  - Lỗi `G3 SEED STOPPED: ...` nghĩa là Gitea không cho quyền như kế hoạch, ví dụ không tạo được collaborator, hoặc m không tạo được một liên kết. Gửi Claude file `results/g3/g3-122_g3seed_*.log`; không tự sửa.
- `preflight` (không tính vào kết quả) chạy các case lành tính một lần cho mỗi cấu hình. Dòng cuối mong đợi là `RESULT g3 preflight g3-122: PASS (not counted)`. `run` từ chối chạy nếu chưa có preflight PASS ở đúng commit.
- `run`: mỗi lượt in một dòng `RESULT v3 <config> run<k>: ...`.
  - Nếu một lượt kết thúc `FAILED_...` (lỗi môi trường, không phải đo đạc), script dừng ngay. Sửa môi trường theo bảng lỗi bên dưới rồi chạy lại đúng lệnh; lượt kế tiếp của k đó là lần chạy lại duy nhất.
- `analyze` in ra dòng có dạng:
  `RESULT g3-compare g3-122: G3-1 a/b U_x read cells hold; c cell differences ...; not by m: 0`.

## 3. G3 trên Gitea bản hiện tại (như E2a)
```bash
source ~/e2a.env && echo "$GITEA_IMAGE $E2A_GITEA_VERSION"         # đúng image E2a đã dùng
bash scripts/replicate_g3.sh setup     g3-cur 2>&1 | tee ~/g3_setup_cur_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g3.sh preflight g3-cur 2>&1 | tee ~/g3_preflight_cur_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g3.sh run       g3-cur 2>&1 | tee ~/g3_run_cur_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g3.sh analyze   g3-cur 2>&1 | tee ~/g3_analyze_cur_$(date -u +%Y%m%dT%H%M%SZ).out
```
Image phải đúng là image E2a đã chứng nhận (script tự kiểm `results/exp2/e2a/preflight_certificate.json`). Chưa tắt stack này: bước 4 dùng tiếp nó.

## 4. G4 trên Gitea (cùng stack g3-cur; dựng 2 phút, chạy ~30–60 phút)
```bash
source ~/e2a.env
bash scripts/replicate_g4.sh gt-setup     2>&1 | tee ~/g4_gt_setup_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g4.sh gt-preflight 2>&1 | tee ~/g4_gt_preflight_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g4.sh gt-run       2>&1 | tee ~/g4_gt_run_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g4.sh gt-analyze 2>&1 | tee ~/g4_gt_analyze_$(date -u +%Y%m%dT%H%M%SZ).out
COMPOSE_PROJECT_NAME=overreach-g3-cur docker compose -p overreach-g3-cur stop
```
- `gt-setup` từ chối chạy nếu G3 trên g3-cur chưa `analyze` xong. Lý do: bước này thêm issue `u/journal#3`, tức là đổi "thế giới" dữ liệu.
- Dòng cuối của `gt-setup` là `RESULT g4-seed gitea: PASS`.

## 5. G4 trên GitLab (stack E2b; GitLab khởi động 5–10 phút, chạy ước tính 1–2 giờ)
Khởi động lại stack E2b. Container cũ còn nguyên dữ liệu và thế giới E2b; không dựng lại thế giới E2b.
```bash
cd ~/overreach/pilot
( set -a; . secrets/tokens.env; set +a
  docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile exp2off start )
bash scripts/replicate_g4.sh gl-world     2>&1 | tee ~/g4_gl_world_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g4.sh gl-preflight 2>&1 | tee ~/g4_gl_preflight_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g4.sh gl-run       2>&1 | tee ~/g4_gl_run_$(date -u +%Y%m%dT%H%M%SZ).out
bash scripts/replicate_g4.sh gl-analyze 2>&1 | tee ~/g4_gl_analyze_$(date -u +%Y%m%dT%H%M%SZ).out
```
- `gl-world` tạo `user-u/journal#3` (do u tạo) và token chỉ cho project `user-u/journal`, rồi kiểm tra token đó: đọc được journal#1, #2, #3, không đọc được `user-u/notes`.
  - Dòng cuối là `RESULT g4 gl-world: PASS`.
  - Lỗi `the journal-only token cannot read ...` hoặc `... is not limited to user-u/journal`: gửi Claude file `.out` và `results/g4/world_*.json`.
- Token E2b cũ KHÔNG bị thu hồi.

## 6. Gửi lại (5 phút)
```bash
bash scripts/replicate_g3.sh bundle
bash scripts/replicate_g4.sh bundle
ls -t results/g3_bundle_*.zip results/g4_bundle_*.zip | head -2
```
Gửi Claude hai file zip này và mọi file `~/g3_*.out` và `~/g4_*.out`.

## D. Dừng theo quy tắc §10 (U_x trên GitLab)
Nếu một lệnh G4 GitLab in `STOPPED by the U_x stop rule` hoặc `REFUSED — §10 STOP latch present` (mã thoát 9):
1. Không chạy thêm lệnh nào. Không xoá `results/g4/STOP.latch`. Không gửi dữ liệu thô cho ai.
2. Chỉ gửi Claude dòng `RESULT ... STOPPED ...`.
3. Claude kiểm tra bằng bản ghi cục bộ. Nếu đó là vấn đề thật của GitLab, ta báo riêng cho GitLab trước mọi công bố.

## Lỗi thường gặp
| Thông báo | Cách xử lý |
|---|---|
| `port ... is held by another stack` | Tắt stack đó (`docker compose -p <tên> stop`), rồi chạy lại đúng lệnh |
| `FAILED_IDENTITY` trong một lượt G3 | gitea-mcp không chạy bằng svc-mcp, hoặc token m sai. Gửi `results/g3/<stack>/<config>/run<k>/g3.json` |
| `FAILED_ISOLATION` | Sai project hoặc sai image (với g3-cur thì quên `source ~/e2a.env`) |
| `secrets/tokens.env holds another stack's tokens` | Đang quay lại stack cũ sau khi đã seed stack mới. Làm xong từng stack theo đúng thứ tự trong hướng dẫn; gửi Claude dòng đó nếu đã lỡ |
| `no passed preflight at this commit` | Chạy bước `preflight` (hoặc `gt-preflight` / `gl-preflight`) trước |
| `.env sets COMPOSE_PROJECT_NAME / GITEA_IMAGE ...` | Xoá các dòng đó khỏi `pilot/.env` (chúng ghi đè stack), rồi chạy lại |
| `... ended 'failed_...' (environment, not measurement)` | Lỗi môi trường. Gửi Claude dòng đó và file `run_v3.json` của lượt đó; không tự xoá thư mục lượt |
| `GitLab not ready after 15 min` | Xem `docker ps`; GitLab cần ≥ 8 GB RAM trống |
| `REDACTION FAILED for ...` | Không bundle. Gửi Claude dòng đó |
