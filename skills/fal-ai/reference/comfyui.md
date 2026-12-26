# ComfyUI

- Địa chỉ `http://127.0.0.1:8188`. Địa chỉ khác thì đặt biến `COMFY_URL`. Chưa chạy thì mở ComfyUI (macOS: `open -a "Comfy Desktop"`), chờ ~30 giây.
- Kết quả nằm trong thư mục `output` của ComfyUI.
- Cần node pack [ComfyUI-fal-API](https://github.com/gokayfem/ComfyUI-fal-API) (thử với bản 2.5.1), có khoá fal riêng của nó.
- Mỗi model fal có node `FalAPI_<model, "/" đổi thành "-">`. Model quá mới hoặc thiếu cổng thì `fal.py comfy` dùng node gọi tự do `FalAnyEndpoint_fal`.
- Các bước ghi MCP cần MCP server `comfy-mcp`; không có thì dùng `fal.py comfy`.

## Quy trình

1. `fal.py comfy … --luu wf.json` dựng workflow.
2. Đã sửa tay file thì bắt buộc `validate_workflow` (MCP) trước khi chạy; `valid: false` thì sửa, không chạy.
3. Chạy: `fal.py comfy … --chay`, hoặc MCP `run_workflow(wait=False)` → `job(action="wait")` → `fetch_outputs`. Quá giờ chờ thì hỏi tiếp bằng `prompt_id`, không chạy lại.
4. Tự mở: kéo file JSON vào cửa sổ ComfyUI.

## Tự nối bước

- Ngõ ra node riêng của model: `0` = ảnh hoặc video, `1` = URL.
- Ngõ ra `FalAnyEndpoint_fal`: `0` ảnh, `1` video, `2` tiếng, `3` JSON. Ảnh vào cổng `image`, `image_2`; gửi đi thành `image_url`/`image_urls`.
- Node riêng có cổng ảnh bắt buộc thì phải nối dây ảnh vào đúng cổng đó; chỉ điền `_direct_url` là thiếu.
- Chạy song song: mỗi job một `FalSubmit_fal` nối một `FalCollect_fal`.
- Lấy lại kết quả cũ không trả tiền nữa: `FalResultByRequestId_fal`.

## Tiền

- MCP KHÔNG chặn tiền cho node fal (`spends_credits` báo `false`), và `[spend_guard]`/`FalCostEstimator_fal` tính theo đơn giá API nên có thể báo thấp. Luôn xem giá bằng `fal.py comfy` hoặc `gia` trước.
- Cùng đầu vào thì lấy từ cache 7 ngày, miễn phí. `force_rerun` hoặc đổi `seed` là trả tiền lại.
- Template nhãn `API` trả bằng credit Comfy, không phải fal.

## Lỗi hay gặp

- Hết số dư fal: báo người dùng nạp; lượt đó không mất tiền.
- Thiếu node của model mới: cập nhật node pack, khởi động lại ComfyUI.
