# S4 trên GitHub Actions

Sáu file `.github/workflows/s4-095-batch-{1..6}.yml` chạy ba seed 52–54 trên data_0.95. Mỗi tên thuộc một batch duy nhất. Các tệp ZIP chứa input đã đóng gói kèm SHA-256 trong JSON cùng tên. Thư mục này và sáu file workflow là toàn bộ mã và dữ liệu cần cho Actions.

| Batch | Giới hạn đồng thời | Số tên 200 | Job nếu chỉ chạy 200 | Job nếu chạy toàn bộ |
|---|---:|---:|---:|---:|
| 1–4, mỗi batch | 7 | 3 | 47 | 242 |
| 5–6, mỗi batch | 6 | 2 | 32 | 242 |
| Tổng | 40 | 16 | 252 | 1.452 |

Mỗi batch chạy tuần tự các bước prepare, ma trận A, ma trận B–E, collect. Chỉ một bước hoạt động tại một thời điểm trong mỗi batch. Cùng batch có chung concurrency group trên các nhánh, không hủy lượt đang chạy. Hạn mức này chỉ áp dụng cho sáu workflow S4. Tài khoản hoặc runner có thể giới hạn thấp hơn.

## Kích hoạt

- Khi workflow đã có trên nhánh mặc định, dùng Run workflow trên từng batch. Chọn 200 (mặc định), 100-200, 6-100 hoặc all.
- Trên nhánh codex/s4-095, đẩy thay đổi riêng cho s4_actions/start-200.txt để chạy cả sáu batch với 200 khách. File này không nằm trong gói phát hành ban đầu. Chỉ kích hoạt khi đã phân chia phạm vi với tiến trình local để tránh chạy trùng.
- Không tự tải lên kho các nghiệm chứa trong artifact. Tải artifact S4-095-batch-N vào result_0.95/S4/github/batchN. Giữ riêng kết quả local và GitHub. Kiểm tra checks.json trước khi tổng hợp. Dùng instances.csv gộp theo tên và cấu hình trước khi tính gap trung bình trên các instance. Không lấy trung bình đơn giản của sáu trung bình batch khi kích cỡ batch khác nhau.

## Giao thức

Mỗi job solver chạy một tổ hợp tên, seed, cấu hình. Python dùng execv để chuyển thành solver đơn luồng. Bước chuẩn bị biên dịch tuần tự. Bước tổng hợp chỉ kiểm tra và xuất tệp. A chạy 9 n ceil(sqrt(n)) vòng. B, C, D, E dùng CPU A cùng tên và seed. Ánh xạ từ paper sang code là A, C, B, D_paper, E. Cỡ 200 dùng giới hạn thời gian thực 7.200 s cho mỗi solver, gồm 2 s dự phòng ghi nghiệm. Giới hạn job 135 phút bao gồm tải và lưu artifact. Các trường hợp chạm trần được ghi trong checks.json và runs.csv. Lỗi hoặc thiếu nghiệm làm bước tổng hợp thất bại và lưu dữ liệu để kiểm tra. Bảng chính chỉ có đủ kết quả khi mọi tên có đủ cả 15 lượt.

## Tạo và kiểm thử trong repo local

Dùng /Users/huetran/anaconda3/bin/python với s4_actions/pack.py để đóng gói lại từ dữ liệu gốc và proposed_schedule.csv, s4_actions/render.py để tạo sáu YAML từ workflow.template và s4_actions/test.py để kiểm tra toàn bộ ma trận và chạy thử một instance nhỏ. Runner Ubuntu dùng Python hệ thống. Không cần nạp solver hoặc nghiệm từ thư mục kết quả local.
