# ỨNG DỤNG PHÂN LOẠI TỒN KHO ABC–XYZ CHO DƯỢC PHẨM

Đây là bộ demo Streamlit chạy trên máy tính cá nhân. Ứng dụng nhận Excel/CSV, tính ABC theo **tổng giá trị tiêu thụ trong kỳ = Σ(số lượng × đơn giá)**, tính XYZ theo **CV của nhu cầu theo tháng**, hiển thị ma trận 9 ô, gợi ý chính sách, tồn kho an toàn, điểm đặt hàng lại (ROP), lượng đặt gợi ý và có tab AI tùy chọn.

> Dữ liệu trong `sample_pharma_data.csv` và `sample_pharma_data.xlsx` là dữ liệu giả lập phục vụ học tập, không phải dữ liệu giao dịch hoặc giá thuốc thực tế.

## 1. Cài đặt và chạy trên Windows

1. Cài Python 3.10 trở lên.
2. Giải nén thư mục ứng dụng.
3. Mở Command Prompt/PowerShell tại thư mục có file `app.py`.
4. Tạo môi trường ảo và cài thư viện:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

5. Khởi động ứng dụng:

```powershell
streamlit run app.py
```

6. Trình duyệt sẽ mở trang Streamlit (thường là `http://localhost:8501`). Nếu không tự mở, sao chép địa chỉ Local URL trong cửa sổ Terminal vào trình duyệt.

### Chạy trên macOS/Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## 2. Dùng thử với dữ liệu mẫu

- Khi khởi động lần đầu, ứng dụng tự nạp `sample_pharma_data.csv` nếu bạn chưa tải tệp khác lên.
- Có thể tải `sample_pharma_data.xlsx` để xem 3 sheet: `Du_lieu_mau`, `Chinh_sach_9_o`, `Huong_dan`.
- Trong sidebar, thay đổi ngưỡng ABC, CV của XYZ, mức dịch vụ mục tiêu và kỳ phân tích. Các bảng, ma trận và lượng đặt gợi ý sẽ tính lại ngay khi thay đổi cấu hình.
- Tải dữ liệu mới lên thì ứng dụng tự chạy lại phân loại trên dữ liệu mới. Đây là cơ chế cập nhật theo lần tải tệp; bản demo chưa đồng bộ tự động từ ERP/POS/WMS hay lưu lịch sử lên database.

## 3. Cấu trúc dữ liệu đầu vào

Mỗi dòng là một SKU trong một tháng. Các cột bắt buộc:

| Cột | Ý nghĩa |
|---|---|
| `product_id` | Mã SKU |
| `month` | Tháng (`YYYY-MM`) hoặc ngày thuộc tháng (`YYYY-MM-DD`) |
| `demand_qty` | Số lượng tiêu thụ trong tháng |
| `unit_price` | Đơn giá theo VND/đơn vị |

Các cột khuyến nghị/tùy chọn:

| Cột | Ý nghĩa |
|---|---|
| `product_name` | Tên sản phẩm |
| `category` | Nhóm hàng/danh mục |
| `unit` | Đơn vị tính |
| `current_stock` | Tồn kho hiện tại tại thời điểm chụp dữ liệu |
| `lead_time_days` | Thời gian cung ứng (ngày) |
| `min_order_qty` | Số lượng đặt hàng tối thiểu (MOQ) |
| `shelf_life_days` | Thời hạn sử dụng tính theo ngày |
| `nearest_expiry_date` | Ngày hết hạn gần nhất theo SKU (`YYYY-MM-DD`) |
| `is_critical` | `TRUE/FALSE`, đánh dấu mặt hàng thiết yếu để ưu tiên rà soát |

### Quy tắc chuẩn bị dữ liệu

- Tốt nhất phải có một dòng cho từng SKU trong từng tháng. Tháng không phát sinh nhu cầu vẫn phải ghi `demand_qty = 0`; không bỏ trống tháng không bán.
- Nếu có nhiều giao dịch trong một SKU/tháng, app cộng số lượng và cộng giá trị từng dòng (`demand_qty × unit_price`).
- Đơn giá có thể thay đổi theo tháng; ABC vẫn tính theo tổng giá trị từng dòng.
- Số lượng âm (hàng trả lại/điều chỉnh) cần được tách và xử lý trước khi nhập, vì đây là mô hình nhu cầu tiêu thụ không âm.
- Không nhập thông tin bệnh nhân, đơn thuốc cá nhân, số điện thoại hoặc dữ liệu định danh vào tệp.
- Nếu thiếu cột tồn kho hiện tại, lead time hoặc MOQ, ứng dụng dùng mặc định lần lượt là 0, 7 ngày và 1 đơn vị; bạn nên cập nhật giá trị thật trước khi dùng các gợi ý đặt hàng.

Ứng dụng hỗ trợ một số tiêu đề tiếng Việt/tiếng Anh thông dụng, nhưng dùng đúng tên cột trong file mẫu sẽ ổn định nhất.

## 4. Phương pháp tính

### ABC — giá trị tiêu thụ trong kỳ

Với mỗi SKU:

```text
Giá trị tiêu thụ = Σ (demand_qty của từng tháng/dòng × unit_price tương ứng)
```

Sau đó sắp xếp SKU giảm dần theo giá trị và tính tỷ trọng tích lũy. Mặc định:

- A: điểm kết thúc tích lũy 70% (người dùng chỉnh được trong khoảng 50–80%).
- C: tỷ trọng mục tiêu 12% (chỉnh được trong khoảng 10–15%).
- Ranh giới B/C = 100% − tỷ trọng C; phần nằm giữa ranh giới A và B/C là nhóm B.

Vì mỗi SKU là đơn vị không thể chia nhỏ, SKU vượt qua ranh giới được gán vào nhóm theo tỷ trọng tích lũy trước SKU đó. Do đó **tỷ trọng thực tế của nhóm A/B/C có thể lệch khỏi ranh giới cài đặt**. App hiển thị tỷ trọng thực tế để người dùng kiểm tra; không nên hiểu ngưỡng cấu hình là cam kết tuyệt đối rằng giá trị nhóm sẽ đúng chính xác 70%/18%/12%.

### XYZ — biến động nhu cầu theo tháng

```text
CV = độ lệch chuẩn mẫu của nhu cầu tháng / nhu cầu bình quân tháng
```

Mặc định theo yêu cầu:

- X: CV < 0,5.
- Y: 0,5 ≤ CV ≤ 1,0.
- Z: CV > 1,0.

Hai ngưỡng CV được chỉnh trên giao diện. SKU có dưới 3 tháng quan sát hoặc nhu cầu bình quân bằng 0 được gắn `N/D` (chưa đủ dữ liệu) và không đưa vào ma trận 9 ô.

### Tồn kho an toàn và điểm đặt hàng lại

Mức dịch vụ mặc định minh họa theo ABC: A = 99%, B = 97,5%, C = 95%. Các mức có thể chỉnh trên sidebar.

```text
SS ≈ z × độ lệch chuẩn nhu cầu tháng × √(lead_time_days / 30,4375)
ROP = nhu cầu bình quân ngày × lead_time_days + SS
Mức tồn mục tiêu = nhu cầu bình quân ngày × (lead time + chu kỳ rà soát của ô) + SS
Lượng đặt gợi ý = phần thiếu so với mức tồn mục tiêu, làm tròn lên theo MOQ
```

**Đây là xấp xỉ** từ dữ liệu tổng hợp tháng, giả định nhu cầu ngày tương đối độc lập và lead time tương đối ổn định. Với dữ liệu theo ngày, nên ước lượng độ lệch chuẩn nhu cầu trong lead time trực tiếp; với nhu cầu gián đoạn, xu hướng/mùa vụ mạnh hoặc lead time biến động, cần mô hình dự báo và phương pháp tồn kho phù hợp hơn.

## 5. Chính sách tham khảo cho 9 ô

| Ô | Hướng quản lý |
|---|---|
| AX | Giá trị cao, ổn định: theo dõi liên tục, cảnh báo ROP; có thể tự động tạo **đề xuất** đặt hàng, người có thẩm quyền duyệt PO. |
| AY | Giá trị cao, biến động vừa: rà soát thường xuyên, cập nhật dự báo/mùa vụ, điều chỉnh lượng đặt. |
| AZ | Giá trị cao, biến động mạnh: kiểm soát thủ công, lô nhỏ, xác minh nhu cầu và lead time trước khi đặt. |
| BX | Giá trị trung bình, ổn định: min–max/ROP và kiểm kê chu kỳ hàng tuần. |
| BY | Giá trị trung bình, biến động vừa: rà soát hàng tuần, điều chỉnh theo mùa vụ. |
| BZ | Giá trị trung bình, biến động mạnh: đặt theo nhu cầu xác nhận, hạn chế tích trữ dài ngày. |
| CX | Giá trị thấp, ổn định: quản lý đơn giản, min–max/2-bin; cân nhắc gom đơn nếu MOQ và hạn dùng cho phép. |
| CY | Giá trị thấp, biến động vừa: đặt theo kế hoạch mùa vụ, theo dõi hạn dùng. |
| CZ | Giá trị thấp, biến động mạnh: rà soát hàng chậm luân chuyển và nhu cầu; **không tự động ngừng thuốc**. |

Bảng chính sách đầy đủ nằm trong ứng dụng và sheet `Chinh_sach_9_o` của Excel mẫu.

## 6. Bật tích hợp AI (không bắt buộc)

Phần tính toán ABC/XYZ không cần API key. AI chỉ giúp diễn giải dữ liệu tổng hợp, phát hiện điểm cần xem xét và đề xuất ưu tiên hành động.

### Cách cấu hình bằng file `.env`

1. Sao chép `.env.example` thành `.env` trong cùng thư mục với `app.py`.
2. Điền API key của tài khoản API mà bạn được cấp quyền:

```text
OPENAI_API_KEY=your_real_api_key
OPENAI_MODEL=gpt-6.3-astra
```

3. Khởi động lại ứng dụng. Trong tab **Trợ lý AI**, xác nhận việc gửi dữ liệu tổng hợp rồi bấm **Phân tích dữ liệu bằng AI**.

Bạn cũng có thể dán API key ngay trong tab AI. Không chia sẻ file `.env`, không đưa khóa API vào GitHub hoặc gửi cho người khác. Model trong `.env` có thể thay bằng model ID mà tài khoản API của bạn được phép sử dụng.

Khi bật AI, app chỉ gửi dữ liệu vận hành tóm tắt: mã SKU, phân loại, giá trị, CV, tồn kho, lead time, SS/ROP, lượng đặt gợi ý và một số cờ cảnh báo. Không gửi tên thuốc, tên khách hàng hay thông tin bệnh nhân. Dù vậy, đây vẫn là dữ liệu hoạt động kinh doanh; chỉ bật khi đơn vị cho phép chia sẻ với dịch vụ bên ngoài.

Nếu không có API key hoặc không bật AI, toàn bộ phân loại, ma trận, chính sách và tồn kho an toàn vẫn hoạt động bình thường.

## 7. Giới hạn và lưu ý dược phẩm

- Đây là công cụ học tập/ra quyết định sơ bộ, không phải hệ thống ERP/WMS/GPP đã thẩm định.
- ABC–XYZ không thay thế đánh giá chuyên môn, danh mục thuốc thiết yếu, điều kiện pháp lý, đăng ký lưu hành, khả năng thay thế hoặc nghĩa vụ cung ứng.
- Không dùng kết quả CZ để tự động ngừng kinh doanh/loại bỏ thuốc. Cần rà soát tính thiết yếu, danh mục được phép, phương án thay thế, yêu cầu pháp lý và phê duyệt của người có chuyên môn.
- `nearest_expiry_date` chỉ là cảnh báo hạn gần nhất ở cấp SKU. Muốn vận hành FEFO đúng nghĩa phải quản lý **từng lô (batch/lot)** với số lô, số lượng và ngày hết hạn riêng.
- Ứng dụng không tự động gửi PO cho nhà cung cấp; mọi lượng đặt chỉ là đề xuất cần người có trách nhiệm kiểm tra.

## 8. Tham khảo về phần mềm thương mại

SAP Integrated Business Planning (SAP IBP) có chức năng ABC/XYZ Segmentation: ABC dựa trên giá trị của key figure đã chọn, XYZ dựa trên độ biến động nhu cầu/tiêu thụ; cho phép cấu hình profile/quy tắc phân đoạn và chạy phân loại trong quy trình lập kế hoạch. Đây là ví dụ thương mại về hướng tiếp cận tương tự, nhưng không có nghĩa app demo này tương đương đầy đủ SAP IBP.

Tài liệu chính thức: <https://help.sap.com/docs/SAP_INTEGRATED_BUSINESS_PLANNING/feae3cea3cc549aaa9d9de7d363a83e6/33e40058547f8073e10000000a441470.html>

## 9. Cấu trúc thư mục

```text
abc_xyz_pharma_app_package/
├── app.py
├── requirements.txt
├── .env.example
├── sample_pharma_data.csv
├── sample_pharma_data.xlsx
├── generate_sample.py
└── README.md
```
