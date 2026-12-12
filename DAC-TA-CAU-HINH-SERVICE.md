# Đặc tả cấu hình các service

Hệ thống có hai đường chạy dùng chung hạ tầng AWS: bản SDK Strands chạy
trong Docker local và bản Console Quick create agent (AgentCore Harness).
Sơ đồ tổng thể xem file `so-do-ha-tang.png`. Region mặc định `us-east-1`,
prefix tài nguyên `brse-lab`.

## 1. Model Amazon Bedrock

| Vai trò | Model ID | Temperature | Max tokens |
|---|---|---:|---:|
| Supervisor (SDK) và agent Console | `global.anthropic.claude-haiku-4-5-20251001-v1:0` | 0.2 | 4096 |
| Knowledge Agent, Project Data Agent (SDK) | `global.amazon.nova-2-lite-v1:0` | 0.2 | 4096 |
| Embedding Knowledge Base | `amazon.titan-embed-text-v2:0` | — | 1024 chiều, FLOAT32 |

Profile `global.*` rẻ hơn profile theo khu vực khoảng 10%, request có
thể route ngoài khu vực; dữ liệu lab là dữ liệu giả nên chấp nhận được.

## 2. S3 tài liệu và S3 Vectors

| Hạng mục | Cấu hình |
|---|---|
| Bucket tài liệu | `brse-lab-project-docs-<account-id>`, chặn public access |
| Nội dung | 7 file Markdown tiếng Việt trong prefix `docs/` |
| Vector bucket | `brse-lab-project-vectors-<account-id>` |
| Vector index | `project-docs-index`, float32, 1024 chiều, cosine |
| Chi phí idle | Gần như 0; không dùng OpenSearch Serverless |

## 3. Bedrock Knowledge Base

| Hạng mục | Cấu hình |
|---|---|
| Tên | `brse-lab-project-kb` |
| Data source | `project-documents`, S3 prefix `docs/` |
| Chunking | Fixed-size 512 token, overlap 20% |
| Embedding | Titan Text Embeddings V2, 1024 chiều |
| Truy xuất | Retrieve top 5 chunk kèm tên file nguồn và score |
| Đồng bộ | Ingestion job chạy lại mỗi lần provision; sửa tài liệu xong phải sync lại |

## 4. AWS Lambda tool

| Hạng mục | Cấu hình |
|---|---|
| Tên | `brse-lab-project-tools` |
| Runtime | Python 3.12, handler `project_tools.lambda_handler` |
| Bộ nhớ / timeout | 256 MB / 30 giây |
| Biến môi trường | `KNOWLEDGE_BASE_ID` |
| Dữ liệu | 25 task hardcode, deadline theo độ lệch ngày; bản SDK cố định `DEMO_DATE=2026-12-11` |
| Số liệu mẫu | 25 tổng, 18 hoàn thành, 7 đang làm, 2 quá hạn; TASK-012/TASK-018 HIGH, TASK-009/TASK-015 CRITICAL |

Lambda nhận ba định dạng sự kiện: bản SDK (`action`/`params`), AgentCore
Gateway (tên tool trong Lambda context) và action group kiểu cũ. Năm
tool: `search_project_knowledge`, `get_project_tasks`,
`get_task_details`, `get_team_progress`, `get_overdue_tasks`. Mức rủi ro
tính bằng code Python, LLM không tính lại.

## 5. Bedrock Prompt Management (bản SDK)

| Prompt | Tên | Model gắn kèm |
|---|---|---|
| Supervisor | `brse-lab-supervisor-prompt` | Haiku 4.5 |
| Knowledge | `brse-lab-knowledge-prompt` | Nova 2 Lite |
| Project Data | `brse-lab-project-data-prompt` | Nova 2 Lite |

Ứng dụng đọc version đã pin trong `.env`, không đọc DRAFT. Sửa file
trong `prompts/` rồi chạy lại provision sẽ tự cập nhật prompt và tạo
version mới. Biến prompt: `current_date`, `language`.

## 6. Bedrock Guardrails (bản SDK)

Tên `brse-lab-project-guardrail`, gọi `ApplyGuardrail` riêng cho input
và output.

| Chính sách | Cấu hình |
|---|---|
| Content filters | HATE, INSULTS, SEXUAL, VIOLENCE, MISCONDUCT: MEDIUM in/out |
| Prompt attack | HIGH input, NONE output |
| Denied topic | `CredentialDisclosure`: yêu cầu tiết lộ password, API key, token, AWS secret |
| PII | EMAIL, PHONE: ANONYMIZE; AWS_ACCESS_KEY, AWS_SECRET_KEY: BLOCK |
| Word filter | `LAB_FORBIDDEN_WORD` |
| Thông báo chặn | Song ngữ Việt/Nhật |

Bản Console không gắn Guardrails; thay bằng quy tắc cấm tiết lộ
credential trong system prompt.

## 7. AgentCore Gateway và Harness (bản Console)

| Hạng mục | Cấu hình |
|---|---|
| Gateway | `brse-tools-gateway`, protocol MCP, authorizer AWS_IAM |
| Gateway target | `brse-tools`, Lambda target, credential `GATEWAY_IAM_ROLE` |
| Tool schema | `harness/tool-schema.json`, 5 tool mô tả tiếng Việt |
| Harness agent | `brse_assistant`, Haiku 4.5, temperature 0.2, maxTokens 4096 |
| System prompt | `harness/system-prompt.md` |
| Allowed tools | `["*"]` (tool qua Gateway có tên `brse-tools___<tool>`) |
| Memory | Tắt |
| Giới hạn | Tối đa 20 vòng lặp, timeout 600 giây |

## 8. IAM roles

| Role | Dùng cho | Quyền chính |
|---|---|---|
| `brse-lab-kb-role` | Knowledge Base | Đọc S3 tài liệu, ghi/đọc S3 Vectors, gọi embedding |
| `brse-lab-lambda-role` | Lambda tool | Ghi log, `bedrock:Retrieve` đúng Knowledge Base |
| `brse-lab-gateway-role` | AgentCore Gateway | Invoke đúng Lambda tool |
| `brse-lab-harness-role` | Harness agent | Gọi model Bedrock, InvokeGateway đúng gateway, ghi log |

## 9. TTL Cache (bản SDK)

| Cache | TTL |
|---|---:|
| Prompt Management | 300 giây |
| Knowledge Base retrieve | 600 giây |
| Lambda tool | 60 giây |

Không cache báo cáo cuối và kết quả Guardrails. Cache sống trong một
tiến trình; chế độ `--interactive` hỏi lại sẽ thấy `CACHE_HIT`.

## 10. Chi phí tham khảo

| Cách dùng | Chi phí |
|---|---:|
| Để nguyên, không chạy | Gần như 0 USD/ngày, dưới 0,01 USD/tháng |
| Báo cáo full flow bản SDK | Khoảng 0,02 USD/lần |
| Báo cáo full flow bản Console | Khoảng 0,02–0,04 USD/lần |
| Câu hỏi đơn giản bản Console | Khoảng 0,005–0,01 USD/lần |

Không có tài nguyên tính tiền theo giờ: không EC2, không OpenSearch
Serverless, không database bật 24/7.
