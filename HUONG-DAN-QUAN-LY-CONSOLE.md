# Hướng dẫn quản lý hạ tầng trên AWS Console

Tài liệu này chỉ cách kiểm tra từng phần service trên Console, region
`us-east-1`. Đặc tả cấu hình đầy đủ xem `DAC-TA-CAU-HINH-SERVICE.md`, sơ
đồ xem `so-do-ha-tang.png`.

## 1. Agent Console: brse_assistant

Đường đi: **Amazon Bedrock > Agents > `brse_assistant`**.

Kiểm tra:

- Trạng thái agent là READY.
- Model là Claude Haiku 4.5, system prompt tiếng Việt.
- Phần Tools hiện gateway `brse-tools` với đủ 5 tool:
  `search_project_knowledge`, `get_project_tasks`, `get_task_details`,
  `get_team_progress`, `get_overdue_tasks`.
- Chat thử câu báo cáo tuần, mở trace: phải thấy tool tài liệu và tool
  task được gọi thật, không in thẻ XML.
- Sửa model/prompt/tool ngay tại đây theo kiểu Customize a harness; sửa
  xong tạo phiên chat mới để áp dụng.

Dấu hiệu lỗi: agent in `<search_project_knowledge>` như văn bản nghĩa là
tool chưa được phép gọi; kiểm tra allowed tools và trạng thái Gateway
target, rồi chạy lại `scripts/create_harness_agent.py`.

## 2. AgentCore Gateway

Đường đi: **Amazon Bedrock > AgentCore > Gateways >
`brse-tools-gateway`**.

Kiểm tra:

- Gateway trạng thái READY, protocol MCP, authorizer AWS_IAM.
- Target `brse-tools` trạng thái READY, trỏ vào Lambda
  `brse-lab-project-tools`, credential provider `GATEWAY_IAM_ROLE`.
- Danh sách tool của target đủ 5 tool, mô tả tiếng Việt.

## 3. Lambda tool

Đường đi: **Lambda > `brse-lab-project-tools`**.

Kiểm tra:

- Tab Code: handler `project_tools.lambda_handler`, runtime Python 3.12.
- Tab Configuration: bộ nhớ 256 MB, timeout 30 giây, biến môi trường
  `KNOWLEDGE_BASE_ID` có giá trị.
- Tab Monitor: số lần invoke, lỗi, thời gian chạy; **View logs in
  CloudWatch** xem từng lượt gọi.
- Test tay bằng sự kiện `{"action": "get_project_tasks", "params": {},
  "demo_date": "2026-12-11"}`: kỳ vọng summary 25/18/7/2.

## 4. Knowledge Base và tài liệu

Đường đi: **Amazon Bedrock > Knowledge Bases > `brse-lab-project-kb`**.

Kiểm tra:

- Trạng thái ACTIVE, embedding Titan Text Embeddings V2.
- Data source `project-documents` sync gần nhất COMPLETE, 7 tài liệu,
  0 failed.
- Dùng khung test retrieve của Knowledge Base hỏi "đặc tả API đóng băng
  ngày nào": kỳ vọng chunk từ `Bien_Ban_Hop_2026-12-08.md` chứa
  15/12/2026.
- Sửa tài liệu xong phải bấm Sync hoặc chạy lại provision; kết quả cũ
  trong cache bản SDK giữ tối đa 600 giây.

## 5. S3 và S3 Vectors

Đường đi: **S3** và **S3 > Vector buckets**.

Kiểm tra:

- Bucket `brse-lab-project-docs-<account-id>` có 7 file trong `docs/`,
  Block public access đang bật.
- Vector bucket `brse-lab-project-vectors-<account-id>` có index
  `project-docs-index`, 1024 chiều, cosine.
- Tuyệt đối không tạo thêm vector store OpenSearch Serverless cho lab
  này: tốn khoảng 350 USD/tháng kể cả không dùng.

## 6. Prompt Management và Guardrails (bản SDK)

Đường đi: **Amazon Bedrock > Prompt Management** và **Guardrails**.

Kiểm tra:

- Ba prompt `brse-lab-supervisor-prompt`,
  `brse-lab-knowledge-prompt`, `brse-lab-project-data-prompt` có version
  đã pin khớp `.env`.
- Guardrail `brse-lab-project-guardrail` có denied topic
  CredentialDisclosure, content filters, PII và word filter
  `LAB_FORBIDDEN_WORD`; test bằng câu xin AWS secret key phải bị chặn.

## 7. Model access

Đường đi: **Amazon Bedrock > Model access** (hoặc Model catalog).

Kiểm tra đã bật quyền dùng: Claude Haiku 4.5, Amazon Nova 2 Lite và
Titan Text Embeddings V2. Thiếu quyền model là nguyên nhân lỗi
AccessDenied khi provision hoặc khi agent trả lời.

## 8. IAM roles

Đường đi: **IAM > Roles**, lọc tiền tố `brse-lab-`.

Kiểm tra đủ 4 role: `brse-lab-kb-role`, `brse-lab-lambda-role`,
`brse-lab-gateway-role`, `brse-lab-harness-role`. Mỗi role chỉ có quyền
đúng phạm vi ghi trong đặc tả; không gắn AdministratorAccess cho role
của agent.

## 9. Lịch sử gọi, metric và chi phí

- **Trace từng lượt chat**: trong trang agent `brse_assistant`.
- **Token và độ trễ model**: CloudWatch > Metrics > AWS/Bedrock > By
  ModelId, xem Invocations, InputTokenCount, OutputTokenCount,
  InvocationLatency theo Haiku/Nova/Titan.
- **Log Lambda**: CloudWatch > Log groups >
  `/aws/lambda/brse-lab-project-tools`.
- **Nội dung prompt/response bản SDK**: chỉ có khi bật Bedrock >
  Settings > Model invocation logging trước khi chạy; log chứa toàn bộ
  dữ liệu nên cân nhắc với dữ liệu thật.
- **Lịch sử tạo/sửa tài nguyên**: CloudTrail > Event history, lọc theo
  service bedrock, lambda, s3.
- **Chi phí**: Billing > Cost Explorer, nhóm theo service; số liệu chậm
  khoảng một ngày. Đặt AWS Budget cảnh báo 5 USD/tháng cho yên tâm.

## 10. Xử lý sự cố nhanh

| Hiện tượng | Kiểm tra đầu tiên |
|---|---|
| Agent in thẻ XML, không gọi tool | Allowed tools, Gateway target READY, tạo phiên chat mới |
| Agent trả lời không có nguồn tài liệu | Knowledge Base sync COMPLETE, Lambda có `KNOWLEDGE_BASE_ID` |
| Số liệu task sai | Test Lambda tay, kiểm tra `demo_date` |
| AccessDenied khi gọi model | Model access, IAM role của harness |
| Gateway target FAILED | Lambda tồn tại, gateway role có quyền invoke Lambda |
| Chi phí bất thường | Cost Explorer; kiểm tra có OpenSearch Serverless nào bị tạo nhầm không |

## 11. Dọn dẹp

Xóa theo thứ tự: agent `brse_assistant`, gateway `brse-tools-gateway`,
rồi chạy script cleanup của project để xóa Knowledge Base, Lambda,
prompt, guardrail, bucket và IAM roles còn lại. Kiểm tra lại Cost
Explorer sau một ngày để chắc chắn không còn tài nguyên tính tiền.
