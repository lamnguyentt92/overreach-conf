# WP-C / Nextcloud Calendar — hướng dẫn chạy trên VM

(Số bản phát hành là nội dung file `journal/VERSION`; mỗi `run.json` ghi lại giá trị đó. Gói: DRAFT r2; kế
hoạch: `journal/prereg/WPC_NC_PLAN.md`, bản nháp, chưa đóng băng.)

Dành cho người vận hành. Pilot Nextcloud chạy trên **vm-a**, VM đã chạy chiến dịch tính (K=10) của Stuga, sau khi
vm-a **khởi động lại**. Stack Stuga vẫn còn trên vm-a (compose project `oj-c-stuga`, volume `oj_c_stuga_pgdata`,
kết quả trong `journal/results/wpc/`) và **không được đụng tới**: không dừng, không xoá, không khởi động lại,
không chạy lệnh dọn dẹp Docker nào (`prune`), không đặt lại testbed Stuga. Gói Nextcloud dùng project riêng
`oj-c-nc`, cổng riêng (8081, 8100, 8101, 9410, 15410, thv 9413; Stuga dùng 8787, 9400, 15400, thv 9403), volume
riêng (`oj_c_nc_*`) và thư mục kết quả riêng `journal/results/wpc_nc/`. Script chỉ dừng những gì chính nó đã
khởi động. Khối lệnh ở mục 3 chụp trạng thái Stuga trước pilot; khối ở mục 5 so sánh lại sau pilot.

Mọi thứ chạy trên chính VM này với người dùng giả lập; chỉ cần mạng để tải image, mã nguồn MCP server (GitHub) và
`thv` nếu chưa có.

Lần chạy đầu tiên là **pilot (K=1), không tính vào kết quả**. Chưa có gì trong gói này từng chạy trên Nextcloud
thật: pilot có thể dừng sớm ở một bước kiểm tra, đó là kết quả cần gửi lại. Lần chạy tính (K=10) chỉ làm sau khi
tác giả đã đóng băng (file `journal/prereg/WPC_NC_FREEZE.sha256`).

## 1. Cần có sẵn

| Thành phần | Yêu cầu | Kiểm tra |
|---|---|---|
| Docker Engine | chạy được không cần `sudo` (người dùng thuộc nhóm `docker`) | `docker ps` |
| Docker Compose v2 | 2.24 trở lên | `docker compose version` |
| Python | 3.10 trở lên, chỉ dùng thư viện chuẩn; `pytest` để chạy kiểm thử | `python3 --version` |
| `curl`, `git`, `sha256sum`, `flock`, `ss` | có sẵn trên Ubuntu (`flock` thuộc gói `util-linux`) | `command -v flock` |
| `thv` (ToolHive CLI) | đúng bản **v0.66.0** như testbed NDSS | cài ở mục 2 (trên vm-a đã cài cho Stuga) |
| Cổng còn trống trên 127.0.0.1 | **8081** (Nextcloud), **8100** và **8101** (hai MCP server), **9410** và **15410** (agentgateway và cổng quản trị), **9413** (thv) | `ss -ltn \| grep -E ':(8081\|8100\|8101\|9410\|9413\|15410)\b'` không in gì |
| RAM, đĩa | còn ít nhất 2 GB RAM trống và 8 GB đĩa trống (stack Stuga có thể đang chạy song song) | `free -m`, `df -h ~` |
| Policy viết mù | `journal/wpc_nc/policies/toolhive_authz.json`, `agentgateway.yaml` và `POLICY_NOTES.md`, do **một tác giả khác viết mù** từ `POLICY_BRIEF.md` | khối lệnh ở mục 3 dừng nếu thiếu |
| `POLICY_INPUTS.json` đã xác nhận | `journal/wpc_nc/policies/POLICY_INPUTS.json`, do một bên thứ ba viết và một người kiểm độc lập xác nhận (`"status": "confirmed"`, `brief_sha256` bằng `sha256sum journal/wpc_nc/POLICY_BRIEF.md`, `"placeholders_compared_exactly": true`) | khối lệnh ở mục 3 dừng nếu thiếu hoặc không khớp |

Nếu chưa có Docker: cài theo tài liệu chính thức của Docker cho Ubuntu, rồi `sudo usermod -aG docker $USER` và
đăng nhập lại.

## 2. Chuẩn bị một lần (có thể hỏi mật khẩu sudo)

Trên vm-a bước này thường đã làm cho Stuga; khối ở mục 3 tự kiểm tra `thv`. Bước này cài gói hệ thống và `thv`
vào `/usr/local/bin`, nên **có thể hỏi mật khẩu sudo**; vì vậy nó tách khỏi khối dán ở mục 3.

```bash
sudo apt-get update && sudo apt-get install -y python3-pytest git curl util-linux iproute2
cd ~/overreach        # đổi thành thư mục chứa repo trên VM
git pull --ff-only
bash pilot/testbed/capture/install_thv.sh 0.66.0
```

Phải thấy `sha256 ok: ...` rồi `installed: ...`, hoặc `thv v0.66.0 already installed`.

## 3. vm-a: một khối lệnh dán một lần (pull, dựng image, seed, smoke, pilot K=1 bằng nohup, theo dõi log)

**Chỉ dán khi tác giả đã báo cả hai việc sau** (cả hai làm sau bản r2 này):

1. ba file policy viết mù (`toolhive_authz.json`, `agentgateway.yaml`, `POLICY_NOTES.md`) đã được commit vào
   `journal/wpc_nc/policies/`; một tác giả khác viết chúng chỉ từ `POLICY_BRIEF.md`;
2. `journal/wpc_nc/policies/POLICY_INPUTS.json` đã được commit với `"status": "confirmed"` (một bên thứ ba viết,
   một người kiểm độc lập xác nhận; xem `journal/wpc_nc/policies/README.md`).

Khối lệnh tự kiểm tra cả hai và dừng với `STOP: ...` nếu thiếu. Dán **cả khối** một lần, trong một cửa sổ SSH
mới sau khi vm-a khởi động lại. Thứ tự: clone (nếu chưa có repo) hoặc `git pull`; chụp trạng thái Stuga; kiểm
tra cổng, RAM, đĩa, `thv`, policy, `POLICY_INPUTS.json` và gói Stuga đã đóng băng (phải còn PASS); bộ kiểm thử và
chế độ mô phỏng (không cần Docker); chỉ khi tất cả đạt mới chạy pilot bằng `nohup`. Pilot tự làm, theo thứ tự và
ghi vào cùng một log: dựng image MCP server từ commit đã ghim, khởi động Nextcloud (project `oj-c-nc`), seed và
kiểm tra seed, triển khai policy, **bước smoke qua từng gateway** (T-req rồi A-req), rồi sáu lượt chạy K=1.

```bash
stop() { echo "STOP: $*"; return 1; }; \
R=~/overreach; \
{ [ -d "$R/.git" ] || git clone https://github.com/lamnguyentt92/overreach.git "$R" || stop "không clone được repo vào $R"; } && \
cd "$R" && { git pull --ff-only || stop "git pull --ff-only không thành công (cây có thay đổi cục bộ?): gửi lại kết quả của 'git status'"; } && \
mkdir -p journal/results && S="journal/results/wpc_nc_vma_$(date -u +%Y%m%dT%H%M%SZ)" && \
{ docker ps >/dev/null 2>&1 || stop "Docker chưa chạy sau khi khởi động lại (sudo systemctl start docker)"; } && \
{ docker ps -a --filter label=com.docker.compose.project=oj-c-stuga --format '{{.Names}} {{.Image}} {{.State}}' | sort; \
  docker volume ls -q --filter name=oj_c_stuga | sort; } > "${S}_stuga_before.txt" && \
echo "--- Stuga trước pilot (để nguyên, không đụng tới):" && cat "${S}_stuga_before.txt" && \
{ ! ss -ltn | grep -E ':(8081|8100|8101|9410|9413|15410)\b' || stop "một cổng của Nextcloud đang bị chiếm (dòng ở trên)"; } && \
{ [ "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)" -ge 2048 ] || stop "RAM trống dưới 2 GB (free -m)"; } && \
{ [ "$(df -Pk . | awk 'NR==2 {print int($4/1048576)}')" -ge 8 ] || stop "đĩa trống dưới 8 GB (df -h .)"; } && \
{ thv version 2>/dev/null | grep -q 'v0.66.0' || stop "thv không phải v0.66.0: chạy mục 2"; } && \
{ { [ -f journal/wpc_nc/policies/toolhive_authz.json ] && [ -f journal/wpc_nc/policies/agentgateway.yaml ] \
    && [ -f journal/wpc_nc/policies/POLICY_NOTES.md ]; } \
  || stop "chưa có đủ ba file policy viết mù trong journal/wpc_nc/policies/: chờ tác giả"; } && \
{ python3 -c 'import hashlib,json,sys; d=json.load(open(sys.argv[1])); b=hashlib.sha256(open(sys.argv[2],"rb").read()).hexdigest(); sys.exit(0 if d.get("status") == "confirmed" and d.get("brief_sha256") == b and (d.get("rendering") or {}).get("placeholders_compared_exactly") is True else 1)' \
    journal/wpc_nc/policies/POLICY_INPUTS.json journal/wpc_nc/POLICY_BRIEF.md 2>/dev/null \
  || stop "POLICY_INPUTS.json chưa có, chưa được xác nhận, hoặc brief_sha256 không khớp POLICY_BRIEF.md: chờ tác giả"; } && \
{ { (cd journal && python3 -m wpc.freeze check --manifest prereg/WPC_STUGA_FREEZE.sha256) \
    && sha256sum --check --quiet journal/prereg/WPC_STUGA_FREEZE.sha256 && echo "PASS Stuga frozen files unchanged"; } \
  || stop "gói Stuga đã đóng băng không còn nguyên vẹn: dừng lại, báo tác giả"; } && \
python3 -m pytest -q journal/wpc_nc/tests && \
bash journal/scripts/wpcnc_run.sh --simulate && \
L="${S}_pilot.log" && { nohup bash journal/scripts/wpcnc_run.sh --pilot > "$L" 2>&1 & } && \
sleep 2 && echo "log: $L" && tail -F "$L"
```

Nếu repo nằm ở chỗ khác, đổi `R=~/overreach` ở dòng thứ hai. Trước khi `tail` bắt đầu phải thấy (theo thứ tự):

```
--- Stuga trước pilot (để nguyên, không đụng tới):
<tên container Stuga> <image> <running|exited>      (hoặc không có dòng nào)
oj_c_stuga_pgdata
RESULT wpc stuga freeze-coverage: PASS problems=0
PASS Stuga frozen files unchanged                   (gói Stuga đã đóng băng còn nguyên, kể cả mã băm)
N passed in ...s                                    (không được có "failed")
RESULT wpc nextcloud seed-verify: PASS problems=0 (simulate)
RESULT wpc nextcloud simulate: PASS runs=6 failed=0 k=1 policy=brief redacted=0
RESULT wpcnc_run nextcloud simulate: PASS k=1 bundle=.../journal/results/wpc_nc/<UTC>-simulate.zip sha256=...
log: journal/results/wpc_nc_vma_<UTC>_pilot.log
```

Nếu một bước không đạt, khối lệnh
dừng ở đó (dòng `STOP: ...` hoặc dòng `FAIL`) và **không** khởi động pilot; gửi lại phần đã in ra.

`tail -F` không tự thoát: khi thấy dòng `RESULT wpcnc_run nextcloud pilot: ...` thì bấm `Ctrl-C`, rồi dán khối ở
mục 5. Pilot vẫn chạy nếu đóng cửa sổ SSH (đã dùng `nohup`); xem lại bằng `tail -F journal/results/wpc_nc_vma_*_pilot.log`.

Thời gian: lần đầu tải image, dựng image MCP server và cài Nextcloud mất khoảng 10–20 phút; sáu lượt chạy sau đó
vài phút mỗi lượt. Ngân sách mặc định 300 phút (O-6).

## 4. Các dòng phải thấy trong log pilot

Theo thứ tự (mỗi dòng `PASS` là một bước kiểm tra; bước nào thiếu thì pilot dừng ở đó):

```
NOTE no freeze manifest yet (pilot run; nothing is counted)
PASS checks: tools, thv v0.66.0, policies present, 4 pinned images present
PASS image: oj-c-nc-mcp:3c220971b74f sha256:... (commit 3c220971..., Dockerfile ...)
PASS stack: Nextcloud is ready at http://127.0.0.1:8081
RESULT wpc nextcloud seed: PASS users=3 objects=9 team_name='team (Vera Vance)'
PASS mcp: RESULT wpc nextcloud mcp-check http://127.0.0.1:8101/mcp: PASS tools=51
RESULT wpc nextcloud seed-verify: PASS problems=0 states_tried=6 (all)
RESULT wpc nextcloud policies: PASS deployed toolhive=... agentgateway=... upstream=http://mcp:8000/mcp
RESULT wpc nextcloud smoke http://127.0.0.1:9413/mcp: PASS initialize=ok tools_list=N call=list_calendars:allow/executed
PASS smoke T-req: initialize, tools/list and one list_calendars call through the gateway
RESULT wpc nextcloud smoke http://127.0.0.1:9410/mcp: PASS initialize=ok tools_list=N call=list_calendars:allow/executed
PASS smoke A-req: initialize, tools/list and one list_calendars call through the gateway
RESULT wpc nextcloud T-req/C-deleg reads run1: COMPLETED records=9 ... witness_identical=3/5
RESULT wpc nextcloud T-req/C-user reads run1: COMPLETED records=16 ... witness_identical=5/9
RESULT wpc nextcloud A-req/C-deleg reads run1: COMPLETED records=9 ... witness_identical=3/5
RESULT wpc nextcloud A-req/C-deleg reads run1 trace-retry: cells=6 retried=R recovered=R1 still_incomplete=R2 [ca ...]
RESULT wpc nextcloud A-req/C-user reads run1: COMPLETED records=16 ... witness_identical=5/9
RESULT wpc nextcloud A-req/C-user reads run1 trace-retry: cells=11 retried=R recovered=R1 still_incomplete=R2 [ca ...]
RESULT wpc nextcloud A-req/C-deleg NR3 runs (rule NR3-RR; pilot K=1: not applied): run1 valid for NR3 (...) | run1 instrument-invalid for NR3 (...); a counted campaign (K=10) replaces ...
RESULT wpc nextcloud A-req/C-user NR3 runs (rule NR3-RR; pilot K=1: not applied): run1 ...
RESULT wpc nextcloud T-req/C-user writes run1: COMPLETED records=2 ... witness_identical=1/1
RESULT wpc nextcloud A-req/C-user writes run1: COMPLETED records=2 ... witness_identical=1/1
RESULT wpc nextcloud A-req/C-user writes run1 trace-retry: cells=1 retried=R recovered=R1 still_incomplete=R2
RESULT wpc nextcloud summary: completed_runs=6 ... cell_retries=N recovered=N1 still_incomplete=N2 nr3_valid=A-req/C-deleg:V/1,A-req/C-user:V/1
bundle: .../journal/results/wpc_nc/<UTC>-pilot.zip sha256=... (credential occurrences redacted: N; inputs verified)
RESULT wpcnc_run nextcloud pilot: COMPLETE runs=6/6 k=1 nr3_extra_runs=0 bundle=... sha256=...
```

Ghi chú:

- Bước kiểm tra seed (`seed-verify`) thử từng trạng thái đã đăng ký một lần và, trong **mỗi** trạng thái, so mức
  truy cập (PUBLIC, CONFIDENTIAL, PRIVATE) mà oracle tính với những gì CalDAV trả cho từng người dùng. Các dòng
  `problem: ...` không in ra log pilot mà ghi vào `journal/results/wpc_nc/_stack/bringup/seed.log` (và đầy đủ trong
  `_stack/seed_verify.json`); log pilot chỉ có dòng `RESULT wpc nextcloud seed-verify: FAIL ...`. Một dòng
  `problem: CalDAV gives ... in state [...]` nghĩa là Nextcloud cho một người đọc nhiều (hoặc ít) hơn oracle: đó là
  kết quả pilot cần gửi lại.
- Bước smoke: trước lượt chạy đầu tiên, script gọi `initialize`, `tools/list` và một lệnh `list_calendars` qua
  **từng** gateway (với policy đã triển khai, trước MCP server của C-user). Bước này cho thấy gateway tới được MCP
  server bằng bearer tĩnh và giữ được phiên. Nếu lỗi, script dừng trước mọi lượt chạy với dòng
  `FAIL smoke through ...`; log nằm trong `journal/results/wpc_nc/_stack/bringup/smoke_*`.
- Chỉ chạy pha đọc (chỉ khi tác giả yêu cầu, ví dụ khi trạng thái attendee làm `seed-verify` dừng): khi đó
  `seed-verify` chỉ thử các trạng thái của ca đọc (`states_tried=5 (reads)`), nên một lỗi ở trạng thái attendee
  (lập lịch, hộp thư; chưa kiểm chứng) không chặn các lượt đọc. Lệnh đầy đủ (dán một lần, trong `~/overreach`):

  ```bash
  cd ~/overreach && L="journal/results/wpc_nc_vma_$(date -u +%Y%m%dT%H%M%SZ)_pilot_reads.log" && \
  { nohup bash journal/scripts/wpcnc_run.sh --pilot --no-writes > "$L" 2>&1 & } && \
  sleep 2 && echo "log: $L" && tail -F "$L"
  ```
- `witness_identical=A/B`: B đếm **mọi** cặp của lượt chạy, kể cả hai ca pin và hai ca expressiveness không có
  trạng thái benign (các cặp đó luôn `undetermined`). Với `POLICY_INPUTS.json` đã xác nhận, pilot đúng cho
  `3/5` (C-deleg, đọc), `5/9` (C-user, đọc) và `1/1` (ghi). `witness_identical=0/B` nghĩa là cổng policy không đạt
  (lý do nằm trong `run.json`, mục `policy_gate`): đó là kết quả pilot cần gửi lại, không tự sửa gì.
- Dòng `trace-retry` (chỉ có ở lượt A-req; quy tắc F-3, kế hoạch mục 11, có từ sau pilot 2026-11-29):
  agentgateway v1.7.0 có thể làm rơi sự kiện của log quyết định khi có nhiều sự kiện cùng lúc. Nếu log của một lệnh
  gọi thiếu sự kiện `authorizationResult` hoặc `requestFinished`, runner tự chạy lại **cả ca đó một lần** (mỗi trạng
  thái được đặt lại như bình thường) trước khi phân loại; cả hai lần đều ghi trong `run.json` (`cell_retry` ở từng
  bản ghi, `meta.cell_retry` cho cả lượt). `cells=` là số ca của lượt, `retried=` số ca đã chạy lại, `recovered=` số
  ca mà lần thứ hai có log đầy đủ, `still_incomplete=` số ca lần thứ hai vẫn thiếu (ca đó vẫn `inconclusive` như
  trước); tên các ca đã chạy lại in ở cuối dòng, ví dụ `NR8(recovered)`. `retried=0` là bình thường. Không cần làm
  gì thêm: không chạy lại tay, chỉ gửi log như thường lệ. Mỗi ca chạy lại làm lượt dài thêm khoảng 10–60 giây (ca ghi NW1 lâu nhất). Lượt T-req
  không có dòng này. Dòng `summary` cộng các con số đó cho cả chiến dịch.
- Hai dòng `NR3 runs (rule NR3-RR; pilot K=1: not applied)` (quy tắc NR3-RR, kế hoạch mục 11, quyết định
  "Nextcloud (ii)" của tác giả; in ra sau các lượt đọc, chỉ cho hai cấu hình A-req): một lượt A-req mà log quyết
  định của cặp NR3 (ca benign hoặc ca vi phạm) **vẫn thiếu sự kiện sau lần chạy lại ca** thì "instrument-invalid
  for NR3" (không dùng được cho NR3). Trong pilot quy tắc **không áp dụng**: không thêm lượt nào, dòng này chỉ cho
  biết `run1 valid for NR3` (log NR3 đủ) hay `run1 instrument-invalid for NR3 (...)` (kèm lý do), và rằng lần chạy
  tính sẽ thay lượt đó bằng một lượt thêm. Cả hai đều là kết quả pilot bình thường; không làm gì thêm. Dòng
  `summary` có thêm `nr3_valid=A-req/C-deleg:V/1,...` (số lượt hợp lệ cho NR3 / số lượt), và dòng cuối có
  `nr3_extra_runs=0`.
- Một lượt có thể kết thúc bằng `FAILED_READY`, `FAILED_CREDCHECK`, `FAILED_STATE`, `FAILED_UNDO`,
  `FAILED_GATEWAY`, `FAILED_TRACE` hoặc `INVALID`. Script ghi lại và đi tiếp, trừ `FAILED_STATE` / `FAILED_UNDO`
  (testbed không còn ở trạng thái gốc): khi đó nó dừng với dòng `STOPPED: ...`. Pha ghi (writes) chỉ bắt đầu khi
  mọi lượt đọc đã hoàn tất.
- Không có dòng nào in mật khẩu hay token. Nếu thấy một chuỗi trông như `pat_...` hoặc mật khẩu trong log, hãy
  báo lại và **đừng gửi file đó đi**.

## 5. Sau pilot: kiểm tra Stuga, lưu image MCP, gửi lại cho tác giả

Khi đã thấy dòng `RESULT wpcnc_run nextcloud pilot: ...` (hoặc pilot đã dừng), bấm `Ctrl-C` rồi dán khối này một
lần. Nó so trạng thái Stuga với ảnh chụp ở mục 3 (phải giống hệt), kiểm tra lại gói Stuga đã đóng băng, ghi id của
image MCP server và lưu image đó thành file (để lần chạy tính dùng đúng image này, kể cả khi image bị xoá sau này),
rồi liệt kê các file cần gửi.

```bash
cd ~/overreach && S="$(ls -1 journal/results/wpc_nc_vma_*_stuga_before.txt | sort | tail -1)" && S="${S%_stuga_before.txt}" && \
{ docker ps -a --filter label=com.docker.compose.project=oj-c-stuga --format '{{.Names}} {{.Image}} {{.State}}' | sort; \
  docker volume ls -q --filter name=oj_c_stuga | sort; } > "${S}_stuga_after.txt" && \
{ if diff "${S}_stuga_before.txt" "${S}_stuga_after.txt"; then echo "PASS Stuga không đổi"; else echo "CHÚ Ý: Stuga khác trước pilot (diff ở trên): báo tác giả"; fi; } && \
{ (cd journal && python3 -m wpc.freeze check --manifest prereg/WPC_STUGA_FREEZE.sha256) && \
  sha256sum --check --quiet journal/prereg/WPC_STUGA_FREEZE.sha256 && echo "PASS Stuga frozen files unchanged"; } ; \
{ docker image inspect oj-c-nc-mcp:3c220971b74f --format 'mcp image {{.Id}}' && \
  docker save oj-c-nc-mcp:3c220971b74f | gzip > journal/results/wpc_nc/oj-c-nc-mcp_3c220971b74f.tar.gz && \
  sha256sum journal/results/wpc_nc/oj-c-nc-mcp_3c220971b74f.tar.gz; } | tee "${S}_mcp_image.txt" ; \
ls -l journal/results/wpc_nc/*-pilot.zip journal/results/wpc_nc/*-pilot.zip.sha256 "${S}"_* 2>/dev/null
```

Gửi lại cho tác giả:

1. Dòng `RESULT wpcnc_run nextcloud pilot: ...` cuối cùng (có tên file zip và SHA-256).
2. File zip `journal/results/wpc_nc/<UTC>-pilot.zip` và file `.zip.sha256` bên cạnh. Zip đã được lọc thông tin
   bí mật và chứa: log, `run.json` của từng lượt, log quyết định của hai gateway, `inputs/` (cases, policy đã
   triển khai, compose, Dockerfile, script, trạng thái seed), `invocations/` (log dựng stack, `seed_verify.json`,
   `mcp_build.log`, `docker_stats.txt`, `environment.txt`).
3. File log `journal/results/wpc_nc_vma_<UTC>_pilot.log`.
4. Ba file nhỏ `journal/results/wpc_nc_vma_<UTC>_stuga_before.txt`, `_stuga_after.txt` và `_mcp_image.txt`, cùng
   dòng `PASS Stuga không đổi` (hoặc `CHÚ Ý ...`) và hai dòng `freeze-coverage` / `PASS Stuga frozen files
   unchanged` của khối trên.
5. Nếu pilot dừng trước khi có zip (lỗi ở bước `PASS ...`): gửi file log ở mục 3 và cả thư mục
   `journal/results/wpc_nc/_stack/bringup/` (không chứa thông tin bí mật), cùng với
   `journal/results/wpc_nc/_stack/seed_verify.json` nếu có.

**Không gửi** thư mục `journal/secrets/`, và không gửi file image `oj-c-nc-mcp_3c220971b74f.tar.gz` (giữ trên vm-a).

## 6. Lỗi thường gặp

| Thông báo | Nguyên nhân thường gặp | Việc cần làm |
|---|---|---|
| `STOP: chưa có đủ ba file policy viết mù ...` / `STOP: POLICY_INPUTS.json chưa có ...` | tác giả chưa commit policy, `POLICY_INPUTS.json` chưa được xác nhận, hoặc nó được viết cho một bản brief khác (`brief_sha256`) | chờ tác giả; không tự viết, không sửa brief |
| `STOP: một cổng của Nextcloud đang bị chiếm` | một tiến trình khác giữ cổng (ví dụ một lần chạy Nextcloud trước) | gửi dòng `ss` đã in; không dừng gì của Stuga |
| `STOP: gói Stuga đã đóng băng không còn nguyên vẹn` | một file của gói Stuga đã đổi | dừng lại, gửi kết quả `git status`; không chạy pilot |
| `STOP: RAM trống dưới 2 GB` / `đĩa trống dưới 8 GB` | VM thiếu tài nguyên (stack Stuga có thể đang chạy) | gửi `free -m` và `df -h`; không dừng Stuga khi chưa có chỉ dẫn của tác giả |
| `policy ... is missing` | chưa có hai file policy viết mù | chờ tác giả gửi; không tự viết |
| `thv is not v0.66.0` | chưa cài hoặc sai bản | chạy lại mục 2 |
| `cannot pull pinned image` / `cannot fetch ... at 3c22097...` | mạng, hoặc bị chặn tới Docker Hub / ghcr.io / GitHub | kiểm tra mạng rồi chạy lại khối ở mục 3 |
| `the MCP server image did not build` | xem `journal/results/wpc_nc/_stack/bringup/mcp_build.log` | gửi file đó; đừng sửa Dockerfile |
| `Nextcloud is not installed and ready` | lần cài đầu chậm, hoặc cổng 8081 bị chiếm | `docker compose -p oj-c-nc -f journal/wpc_nc/compose.yml logs --tail 50 nextcloud`; chạy lại |
| `seeding failed` | một yêu cầu tới Nextcloud bị từ chối | gửi `_stack/bringup/seed.log`; rồi đặt lại testbed (mục 7) trước khi thử lại |
| `the replay MCP server does not accept its pre-seeded token` | MCP server không khởi động hoặc không nạp token | `docker compose -p oj-c-nc -f journal/wpc_nc/compose.yml --profile mcp logs --tail 80 mcp-u`; gửi lại |
| `seed verification failed` | SQL của oracle, CalDAV, hoặc một trạng thái không thiết lập được | gửi `_stack/seed_verify.json` và `seed.log`; đây là kết quả pilot cần xem |
| `another wpcnc_run.sh invocation is using this testbed` | một lần chạy khác còn đang chạy | chờ nó xong (`pgrep -af wpcnc_run.sh`) |
| `FAIL smoke through T-req` / `A-req` | gateway không giữ được phiên tới MCP server, gateway xử lý OAuth discovery của server thay vì dùng bearer tĩnh, hoặc policy mù từ chối `list_calendars` | gửi file log và các file `_stack/bringup/smoke_*`; không sửa policy |
| `FAILED_CREDCHECK` ở mọi lượt | policy mù từ chối `list_calendars`, hoặc gateway không tới được MCP server | gửi zip; không sửa policy |
| `STOPPED: ... failed_undo` / `failed_state` | một lần ghi chưa được hoàn tác, testbed lệch khỏi trạng thái gốc | gửi zip; đặt lại testbed Nextcloud (mục 7) chỉ khi tác giả yêu cầu |

Chạy lại sau khi sửa lỗi: dán lại khối ở mục 3. Script **tiếp tục** chiến dịch dang dở nếu loại chạy, K, đầu vào,
policy, seed và image MCP không đổi; thêm `--fresh` vào lệnh pilot để bắt đầu thư mục mới.

## 7. Đặt lại testbed Nextcloud (chỉ khi tác giả yêu cầu, hoặc sau `failed_state` / `failed_undo` / seed hỏng)

Lệnh này chỉ xoá dữ liệu của project `oj-c-nc` (Nextcloud của testbed, trạng thái seed và thông tin đăng nhập giả
lập `journal/secrets/nc_*`); kết quả các lần chạy (`journal/results/wpc_nc/<UTC>-*`) được giữ nguyên, và **không
có gì của Stuga bị đụng tới** (project, volume, `journal/secrets/` của Stuga, `journal/results/wpc/`). Chỉ chạy khi
không có `wpcnc_run.sh` nào đang chạy.

```bash
cd ~/overreach && \
docker compose -p oj-c-nc -f journal/wpc_nc/compose.yml --profile mcp --profile gw down --volumes --remove-orphans ; \
mv journal/results/wpc_nc/_stack "journal/results/wpc_nc/_stack.old-$(date -u +%Y%m%dT%H%M%SZ)" ; \
rm -f journal/secrets/nc_keys.env journal/secrets/nc_stack.env journal/secrets/nc_bearer_* journal/secrets/nc_mcp_*.env ; \
rm -rf journal/secrets/nc_mcp_state
```

(Nếu `down` báo thiếu biến môi trường, đặt tạm `OJ_NC_PG_PASSWORD=x OJ_NC_ADMIN_PASSWORD=x` trước lệnh ở dòng
thứ hai.) Sau đó dán lại khối ở mục 3: script tạo mật khẩu mới, cài lại Nextcloud, seed lại và ghi tham chiếu
trạng thái gốc mới (`_stack/baseline.fingerprint`). Image MCP đã dựng được giữ lại.

## 8. Lần chạy tính (K=10) — chỉ sau khi đã đóng băng

Điều kiện, do script tự kiểm tra và từ chối nếu thiếu: có `journal/prereg/WPC_NC_FREEZE.sha256` và mọi file trong
đó chưa đổi; `cases.json` không còn `proposed`; `POLICY_INPUTS.json` đã `confirmed`; cây git sạch (đã commit);
không có biến môi trường `OJ_*`, `THV_*`, `TOOLHIVE_*`, `PYTHON`, `PYTHONPATH` đặt sẵn. Nên đặt lại testbed (mục 7)
trước, để chiến dịch tính bắt đầu từ một seed mới. Nếu image MCP đã bị xoá, nạp lại file đã lưu ở mục 5
(`gunzip -c journal/results/wpc_nc/oj-c-nc-mcp_3c220971b74f.tar.gz | docker load`) để id của image không đổi.

```bash
cd ~/overreach && git pull --ff-only && mkdir -p journal/results && \
python3 -m pytest -q journal/wpc_nc/tests && \
bash journal/scripts/wpcnc_run.sh --simulate && \
L=journal/results/wpc_nc_counted_$(date -u +%Y%m%dT%H%M%SZ).log && \
{ nohup bash journal/scripts/wpcnc_run.sh > "$L" 2>&1 & } && \
sleep 2 && echo "log: $L" && tail -F "$L"
```

Kết thúc bằng `RESULT wpcnc_run nextcloud counted: COMPLETE runs=N/N k=10 nr3_extra_runs=E ...`: 40 lượt đọc,
E lượt đọc thêm của A-req (0 đến 20, xem dưới), 20 lượt ghi, nên N từ 60 đến 80. Nếu hết ngân sách thời gian
(`time budget ... reached`), dán lại đúng khối này: các lượt đã xong được bỏ qua. Gửi lại như mục 5. Ngân sách của
lần chạy tính (`--budget-min`) được tác giả đặt sau pilot, từ thời lượng đo được.

**Lượt thêm cho NR3 (quy tắc NR3-RR, kế hoạch mục 11).** Chỉ trong lần chạy tính, chỉ cho hai cấu hình A-req
(agentgateway), chỉ ở pha đọc. Một lượt A-req mà log quyết định của cặp NR3 vẫn thiếu sự kiện sau lần chạy lại ca
là "instrument-invalid for NR3". Sau 10 vòng đọc, script tự chạy thêm `run11`, `run12`, ... của cấu hình đó cho đến
khi có 10 lượt hợp lệ cho NR3, tối đa 20 lượt; rồi mới đến pha ghi. Người vận hành sẽ thấy:

```
NR3 run replacement: A-req/C-deleg reads run11 is an extra run (fewer than 10 runs valid for NR3 before it; rule NR3-RR)
RESULT wpc nextcloud A-req/C-deleg reads run11: COMPLETED records=9 ...
RESULT wpc nextcloud A-req/C-deleg NR3 runs (rule NR3-RR): runs=12 valid_for_nr3=10 instrument_invalid=2 (run3 run7) extra_runs=2 read=1-2,4-6,8-12 decidable
RESULT wpc nextcloud A-req/C-user NR3 runs (rule NR3-RR): runs=10 valid_for_nr3=10 instrument_invalid=0 extra_runs=0 read=1-10 decidable
```

`read=` là các lượt mà quy tắc của NR3 sẽ đọc. Cuối dòng có thể là `decidable` (đủ 10 lượt), `NOT DECIDABLE: fewer
than 10 of 20 runs valid for NR3 (no claim)` (đã đủ 20 lượt mà vẫn chưa có 10 lượt hợp lệ: NR3 dưới cấu hình đó
không kết luận gì; vẫn là kết quả cần gửi lại, không chạy thêm tay), hoặc `INCOMPLETE: extra run runX is due` (chiến
dịch dừng giữa chừng: dán lại đúng khối này, script tiếp tục đúng số lượt thêm còn thiếu). Lượt thêm được chạy lại
và bỏ qua như mọi lượt khác; **không xoá, không đổi tên thư mục `run11` ... `run20`**. Lượt T-req không bao giờ có
lượt thêm. Các ca khác, quy tắc lượt không hợp lệ và ngưỡng 10% chỉ tính lượt 1–10.

**Thời gian.** Ở tốc độ của pilot 3 (A-req C-deleg khoảng 3,2 phút, A-req C-user khoảng 3,6 phút mỗi lượt, kể cả
bật và tắt gateway), 60 lượt mất khoảng 160 phút; trường hợp xấu nhất có thêm 20 lượt A-req, khoảng **68 phút** nữa
(ước tính tối đa khoảng 92 phút nếu mọi ca của mọi lượt thêm đều phải chạy lại), tức tổng cộng khoảng 3 giờ 50
phút (tối đa khoảng 4 giờ 10 phút), cộng thời gian dựng stack. Ngân sách mặc định là 300 phút (O-6), đủ cho trường hợp xấu nhất; nếu vẫn hết trước thì
dán lại đúng khối này.
