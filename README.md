# fal-ai skill

Skill cho Claude Code, Codex, Cursor và các agent đọc được `SKILL.md`: tạo ảnh, video AI qua [fal.ai](https://fal.ai), chạy bằng lệnh hoặc dựng thành workflow ComfyUI.

- Tra hơn 1.000 model theo điểm chất lượng (Elo) và giá, hiểu vài từ khoá tiếng Việt.
- Báo giá trước khi gửi. Dừng khi một lệnh vượt 1 USD hoặc không ước được giá.
- Kiểm tham số theo schema của model trước khi gửi, tránh mất tiền vì sai tên.
- Dựng workflow ComfyUI, kể cả nối ảnh → video.
- Python 3 thuần, không cần cài thư viện.

## Cài

```bash
npx skills add tanthanhkid/fal-ai-skill
```

## Khoá fal.ai

Tạo khoá ở [fal.ai/dashboard/keys](https://fal.ai/dashboard/keys), rồi chọn một cách:

- đặt biến môi trường `FAL_KEY`;
- hoặc chép `config.example.json` thành `config.json` trong thư mục skill và điền khoá. File này đã nằm trong `.gitignore`.

fal.ai tính tiền theo từng lượt chạy, trừ vào tài khoản của bạn.

## Thử

Trong thư mục `skills/fal-ai`:

```bash
python3 scripts/fal.py tim xoá nền
python3 scripts/fal.py image "quán cà phê buổi sáng" --aspect 16:9 --thu
```

`--thu` chỉ kiểm tham số và in giá, không gửi và không tốn tiền. Hoặc nói thẳng với agent: "tạo ảnh quán cà phê buổi sáng bằng fal".

## Dùng với ComfyUI (tuỳ chọn)

Cần ComfyUI đang chạy và node pack [ComfyUI-fal-API](https://github.com/gokayfem/ComfyUI-fal-API). Chi tiết: [comfyui.md](skills/fal-ai/reference/comfyui.md).

## Bảng giá

Quét ngày 17/12/2026, giá thật có thể đã đổi. Cập nhật bằng `python3 scripts/cap_nhat_gia.py` (khoảng 3 phút, không tốn tiền).

Nguồn: giá từ [fal.ai](https://fal.ai/models), điểm Elo từ [Artificial Analysis](https://artificialanalysis.ai/). Dự án này không thuộc fal.ai, Artificial Analysis hay ComfyUI.

## Giấy phép

MIT cho mã nguồn. Dữ liệu giá và điểm thuộc về các nguồn nêu trên.
