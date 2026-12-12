# Hướng dẫn kiểm thử

## Điều kiện bắt đầu kiểm thử tích hợp
Chỉ bắt đầu kiểm thử tích hợp khi các API chính đã qua kiểm thử khói
(smoke test) và môi trường kiểm thử tích hợp ổn định. Nếu môi trường
không ổn định, người phụ trách kiểm thử báo cáo ảnh hưởng và kế hoạch
khôi phục ngay trong ngày.

## Báo cáo lỗi
Mỗi báo cáo lỗi gồm các bước tái hiện, kết quả mong đợi, kết quả thực
tế, mức độ nghiêm trọng và mã task liên quan. Lỗi nghiêm trọng phải báo
ngay cho BRSE.

## Tiến độ kiểm thử
Tiến độ kiểm thử được báo cáo theo số trường hợp kiểm thử đã chạy, đã
đạt, đã lỗi và đang bị chặn. Task có nhiều trường hợp kiểm thử bị chặn
không được báo cáo là đúng tiến độ chỉ vì đã bắt đầu chạy kiểm thử.

## Chuẩn bị kiểm thử chấp nhận
Kế hoạch kiểm thử chấp nhận cuối cùng cần khách hàng rà soát trước khi
bắt đầu kiểm thử chấp nhận. Các lỗi nghiêm trọng còn mở phải được liệt
kê là rủi ro khi nghiệm thu.
