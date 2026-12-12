# Multi-Agent IT Project Assistant for BRSE

MVP dùng service AWS thật, đúng phạm vi lab:

- **Supervisor Agent** điều phối và tổng hợp báo cáo.
- **Knowledge Agent** tra cứu tài liệu bằng Amazon Bedrock Knowledge Bases + S3 Vectors.
- **Project Data Agent** gọi AWS Lambda để lấy task, deadline, tiến độ, overdue và risk.
- **Strands Agents SDK** chạy 3 agent trên Amazon Bedrock, chia model tiết kiệm:
  Supervisor dùng Claude Haiku 4.5, hai agent chuyên trách dùng Amazon Nova 2 Lite.
- **Bedrock Prompt Management** lưu và version hóa prompt của 3 agent.
- **Bedrock Guardrails** kiểm tra input/output bằng `ApplyGuardrail`.
- **Python TTL Cache** cache prompt, kết quả Knowledge Base và kết quả Lambda.

Không có frontend, Jira thật, DynamoDB, Step Functions, authentication hay Redis.
Dữ liệu task hardcode trong Lambda theo đúng phạm vi lab; mọi service AI còn lại đều là service thật trên AWS.

## Cài đặt bằng Docker

Máy local chỉ cần Docker Desktop, không cài Python/pip/AWS CLI thẳng vào máy.
Mọi lệnh chạy trong container qua `docker compose run --rm app ...`;
`docker-compose.yml` mount thư mục project (để `.env` ghi ra máy) và `~/.aws`
(để dùng AWS profile/SSO sẵn có).

Đọc file riêng **[HUONG-DAN-CAI-DAT-AWS.md](HUONG-DAN-CAI-DAT-AWS.md)** để làm từng bước:
chuẩn bị AWS account/model access, build image, đăng nhập AWS, chạy script
provision, kiểm tra từng service, chạy demo tiếng Việt/tiếng Nhật, xử lý lỗi
và cleanup.

```powershell
docker compose build
docker compose run --rm app python scripts/provision_aws.py --region us-east-1
docker compose run --rm app python scripts/check_aws.py
```

## Chạy nhanh sau khi cài

```powershell
docker compose run --rm app python -m src.main --lang vi --verbose "Kiểm tra tình hình dự án tuần này, tìm các task có nguy cơ trễ deadline và tổng hợp những vấn đề cần tôi xử lý."
docker compose run --rm app python -m src.main --lang ja --verbose "今週のプロジェクト状況を確認し、遅延リスクのあるタスクと対応が必要な課題をまとめてください。"
```

## Cấu trúc

```text
Dockerfile, docker-compose.yml   Chạy toàn bộ app/script trong container
docs/       7 tài liệu dự án tiếng Việt upload lên S3 để RAG
test-data/  bộ câu hỏi test kèm đáp án kỳ vọng (không nạp vào Knowledge Base)
prompts/    Prompt gốc của 3 agent, script đưa lên Prompt Management
lambda/     Lambda project tools, 25 task hardcode, risk tính bằng code
src/        CLI, 3 agent Strands, tools, guardrails, TTL cache
harness/    Config Quick create agent: system prompt, tool schema, harness.json
scripts/    Provision AWS, kiểm tra service, tạo harness agent, cleanup
tests/      Test Lambda risk/summary, cache, prompt rendering
so-do-ha-tang.png                 Sơ đồ hạ tầng
DAC-TA-CAU-HINH-SERVICE.md        Đặc tả cấu hình từng service
HUONG-DAN-QUAN-LY-CONSOLE.md      Quản lý/kiểm tra hạ tầng trên Console
HUONG-DAN-CHAY-TREN-CONSOLE.md    Quick create agent: script và làm tay
```
