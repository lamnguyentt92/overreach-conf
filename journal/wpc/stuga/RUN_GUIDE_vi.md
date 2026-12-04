# WP-C / Stuga — hướng dẫn chạy trên VM

(Số bản phát hành là nội dung file `journal/VERSION`; mỗi `run.json` ghi lại giá trị đó.)

Dành cho người vận hành trên một VM Ubuntu mới (22.04 hoặc 24.04, x86-64, RAM 8 GB, còn trống ít nhất 20 GB đĩa).
Mọi thứ chạy trên chính VM này với người dùng giả lập; không liên hệ hệ thống bên ngoài nào ngoài việc tải
image và `thv` lần đầu.

Lần chạy đầu tiên là **pilot (K=1), không tính vào kết quả**. Lần chạy tính (K=10) chỉ làm sau khi tác giả đã
đóng băng danh sách ca, dự đoán, policy và mã (file `journal/prereg/WPC_STUGA_FREEZE.sha256`).

## 1. Cần có sẵn

| Thành phần | Yêu cầu | Kiểm tra |
|---|---|---|
| Docker Engine | chạy được không cần `sudo` (người dùng thuộc nhóm `docker`) | `docker ps` |
| Docker Compose v2 | 2.24 trở lên | `docker compose version` |
| Python | 3.10 trở lên, chỉ dùng thư viện chuẩn; `pytest` để chạy kiểm thử | `python3 --version` |
| `curl`, `git`, `sha256sum`, `flock` | có sẵn trên Ubuntu (`flock` thuộc gói `util-linux`) | |
| `thv` (ToolHive CLI) | đúng bản **v0.66.0** như testbed NDSS | cài ở mục 2 |
| Cổng còn trống trên 127.0.0.1 | **8787** (Stuga), **9400** và **15400** (agentgateway và cổng quản trị), **9403** (thv) | `ss -ltn \| grep -E ':(8787\|9400\|9403\|15400)\b'` không in gì |
| Hai file policy | `journal/wpc/stuga/policies/toolhive_authz.json` và `agentgateway.yaml`, do **một tác giả khác viết mù** từ `POLICY_BRIEF.md` | script báo lỗi nếu thiếu |

Nếu chưa có Docker: cài theo tài liệu chính thức của Docker cho Ubuntu, rồi `sudo usermod -aG docker $USER` và
đăng nhập lại. Nếu chưa có pytest: `sudo apt-get install -y python3-pytest`.

## 2. Chuẩn bị một lần (có thể hỏi mật khẩu sudo)

Bước này cài `thv` vào `/usr/local/bin`, nên **có thể hỏi mật khẩu sudo**; vì vậy nó tách khỏi khối dán ở mục 3.

```bash
cd ~/overreach        # đổi thành thư mục chứa repo trên VM
git pull --ff-only
bash pilot/testbed/capture/install_thv.sh 0.66.0
```

Phải thấy `sha256 ok: ...` rồi `installed: ...`, hoặc `thv v0.66.0 already installed`.

## 3. Một khối lệnh dán một lần: kiểm tra, chạy pilot bằng nohup, theo dõi log

Dán **cả khối** này một lần. Nó chạy bộ kiểm thử và chế độ mô phỏng (không cần Docker); chỉ khi cả hai đạt mới
khởi động pilot trên stack thật bằng `nohup`, rồi theo dõi log bằng `tail -F`.

```bash
cd ~/overreach && mkdir -p journal/results && \
python3 -m pytest -q journal/wpc/tests && \
bash journal/scripts/wpc_run.sh stuga --simulate && \
L=journal/results/wpc_stuga_pilot_$(date -u +%Y%m%dT%H%M%SZ).log && \
{ nohup bash journal/scripts/wpc_run.sh stuga --pilot > "$L" 2>&1 & } && \
sleep 2 && echo "log: $L" && tail -F "$L"
```

Trước khi `tail` bắt đầu phải thấy (từ kiểm thử và mô phỏng):

```
N passed in ...s                        (không được có "failed")
RESULT wpc stuga seed-verify: PASS problems=0 (simulate)
RESULT wpc stuga simulate: PASS runs=10 failed=0 k=1 policy=brief redacted=0
RESULT wpc_run stuga simulate: PASS k=1 bundle=.../journal/results/wpc_stuga/<UTC>-simulate.zip sha256=...
```

Nếu kiểm thử hoặc mô phỏng không đạt thì khối lệnh **dừng ngay ở đó**: pilot không được khởi động và `tail`
không chạy. Gửi phần đầu ra cho tác giả. Mỗi lần chạy ghi vào một file log mới (tên có dấu thời gian, in ở dòng
`log: ...`), nên `tail` không bao giờ hiện log của lần chạy cũ.

`Ctrl+C` chỉ thoát `tail`, không dừng pilot. Xem lại log bất cứ lúc nào:
`tail -F ~/overreach/journal/results/wpc_stuga_pilot_<UTC>.log` (file mới nhất).

Pilot gồm 10 lượt: 6 lượt đọc (2 gateway × 3 kiểu khóa), rồi — chỉ khi cả 6 lượt đọc đã xong — 4 lượt ghi (W1;
không có K-scope). Lần đầu còn có bước seed, trong đó script **chờ Stuga lập chỉ mục** (tới vài phút). Thời gian
dự kiến 30–90 phút; giới hạn mặc định 240 phút (`--budget-min M` để đổi). Nếu bị ngắt, chạy lại riêng dòng
`nohup ... --pilot ...`: script tự chạy tiếp đợt cũ, bỏ qua các lượt đã xong, **chỉ khi** loại lần chạy, K,
file đầu vào, policy và seed đều giống hệt; nếu khác, nó mở một đợt mới.

## 4. Các dòng phải thấy trong log pilot

```
PASS checks: tools, thv v0.66.0, policies present, 3 pinned images present
NOTE no freeze manifest yet (pilot run; nothing is counted)
PASS stack: Stuga is ready at http://127.0.0.1:8787
RESULT wpc stuga seed: PASS workspace=ws-... pages=10 keys=3 database=yes
RESULT wpc stuga seed-verify: PASS problems=0
RESULT wpc stuga policies: PASS cedar=... agentgateway=...
RESULT wpc stuga T-req/K-user reads run1: COMPLETED records=16 candidate_p=... claim_bearing_candidate_p=... inconclusive=... invalid=0 removed=... removed_with_positive_evidence=... witness_identical=.../10
... (một dòng RESULT cho mỗi lượt: T-req và A-req × K-user, K-shared, K-scope; rồi các lượt "writes")
RESULT wpc summary: completed_runs=10 other_runs=0 configs=6 claim_bearing_candidate_p=... invalid=0 removed=... removed_with_positive_evidence=... rules_fired=...
RESULT wpc_run stuga pilot: COMPLETE runs=10/10 k=1 bundle=.../journal/results/wpc_stuga/<UTC>-pilot.zip sha256=...
```

Ghi chú:
- `database=NO` ở dòng seed nghĩa là không tạo được cơ sở dữ liệu cho ca SR5 (các ca khác vẫn chạy); hãy báo lại.
- Các con số `candidate_p`, `inconclusive`, `witness_identical` là **kết quả đo**, không phải tiêu chí đạt/không
  đạt: đừng sửa gì để "làm đẹp" chúng. Dòng cuối là `COMPLETE` hay `INCOMPLETE` đều gửi về.
- `invalid=` phải là 0. Một lượt mà mọi bản ghi đều `invalid` (không gọi được gì) kết thúc với trạng thái
  `INVALID`, không phải `COMPLETED`, và không được tính là lượt đã xong.
- `rules_fired=SR5-R1` nghĩa là quy tắc đã đăng ký trước cho SR5 được áp dụng (lỗi tiềm năng của backend, báo cho
  nhà cung cấp); đó là kết quả, không phải lỗi chạy.
- Một lượt không có bằng chứng gateway dùng đúng khóa (`FAILED_CREDCHECK`) là lượt **không hợp lệ**; không có
  tùy chọn nào để bỏ qua kiểm tra này.

## 5. Gửi lại cho tác giả

1. File zip và file SHA-256 ở dòng `RESULT wpc_run ...` cuối cùng:
   `journal/results/wpc_stuga/<UTC>-pilot.zip` và `<UTC>-pilot.zip.sha256`. Zip đã chứa đúng các file đầu vào
   (ca, policy mù và policy đã triển khai, compose, script), commit git và `git status`.
2. Log nohup: `journal/results/wpc_stuga_pilot_<UTC>.log` (file in ở dòng `log: ...`).
3. Mức dùng RAM (tài liệu Stuga không ghi con số): chạy một lần khi stack đang lên
   `docker stats --no-stream > journal/results/wpc_stuga_docker_stats.txt` và gửi kèm.

**Không gửi và không dán ở đâu** thư mục `journal/secrets/` (khóa API và mật khẩu của testbed). Script đã xóa mọi
giá trị khóa khỏi log trước khi đóng gói; zip không chứa `journal/secrets/`.

## 6. Lỗi thường gặp

| Dòng trong log | Ý nghĩa | Cách xử lý |
|---|---|---|
| `FAIL thv is not installed` / `thv is not v0.66.0` | thiếu hoặc sai bản ToolHive | làm lại mục 2 |
| `FAIL policy ... is missing` | chưa có policy viết mù | chờ tác giả gửi hai file policy; không tự viết |
| `FAIL cannot pull pinned image ...` | không tải được image theo digest | kiểm tra mạng rồi chạy lại |
| `FAIL Stuga is not ready at .../ready` | node chưa sẵn sàng sau 3 phút (cổng 8787 bận, hoặc mật khẩu cơ sở dữ liệu không khớp sau khi đặt lại dở dang) | `docker compose -p oj-c-stuga -f journal/wpc/stuga/compose.yml logs --tail 50 node`; gửi cho tác giả |
| `FAIL cannot read the node's setup code` | không đọc được `/data/setup-code` trong container | `docker compose -p oj-c-stuga -f journal/wpc/stuga/compose.yml logs node \| grep -i setup`, chép mã vào `journal/results/wpc_stuga/_stack/setup-code` (một dòng), chạy lại |
| `FAIL seeding failed` (trong `seed.log`: `index not settled`, `stored title is not the seeded title`, `seed verification failed`) | Stuga chưa lập chỉ mục kịp, hoặc tiêu đề/quyền đọc không như thiết kế | gửi thư mục `journal/results/wpc_stuga/_stack/bringup/`; workspace có thể đã tạo dở: chỉ đặt lại (mục 7) khi tác giả yêu cầu |
| `RESULT wpc stuga seed-verify: FAIL` | quyền đọc, tiêu đề, liên kết hoặc khóa trong cơ sở dữ liệu không khớp thiết kế | gửi `journal/results/wpc_stuga/_stack/seed_verify.json`; chưa chạy tiếp |
| `RESULT wpc stuga policies: FAIL ...` | policy có placeholder lạ hoặc thiếu phần đầu của người vận hành | gửi dòng lỗi cho tác giả |
| `... FAILED_READY gateway ... does not answer` | gateway không trả lời `initialize` | gửi zip (thư mục `pdp/` của lượt đó có `thv_debug.log` hoặc `agentgateway.log`) |
| `... FAILED_GATEWAY ...` | tiến trình `thv` của lượt đó không còn chạy (không thoát kịp, cổng 9403 còn bận, hoặc chết giữa lượt); lượt không hợp lệ | chạy lại dòng `nohup` (script tự chạy lại lượt đó); nếu lặp lại, gửi zip |
| `... FAILED_CREDCHECK ...` | không có bằng chứng gateway dùng đúng khóa của kiểu khóa đang đo; lượt không hợp lệ | gửi zip; không có cách bỏ qua |
| `STOPPED: read phase incomplete ...` | còn lượt đọc chưa xong nên pha ghi không được bắt đầu | gửi zip; chạy lại sau khi tác giả xử lý |
| `STOPPED: ... failed_undo` hoặc `failed_state` | một lần ghi không hoàn tác được, hoặc trạng thái testbed không còn là baseline (kể cả `stale baseline reference`) | dừng; gửi zip; chỉ đặt lại testbed (mục 7) khi tác giả yêu cầu |
| `... FAILED_UNDO ...`, trong `run.json` có `undo.detail` dạng `after undo and <số giây đã chờ>s (limit 120s): ...` | sau khi hoàn tác và chờ tối đa 120 giây, văn bản của trang (đọc qua API) hoặc chỉ mục của Stuga vẫn chưa đúng như trước khi ghi. `undo.text_diff` ghi rõ: `identical: true` = văn bản đã về như cũ, chỉ mục chưa chạy kịp; `identical: false` = văn bản thật sự khác (có vị trí khác đầu tiên và `whitespace_only`). Nếu có `an index job failed for good for page ...` thì một việc lập chỉ mục của Stuga đã hỏng hẳn | dừng; gửi zip |
| `... FAILED_STATE the baseline reference baseline.fingerprint was written by an older harness ...` | file tham chiếu do bản mã cũ ghi, không có mã băm văn bản từng trang nên pha ghi không được phép chạy | đặt lại testbed (mục 7) khi tác giả xác nhận, rồi chạy lại từ đầu |
| `... FAILED_STATE the live text of page(s) [...] (read through the API) differs ...` | văn bản đang nằm trong Stuga khác với lúc seed dù chỉ mục chưa đổi (một lần ghi chưa được hoàn tác, hoặc còn chờ Stuga ghi xuống) | dừng; gửi zip; đặt lại testbed (mục 7) khi tác giả xác nhận |
| `FAIL another wpc_run.sh invocation is using this testbed (lock ...)` | đang có một lần chạy khác trên cùng testbed | chờ lần chạy đó xong (`tail -f` log của nó); không chạy hai lần song song |
| `STOPPED: ... no run.json ...; the testbed state is unknown` | một lượt chạy kết thúc mà không ghi được `run.json` | dừng; gửi zip (có `runner.err` trong thư mục lượt đó) |
| `... FAILED_STATE baseline differs from the reference of this seed after the index went quiet: the text of page(s) [...] differs from the seed ...` | script đã chờ chỉ mục của Stuga chạy xong rồi mới so; văn bản của trang nêu tên vẫn khác lúc seed (một lần ghi trước đó không được hoàn tác đúng từng byte) | dừng; gửi zip; đặt lại testbed (mục 7) khi tác giả xác nhận |
| `... FAILED_STATE baseline not established: index not quiet after 90s: ...` hoặc `an index job failed for good ...` | hàng đợi chỉ mục của Stuga còn việc chưa xong sau 90 giây, hoặc có việc lập chỉ mục bị hỏng hẳn | `docker compose -p oj-c-stuga -f journal/wpc/stuga/compose.yml logs --tail 80 node`; gửi zip kèm đoạn log đó |
| `STOPPED: time budget ... reached` | hết thời gian cho phép | chạy lại dòng `nohup` (tự chạy tiếp) hoặc thêm `--budget-min 480` |

Các tùy chọn khác: `--no-writes` (bỏ pha ghi W1), `--fresh` (bắt đầu một đợt mới thay vì chạy tiếp). Chỉ khi tác
giả yêu cầu, và **chỉ cho pilot** (lần chạy tính từ chối mọi biến môi trường `OJ_*`): `OJ_THV_FLAGS=""` đặt trước
lệnh để bỏ cờ `--stateless` của `thv`. Biến như vậy được ghi vào `invocations/<UTC>/environment.txt`.
agentgateway chạy dưới uid của người vận hành để đọc file khóa (quyền 0600); nếu nó không khởi động được
(`FAILED_READY` ở mọi lượt A-req) thì **không có tùy chọn thay thế**: gửi zip, tác giả sẽ sửa trong mã.

Lưu ý: năm trang ở trạng thái baseline nằm trong thùng rác của Stuga, và Stuga xóa hẳn thùng rác sau **30 ngày**.
Nếu stack bị bỏ quá 30 ngày thì phải đặt lại và seed lại (mục 7).

## 7. Đặt lại testbed (chỉ khi tác giả yêu cầu)

Script không bao giờ tự xóa dữ liệu. Để seed lại từ đầu, người vận hành tự làm các việc sau (xóa **chỉ** dữ liệu
của testbed Stuga này). Thư mục `_stack` chứa cả seed, policy đã triển khai và file tham chiếu
`baseline.fingerprint`, nên chuyển nó đi là đủ để lần chạy sau lấy baseline mới:

```bash
cd ~/overreach
docker compose -p oj-c-stuga -f journal/wpc/stuga/compose.yml --profile gw down -v
mv journal/results/wpc_stuga/_stack journal/results/wpc_stuga/_stack.old-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p journal/secrets/old && mv journal/secrets/stuga_* journal/secrets/old/
```

Nếu `mv` thư mục `_stack` báo thiếu quyền (dữ liệu do container tạo), dùng `sudo mv`. Sau khi đặt lại, lần chạy
kế tiếp tự mở một đợt mới (seed khác nên không chạy tiếp đợt cũ); thêm `--fresh` nếu muốn chắc chắn. Nếu chỉ
`baseline.fingerprint` bị báo `stale` mà **không** đặt lại gì, đừng xóa file: gửi zip cho tác giả.

## 8. Lần chạy tính (K=10) — chỉ sau khi đã đóng băng

Khi tác giả báo đã có `journal/prereg/WPC_STUGA_FREEZE.sha256` và đã `git pull`:

```bash
cd ~/overreach && git status --short && \
L=journal/results/wpc_stuga_k10_$(date -u +%Y%m%dT%H%M%SZ).log && \
{ nohup bash journal/scripts/wpc_run.sh stuga --budget-min 360 > "$L" 2>&1 & } && \
sleep 2 && echo "log: $L" && tail -F "$L"
```

`git status --short` phải không in gì về `journal/` hay `pilot/harness/`. Script tự từ chối chạy nếu: cây mã không
sạch (kể cả file chưa theo dõi), chưa có file đóng băng, file đóng băng không liệt kê đủ mọi file đầu vào, một
file đã đóng băng bị đổi, `cases.json` còn ở trạng thái `proposed`, hoặc có biến môi trường ghi đè (`OJ_*`,
`PYTHON`, `PYTHONPATH`, `OVERREACH_PILOT_HARNESS`, `TOOLHIVE_*`). Dòng cuối mong đợi:
`RESULT wpc_run stuga counted: COMPLETE runs=100/100 k=10 bundle=... sha256=...` (60 lượt đọc + 40 lượt ghi).
Gửi lại như mục 5.

**Thời gian.** Ước tính từ pilot 4 (10 lượt mất 21 phút): 100 lượt mất khoảng **3 giờ 45 phút** (đọc khoảng
1 giờ 46 phút, ghi khoảng 1 giờ 57 phút vì mỗi lần ghi phải chờ Stuga khoảng 31 giây). `--budget-min 360` cho
phép tối đa 6 giờ; mặc định của script (240 phút) quá sát nên luôn dùng dòng lệnh trên.

**Chạy tiếp.** Nếu log kết thúc bằng `STOPPED: time budget ...` hoặc máy bị ngắt giữa chừng, dán lại **đúng khối
lệnh trên**: script tự nhận ra đợt đang dở (cùng mã, cùng seed, cùng policy), bỏ qua các lượt đã xong và chạy
lại lượt chưa xong; thư mục của lượt hỏng được giữ lại với đuôi `.failed-N`. Mỗi lượt chỉ được chạy lại **một
lần**: nếu cùng một lượt hỏng lần thứ hai, hoặc log có `failed_undo`, `failed_state` hay `no run.json`, thì dừng
và gửi zip cho tác giả, không chạy lại nữa và không thêm `--fresh`.
