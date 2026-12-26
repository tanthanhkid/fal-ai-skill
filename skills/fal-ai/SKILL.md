---
name: fal-ai
description: Tạo video AI và ảnh AI qua fal.ai (hơn 1.000 model), chạy bằng lệnh hoặc bằng workflow ComfyUI trên máy; có bảng giá, điểm chất lượng và chốt chặn tiền. Dùng khi người dùng nói "fal", "fal.ai", "comfyui", "comfy", "workflow ComfyUI", "tạo video AI", "text to video", "image to video", "ảnh thành video", "upscale", "làm nét", "4K", "xoá nền", "nền trong suốt", "ghép mặt", "giữ mặt", "khớp môi", "lip-sync", "FLUX", "Kling", "Veo", "Seedance", "model nào đẹp/rẻ nhất", "giá model", "so sánh model ảnh/video".
---

# fal.ai + ComfyUI

`F=<thư mục chứa SKILL.md này>/scripts/fal.py` (Python 3 thuần, không cần cài thêm gì). Khoá: `FAL_KEY` hoặc `config.json` của skill; không in khoá ra.

- **Lệnh trực tiếp** (`image`, `video`, `run`): agent tự làm, cần file về đúng chỗ.
- **ComfyUI** (`comfy`): người dùng muốn xem, kéo thả, chỉnh tay, hoặc nối ảnh → video trong một workflow.

## 1. Chọn model

<!-- chon -->
| Việc | Model | Giá niêm yết | Vì sao |
|---|---|---|---|
| Ảnh (mặc định) | `blackforestlabs/flux-3.1/fast/text-to-image` | 0,015 USD/ảnh 1K | Elo 1186, hạng 8/86 |
| Ảnh đẹp hơn | `microsoft/mai-image-2.7/text-to-image` | 0,035 USD/ảnh | Elo 1206 |
| Ảnh cần nền trong suốt | `google/nano-banana-3` | từ 0,04 USD/ảnh | Elo 1212; thêm token suy nghĩ |
| Ảnh đẹp nhất | `openai/gpt-image-2.6/sunburst/text-to-image` + `-i quality=max` | 0,21 USD/ảnh | Elo 1264, hạng 1. Không thêm `quality=max` thì chạy mức high, ~0,05 USD, chưa ai chấm |
| Sửa ảnh (mặc định) | `microsoft/mai-image-2.7/flash/edit` | ~0,013 USD/ảnh | Elo 1180 |
| Sửa ảnh, giữ mặt | `microsoft/mai-image-2.7/edit` | ~0,043 USD/ảnh | Elo 1217, ngang GPT Image 2.6 mà rẻ bằng 1/5 |
| Video (mặc định), 720p | `meta/muse-video-2/text-to-video`, `/image-to-video` | 0,08 USD/giây | Từ chữ hạng 1 (1260); từ ảnh ngang nhóm đầu (1185). Mới ra 15/12/2026, xem lại đầu tháng 1 |
| Video 1080p | `pixverse/v7/text-to-video`, `/image-to-video` | 0,142 USD/giây | Elo 1209 và 1186. Từ ảnh phải thêm `-i generate_audio_switch=true` mới có tiếng |
| Video nháp rẻ | `heygen/heygen-video/text-to-video`, `/image-to-video` | 0,035 USD/giây 768p | Elo 1146 và 1127 |
<!-- chon -->

Việc khác thì tra, đừng dùng trí nhớ vì model đổi từng tháng:

```bash
python3 $F tim xoá nền                        # hiểu vài từ tiếng Việt; xếp theo Elo
python3 $F tim --loai image-to-video --re     # rẻ trước
python3 $F gia <model>                        # giá sống + câu niêm yết
python3 $F schema <model>                     # tham số, giá trị hợp lệ, mặc định
```

Theo nhu cầu (sản phẩm, người, thoại, kiến trúc…): chạy `cap_nhat_gia.py` (mục 5) rồi đọc `bang-gia/Chọn model fal.ai.md`.

## 2. Chạy

```bash
python3 $F image "quán cà phê buổi sáng, nắng xiên" --aspect 16:9 -o out/quan.png
python3 $F image "đặt người ở ảnh 1 vào cảnh ảnh 2, giữ nguyên khuôn mặt" --image mat.jpg --image canh.jpg -m microsoft/mai-image-2.7/edit -o out/ghep.png
python3 $F video "máy quay bay chậm qua phố đêm" --duration 5 --aspect 16:9 -o out/pho.mp4
python3 $F video "nắng di chuyển, rèm lay nhẹ" --image out/quan.png --duration 5 -o out/quan.mp4
python3 $F run fal-ai/bytedance-upscaler/upscale/video --file video_url=in.mp4 -i target_resolution=4k --ok-gia 0.3 -o out/4k.mp4
```

- `--thu`: kiểm tham số, in giá, không gửi.
- Luôn có `-o`, vì link fal sống tạm.
- Model dùng `--aspect`/`--resolution` hay `--size` tuỳ loại; sai thì script báo danh sách tham số đúng trước khi gửi.
- Ảnh có chữ hoặc có mặt người: mở file ra soát trước khi giao. AI hay sai dấu tiếng Việt.
- Đưa logo qua model video thì nét có thể méo.
- Ghép mặt người khác: chỉ khi người dùng có quyền dùng ảnh đó.

## 3. Tiền

- Script in giá trước khi gửi và dừng khi quá 1 USD một lệnh hoặc không ước được.
- Không ước được (upscale, video vào…): tính từ câu niêm yết nó in ra, rồi khai `--ok-gia <USD>`.
- Vượt trần: chỉ nâng `--toi-da` khi người dùng đã đồng ý mức đó; chưa thì hỏi kèm số tiền.
- Video: chốt khung hình bằng ảnh trước, thử 5 giây rồi mới làm dài.
- Không chạy hàng loạt khi người dùng chưa nói số lượng.
- Clip người thật (thử vài cảnh, 12/2026): PixVerse V7 giữ tay, đồ vật tốt hơn; Muse Video 2 làm đúng lời dặn chuyển động hơn.
- Mất kết nối: dùng đúng lệnh `poll` script đã in. Gửi lại là trả tiền hai lần.
- `gia` in đơn giá API có thể là bậc rẻ nhất hoặc giá đang giảm; tính theo niêm yết.

## 4. ComfyUI

```bash
# ảnh → video trong một workflow
python3 $F comfy meta/muse-video-2/image-to-video --anh-prompt "quán cà phê buổi sáng" --prompt "nắng di chuyển, rèm lay" -i duration=5 -i aspect_ratio=16:9 --luu wf.json
# từ ảnh có sẵn
python3 $F comfy microsoft/mai-image-2.7/flash/edit --prompt "đổi nền xanh" --image logo.png --luu wf.json
```

Mặc định chỉ ghi file và báo giá; thêm `--chay` mới chạy và tốn tiền. Mở ComfyUI, sửa workflow, chạy qua MCP, lỗi thường gặp: `reference/comfyui.md`.

## 5. Cập nhật giá

Script tự nhắc khi bảng giá quá 14 ngày. Chạy (~3 phút, không tốn tiền):

```bash
python3 <thư mục skill>/scripts/cap_nhat_gia.py
```

Nó ghi lại catalog và 4 trang Markdown trong `bang-gia/` (đổi chỗ bằng biến `FAL_BANG_GIA`), rồi in model đổi giá và model mới chưa ghép. Đọc giá mới, sửa `data/ghep-xep-hang.json`, chạy lại với `--chot-gia`. Model đứng đầu đổi thì sửa bảng mục 1 (trang Markdown lấy từ bảng này) và các hằng `DEFAULT_*` trong `fal.py`.
