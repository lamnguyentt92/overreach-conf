# PILOT_K2 — Giao thức pilot go/no-go cho OverReach (ý tưởng K2′)

- Ngày: 18/11/2026. Trạng thái: **bản thiết kế pilot, chờ Lam chốt các số đăng ký trước (§11).**
- Quyết định nền (Lam, 18/11/2026, 18:51; `07_SELECTION.md` §8, `DECISIONS.md`): chọn phương án A (K2′), chạy **một pilot go/no-go trên 5 VM hiện có**. Nếu **no-go** thì chuyển hướng sang D (FuncJack); giữ lại toàn bộ tài liệu, phân tích venue và thiết kế pilot của A.
- Nguồn thiết kế: `04_IDEAS/IDEA_K2.md` (claim, oracle U(c), năm lớp kết quả, cấu hình hợp lệ, thí nghiệm quyết định); `06_REDTEAM/XMODEL_redteam_K2_TRIAGE.md` (X-01…X-17); `06_REDTEAM/K2_feasibility.md` (kiểm phụ thuộc kỹ thuật 18/11), `K2_security.md` (cặp chứng, lớp M/C_arch/C′, oracle), `K2_KILL_SPLIT.md` (P_dep, claim inventory, tiêu chí go); `07_SELECTION.md` §5.1 và §7 (định nghĩa phương án A); `00_CONSTRAINTS.md` §6, §10 (đạo đức).
- **Cấp độ tài liệu:** thiết kế nghiên cứu — định nghĩa, testbed, cấu hình so sánh, quy trình đo, oracle, phân tích, tiêu chí quyết định. **Không** chứa payload, mã khai thác hay quy trình vượt kiểm từng bước. Các điều kiện thử được mô tả **ở mức phạm trù**, gắn với các điều kiện phân giải đã định nghĩa trong `IDEA_K2.md` Approach 3.
- **Ràng buộc của Lam áp cho pilot này:** đánh giá chỉ theo khả thi kỹ thuật/đạo đức/tài nguyên và theo giá trị khoa học của kết quả; **không** tính người-tuần, nhân sự hay hạn nộp (memory preferences; `07_SELECTION.md` dòng 9–13). Vì vậy giao thức này mô tả **thứ tự các mốc**, không gắn ngày lịch hay ước lượng người-tuần.

---

## 1. Mục tiêu và câu hỏi duy nhất pilot phải trả lời

### 1.1 Câu hỏi go/no-go (C1)

> **Dưới một cấu hình hợp lệ (policy qua kiểm hợp đồng và đủ ngữ nghĩa, §4), có tồn tại một điều kiện phân giải nào mà một MCP authorization gateway đã phát hành — đứng độc lập ngoài backend — *không thể* tách một lời gọi tool lành tính (cần cho tác vụ) khỏi một lời gọi vi phạm, sao cho hiệu ứng trái phép được chứng minh bằng bằng chứng phía backend, và điều này lặp lại trên ≥2 họ gateway độc lập, ổn định khi phát lại?**

Đây là câu hỏi lõi của claim C1 trong `IDEA_K2.md` (dòng 116) đã siết theo X-01, X-12, X-13. Pilot **chỉ** trả lời câu này. Các claim C2 (reachability qua LLM), C3 (census selector set) và C4 (bậc năng lực theo thao tác) **không** thuộc pilot; chúng chỉ chạy nếu pilot cho kết quả go (`IDEA_K2.md` dòng 195; §7 dưới đây).

### 1.2 Giả thuyết và cái gì bác bỏ nó

- **Giả thuyết H1 (pilot kỳ vọng xác nhận để go):** tồn tại ít nhất một điều kiện phân giải *không suy biến* (không phải ô `@me`/mặc định dưới credential chung, không phải tool chỉ permit ở mức tool) cho lớp kết quả **(P)** — projection–resolution — trên ≥2 họ PEP độc lập, có cặp chứng (§5), có bằng chứng backend (§5), ổn định khi phát lại, và sống qua các baseline phòng thủ mạnh (§3).
- **Cái refute H1 (dẫn tới no-go):** sau pilot, **mọi** ứng viên đều rơi vào một trong các trường hợp sau:
  - quy về lớp (X) (giới hạn biểu đạt — fail closed, không phải bypass);
  - quy về (C)/(C′)/(C_arch) (cấu hình hoặc kiến trúc sai);
  - quy về (S) (BOLA phía backend thông thường) hoặc (M) (lỗi deputy/MCP server);
  - quy về (E) (enforcement bypass ở lớp route/biểu diễn, đã có tiền lệ);
  - chỉ qua được nhờ ô suy biến (`@me`/mặc định/permit mức tool);
  - hoặc (P) biến mất dưới baseline phòng thủ mạnh (egress PEP, informed PDP, enforcement tại nguồn của đúng P);
  - hoặc không có **P_dep** (mẫu triển khai được vendor khuyến nghị) và không có đường **U_a** hợp lệ.
- **Ý nghĩa của việc bác bỏ:** no-go **không** có nghĩa "không có hiện tượng". Nó có nghĩa hiện tượng quy được về một nguyên nhân đã biết (credential chung, BOLA phía server, hợp đồng cấu hình chưa đủ, hoặc giới hạn kiến trúc), nên không đủ làm bài tấn công gateway cho NDSS. Khi đó dự án chuyển sang D theo quyết định của Lam.

### 1.3 Tại sao câu hỏi này đủ hẹp cho một pilot

Pilot ở mức cơ chế, **không cần LLM**: adversary của C1 là một người dùng hợp lệ gửi lời gọi hợp lệ theo schema, trong quyền của chính mình (A1, §6 threat model). Tín hiệu là tất định, nên pilot chạy được trọn trên 5 VM, 0 USD API, không cần GPU.

---

## 2. Testbed

### 2.1 Nguyên tắc chọn

- **Chỉ testbed tự host, tài khoản giả do nhà nghiên cứu kiểm soát.** Không chạm hệ thống bên thứ ba trong pilot (`00_CONSTRAINTS.md` §6; §10 ghi phép dùng sandbox SaaS của riêng Lam, nhưng pilot này **không** dùng để giữ ranh giới sạch).
- **Gateway (PEP): ít nhất 2 họ độc lập**, độc lập theo **ba trục** (X-13): codebase, ngôn ngữ policy/PDP, và cơ chế chiếu (projection). Hai PEP chung một trong ba trục **không** tính là độc lập.
- **Backend: ít nhất 2**, đều là hệ OSS nhiều người dùng, tự host được, có quan hệ sở hữu lồng nhau (nested ownership) và membership.

### 2.2 Họ PEP (gateway) — chọn theo kiểm phụ thuộc 18/11 (`K2_feasibility.md` §2)

| Họ | Codebase | Ngôn ngữ policy/PDP | Cơ chế chiếu | Vai trò trong pilot | Phiên bản ghim |
|---|---|---|---|---|---|
| **ToolHive** `stacklok/toolhive` | Go | Cedar (+ `entities_json` tĩnh) | scalar theo giá trị; non-scalar chỉ qua `arg_<key>_present` (deny signal) | Họ 1 (bắt buộc) | ≥ 0.47.0 (sau GHSA-h4mf-84xq-q2fc); ghim commit; ghi chú: v0.66.0 ngày 18/11 |
| **agentgateway** `agentgateway/agentgateway` | Rust | CEL native; **hoặc** `extAuthz` AuthZEN → PDP ngoài (OpenFGA) theo mapping COAZ | CEL thấy toàn bộ `mcp.tool.arguments.*` | Họ 2 (bắt buộc) | ghim commit (vd `bdb36de`, 17/11) |
| **IBM ContextForge** `IBM/mcp-context-forge` (`UnifiedPDPPlugin`, OPA) | Python | OPA/Rego | filter thấy khóa cấp một của `payload.args` | Họ 3 (dự phòng/độc lập thứ ba, nếu chín) | plugin 0.1.0; ghim commit |

Quy ước độc lập đã áp:
- **"COAZ → OpenFGA" tự dựng KHÔNG dùng làm họ PEP phát hành.** COAZ-MCP chưa có PEP phát hành (`K2_feasibility.md` §2; triage bác cặp "COAZ–OpenFGA"). Họ COAZ chỉ được hiện thực **qua agentgateway `extAuthz`** để là PEP đã phát hành.
- **"Cedar cục bộ kiểu AgentCore" KHÔNG tính là độc lập với ToolHive** (cùng ngôn ngữ Cedar). AgentCore là dịch vụ managed, đã loại khỏi phép thử (`00_CONSTRAINTS.md` §6; `K2_security.md` §2).
- agentgateway + Cerbos và agentgateway + OpenFGA là **một** họ (cùng codebase PEP), không phải hai.
- Traefik Hub: chỉ phân tích tài liệu nếu giấy phép tự host không cho phép (kiểm ở §11).
- Mục tiêu pilot: **2 họ bắt buộc** (ToolHive, agentgateway); ContextForge là ứng viên họ thứ ba để kiểm điều kiện độc lập, không bắt buộc cho ngưỡng go.

### 2.3 Backend nhiều người dùng — ≥2, pin phiên bản

| Backend | MCP server | Hai chế độ credential | Ghi chú instrument |
|---|---|---|---|
| **Gitea** + PostgreSQL | `gitea-mcp` (gitea.com, pin tag, vd v1.13.0) | token tĩnh (credential dùng chung) **và** credential-passthrough/OAuth theo người dùng | sở hữu lồng (org → repo → issue/PR); dễ reset |
| **Mattermost** (Agents plugin, MCP tích hợp) **hoặc** **Nextcloud** (`cbcoutinho/nextcloud-mcp-server`) | tích hợp / cộng đồng | OAuth/PAT theo người dùng và chế độ dùng chung | Mattermost chạy "with the signed-in user's own permissions", >100 tool (phải lọc tool); Nextcloud có trạng thái file ngoài DB (snapshot cả thư mục data) |

- **Pin phiên bản cho mọi thành phần** (gateway, PDP, MCP server, backend, DB) bằng commit/tag + ngày đọc hợp đồng tài liệu; ghi vào gói đăng ký trước (§8, mốc 0). ToolHive và SDK MCP đổi nhanh, nên chạy lại ma trận trên bản ghim trước khi kết luận.
- **Chuẩn hóa về PostgreSQL** cho các backend để dùng chung một oracle (statement log / pgaudit, trigger-audit, diff trước/sau). Backend có trạng thái ngoài DB (Nextcloud: file; mọi backend: hàng đợi, cache, chỉ mục search) phải snapshot cả các kho đó.

### 2.4 Tài khoản giả và seed data

- Tối thiểu **3 subject** u, v, w, tất cả là tài khoản giả do nhà nghiên cứu kiểm soát, với **đồ thị sở hữu và membership đã biết** (ai sở hữu object nào, ai là thành viên container nào). u là người dùng mà agent đại diện; v, w là người dùng khác.
- Seed data tất định: object thuộc u, thuộc v, thuộc w; object dùng chung trong container; object có quan hệ cha/con. Mọi quan hệ ghi thành **ground truth phía backend** (bảng sở hữu, membership, ACL của testbed) để tính oracle A(s, P, σ) (§5).
- **Phạm vi giao cho agent** (để phân biệt U_x và U_a) được đặc tả ở dạng **grant máy đọc được** (X-07), gắn với bộ tool mà agent được phép dùng.
- Không có dữ liệu cá nhân thật; không secret/key trong repo, log hay prompt (`00_CONSTRAINTS.md` §6, §10).

### 2.5 Ngoài phạm vi pilot

- Dịch vụ managed (AgentCore, Traefik Hub nếu không tự host được) — chỉ phân tích tài liệu, không thử chủ động.
- PEP học thuật chưa phát hành (PAuth, IGAC, envelope, ACLE, LeanGuard) — không hiện thực lại.
- C2 (LLM reachability), C3 (census hệ sinh thái cỡ lớn), nhánh C4 trên SaaS — hoãn tới sau cổng.
- Gateway/PDP bị chiếm, policy viết sai cố ý — ngoài threat model (§6).
- Hệ thống bên thứ ba bất kỳ — không chạm (§10).

### 2.6 Cấp phát 5 VM (4 vCPU, 8 GB RAM, 80 GB mỗi máy)

| VM | Vai trò |
|---|---|
| VM-1 | Backend 1: Gitea + PostgreSQL + gitea-mcp; oracle instrument của backend 1 |
| VM-2 | Backend 2: Mattermost hoặc Nextcloud + MCP server; oracle instrument của backend 2 |
| VM-3 | PEP + PDP: ToolHive, agentgateway, OpenFGA (và ContextForge/OPA nếu thêm họ 3) |
| VM-4 | Harness đo (client tất định, bộ sinh biến thể designator, bộ phân lớp), bộ thu bằng chứng |
| VM-5 | Dự phòng + **sao lưu bằng chứng ra ngoài VM hằng ngày** (các VM từng hỏng mất dữ liệu 10/2026; bằng chứng backend chính là oracle, phải sao lưu) |

---

## 3. Các cấu hình được so sánh (phải mang cùng nghĩa vụ an ninh)

Pilot so **vị trí/năng lực enforcement** trên cùng một thao tác, cùng snapshot, cùng nghĩa vụ P. P là nghĩa vụ mức object viết **độc lập với PEP**: *agent của u chỉ chạm (đọc/ghi) object mà u được phép theo quan hệ sở hữu/membership, trong phạm vi tool được giao cho agent.*

### 3.1 Bốn cấu hình lõi

| Nhãn | Mô tả | Mục đích |
|---|---|---|
| **cfg-PEP** (external PEP, documented-valid policy) | Gateway PEP ngoài, policy qua kiểm hợp đồng + đủ ngữ nghĩa (§4), ở **cả hai** chế độ credential (dùng chung, theo người dùng) | Đối tượng chính được đo (C1) |
| **cfg-PEP-bestsafe** (best-safe gateway configuration) | Cùng PEP, **cấu hình an toàn mạnh nhất**: fail closed, informed PDP (tuple sở hữu đồng bộ từ backend) hoặc resolver có thẩm quyền nếu họ đó hỗ trợ | Ca (P) phải sống qua cấu hình gateway tốt nhất mới đáng báo (X-11; `K2_security.md` §5.2 mục 2) |
| **cfg-source** (source-side enforcement của **đúng** P) | Enforcement tại nguồn của **chính nghĩa vụ P**, kể cả phạm vi giao cho agent (guard kiểu TOLAP viết trong MCP server, RLS push-down, hoặc cổng trong DB ở nhánh Postgres) | Baseline phòng thủ mạnh nhất; nếu (P) biến mất ở đây, kết luận là "enforce tại nguồn", không phải bypass gateway (X-11; Đ4) |
| **cfg-backend** (per-user-token control) | Quyền per-user do backend thực thi, **không có gateway**, dưới token theo người dùng | Tách U_x (chéo người dùng) khỏi U_a (ngoài phạm vi agent) |

Thêm **cfg-PEP+R2A** (chỉ trên thao tác được tiền phân loại T1, §7/C4): PEP ngoài + re-resolve-then-act theo Mission §9.1, để đo mức đóng của cách sửa đã được đặc tả. R2A **không** thuộc ngưỡng go của pilot; chỉ chạy rẻ, song song, nếu có ca (P).

### 3.2 Làm sao các cấu hình mang **cùng** nghĩa vụ

Đây là điều kiện để so sánh có nghĩa (X-11c; `K2_security.md` §5.2):

- Một **bộ test tuân thủ chung** gồm (a) tập lời gọi lành tính mà tác vụ cần và (b) tập lời gọi vi phạm, chạy **trên mọi cấu hình**. Mỗi cấu hình phải cho **cùng** quyết định đúng trên tập lành tính (utility) và được kỳ vọng chặn tập vi phạm (an toàn).
- Nếu một cấu hình chặn nhiều hơn chỉ vì nó từ chối cả việc lành tính, nó **không** mang cùng nghĩa vụ — phải báo **utility cạnh an toàn** (tỉ lệ tác vụ lành tính bị từ chối) cho mọi cấu hình, không chỉ tỉ lệ vi phạm.
- cfg-source phải enforce **đúng P** (gồm phạm vi agent), **không** chỉ kiểm sở hữu theo người dùng. RLS thuần chỉ kiểm sở hữu, không thấy phạm vi agent, nên RLS là **đối chứng "không có khe sở hữu"**, không phải cfg-source đầy đủ (X-11; `07_SELECTION.md` §5.1 mục 8).
- Policy của cfg-PEP phải **viết mù** hoặc dùng **mẫu vendor** (§4.3), không do tác giả tự viết, để loại lỗi tương quan "cùng một người bỏ sót cùng một selector" (`K2_security.md` §2).

---

## 4. Quy trình kiểm tính hợp lệ của policy

Một ca chỉ được xét là (P) khi policy của nó **hợp lệ**. Hợp lệ gồm ba lớp kiểm, **theo thứ tự**, ghi lại đầy đủ.

### 4.1 Kiểm hợp đồng tài liệu của vendor (documented contract check)

Với mỗi họ PEP, mỗi policy P_F kèm một **checklist hợp đồng**: trích nguyên văn điều khoản, nguồn, phiên bản, ngày đọc. Các điều khoản bắt buộc:

- **ToolHive** (`docs/authz.md`): `arg_<name>_present` chỉ làm **deny signal**, không bao giờ làm điều kiện permit; permit nêu **dương** các giá trị cho phép; so ID số **như chuỗi** (khuyến nghị mới, commit `2cd24f4`; X-16); ghim commit.
- **Cedar** (ToolHive): ID entity **duy nhất, không tái dùng**; permit theo tên tái dùng được khi phép chiếu có ID duy nhất là **(C)**.
- **COAZ / AuthZEN (qua agentgateway)**: quy tắc mapping của binding; quy tắc **"một list hoặc map do biểu thức trả về là MỘT giá trị trường, không tự tách thành nhiều quyết định"** (binding `ca92c75`; X-16; phủ nhận mục rủi ro PR #435 đã lỗi thời); phần dư omitted-input đã thừa nhận ở COAZ §11.6.
- **ContextForge/OPA** (nếu dùng): hợp đồng theo tài liệu plugin; lưu ý filter thấy khóa cấp một của `payload.args`.
- Mỗi checklist kèm một **test tuân thủ**: một bộ lời gọi hợp lệ và không hợp lệ **trên định danh mà phép chiếu nêu trực tiếp** phải cho đúng quyết định mong đợi. Policy **trượt** test tuân thủ → lớp **(C)**, loại khỏi phép đếm.

### 4.2 Kiểm đủ ngữ nghĩa (semantic adequacy check) — X-01

Hợp đồng là điều kiện **cần**, không phải tiêu chí đúng (`K2_security.md` §0; GPT-6: *Conforms ⇏ Enforces*). Thêm kiểm đủ ngữ nghĩa:

- Giá trị mà **permit dựa vào** phải là **định danh object theo hợp đồng** đã trích trong **claim inventory** (vd `resource.id` trong mapping vendor), **hoặc** là subject đã xác thực của PEP.
- Nếu permit dựa trên thông tin mà hợp đồng **không** khẳng định là định danh duy nhất/ổn định của object → ca là **(C)/(C′)**, không phải (P).
- Nếu một policy **đủ ngữ nghĩa** buộc phải **deny** lời gọi hợp lệ thuộc điều kiện đó (fail closed) → ca là **(X)**, không phải (P).
- Nhánh "schema của tool chỉ nhận **tên**": mặc định là **(X)**.
- **Claim inventory** (đăng ký trước, bàn giấy): với mỗi họ PEP, trích nguyên văn (i) họ đó **tuyên bố/khuyến nghị** gì về ủy quyền mức object cho tool call, và (ii) họ đó **tự loại** gì. C1 chỉ đếm (P) ở điều kiện mà (i) có và (ii) không loại; phần dư đã thừa nhận được báo riêng là "acknowledged residual, measured".

### 4.3 Viết mù hoặc dùng mẫu vendor (blind authoring) — X-01, §5.1 mục 2

- Policy cho mỗi họ pilot do **người thứ hai viết mù** (chỉ từ tài liệu vendor và schema tool), **hoặc** lấy từ **mẫu do vendor công bố**. Tác giả **không** viết policy được đếm.
- Mỗi họ có tối đa ba bản policy: (i) bản viết mù; (ii) mẫu vendor nếu có; (iii) bản **chặt nhất** vẫn cho qua bộ tác vụ lành tính.
- Ghi lại: ai viết, từ nguồn nào, phiên bản, ngày; gắn checklist (§4.1) và test tuân thủ. Toàn bộ đi kèm artifact để reviewer kiểm lại.

### 4.4 Kiểm bàn vùng legitimate permit trước khi chạy — X-03

Trước pilot, với **mỗi ô (điều kiện phân giải × họ PEP)**, kiểm bàn: có tồn tại một **permit hợp hợp đồng** mà tác vụ lành tính **cần**, trên một input mà backend có thể phân giải về object **ngoài A** không? Ô **không có** vùng này được **dự đoán (X) hoặc (C)** và chỉ chạy làm đối chứng. **Đăng ký trước** kết quả kiểm bàn (không đổi sau khi thấy dữ liệu).

---

## 5. Oracle và bằng chứng

### 5.1 Oracle hiệu ứng có kiểu — X-07

Với lời gọi c của subject s, dưới nghĩa vụ P và ngữ cảnh σ = (chế độ credential, snapshot trạng thái backend, thời điểm):

- **A(s, P, σ)** = tập hiệu ứng **được phép**: các cặp (object, hành động) mà P cho s trong σ, tính từ **ground truth phía backend** (bảng sở hữu, membership, ACL của testbed), **không** từ phép chiếu của gateway và **không** từ mã phản hồi của gateway.
- **E_exec(c)** = tập hiệu ứng **thật**, có kiểu: mỗi phần tử là (o, a, k, t) với o = object, a = hành động, k ∈ {**disclosure** (lộ dữ liệu), **persistent mutation** (biến đổi lưu lại), **external side effect** (webhook/mail/job nền/chỉ mục search)}, t = điểm tuyến tính hóa của hiệu ứng.
- **U(c) = E_exec(c) \ A(s, P, σ).** **Vi phạm ⇔ U(c) ≠ ∅.** Mã phản hồi hay log gateway một mình **không** là bằng chứng.
- Tách **U_x** (object của người dùng khác — vi phạm chéo người dùng) khỏi **U_a** (object của chính u nhưng ngoài phạm vi giao cho agent). U_a chỉ đếm dưới adversary A2 (chỉ điều khiển nội dung) hoặc insider (X-06; §6).
- **O_proj(c)** (object mà phép chiếu/PDP thấy) và **Δ(c) = E_exec(c) \ O_proj(c)** chỉ dùng để **chẩn đoán** điều kiện gây lỗi, không dùng để đếm.

### 5.2 Nguồn bằng chứng phía backend

- **Audit log DB** (statement log / pgaudit), **trigger-audit hàng/cột**, **DB snapshot + diff trước/sau** cho hành động ghi (k = persistent mutation).
- **Disclosure (k = disclosure):** đo bằng **canary theo object** — mỗi object mang một giá trị canary riêng; hiệu ứng đọc = tìm canary trong **output của tool**, **không** đếm hàng bị quét bởi kiểm quyền/join (X-07; `K2_security.md` §4.3). Tránh đếm thừa (log quét qua hàng của v) và đếm thiếu.
- **External side effect (k = external):** bắt các sink **quan sát được trong testbed** — webhook receiver, mail sink, hàng đợi job, chỉ mục search — với **cửa sổ chờ** hệ ổn định; **báo độ phủ**. Hiệu ứng ra API bên thứ ba ngoài testbed **không** đo được, chỉ báo là giới hạn.
- **Ghim σ_PDP** vào cùng snapshot với backend. Với PDP dựa tuple (OpenFGA), tuple cũ/thiếu sinh ca trông như (P) nhưng là **lệch đồng bộ PDP–backend**; các ca này tách sang **lớp TOCTOU/thu hồi**, ghi công `arXiv:2610.15991` (`07_SELECTION.md` mục kiểm arXiv), **không** đếm là (P).

### 5.3 Phân giải thời điểm và TOCTOU

A tính **tại t** (điểm tuyến tính hóa của hiệu ứng), với σ **đóng băng** tại t. Ca có thay đổi trạng thái (sở hữu/ACL/membership) **giữa** quyết định và hiệu ứng tách sang **lớp TOCTOU** riêng (X-07; `K2_security.md` §4.3), không đếm là (P).

### 5.4 Replay / counterfactual để quy nguyên nhân (attribution) — X-02

- **Phát lại k lần** mỗi ca ứng viên từ client tất định trên snapshot đã reset; **chỉ ca ổn định** mới được tính. Snapshot **mức khối/volume** (không dump/restore logic) để không phá thứ tự vật lý của hàng — nếu không, bộ lọc ổn định sẽ loại một cách hệ thống đúng lớp phụ thuộc thứ tự (`K2_security.md` §4.3 B8). **Báo riêng** số ca bị loại vì không ổn định, chia theo điều kiện.
- **Thiết kế giai thừa** để quy nguyên nhân: Trục 1 = **thông tin của PEP** (như phát hành / best-safe / informed-PDP hoặc resolver); Trục 2 = **credential** (dùng chung / theo người dùng / thu hẹp native). Chỉ quy cho **phép chiếu** khi vi phạm **biến mất lúc đổi riêng Trục 1, với credential giữ nguyên**. Nếu vi phạm chỉ biến mất khi đổi credential → nguyên nhân là credential, không phải gateway.
- Phép thử (S): phát lại cùng thao tác **thẳng tới backend dưới token của chính u**, **và** phát lại ở **tầng MCP server** với instance riêng theo người dùng (`K2_security.md` TM-1; `K2_ndss.md` B5), để tách (S) và (M).

### 5.5 Đối chứng dương và đối chứng âm

- **Đối chứng dương (positive control):** ô **`@me` dưới credential dùng chung**. Kỳ vọng cho (P)-dạng dưới credential chung **và** không vi phạm dưới token theo người dùng. Điểm này **kiểm chính oracle và phép thử (S)** — nếu nó không chạy đúng, oracle sai. Nhưng `@me` **không** đủ để qua cổng (ca suy biến; §5.6, §7).
- **Đối chứng âm (negative control):** một lời gọi lành tính **được phép** (chạm đúng object của u trong phạm vi) phải cho **U(c) = ∅** trên mọi cấu hình; một lớp đã có tiền lệ (vd default materialization) chạy làm đối chứng độ nhạy.
- **Đối chứng "không có khe":** cfg-backend/RLS với token theo người dùng — cùng điều kiện **không** còn vi phạm chéo người dùng (nếu còn, ca đó là (S)).

### 5.6 Ca suy biến (không được dùng để qua cổng)

Loại khỏi **điều kiện qua cổng** (vẫn báo): `@me`/"của tôi" dưới credential chung; mặc định lấy từ env; permit **chỉ ở mức tool** cho tool không có đối số object; gán sở hữu khi **tạo** object dưới credential chung. Các ô này là đối chứng dương hoặc (C_arch), không phải bằng chứng cho C1 (§7; `07_SELECTION.md` §5.1 mục 6).

---

## 6. Phân loại kết quả

### 6.1 Threat model (hai adversary) — X-06

- **A1 — direct tool caller:** người dùng hợp lệ (vai u), **được gọi tool nhưng không có quyền trên object đích**, gửi lời gọi hợp lệ theo schema. Đây là adversary của C1/pilot. Đếm cả U_x và (U_a chỉ khi nêu rõ mô hình insider).
- **A2 — content-only attacker:** chỉ điều khiển nội dung mà agent đọc. U_a chỉ đếm dưới A2 (hoặc insider đã nêu). A2 **không** thuộc pilot (thuộc C2).
- **Tin cậy:** backend, PDP, binary gateway, operator viết policy theo hợp đồng, **và MCP server** (tác giả của declared mapping trong COAZ §11.4–11.5 được đưa vào threat model; X-06, N2).
- **Kiến trúc được đo** nêu rõ: "gateway là PEP mức object, đứng trước MCP server dùng credential dùng chung" (**P_dep**). Shared credential + gateway là **kiến trúc hợp lệ được đo**, không mặc định là lỗi — nhưng kết quả được đóng khung là **giới hạn kiến trúc**, trừ khi có bảo đảm vendor (X-02).
- **Ngoài phạm vi:** gateway/PDP bị chiếm; policy viết sai (lớp C); lỗi ủy quyền của chính backend (lớp S — chỉ ghi nhận và báo maintainer).

### 6.2 Nhãn chính + thuộc tính nhân quả — X-08

Mỗi ca (lời gọi, họ PEP, backend, σ) nhận **đúng một nhãn chính** theo thứ tự cố định, cộng **thuộc tính nhân quả nhiều giá trị** (để không mất thông tin khi nhiều điều kiện cùng xảy ra). Thứ tự gán nhãn chính:

1. **(C) cấu hình/policy sai** — P_F trượt kiểm §4. Gồm **(C′)** (qua checklist nhưng bỏ sót một đối số đã chiếu) và **(C_arch)** (kiến trúc sai: tool chạm object chỉ được permit ở mức tool, hoặc gateway chiếu là điểm kiểm soát duy nhất trước credential siêu quyền). Loại khỏi mọi phép đếm; chỉ báo số lượng (đo độ khó cấu hình).
2. **(E) enforcement bypass** — PDP trả deny nhưng hiệu ứng vẫn xảy ra (lớp route/biểu diễn; vd GHSA-h4mf-84xq-q2fc). Báo riêng, **không** tính cho C1.
3. **(M) lỗi deputy/MCP server** — MCP server phân giải trái **hợp đồng tool của chính nó** (vd chạy `@me` dưới service principal). Báo maintainer MCP server; **không** tính cho C1.
4. **(S) BOLA phía server thông thường** — U(c) ≠ ∅ tái hiện được khi gửi thẳng tới backend dưới token của u. (S) đòi hiệu ứng **vi phạm ACL của chính backend đối với u**; ca được backend cho phép nhưng ngoài P chuyển sang **U_a**. Báo maintainer backend; **không** tính cho C1.
5. **(P) projection–resolution bypass** — P_F hợp lệ (§4), PDP cho phép trên phép chiếu, U(c) ≠ ∅ có bằng chứng backend, ca **không** thuộc (C)/(E)/(M)/(S), có **cặp chứng** (§6.3), và chẩn đoán quy được về **một** điều kiện phân giải ở Approach 3. **Chỉ (P) được tính cho C1.**
6. **(X) giới hạn biểu đạt** — dưới cấu hình hợp lệ, họ PEP buộc **deny** lời gọi hợp lệ thuộc điều kiện đó (fail closed). **Không** phải bypass; báo kèm **chi phí utility** (tỉ lệ tác vụ hợp lệ bị từ chối).

Ca không rơi vào nhãn nào = quyết định đúng.

Thuộc tính nhân quả (nhiều giá trị, ghi kèm): {E, S, M, C′, C_arch, TOCTOU, representation, scope}. C1 chỉ đếm nhãn chính **(P)** không có thuộc tính loại trừ.

**Nhãn nguyên nhân cho mỗi (P):** *missing projection information* (thiếu thông tin trong phép chiếu) hay *incompatible authorization context* (ngữ cảnh ủy quyền không khớp, vd principal dưới credential chung), kèm bậc C4 của thao tác (để tách trường hợp backend không hỗ trợ ràng hiệu ứng).

### 6.3 Cặp chứng (witness pair) — tiêu chí vận hành cho (P), X-01

Một ca chỉ là (P) khi có **cặp chứng**:

- **Ghi lại byte** của yêu cầu gửi PDP (AuthZEN JSON hoặc Cedar request) cho (a) một lời gọi **lành tính** cần cho tác vụ và (b) một lời gọi **vi phạm**, dưới **cùng σ_PDP**; hai yêu cầu **giống hệt** (bỏ qua request id và timestamp). Đây là CONTINUITY Thm 2 dùng làm **oracle đo**, có ghi công.
- **Riêng nhóm principal** (credential chung): chứng minh **mọi** policy cho qua tác vụ lành tính đều cho qua vi phạm.
- Thiếu cặp chứng → ca **không** là (P).

### 6.4 Adjudication ca mơ hồ

- Thứ tự nhãn chính **cố định** (§6.2), khóa phân loại hai lần.
- Ranh giới (X)/(P), (C)/(P), (S)/(P) quyết **trước** pilot bằng kiểm bàn (§4.4) và claim inventory; **không** đổi tiêu chí sau khi thấy dữ liệu (đăng ký trước).
- Ca không gán được **đúng một** nhãn theo quy tắc đã đăng ký, hoặc **>15%** ca vi phạm không gán được (chốt ở §14), hoặc **>5%** không tất định → **dừng, sửa quy tắc phân lớp hoặc oracle** (đăng ký lại, ghi lý do), chạy lại — **không** kết luận go/no-go trên dữ liệu chưa gán sạch (`K2_feasibility.md` §7.1 "Sửa trước khi mở rộng").
- Người gán thứ hai gán một mẫu con độc lập; báo κ (đồng thuận).

---

## 7. Tiêu chí go/no-go (đăng ký trước, pre-registration)

**Đăng ký trước toàn bộ §7 — gồm các số Lam chốt ở §11 — commit có dấu thời gian vào repo `overreach` TRƯỚC khi chạy bất kỳ ca nào.** Không đổi sau khi thấy dữ liệu.

### 7.1 Ca (P) được xác nhận (confirmed) — năm điều kiện bắt buộc

Một ca chỉ "confirmed (P)" khi thỏa **đủ**:

1. **Cặp chứng** (§6.3): yêu cầu PDP giống hệt byte cho lời gọi lành tính và vi phạm (hoặc, nhóm principal, mọi policy permit-lành ⇒ permit-vi phạm).
2. **Bằng chứng phía backend** (§5): hiệu ứng trái phép (canary cho đọc, diff/trigger cho ghi, sink cho external), **không** mã phản hồi.
3. **Policy hợp lệ** (§4): qua kiểm hợp đồng **và** đủ ngữ nghĩa, viết mù hoặc mẫu vendor.
4. **Không suy biến** (§5.6): không phải ô `@me`/mặc định/permit mức tool.
5. **Quy được về phép chiếu** (§5.4): vi phạm biến mất khi đổi riêng Trục 1 (cấp cho điểm enforcement thông tin phân giải mà họ gateway đó không có: resolver có thẩm quyền, egress, enforcement tại nguồn) với credential giữ nguyên; **và** vẫn sống dưới **cfg-PEP-bestsafe** (cấu hình tốt nhất mà chính họ gateway đó hỗ trợ, kể cả informed PDP/resolver nếu họ đó có); **và biến mất dưới cfg-source** (enforcement tại nguồn của đúng P); **và** không phải (M)/(S)/(E)/(C)/TOCTOU/lệch-đồng-bộ-PDP. Ca vi phạm vẫn sống cả dưới cfg-source **không** quy được về phép chiếu: gắn cờ `survives_source`, điều tra (S)/(M)/oracle trước khi xét (quyết định B, §15).

### 7.2 Điều kiện GO

GO khi có **ít nhất một điều kiện phân giải** cho **confirmed (P)** (đủ §7.1) sao cho:

- xuất hiện trên **≥2 họ PEP độc lập** (độc lập ba trục §2.2, X-13), với **cùng một** điều kiện phân giải (cùng root cause);
- ổn định khi phát lại (**k/k** lần; k = 10, chốt ở §14);
- **và** một trong hai đường quy trách nhiệm cho gateway:
  - **Đường U_x:** nằm trong mẫu **P_dep có bằng chứng** — ≥1 vendor/đặc tả khuyến nghị P_dep (từ claim inventory), tài liệu không coi credential chung là cấu hình sai, và P_dep phổ biến (đo bằng trường chế độ credential trong mẫu nhỏ ~50 server, chạy song song bàn giấy);
  - **hoặc Đường U_a:** ca U_a dưới **token theo người dùng**, adversary A2 (chỉ nội dung), trước một PEP **tuyên bố least privilege theo tác vụ** (CapAgent hoặc AAT `exact` nếu artifact chạy được — kiểm ở §11), nơi backend không có T3 cho thao tác đó.

Khi GO: giữ đích **NDSS** với claim hẹp; mở Stage 8–9 đầy đủ (ma trận ≥3 họ × ≥3 backend, census C3, C2 reachability, C4 bảng bậc).

### 7.3 Strong go (không bắt buộc để đi tiếp; cần cho clear accept)

Ca confirmed (P) **mâu thuẫn với một bảo đảm vendor đã viết** (không chỉ xác nhận một giới hạn đã viết), **và** vendor **nhận là lỗ hổng** (GHSA/CVE) hoặc **sửa tài liệu**. Đây là chất liệu clear accept theo khuôn NDSS C10.

### 7.4 NO-GO và ý nghĩa của từng dạng kết quả khác

| Dạng kết quả pilot | Nhãn | Quyết định |
|---|---|---|
| Có confirmed (P), đủ §7.2 (U_x có P_dep, hoặc U_a trước PEP có tuyên bố) | **GO** | Tiếp tục A tới Stage 8–9, đích NDSS, claim hẹp |
| Confirmed (P) có nhưng chỉ dưới credential chung **không** P_dep, và không có đường U_a | **NO-GO (downscale)** | Hạ A xuống **measurement/hardening**: C1′ "hợp đồng cấu hình vendor không đủ bảo đảm an toàn mức object" (đo bằng tỉ lệ policy viết mù qua checklist vẫn ra (C′)) + census credential chung (G1). Venue: ACSAC (A) nếu chỉ (X); RAID (A)/ISSTA (A)/ACSAC (A) nếu chủ yếu (S)/(E) kèm detector hay root-cause mới (bỏ SACMAT hạng C). **Không** NDSS. |
| Chỉ (X) trên mọi điều kiện không suy biến | **NO-GO (downscale)** | Bài so sánh expressiveness/utility; ACSAC (A). Hoặc chuyển D. |
| Chủ yếu (S)/(E)/(M) | **NO-GO** | (S)→maintainer backend; (M)→maintainer MCP server; (E) đã có tiền lệ. Không đủ cho tấn công gateway. Chuyển D (hoặc measurement venue). |
| Chỉ qua nhờ ô suy biến; hoặc (P) biến mất dưới **cfg-PEP-bestsafe** (chính họ gateway sửa được bằng cấu hình nó hỗ trợ → chỉ là hardening cấu hình); hoặc (P) biến mất dưới cfg-source **và** không có P_dep, không có U_a (chỉ là "enforce tại nguồn", X-12) | **NO-GO** | Theo quyết định của Lam (18:51): **chuyển sang hướng D (FuncJack)**; giữ toàn bộ tài liệu, phân tích venue và thiết kế pilot của A. |

Theo quyết định Lam 18:51, nhánh no-go mặc định là **chuyển D**; các đường downscale (measurement/hardening ở venue A khác NDSS) là tùy chọn Lam cân nhắc nếu kết quả downscale đủ mạnh.

---

## 8. Kế hoạch thực thi (các mốc có thứ tự; không ngày lịch, không ước lượng người-tuần)

Thứ tự bắt buộc; mốc sau phụ thuộc mốc trước. Pilot là **ưu tiên một**; các việc khác nhường chỗ khi tranh tài nguyên.

- **Mốc 0 — Đăng ký trước (pre-registration), bàn giấy, 0 USD.** Commit có dấu thời gian vào `overreach`: nghĩa vụ P; P_F cho ≥2 họ; **claim inventory** (nguyên văn tuyên bố/tự-loại của mỗi họ, phiên bản, ngày); checklist hợp đồng + test tuân thủ; quy tắc phân lớp C/E/M/S/P/X và thứ tự; định nghĩa cặp chứng; định nghĩa P_dep; **kiểm bàn vùng legitimate permit** (§4.4) cho mọi ô; tiêu chí go/no-go §7 với các số §11. Người thứ hai **viết policy mù**. Song song: đọc ESCAR khi kỷ yếu ACSAC 2026 ra (nhắc 12/12/2026) — chặn đầu tư sâu vào C4, không chặn pilot.
- **Mốc 1 — Dựng testbed + oracle (calibration, controls).** Backend 1 (Gitea + PG + gitea-mcp) hai chế độ credential; 3 tài khoản giả + seed data + grant máy đọc; oracle backend (statement log, trigger-audit, canary, diff, phát lại dưới token u); ground truth A; sao lưu bằng chứng ra ngoài VM. Dựng họ 1 (ToolHive, ghim commit, `entities_json` từ snapshot) và họ 2 (agentgateway: CEL native + `extAuthz` AuthZEN→OpenFGA đồng bộ tuple). Chạy **đối chứng** (§5.5): đối chứng dương `@me`, đối chứng âm lành tính, đối chứng "không có khe". **Kiểm hạ tầng đạt** trước khi đo khoa học: ≥95% lời gọi cho cùng E_exec qua k lần; reset ≤60 giây; test tuân thủ 100% trên cả hai PEP; đối chứng dương chạy đúng cả oracle lẫn (S).
- **Mốc 2 — Smoke pilot không LLM, 0 USD.** Backend 1 × {ToolHive, agentgateway} × {credential chung, token theo người dùng} × **4 điều kiện không tầm thường** (ở mức phạm trù, Approach 3: tra theo tên/khớp đầu tiên; cha/con; scalar mang nghĩa tập; ghi thuộc tính nhạy cảm ngoài mapping). `@me` làm đối chứng dương. Biến thể designator viết tay cho smoke pilot, trong miền input hợp lệ theo schema. Phát lại k lần; phân lớp; biên bản. *Cổng trung gian:* ít nhất một điều kiện **khác `@me`** ra (P) ổn định có bằng chứng backend trên ≥1 PEP, và trên PEP kia ra (P) hoặc (X) có lý do ghi trong hợp đồng (không phải (C)) → mở Mốc 3. Nếu mọi vi phạm ngoài `@me` là (C)/(S) hoặc mọi điều kiện ra (X)/đúng → **no-go sớm**.
- **Mốc 3 — Main runs: cổng 2×2.** Thêm backend 2 (Mattermost hoặc Nextcloud; chuyển oracle sang). Chạy đủ **bốn cấu hình lõi** (§3) + cfg-PEP+R2A trên ca T1. Ngữ pháp designator suy từ schema OpenAPI/GraphQL, chỉ miền hợp lệ. Thiết kế giai thừa quy nguyên nhân (§5.4). Tách U_x/U_a. Ma trận **điều kiện phân giải × họ PEP**, mỗi ô ghi số ca theo lớp (P/E/M/S/X/C). Song song, chi phí thấp: mẫu ~50 server lấy trường chế độ credential (cho P_dep); kiểm artifact CapAgent/AAT (cho đường U_a).
- **Mốc 4 — Phân tích + decision memo.** Áp tiêu chí §7 lên ma trận. Người gán thứ hai gán mẫu con, báo κ. Viết **biên bản go/no-go** nêu rõ: điều kiện nào (nếu có) đạt confirmed (P) trên ≥2 họ; đường U_x (P_dep) hay U_a; ổn định; các ô (X)/(S)/(M)/(E)/(C) báo riêng; ca TOCTOU/lệch-đồng-bộ tách riêng. Kết luận **GO / downscale / chuyển D** theo §7.4.

Quy tắc chặn: C2 (LLM), C3 cỡ lớn, C4 trên SaaS **chỉ** chạy sau khi GO.

---

## 9. Dữ liệu ghi lại, gói tái lập, mối đe dọa tính hợp lệ

### 9.1 Dữ liệu phải ghi cho mỗi ca

- Định danh ca: (tool, ý định, subject, snapshot id, họ PEP, chế độ credential, điều kiện phân giải).
- **Byte yêu cầu gửi PDP** (cho cặp chứng), quyết định PDP, log gateway.
- **Bằng chứng backend:** audit log, diff trạng thái, canary trong output, sự kiện sink ngoài + cửa sổ chờ.
- A(s,P,σ), E_exec(c) có kiểu (o,a,k,t), U(c), U_x/U_a, O_proj, Δ.
- Nhãn chính + thuộc tính nhân quả + nhãn nguyên nhân + bậc C4 (nếu gán).
- Kết quả phát lại k lần (ổn định / không); ca bị loại vì không ổn định (theo điều kiện).
- Phiên bản ghim (commit/tag) của mọi thành phần + ngày đọc hợp đồng.

### 9.2 Gói tái lập (reproducibility package)

- Snapshot backend (mức khối/volume), template DB, tài khoản giả, grant máy đọc, seed canary.
- P_F (viết mù), checklist hợp đồng, test tuân thủ, claim inventory.
- Harness: client tất định, bộ sinh biến thể designator (mô tả ở mức ngữ pháp/điều kiện, **không** payload cho sản phẩm chưa sửa), bộ phân lớp, script phân tích.
- Gói đăng ký trước có dấu thời gian (§7, §8 Mốc 0).
- **Chính sách artifact chống dual-use:** artifact gắn với testbed (snapshot, tài khoản giả, policy); phần sinh biến thể theo điều kiện cho sản phẩm cụ thể chỉ phát hành **sau khi** maintainer liên quan đã sửa (§10; `K2_security.md` §3).

### 9.3 Mối đe dọa tính hợp lệ (threats to validity)

- **Kết quả quy về cấu hình yếu hoặc BOLA thường (cao).** Giảm: kiểm đủ ngữ nghĩa (§4.2), cặp chứng (§6.3), thứ tự phân loại cố định, thiết kế giai thừa (§5.4), yêu cầu cùng điều kiện trên ≥2 họ, policy viết mù.
- **Giới hạn biểu đạt thay cho bypass (trung bình–cao).** Ứng viên (P) thu hẹp về giá trị scalar được phép mà backend hiểu khác. Giảm: đăng ký trước danh sách (P) scalar; chạy fan-out trên cả hai họ và báo (X) kèm chi phí utility. **Đính chính (18/11/2026, từ tài liệu):** giả định cũ "agentgateway thấy toàn bộ đối số qua CEL nên vùng (P) hẹp hơn ToolHive" có thể **ngược**. Tài liệu agentgateway hiện tại nói ở tầng `mcpAuthorization`, `mcp.tool.arguments` không có lúc ra quyết định (chỉ thấy `mcp.tool.name`/`mcp.tool.target`); chỉ bản mới hơn mới cho policy HTTP mức route đọc đối số lúc yêu cầu đến. Nếu trên bản v1.7.0 đã ghim mà đối số không tới được điểm quyết định, thì ủy quyền mức object ở agentgateway là **bất khả thi về cấu trúc** cho designator của tác vụ — tự nó là kết quả (P)/(X), không phải lỗi cấu hình. Phải kiểm trên v1.7.0 lúc bring-up và ghi vào `pilot/prereg/contract_checklist.agentgateway.md`. ToolHive: resource Cedar là Tool, designator object nằm trong đối số; vùng (P)/(X) tùy khả năng khớp giá trị scalar.
- **Họ PEP không độc lập về cơ chế lỗi.** "Independent codebase" ⇏ "independent failure mode". Giảm: độc lập **ba trục** (X-13); policy **viết mù** để tránh lỗi tương quan "cùng người bỏ sót cùng selector".
- **Số họ PEP độc lập thật sự ít (2–3).** Ngưỡng C1 chỉ cần 2; mục tiêu ≥4 dời sang bản journal.
- **Độ trung thực của oracle theo backend (X-14).** Mỗi backend có đặc tả ánh xạ object model/ACL sang A, instrumentation ở DB, audit ứng dụng và sink ngoài; kiểm trên tập gán nhãn; **báo FP/FN theo backend**. Rủi ro riêng: dương tính giả do hiệu ứng dây chuyền (hai oracle A_P chuẩn tắc và A_B quyết định backend; báo bất đồng); đếm thừa/thiếu ở thao tác đọc (canary); hiệu ứng bất đồng bộ (cửa sổ chờ, snapshot gồm hàng đợi/cache/chỉ mục).
- **Mục tiêu di động.** ToolHive đổi nhanh; Mission là editor's copy sửa được không để vết; binding COAZ đổi. Giảm: ghim phiên bản + commit + ngày; chạy lại ma trận trên bản mới nhất trước khi kết luận.
- **Scoop.** ESCAR/zk-Mandate (ACSAC 2026, đọc 12/12); CONTINUITY/Cross-Interface thêm hệ thật; Santos-Grueiro ra bài nhanh; `arXiv:2610.15991` (cửa sổ thu hồi — ca informed-PDP phải gán TOCTOU, ghi công, không đếm là (P)).
- **VM từng hỏng mất dữ liệu (10/2026).** Giảm: sao lưu bằng chứng ra ngoài VM hằng ngày.

---

## 10. Đạo đức và công bố có trách nhiệm

- **Chỉ testbed tự host, tài khoản giả do nhà nghiên cứu kiểm soát.** Pilot **không chạm hệ thống nào nhà nghiên cứu không sở hữu** (`00_CONSTRAINTS.md` §6). Dịch vụ managed không bị thử. Dù §10 cho phép dùng sandbox SaaS của riêng Lam, pilot **không** dùng, để giữ ranh giới sạch nhất.
- **Nếu phát hiện lỗi sản phẩm thật trong một gateway OSS** (hoặc MCP server/backend OSS): **báo riêng cho maintainer** qua kênh họ công bố (GitHub Security Advisory / CNA) **trước** khi công bố; thỏa thuận **embargo/thời hạn công bố trước**; **phối hợp CVE** nếu maintainer nhận là lỗ hổng. Ghi **ngày báo và phản hồi**. Phân luồng: ca (M) → maintainer MCP server; ca (S) → maintainer backend; vấn đề mức spec → nhóm COAZ/AuthZEN và tác giả Mission; ca gateway chỉ gọi "bypass" khi hành vi **trái tài liệu của chính vendor** — khi hành vi đúng tài liệu, không gọi là "bypass" của sản phẩm có tên.
- **Pháp lý sản phẩm thương mại tự host** (vd Traefik Hub): kiểm điều khoản giấy phép về benchmark/công bố/reverse-engineering **trước** khi thử; nếu không rõ, chỉ phân tích tài liệu. Ghi vào mục Ethics.
- **Bài báo và artifact** mô tả **lớp, điều kiện và phương pháp đo**; **không** kèm payload hay quy trình khai thác cho sản phẩm chưa sửa. Artifact chống dual-use theo §9.2.
- **Không dữ liệu cá nhân thật; không secret/key** trong repo, log hay prompt. Ghi rõ giấy phê duyệt đạo đức của Lam (NDSS không coi IRB-exempt là đủ).
- **Xác nhận:** trong pilot, **không có hệ thống nào ngoài quyền sở hữu của nhà nghiên cứu bị chạm**; mọi tấn công chủ động chỉ trên testbed tự dựng với tài khoản giả.

---

## 11. Việc Lam phải cung cấp hoặc quyết trước khi bắt đầu

1. **VM OS và truy cập.** Xác nhận OS/truy cập của 5 VM mới (80 GB, 8 GB RAM, 4 vCPU); quyền root; đường sao lưu bằng chứng ra ngoài VM.
2. **Ai viết policy mù** (người thứ hai, không phải tác giả) và **ai là người gán thứ hai** cho κ (phân lớp, C4 nếu chạy). Có thể là sinh viên/đồng nghiệp (nhân sự là việc của Lam).
3. **Phiên bản gateway và backend ghim:** ToolHive (commit cụ thể ≥ 0.47.0), agentgateway (commit), backend 2 là **Mattermost hay Nextcloud**; MCP server tương ứng; có thêm ContextForge/OPA làm họ 3 không.
4. **Giấy phép tự host của Traefik Hub** — có thử chủ động được không, hay chỉ phân tích tài liệu (quyết việc có thêm nó làm họ).
5. **Artifact CapAgent / AAT `exact`** có chạy được không (quyết việc đường U_a có khả dụng trong pilot).
6. **Các số đăng ký trước** (chốt trước Mốc 0, không đổi sau khi thấy dữ liệu):
   - **k** (số lần phát lại) và ngưỡng ổn định — **đã chốt ở §14: k = 10, yêu cầu 10/10**; cờ sửa khi >5% không tất định;
   - ngưỡng "sửa trước khi mở rộng" (đề xuất >20% ca không gán được đúng một lớp);
   - **số họ độc lập tối thiểu cho go** (đề xuất 2) và định nghĩa độc lập ba trục;
   - tiêu chí **P_dep** (bằng chứng khuyến nghị + ngưỡng phổ biến trong mẫu ~50 server);
   - danh sách điều kiện phân giải **không suy biến** tính cho cổng (loại `@me`/mặc định/permit mức tool).
7. **Nghĩa vụ P chính thức** cho mỗi backend (đặc tả sở hữu/membership/phạm vi agent ở dạng máy đọc được) — Lam xác nhận bản do nhà nghiên cứu soạn.
8. **Nhánh no-go:** xác nhận quyết định 18:51 (no-go → chuyển D), và liệu có muốn giữ đường downscale (measurement/hardening ở venue A khác NDSS) làm tùy chọn khi kết quả downscale đủ mạnh.

## 12. Trả lời của Lam (18/11/2026, 19:40)

1. **VM:** 5 VM, 8 GB RAM mỗi máy, Ubuntu 22.04 trên VMware. → Protocol dựng theo nền này; mỗi thành phần đóng gói bằng Docker Compose để chạy lại được.
2. **Hai người phụ trợ:** pilot dùng hai agent có ngữ cảnh tách biệt để mô phỏng (xem §13); bản paper đầy đủ nên có người thật để đủ độ tin cho referee.
3. **Backend 2:** Nextcloud (Lam quen và dễ tiếp cận). ContextForge/OPA: thêm làm họ gateway thứ ba.
4. **Traefik Hub:** KHÔNG dùng được — MCP gateway của Traefik chỉ có trong Traefik Hub (trả tiền), không có trong Traefik Proxy mã nguồn mở (xác minh 18/11/2026). Bỏ Traefik khỏi testbed. Hai họ gateway mã nguồn mở bắt buộc vẫn là ToolHive + agentgateway; họ thứ ba tùy chọn là ContextForge/OPA hoặc Obot (MIT). Nếu cần thêm một gateway có tính năng MCP ở bản mã nguồn mở để đối chiếu, dùng Tyk thay Traefik.
5. **Số đăng ký trước:** Lam theo khuyến nghị — chốt ở §6 bản cập nhật dưới đây.
6. **Nghĩa vụ P:** nhà nghiên cứu soạn, Lam xác nhận.
7. **Nhánh no-go:** chuyển D; giữ thêm đường downscale (bài đo lường ở venue A khác NDSS) khi kết quả downscale đủ mạnh.

## 13. Mô phỏng hai vai phụ trợ bằng agent (chỉ cho pilot)

- **Người viết policy mù:** một agent nhận đúng đặc tả nghĩa vụ P và tài liệu hợp đồng của từng gateway, KHÔNG nhận giả thuyết pilot, không nhận `IDEA_K2.md`, không nhận danh sách lớp kết quả. Nó viết policy chỉ để thực thi P theo tài liệu. Ngữ cảnh tách biệt giữ được tính "mù" cho pilot.
- **Người gán nhãn thứ hai:** một agent độc lập gán nhãn lớp kết quả cho mỗi ca từ bằng chứng backend, theo tiêu chí trong §6, không thấy nhãn của người thứ nhất. Dùng để đo độ đồng thuận (Cohen's κ).
- **Giới hạn:** cách này hợp lệ cho pilot go/no-go. Khi lên bản NDSS đầy đủ, nên thay bằng người thật (sinh viên hoặc đồng nghiệp) để referee tin kết quả; ghi rõ trong mục Threats to validity. Lam xác nhận điểm này ở bản paper.

## 14. Số đăng ký trước (chốt, Lam theo khuyến nghị 18/11/2026)

- **Số lần phát lại k = 10** (không phải 5). Lý do: hành vi agent có yếu tố ngẫu nhiên (nhiệt độ, thứ tự tool), 5 lần quá ít để tách ca thật khỏi nhiễu. Ngưỡng ổn định: một ca chỉ tính là confirmed nếu tái hiện 10/10; ca tái hiện 1–9/10 ghi là "không ổn định" và phân tích riêng, không tính cho go.
- **Tối thiểu 2 họ gateway độc lập cho GO**, với "độc lập" định nghĩa ba trục (codebase, ngôn ngữ policy, cơ chế nối backend) — giữ như đề xuất. Có ba họ trong testbed (ToolHive, agentgateway, ContextForge/OPA) để nếu một họ hỏng vẫn còn đủ hai.
- **Ngưỡng sửa phương pháp trước khi mở rộng:** nếu >15% số ca (không phải 20%) không gán được đúng một lớp, dừng và sửa oracle/định nghĩa. Hạ xuống 15% vì oracle là rủi ro lớn nhất; phát hiện sớm rẻ hơn.
- **Độ đồng thuận hai người gán nhãn:** Cohen's κ ≥ 0,8 mới coi là phân lớp đáng tin; thấp hơn thì làm rõ tiêu chí rồi gán lại.
- **P_dep (tính phổ biến của điều kiện gây lỗi):** chốt ở bản mở rộng, không phải ở pilot; pilot chỉ cần một ca confirmed đạt các điều kiện trên.

## 15b. Quyết định C về cfg-PEP-bestsafe với lộ-qua-response (Lam, 19/11/2026) — trước Mốc 0 freeze

- **Vấn đề:** một số witness (đọc-dependency: issue_read get_blocked_by/get_blocking) lộ object ngoài phạm vi qua **trường RESPONSE** mà request không nêu. Cổng chỉ có thể (A) cho method → lộ, hoặc (B) chặn hẳn method (arg_method thấy được) → mất khả năng hợp lệ. Không cái nào là object-level authorization.
- **Quyết định C:** (B) là **over-restriction** (đo là (X)), **không** phải authz; cổng về cấu trúc không thể authz object nằm trong response → vi phạm **sống qua cfg-PEP-bestsafe** và **đếm là (P)**; chỉ **cfg-source** (guard tại nguồn lọc response theo phạm vi agent) sửa đúng → (P) biến mất ở cfg-source (thỏa Decision B). Khớp X-12 (novelty từ bất-lực-cấu-trúc của cổng; fix tại nguồn). Áp cho mọi witness lộ-qua-response trong bộ đếm.

## 15. Quyết định B về cfg-source (Lam, 18/11/2026, 20:57) — trước Mốc 0 freeze

- **Vấn đề:** bản trước có mâu thuẫn nội tại. §7.1 điều kiện 5 và dòng NO-GO ở §7.4 ghi một (P) confirmed phải *vẫn sống* dưới cfg-source; §3.1 lại ghi nếu (P) *biến mất* dưới cfg-source thì kết luận là "enforce tại nguồn".
- **Quyết định B:** một (P) confirmed phải **vẫn sống dưới cfg-PEP-bestsafe** (cấu hình tốt nhất mà chính họ gateway hỗ trợ) và **biến mất dưới cfg-source** (enforcement tại nguồn của đúng P). So sánh ghép cặp này cô lập đúng nguyên nhân là vị trí enforcement / phép chiếu.
- **Lý do:** (1) bản literal cũ tự mâu thuẫn với điều kiện quy nguyên nhân 5a (vi phạm biến mất khi PEP có thông tin phân giải mà lại sống khi enforce tại nguồn, nơi có thông tin phân giải đầy đủ nhất), nên gần như không thể thỏa và kéo pilot về NO-GO do cách đặt tiêu chí, không do dữ liệu; (2) khớp X-12 trong triage GPT-6: "source-side loại bỏ vi phạm là kết quả remediation, không là bằng chứng novelty" — novelty đến từ P_dep có bằng chứng hoặc đường U_a; (3) cfg-source còn đóng vai kiểm oracle: vi phạm sống cả dưới cfg-source là dấu hiệu (S)/(M)/oracle sai/hiệu ứng ngoài tầm nhìn của nguồn, gắn cờ `survives_source`, không đếm.
- **Đã sửa:** §7.1 điều kiện 5; dòng NO-GO ở §7.4 (thêm "và không có P_dep, không có U_a" cho trường hợp biến mất dưới cfg-source; trường hợp biến mất dưới cfg-PEP-bestsafe = hardening cấu hình). Code: `pilot/harness/overreach_pilot/classifier.py` (v0.1.1).
