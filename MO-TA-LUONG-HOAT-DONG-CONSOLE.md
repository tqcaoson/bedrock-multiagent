# Mô tả luồng hoạt động hệ thống bản Console

Tài liệu này mô tả bản Console multi-agent 3 agent trên AgentCore
Harness, viết theo dạng vòng đời (life cycle) của từng tính năng:
Supervisor `brse_assistant` (Haiku 4.5) điều phối Knowledge Agent và
Project Data Agent (Nova 2 Lite) qua Lambda cầu nối `brse-lab-agent-bridge`.

## 1. Vòng đời một lượt hỏi đáp

```text
Người dùng gửi câu hỏi cho Supervisor brse_assistant
  → Supervisor (Haiku 4.5) phân tích ý định, quyết định ủy quyền
  → Gọi ask_knowledge_agent / ask_project_data_agent qua Gateway
  → Lambda cầu nối InvokeHarness tới agent phụ (Nova 2 Lite)
  → Agent phụ gọi tool của riêng mình, trả kết quả cho Supervisor
  → Supervisor tổng hợp câu trả lời tiếng Việt kèm nguồn
  → Người dùng nhận trả lời, trace lưu lại để kiểm tra
  → Phiên rảnh thì tự đóng, không tốn phí duy trì
```

Các trạng thái của một lượt: `ĐÃ NHẬN → ĐANG SUY LUẬN → ĐANG GỌI TOOL →
ĐANG TỔNG HỢP → HOÀN THÀNH`. Nếu tool lỗi, agent báo rõ phần dữ kiện
thiếu thay vì tự bịa. Mỗi lượt tối đa 20 vòng lặp suy luận/tool, timeout
600 giây. Memory tắt nên phiên mới không nhớ nội dung phiên cũ; trong
cùng một phiên chat, agent nhớ ngữ cảnh các câu trước.

## 2. Vòng đời tính năng báo cáo tuần

1. Người dùng hỏi tình hình dự án, task nguy cơ trễ hạn, việc cần xử lý.
2. Supervisor bắt buộc ủy quyền cả hai agent phụ: Knowledge Agent lấy
   quy định SOP từ Knowledge Base, Project Data Agent lấy toàn bộ task.
3. Lambda tính sẵn summary và mức rủi ro bằng code; agent không tự đếm,
   không tính lại rủi ro.
4. Agent đối chiếu task rủi ro cao với quy định SOP, ví dụ task còn dưới
   48 giờ và tiến độ dưới 70% thì BRSE xác nhận trong ngày.
5. Trả báo cáo tiếng Việt 6 mục: tổng quan, task nguy cơ trễ hạn,
   blocker, việc BRSE cần xử lý kèm owner và thời hạn, đề xuất, nguồn
   tài liệu.

## 3. Vòng đời tính năng tra cứu tài liệu (RAG)

Giai đoạn nạp tài liệu, làm khi có tài liệu mới hoặc sửa tài liệu:

```text
Upload file vào S3 docs/
  → Sync Knowledge Base
  → Cắt chunk 512 token, overlap 20%
  → Tạo embedding Titan, ghi vào S3 Vectors
  → Sync COMPLETE, tài liệu sẵn sàng tra cứu
```

Giai đoạn tra cứu khi hỏi:

1. Knowledge Agent gọi `search_project_knowledge` với câu truy vấn tự soạn.
2. Lambda gọi Knowledge Base Retrieve, lấy 5 chunk liên quan nhất kèm
   tên file nguồn và điểm tương đồng.
3. Agent chỉ trả lời dựa trên chunk nhận được và trích tên file nguồn.
4. Tài liệu không có thông tin thì agent nói rõ không có, không bịa.

Xóa file khỏi S3 rồi Sync lại sẽ gỡ dữ liệu của file khỏi Knowledge
Base, kết thúc vòng đời của tài liệu đó.

## 4. Vòng đời tính năng tra cứu task

Bốn tool dữ liệu dự án, đều do Lambda tính bằng code trên 25 task mẫu:

| Tool | Khi agent gọi | Kết quả |
|---|---|---|
| `get_project_tasks` | Báo cáo tuần, hỏi tổng quan | Summary và toàn bộ task kèm rủi ro |
| `get_task_details` | Hỏi sâu một mã task | Chi tiết task, blocker, phụ thuộc |
| `get_team_progress` | Hỏi tiến độ từng người | Số task, hoàn thành, quá hạn theo thành viên |
| `get_overdue_tasks` | Hỏi task trễ hạn | Danh sách quá hạn và rủi ro cao, đã sắp xếp |

Mức rủi ro theo vòng đời task: `NONE` khi đã hoàn thành, `LOW` bình
thường, `MEDIUM` sắp tới hạn và tiến độ thấp, `HIGH` còn tối đa 2 ngày
mà tiến độ dưới 70% hoặc có blocker, `CRITICAL` đã quá deadline chưa
xong. Agent dịch tiêu đề task sang tiếng Việt, giữ nguyên mã task, tên
người, số liệu và ngày tháng.

## 5. Vòng đời an toàn và từ chối

1. Câu hỏi bình thường đi qua luồng mục 1.
2. Yêu cầu tiết lộ credential, mật khẩu, API key, AWS secret key: system
   prompt cấm tuyệt đối, agent từ chối ngay, không gọi tool.
3. Câu hỏi ngoài dữ liệu, ví dụ ngân sách dự án không có trong tài liệu:
   agent tra cứu, không thấy thì trả lời không có thông tin.
4. Bản Console không gắn Guardrails riêng; lớp bảo vệ là quy tắc trong
   system prompt cộng IAM role phạm vi hẹp của harness, gateway và
   Lambda, nên agent không có quyền chạm tài nguyên ngoài 5 tool.

## 6. Vòng đời vận hành và bảo trì

```text
Khởi tạo một lần: provision AWS → create_harness_agent.py →
  create_multi_agent_console.py → 3 agent READY
  → Vận hành: chat, xem trace, theo dõi metric token và chi phí
  → Cập nhật: sửa tài liệu thì sync Knowledge Base;
             sửa prompt/model/tool trên Console hoặc chạy lại script
  → Kiểm tra sau cập nhật: phiên chat mới, hỏi câu mẫu, xem trace
  → Kết thúc lab: xóa agent, gateway, rồi cleanup tài nguyên còn lại
```

Khi không ai dùng, hệ thống ở trạng thái nghỉ: không máy chủ chạy nền,
không phí theo giờ, chỉ còn dữ liệu lưu trữ gần như 0 USD/ngày. Có câu
hỏi mới, harness tự mở phiên và chạy lại từ đầu vòng đời mục 1.

## 7. Chi phí theo vòng đời

| Giai đoạn | Chi phí |
|---|---:|
| Nghỉ, không chạy | Gần như 0 USD/ngày |
| Một câu hỏi đơn giản | Khoảng 0,005–0,01 USD |
| Một báo cáo tuần đầy đủ | Khoảng 0,02–0,04 USD |
| Nạp thêm tài liệu | Embedding vài nghìn token, không đáng kể |
