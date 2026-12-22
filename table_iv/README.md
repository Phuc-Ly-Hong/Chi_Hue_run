# Table IV trên data_0.95

Đặt thư mục `table_iv/` và `.github/workflows/table-iv-095.yml` ở gốc repo. Có thể chạy thủ công khi workflow nằm trên nhánh mặc định hoặc push thay đổi riêng của `table_iv/start.txt` trên nhánh `codex/table-iv-095`. File kích hoạt không có trong gói.

Mỗi tổ hợp dùng chung một nghiệm khởi tạo khả thi trong starts.json cho 4 tiến trình V4 riêng, seed 42–45. Kết quả là warm start. Single-trip chỉ giới hạn số chuyến của truck. Drone được phép bay nhiều chuyến. Tải truck 40 kg. Dữ liệu normal, 5T5D ở 200 và 10T10D ở 500.

- 200 khách dừng ở 27.000 vòng hoặc 7.200 giây tính từ đầu tiến trình.
- 500 khách dừng ở 103.500 vòng hoặc 14.400 giây tính từ đầu tiến trình.

Solver lưu nghiệm tốt nhất khi đạt giới hạn đầu tiên. Job có thêm 15 phút cho tải dữ liệu và lưu kết quả. Workflow dùng tối đa 28 job solver đồng thời, phụ thuộc hạn mức tài khoản.

Tải artifact `Table-IV-095-7x4`. File runs.csv chỉ được tạo sau khi kiểm tra đủ 28 JSON. Nếu có lỗi, kiểm tra log và JSON theo instance, seed trong raw. Các file cấu hình ghi nguồn nghiệm và tham số. Script pack.py chỉ dùng khi cần đóng gói lại từ repo nghiên cứu đầy đủ.
