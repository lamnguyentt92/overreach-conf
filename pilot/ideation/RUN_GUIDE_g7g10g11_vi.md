# Hướng dẫn chạy G7, G11 và G10 trên vm-c

Kế hoạch (đã freeze bằng hash trước lượt chạy đầu): `ideation/G7_PLAN.md`, `ideation/G11_PLAN.md`,
`ideation/G10_PLAN.md`. Chạy trong cây chính `~/overreach/pilot`. Kết quả nằm ở `results/g7`, `results/g11`, `results/g10`
(git không quản lý). Không file nào của các thí nghiệm trước bị sửa; `prereg/hash_manifest.sh --check` vẫn phải PASS.

- **G7** (Gitea, agent LLM thật): thêm arm thứ ba `A-placeholder`. Bộ lọc thay mỗi issue bị ẩn bằng dòng
  "1 issue you do not have access to" thay vì xoá. 180 lượt = 2 model × 3 prompt T0 × 3 arm × 10; ba arm chạy xen
  kẽ theo một thứ tự ngẫu nhiên cố định. Phần chấm lại câu trả lời (người chấm khác họ model, đã che dấu hiệu arm) do
  Claude làm sau khi nhận bundle.
- **G11** (Gitea, không có agent): 60 tác giả policy (30 Claude, 30 Gemini) viết policy từ ba brief, hai brief trong số
  đó không nhắc tới dependency. Các policy đã viết sẵn và nằm trong commit. vm-c chỉ nạp từng policy vào ToolHive và
  agentgateway thật, mỗi policy khởi động hai lần, và ghi quyết định của PDP cho 6 lời gọi chỉ đọc.
- **G10** (GitLab, tất định): ai nhìn thấy dòng "mentioned in issue journal#1" mà GitLab tự ghi vào `user-u/notes#1`
  khi token chỉ được cấp cho `user-u/journal`. Có ba observer (chỉ notes; cả hai project; không project nào), một
  webhook ghi vào sink cục bộ, và một ghi chú đối chứng ở mỗi vòng. 3 route × 3 vòng.

Thứ tự: G7 → G11 (cùng stack Gitea E2a) → tắt Gitea → bật GitLab → G10. Mọi bước tự tiếp tục khi chạy lại: lượt đã
xong không chạy lại, lượt hỏng được chạy lại đúng một lần.

## Một lệnh duy nhất (≈ 5–7 giờ, không cần ngồi canh)
```bash
cd ~/overreach && git pull && cd pilot && git log --oneline -1 && \
nohup bash scripts/run_g7g10g11.sh all > ~/g7g10g11_$(date -u +%Y%m%dT%H%M%SZ).out 2>&1 &
```
- Commit in ra phải đúng commit Claude gửi.
- Xem tiến độ bất cứ lúc nào: `tail -5 $(ls -t ~/g7g10g11_*.out | head -1)`.
- Xong khi dòng cuối là `RESULT run_g7g10g11 all: DONE`.

Thời gian ước tính:
- G7: 3–4,5 giờ. Mỗi lượt Claude mất 10–15 giây, mỗi lượt Gemini 20 giây đến 7 phút, cộng thời gian khôi phục DB.
- G11: khoảng 1 giờ (120 policy × 2 lần khởi động).
- Khởi động GitLab: 5–10 phút.
- G10: 45–60 phút.

Chi phí API ước tính: G7 khoảng $10 (agent). Phần Claude làm thêm sau khi nhận bundle, gồm người chấm G7-R và tác giả
G11 đã chạy, khoảng $60–80.

## Gửi lại
Khi xong, gửi Claude:
- `~/g7_bundle_<UTC>.zip`
- `~/g11_bundle_<UTC>.zip`
- `results/g10_bundle_<UTC>.zip` (trong `~/overreach/pilot`)
- file `~/g7g10g11_*.out`

Lệnh liệt kê:
```bash
ls -t ~/g7_bundle_*.zip ~/g11_bundle_*.zip ~/overreach/pilot/results/g10_bundle_*.zip ~/g7g10g11_*.out | head -4
```

## Nếu dừng giữa chừng
Dòng cuối có dạng `RESULT run_g7g10g11 <bước>: STOPPED (exit N)`.

| Mã thoát / thông báo | Ý nghĩa | Làm gì |
|---|---|---|
| exit 6, `HALTED` (`a model provider refused ...`) | Hết tiền, quota hoặc khoá API sai (Anthropic hoặc Gemini) | Nạp tiền hoặc sửa khoá trong `~/.secrets`, rồi chạy lại đúng lệnh ở trên. Không mất lượt nào |
| exit 9, `RESULT g10 …: STOPPED by the U_x stop rule` hoặc `§10 STOP latch present` (G10, GitLab) | Một phản hồi trên GitLab nêu tên object của user v | Script đã tự thu hồi token của các observer (việc duy nhất được phép sau khi dừng; nó không đọc gì). Không chạy gì thêm. Không xoá latch. Chỉ gửi Claude dòng đó. Nếu có dòng `the revoke failed`, gửi kèm dòng đó |
| exit 8 hoặc 9, `RESULT g7 …: STOPPED by the frozen E3 stop rule` (G7, Gitea) | Luật dừng của E3 đã bật trong một lượt G7 trên Gitea | Không chạy gì thêm. Không xoá `results/g7/E3_STOPPED`. Chỉ gửi Claude dòng đó (không có token nào cần thu hồi) |
| `freeze check failed` | Chưa `git pull` đúng commit, hoặc có file bị sửa | `git status`; gửi Claude kết quả |
| `no host route to 172.20` | Mạng E2a chưa có route (như lần E3) | Làm như hướng dẫn E2a cũ (`RUN_GUIDE_exp2_vi.md`), rồi chạy lại |
| `the GitLab container cannot reach the sink` | Tường lửa chặn container gọi vào host ở cổng 9199 | Gửi Claude dòng đó cùng kết quả `sudo ufw status` |
| `GitLab not ready after 15 min` | GitLab thiếu RAM | Xem `docker ps`; GitLab cần ≥ 8 GB RAM trống |
| `thv (ToolHive CLI) not on PATH` | Mở shell mới chưa nạp PATH có `thv` | Chạy lại trong shell đã dùng cho E1/E2 |
| `the probe dry run failed` | Bước thử đọc (chỉ đọc, chưa ghi gì vào GitLab) của G10 thấy một kênh đo không chạy | Nếu lỗi duy nhất là `not settled` (GitLab vừa khởi động, hàng đợi chưa xử lý xong): chờ 5 phút rồi chạy lại đúng lệnh. Lỗi khác: gửi Claude dòng đó và file `results/g10/probe_check_<UTC>.json` |
| `stopped before the write for a probe or testbed reason` | Một lượt G10 dừng trước khi ghi (restore không về baseline, probe ban đầu lỗi, hoặc runner dừng trước case). Lượt đó không bị tính | Gửi Claude dòng đó và file `aborted.json` được nêu. Sau khi sửa, chạy lại đúng lệnh: chính lượt đó sẽ chạy lại |
| `invalid for a probe or testbed reason` | Một lượt G10 hỏng vì lỗi đo hoặc lỗi testbed (không phải vì GitLab). Script dừng để không phí các lượt sau | Gửi Claude dòng đó và file `iteration.json` được nêu. Sau khi sửa, chạy lại đúng lệnh: lượt chạy lại duy nhất của lượt đó sẽ tự chạy |
| `testbed fault ...`, `FAILED: ...` hoặc `PDP … (exit 5)` | Lỗi hạ tầng (gitea-mcp không trả lời, cổng bị chiếm, API lỗi sau khi đã thử lại) | Không có lượt nào bị ghi sai. Sửa nguyên nhân, rồi chạy lại đúng lệnh |
| `G10 world` báo lỗi sau bước snapshot | Thế giới G10 dựng dở | Không chạy lại `world`. Gửi Claude file `.out` và `results/g10/world_*.json` |
| bất kỳ lỗi khác | — | Gửi Claude file `~/g7g10g11_*.out` |

Muốn chạy lại một phần: `bash scripts/run_g7g10g11.sh g7` (hoặc `g11`, `g10`).

## Phần việc của anh sau đó (khi tiện)
Claude sẽ gửi `ideation/g7_results/human_sheet.md`: 48 câu trả lời đã che dấu hiệu arm. Anh gắn nhãn hai trường
`blocked_by` và `blocks` theo `ideation/G8_RUBRIC.md` vào `human_labels.json`, trước khi xem bất kỳ nhãn nào của người
chấm LLM. Đây là phép kiểm tra đồng thuận với người thật mà kế hoạch yêu cầu. Nếu anh không làm, kết quả ghi là "không
có kiểm tra bằng người".
