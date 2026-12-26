#!/usr/bin/env python3
"""fal.ai CLI — tạo ảnh và video qua fal Queue API. Chỉ dùng stdlib Python 3."""

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

QUEUE = "https://queue.fal.run"
OPENAPI = "https://fal.ai/api/openapi/queue/openapi.json?endpoint_id="

PRICING = "https://api.fal.ai/v1/models/pricing?endpoint_id="
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")

# Chọn theo Elo/giá ngày 17/12/2026 — đổi thì sửa cả bảng mục 1 trong SKILL.md
DEFAULT_IMAGE_MODEL = "blackforestlabs/flux-3.1/fast/text-to-image"
DEFAULT_EDIT_MODEL = "microsoft/mai-image-2.7/flash/edit"
DEFAULT_VIDEO_MODEL = "meta/muse-video-2/text-to-video"
DEFAULT_I2V_MODEL = "meta/muse-video-2/image-to-video"
TRAN_USD = 1.0      # một lệnh ước tính quá mức này thì dừng, trừ khi nâng --toi-da

LOI_MANG = (urllib.error.URLError, TimeoutError, ConnectionError)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def get_key():
    key = os.environ.get("FAL_KEY")
    if key:
        return key.strip()
    for path in (os.path.join(HERE, "config.json"),
                 os.path.expanduser("~/.fal/config.json")):
        if os.path.exists(path):
            with open(path) as f:
                data = json.load(f)
            key = data.get("fal_key") or data.get("key")
            if key:
                return key.strip()
    die("thiếu API key. Đặt biến môi trường FAL_KEY hoặc tạo config.json "
        '{"fal_key": "id:secret"} trong thư mục skill.')


def clean_error(body):
    """Bỏ phần 'input' echo lại payload (có thể là data URI vài MB)."""
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return body[:1500]
    for item in data.get("detail", []) if isinstance(data.get("detail"), list) else []:
        if isinstance(item, dict):
            item.pop("input", None)
    return json.dumps(data, ensure_ascii=False, indent=2)[:1500]


_SCHEMA = {}


def input_schema(model):
    """Input schema theo requestBody của POST. Không đọc được thì dừng: thiếu nó là mất cả kiểm tham số lẫn dự toán."""
    if model not in _SCHEMA:
        _SCHEMA[model] = _tai_schema(model)
    return _SCHEMA[model]


def _tai_schema(model):
    for lan in range(4):
        try:
            with urllib.request.urlopen(OPENAPI + urllib.parse.quote(model), timeout=60) as r:
                spec = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                die(f"không có model '{model}' trên fal. Tìm: fal.py tim <từ khoá>")
            loi = e
        except LOI_MANG as e:
            loi = e
        time.sleep(2 * (lan + 1))
    else:
        die(f"không đọc được schema của {model} ({loi}) nên CHƯA gửi gì. Thử lại sau.")
    for path in spec.get("paths", {}).values():
        ref = (path.get("post", {}).get("requestBody", {}).get("content", {})
               .get("application/json", {}).get("schema", {}))
        name = ref.get("$ref", "").rsplit("/", 1)[-1]
        if name:
            return spec["components"]["schemas"].get(name, {})
        if ref.get("properties"):
            return ref
    return {}


def input_props(model):
    return input_schema(model).get("properties", {})


def enum_of(prop):
    if "enum" in prop:
        return prop["enum"]
    return next((x["enum"] for x in prop.get("anyOf", []) if "enum" in x), None)


def fit(model, payload):
    """Khớp payload với schema TRƯỚC khi gửi: chặn tên tham số sai, tự đổi 5 → "5"/"5s"."""
    sch = input_schema(model)
    props = sch.get("properties", {})
    if not props:
        return payload
    la = [k for k in payload if k not in props]
    if la:
        die(f"{model} không có tham số {', '.join(la)}. Có: {', '.join(props)}")
    thieu = [k for k in sch.get("required", []) if k not in payload and "default" not in props.get(k, {})]
    if thieu:
        die(f"{model} thiếu tham số bắt buộc: {', '.join(thieu)}")
    for k, v in payload.items():
        e = enum_of(props[k])
        kieu = {props[k].get("type")} | {x.get("type") for x in props[k].get("anyOf", [])}
        if k.endswith(("_url", "_urls")):
            payload[k] = v = [as_ref(x) for x in v] if isinstance(v, list) else as_ref(v) if isinstance(v, str) else v
        if isinstance(v, str) and kieu & {"integer", "number"} and "string" not in kieu and v[-1:] == "s":
            v = payload[k] = coerce(v[:-1])
        for canh in [props[k]] + props[k].get("anyOf", []):
            if isinstance(v, (int, float)) and not isinstance(v, bool) and (
                    v < canh.get("minimum", v) or v > canh.get("maximum", v)):
                die(f"{model}: {k}={v} ngoài khoảng {canh.get('minimum', '…')}–{canh.get('maximum', '…')}")
        if e and v not in e and not isinstance(v, (dict, list)) and "object" not in kieu:
            hop = next((c for c in e if str(c).lower() in (str(v).lower(), f"{v}s".lower())), None)
            if hop is None:
                # enum nằm trong anyOf với kiểu tự do thì để fal tự kiểm
                if "enum" in props[k]:
                    die(f"{model}: {k}={v} không hợp lệ. Chọn: {', '.join(map(str, e))}")
            else:
                payload[k] = hop
        elif "string" in kieu and not kieu & {"integer", "number"} and isinstance(v, (int, float)) and not isinstance(v, bool):
            payload[k] = str(v)
    return payload


def catalog():
    p = os.path.join(HERE, "data", "catalog.json")
    return json.load(open(p)) if os.path.exists(p) else {"ngay": "?", "model": {}}


def uoc_tinh(model, payload, props):
    """(USD, giải thích). USD = None khi không chắc — thà hỏi thừa còn hơn báo thấp."""
    c = catalog()["model"].get(model)
    if not c:
        return None, "model chưa có trong catalog"
    ban = c["mo_ta_gia"] or f"{c['gia_api']} USD/{c['don_vi']}"
    g = c.get("gia_chuan") if c.get("gia_chuan") is not None else c.get("gia_phang")
    if g is None:
        return None, ban
    hieu = lambda k: payload.get(k, props.get(k, {}).get("default"))
    if hieu("enable_web_search") or hieu("multi_prompt"):
        return None, "có tìm web hoặc nhiều cảnh, phải tự cộng. " + ban
    res = str(hieu("resolution") or "").lower()
    res = {"auto_2k": "2k", "auto_1k": "1k", "auto_4k": "4k"}.get(res, res)
    bac, phi = c.get("bac") or {}, c.get("phi_anh")
    anh = [v for k, v in payload.items() if k.endswith(("image_url", "image_urls", "images"))]
    so_anh = sum(len(v) if isinstance(v, list) else 1 for v in anh)
    if c["loai"].endswith("video"):
        if c["loai"] in ("video-to-video", "audio-to-video"):
            return None, "tính theo độ dài file vào. " + ban
        so_giay = "".join(ch for ch in str(hieu("duration") or "") if ch.isdigit() or ch == ".")
        if not so_giay:
            return None, "không rõ số giây. " + ban
        if res and bac:
            if res not in bac:
                return None, f"chưa có giá mức {res}. {ban}"
            g = bac[res]
        elif res and res != str(c.get("muc", res)).lower():
            return None, f"{res} khác mức chuẩn {c.get('muc')}. {ban}"
        return g * float(so_giay) + (phi or 0) * so_anh, f"{g} USD/giây × {so_giay}s ({res or c.get('muc') or 'một giá'})"
    size = hieu("image_size")
    if isinstance(size, dict):
        diem = size.get("width", 0) * size.get("height", 0)
        co = "1k" if diem <= 1_100_000 else "2k" if diem <= 4_624_220 else "4k"
    else:
        co = next((t for t in ("4k", "3k", "2k") if t in str(size or "").lower()), "")
    co = co or res
    if c.get("chat_luong"):
        q = hieu("quality")
        if co not in ("", "1k") or q not in c["chat_luong"]:
            return None, f"quality={q}, khổ {co or '1k'}: chưa có giá sẵn. {ban}"
        g = c["chat_luong"][q]
    elif co and co in bac:
        g = bac[co]
    elif co not in ("", "1k", "0.5k", "512", "768", str(c.get("muc", "")).lower()) and c.get("gia_phang") is None:
        return None, f"khổ {co} lớn hơn mức chuẩn. {ban}"
    if so_anh > 1:
        if phi is None:
            return None, f"{so_anh} ảnh vào, giá chuẩn chỉ tính 1. {ban}"
        g += phi * (so_anh - 1)
    n = int(hieu("num_images") or 1) * int(hieu("max_images") or 1)
    return g * n, f"{g:.4g} USD/ảnh × {n}"


def gac_tien(model, payload, args):
    """In giá trước khi gửi; dừng khi vượt trần hoặc không ước được mà chưa khai --ok-gia."""
    usd, vi = uoc_tinh(model, payload, input_props(model))
    print(f"giá ước tính: {'?' if usd is None else f'{usd:.4f} USD'} — {vi}", file=sys.stderr)
    tuoi = tuoi_catalog()
    if tuoi > 14:
        print(f"⚠️ bảng giá đã {tuoi} ngày — nên chạy cap_nhat_gia.py", file=sys.stderr)
    if args.thu:
        cat = lambda v: ([cat(x) for x in v] if isinstance(v, list) else
                         v[:60] + "…" if isinstance(v, str) and v.startswith("data:") else v)
        print(json.dumps({"model": model, "input": {k: cat(v) for k, v in payload.items()}, "uoc_tinh_usd": usd},
                         ensure_ascii=False, indent=2)[:3000])
        sys.exit(0)
    if usd is None:
        if args.ok_gia is None:
            die("chưa ước được giá nên CHƯA gửi. Tự tính từ câu niêm yết ở trên rồi khai --ok-gia <USD>")
        usd = args.ok_gia
    if usd > args.toi_da:
        die(f"{usd:.2f} USD vượt trần {args.toi_da} USD nên CHƯA gửi. Nâng bằng --toi-da khi người dùng đã đồng ý mức đó")


def tuoi_catalog():
    try:
        return int((time.time() - time.mktime(time.strptime(catalog()["ngay"], "%Y-%m-%d"))) / 86400)
    except ValueError:
        return 999


def image_field(model, refs):
    """Mỗi model một tên cổng ảnh (image_url, image_urls, start_image_url…) — hỏi schema."""
    props = input_props(model)
    if "image_urls" in props and (len(refs) > 1 or "image_url" not in props):
        return "image_urls", refs
    if "reference_image_urls" in props and "image_url" not in props and "start_image_url" not in props:
        return "reference_image_urls", refs
    for k in ("image_url", "start_image_url", "first_image_url", "first_frame_url", "first_frame_image_url",
              "input_image_url", "reference_image_url"):
        if k in props:
            if len(refs) > 1:
                die(f"{model} chỉ nhận một ảnh ({k})")
            return k, refs[0]
    if props:
        die(f"{model} không có cổng ảnh. Có: {', '.join(props)}")
    return ("image_urls", refs) if len(refs) > 1 else ("image_url", refs[0])


def request(url, method="GET", body=None):
    headers = {"Authorization": f"Key {get_key()}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    for lan in range(6 if method == "GET" else 1):      # POST không tự gửi lại: có thể trả tiền hai lần
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if method == "GET" and (e.code == 429 or e.code >= 500) and lan < 5:
                time.sleep(3 * (lan + 1))
                continue
            die(f"HTTP {e.code} {url}\n{clean_error(e.read().decode(errors='replace'))}")
        except LOI_MANG as e:
            loi = e
            time.sleep(3 * (lan + 1) if method == "GET" else 0)
    if method == "POST":
        die(f"đứt mạng lúc gửi ({loi}). Job CÓ THỂ đã chạy: xem https://fal.ai/dashboard/requests trước khi gửi lại")
    die(f"lỗi mạng: {loi}. Lấy lại, không gửi lại: fal.py poll {url} -o <file>")


def to_data_uri(path):
    """Ảnh/video local -> data URI (fal chấp nhận thay cho URL)."""
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    with open(path, "rb") as f:
        return f"data:{mime};base64," + base64.b64encode(f.read()).decode()


def tai_len(path):
    """Tải file lên kho fal (CDN), trả URL. Dùng cho video và file lớn: nhiều model chặn data URI dài quá 2083 ký tự."""
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    h = {"Authorization": f"Key {get_key()}", "Content-Type": "application/json"}
    r = urllib.request.Request("https://rest.alpha.fal.ai/storage/upload/initiate?storage_type=fal-cdn-v3", method="POST",
                               data=json.dumps({"content_type": mime, "file_name": os.path.basename(path)}).encode(), headers=h)
    with urllib.request.urlopen(r, timeout=60) as x: d = json.load(x)
    with open(path, "rb") as fh:
        urllib.request.urlopen(urllib.request.Request(d["upload_url"], data=fh.read(), method="PUT", headers={"Content-Type": mime}), timeout=300).read()
    return d["file_url"]


def as_ref(value):
    """Giữ nguyên nếu là URL/data-uri; file local: video hoặc > 1,5 MB thì tải lên kho fal, còn lại nhúng data URI."""
    if value.startswith(("http://", "https://", "data:")):
        return value
    if not os.path.exists(value):
        die(f"không tìm thấy file: {value}")
    if os.path.getsize(value) > 1_500_000 or (mimetypes.guess_type(value)[0] or "").startswith(("video/", "audio/")):
        return tai_len(value)
    return to_data_uri(value)


def coerce(raw):
    """'true' -> True, '3' -> 3, '[..]'/'{..}' -> JSON, còn lại giữ string."""
    low = raw.lower()
    if low in ("true", "false"):
        return low == "true"
    if low == "null":
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        pass
    if raw[:1] in ("[", "{"):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
    return raw


def parse_inputs(pairs):
    out = {}
    for p in pairs or []:
        if "=" not in p:
            die(f"-i cần dạng key=value, nhận: {p}")
        k, v = p.split("=", 1)
        out[k.strip()] = coerce(v)
    return out


def submit(model, payload, wait=True, quiet=False):
    if not wait:
        return request(f"{QUEUE}/{model}", "POST", payload)

    job = request(f"{QUEUE}/{model}", "POST", payload)
    status_url, result_url = job["status_url"], job["response_url"]
    print(f"đã gửi {job['request_id']} → {model}\n  mất kết nối thì lấy lại: fal.py poll {status_url} -o <file>", file=sys.stderr)

    delay, waited = 2, 0
    while True:
        st = request(status_url)
        state = st.get("status")
        if state == "COMPLETED":
            break
        if state not in ("IN_QUEUE", "IN_PROGRESS"):
            die(f"trạng thái bất thường: {json.dumps(st)[:500]}")
        if not quiet:
            pos = st.get("queue_position")
            extra = f" (hàng đợi {pos})" if pos else ""
            print(f"  ...{state}{extra} — {waited}s", file=sys.stderr)
        time.sleep(delay)
        waited += delay
        delay = min(delay + 1, 10)
        if waited > 1800:
            die(f"quá 30 phút vẫn chưa xong. Xem lại: {status_url}")
    return request(result_url)


def collect_urls(node, acc):
    if isinstance(node, dict):
        u = node.get("url")
        if isinstance(u, str) and u.startswith("http"):
            acc.append((u, node.get("content_type", "")))
        for v in node.values():
            collect_urls(v, acc)
    elif isinstance(node, list):
        for v in node:
            collect_urls(v, acc)
    return acc


def download(result, out):
    """out = đường dẫn file (1 kết quả) hoặc thư mục (nhiều kết quả)."""
    urls = collect_urls(result, [])
    if not urls:
        return []
    multi = len(urls) > 1
    is_dir = out.endswith("/") or os.path.isdir(out) or (multi and not os.path.splitext(out)[1])
    if is_dir:
        os.makedirs(out, exist_ok=True)
    else:
        parent = os.path.dirname(os.path.abspath(out))
        os.makedirs(parent, exist_ok=True)

    saved = []
    for i, (url, ctype) in enumerate(urls):
        if is_dir:
            name = os.path.basename(urllib.parse.urlparse(url).path) or f"out_{i}"
            path = os.path.join(out, name)
        elif multi:
            base, ext = os.path.splitext(out)
            path = f"{base}_{i}{ext}"
        else:
            path = out
        for lan in range(4):
            try:
                with urllib.request.urlopen(url, timeout=300) as r:
                    data = r.read()
                break
            except LOI_MANG as e:
                if lan == 3:
                    die(f"đã tạo xong nhưng tải lỗi ({e}). Tải tay: {url}")
                time.sleep(3 * (lan + 1))
        with open(path, "wb") as f:
            f.write(data)
        saved.append(path)
    return saved


def finish(result, args):
    saved = download(result, args.output) if args.output else []
    if args.json or not saved:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    for p in saved:
        print(f"đã lưu: {p}", file=sys.stderr)


# ---------------------------------------------------------------- commands

def chay(model, payload, args):
    duoi = os.path.splitext(args.output or "")[1][1:].lower().replace("jpg", "jpeg")
    if duoi and "output_format" not in payload and duoi in (enum_of(input_props(model).get("output_format", {})) or []):
        payload["output_format"] = duoi         # không thì poster.png chứa dữ liệu JPEG
    payload = fit(model, payload)
    gac_tien(model, payload, args)
    finish(submit(model, payload, quiet=args.quiet), args)


def cmd_image(args):
    model = args.model or (DEFAULT_EDIT_MODEL if args.image else DEFAULT_IMAGE_MODEL)
    payload = {"prompt": args.prompt}
    if args.size:
        payload["image_size"] = coerce(args.size)
    if args.aspect:
        payload["aspect_ratio"] = args.aspect
    if args.resolution:
        payload["resolution"] = args.resolution
    if args.n:
        payload["num_images"] = args.n
    if args.seed is not None:
        payload["seed"] = args.seed
    if args.image:
        key, value = image_field(model, [as_ref(p) for p in args.image])
        payload[key] = value
    payload.update(parse_inputs(args.input))
    chay(model, payload, args)


def cmd_video(args):
    model = args.model
    if model is None:
        model = DEFAULT_I2V_MODEL if args.image else DEFAULT_VIDEO_MODEL
    payload = {"prompt": args.prompt}
    if args.image:
        key, value = image_field(model, [as_ref(p) for p in args.image])
        payload[key] = value
    if args.image_cuoi:
        cong = next((k for k in ("end_image_url", "last_frame_url", "last_image_url", "tail_image_url",
                                 "last_frame_image_url") if k in input_props(model)), None)
        if not cong:
            die(f"{model} không nhận ảnh khung cuối")
        payload[cong] = as_ref(args.image_cuoi)
    if args.duration:
        payload["duration"] = coerce(args.duration)
    if args.resolution:
        payload["resolution"] = args.resolution
    if args.aspect:
        payload["aspect_ratio"] = args.aspect
    if args.seed is not None:
        payload["seed"] = args.seed
    payload.update(parse_inputs(args.input))
    chay(model, payload, args)


def cmd_run(args):
    payload = parse_inputs(args.input)
    if args.prompt:
        payload["prompt"] = args.prompt
    for spec in args.file or []:
        if "=" not in spec:
            die(f"--file cần dạng key=path, nhận: {spec}")
        k, v = spec.split("=", 1)
        payload[k] = as_ref(v)
    if not payload:
        die("chưa có input nào. Dùng -i key=value hoặc --prompt.")
    payload = fit(args.model, payload)
    gac_tien(args.model, payload, args)
    if args.no_wait:
        print(json.dumps(submit(args.model, payload, wait=False), indent=2))
        return
    finish(submit(args.model, payload, quiet=args.quiet), args)


def cmd_schema(args):
    sch = input_schema(args.model)
    if not sch:
        die(f"không đọc được schema của {args.model}")
    required = set(sch.get("required", []))
    print(f"# {args.model}\n")
    for key, prop in sch.get("properties", {}).items():
        typ = prop.get("type") or "/".join(x.get("type", "object") for x in prop.get("anyOf", [])) or "object"
        line = f"- {key}: {typ}{' (bắt buộc)' if key in required else ''}"
        if enum_of(prop):
            line += f"  [{', '.join(map(str, enum_of(prop)))}]"
        if prop.get("default") is not None:
            line += f"  mặc định={prop['default']}"
        print(line)
        if prop.get("description"):
            print(f"    {prop['description'].strip().splitlines()[0][:200]}")


DONG_NGHIA = {"xoá nền": "background/remove|background-removal|rembg|birefnet", "xóa nền": "background/remove|background-removal|rembg|birefnet",
              "ghép mặt": "swap|character|face", "giữ mặt": "character|reference|face", "khớp môi": "lip", "làm nét": "upscale",
              "phóng to": "upscale", "thử đồ": "try-on|tryon"}


def cmd_tim(args):
    """Tìm trong catalog đã quét (không mạng, không tốn tiền)."""
    cat, cau = catalog(), " ".join(args.tu_khoa).lower()
    for viet, anh in DONG_NGHIA.items():
        cau = cau.replace(viet, anh)
    tu = cau.split()
    if args.re and not args.loai:
        die("--re cần kèm --loai (giá ảnh và giá giây video không so được với nhau)")
    ds = [(i, c) for i, c in cat["model"].items()
          if all(any(x in f"{i} {c['ten']} {c['hang']}".lower() for x in t.split("|")) for t in tu)
          and (not args.loai or c["loai"] == args.loai) and not c["cu"]
          and (not args.toi_da_gia or (c.get("gia_chuan") or 9e9) <= args.toi_da_gia)]
    khoa = (lambda x: (x[1].get("gia_chuan") or 9e9, x[0])) if args.re else (lambda x: -x[1].get("elo", 0))
    ds.sort(key=khoa)
    print(f"# {len(ds)} model, catalog quét {cat['ngay']}")
    if args.re and ds and not ds[0][1].get("gia_chuan"):
        print("# nhóm này chưa có giá chuẩn để so rẻ/đắt, đọc giá từng dòng")
    for i, c in ds[:args.so]:
        g = f"{c['gia_chuan']} USD/{'giây' if c['loai'].endswith('video') else 'ảnh'}" if c.get("gia_chuan") else \
            (c["mo_ta_gia"][:110] or f"{c['gia_api']} USD/{c['don_vi']}")
        chat = f"Elo {c['elo']}" if "elo" in c else (f"~họ {c['cung_ho']}" if "cung_ho" in c else "chưa chấm")
        print(f"{i} | {c['loai']} | {chat} | {g}")


def cmd_gia(args):
    """Giá sống từ API + lời niêm yết trong catalog."""
    cat = catalog()
    for m in args.model:
        c = cat["model"].get(m, {})
        p = request(PRICING + urllib.parse.quote(m)).get("prices", [])
        song = f"{p[0]['unit_price']} USD/{p[0]['unit']}" if p else "không có"
        print(f"{m}\n  API hôm nay: {song}\n  niêm yết ({cat['ngay']}): {c.get('mo_ta_gia') or '—'}")
        if p and c and p[0]["unit_price"] != c["gia_api"]:
            print(f"  ⚠️ giá API đã đổi (lúc quét: {c['gia_api']}) — chạy cap_nhat_gia.py")


def comfy(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(COMFY + path, data=data,
                                    headers={"Content-Type": "application/json"}), timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        die(f"ComfyUI {e.code}: {e.read().decode(errors='replace')[:1500]}")
    except urllib.error.URLError:
        die(f"ComfyUI chưa chạy ở {COMFY}. Mở ComfyUI hoặc đặt biến COMFY_URL")


def comfy_upload(path):
    """Đưa ảnh local vào thư mục input của ComfyUI, trả tên cho node LoadImage."""
    b = "----fal" + os.urandom(8).hex()
    ten = f"fal_{os.urandom(4).hex()}{os.path.splitext(path)[1]}"
    with open(path, "rb") as f:
        body = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{ten}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + f.read() + f"\r\n--{b}--\r\n".encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(COMFY + "/upload/image", data=body, headers={
                "Content-Type": f"multipart/form-data; boundary={b}"}), timeout=120) as r:
            d = json.loads(r.read().decode())
    except LOI_MANG as e:
        die(f"không đưa được ảnh vào ComfyUI: {e}")
    return os.path.join(d.get("subfolder", ""), d["name"])


def node_fal(model, payload, anh):
    """(node, ngõ ra). anh = các dây IMAGE. Dùng node riêng của model nếu đủ cổng, không thì node gọi tự do."""
    key = "FalAPI_" + model.replace("/", "-")
    node = comfy("/object_info/" + urllib.parse.quote(key)).get(key)
    tieu_de = {"_meta": {"title": "fal: " + model}}
    cong_anh = image_field(model, ["x"] * len(anh))[0] if anh else None
    if node:
        bat_buoc, tuy = node["input"].get("required", {}), node["input"].get("optional", {})
        ten = {**tuy, **bat_buoc}
        vao = {}
        for k, v in payload.items():
            if f"{k}_direct_url" in ten:
                k, v = f"{k}_direct_url", ",".join(v) if isinstance(v, list) else v
            vao[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
        if len(anh) == 1 and cong_anh in ten and ten[cong_anh][0] == "IMAGE":
            vao[cong_anh] = anh[0]
        for k, spec in bat_buoc.items():
            if k not in vao and len(spec) > 1 and "default" in spec[1] and spec[0] != "IMAGE":
                vao[k] = spec[1]["default"]
        du = all(k in ten for k in vao) and all(k in vao for k in bat_buoc) and (not anh or cong_anh in vao)
        if du:
            return {"class_type": key, "inputs": vao, **tieu_de}, node["output"]
    if anh and (len(anh) > 2 or cong_anh not in ("image_url", "image_urls") or (len(anh) == 1 and cong_anh == "image_urls")):
        die(f"ComfyUI chưa nối được {len(anh)} ảnh vào cổng {cong_anh} của {model}. Đổi model, hoặc chạy fal.py image/video")
    if any(isinstance(v, str) and v.startswith("data:") for v in payload.values()):
        die("file local cho ComfyUI phải đi qua --image")
    vao = {"endpoint_id": model, "arguments_json": json.dumps(payload, ensure_ascii=False), "seed": -1}
    vao.update(zip(("image", "image_2"), anh))
    return {"class_type": "FalAnyEndpoint_fal", "inputs": vao, **tieu_de}, ["IMAGE", "VIDEO", "AUDIO", "STRING"]


def la_video(model):
    c = catalog()["model"].get(model)
    return c["loai"].endswith("video") if c else "video" in model


def cmd_comfy(args):
    """Dựng workflow ComfyUI (API format); mặc định chỉ ghi file. --anh-prompt nối thêm bước tạo ảnh đứng trước."""
    payload = parse_inputs(args.input)
    if args.prompt:
        payload["prompt"] = args.prompt
    g, anh, buoc = {}, [], []
    if args.anh_prompt:
        pa = {"prompt": args.anh_prompt}
        khung = payload.get("aspect_ratio")
        if khung and "aspect_ratio" in input_props(args.anh_model):
            pa["aspect_ratio"] = khung
        pa = fit(args.anh_model, pa)
        g["1"], ra = node_fal(args.anh_model, pa, [])
        anh.append(["1", ra.index("IMAGE")])
        buoc.append((args.anh_model, pa))
        g["2"] = {"class_type": "SaveImage", "_meta": {"title": "Lưu ảnh"},
                  "inputs": {"images": anh[0], "filename_prefix": args.ten + "-anh"}}
    for p in args.image or []:
        n = str(len(g) + 1)
        if p.startswith("http"):
            die("--image của comfy nhận file local; URL thì dùng -i <cổng>=<url>")
        if not os.path.exists(p):
            die(f"không tìm thấy file: {p}")
        # chỉ đưa file vào ComfyUI khi không phải chạy thử
        g[n] = {"class_type": "LoadImage", "_meta": {"title": "Ảnh vào"},
                "inputs": {"image": os.path.basename(p) if args.thu else comfy_upload(p)}}
        anh.append([n, 0])
    # kiểm tham số với ảnh giữ chỗ, vì ảnh đi bằng dây chứ không nằm trong payload
    gia_payload = dict(payload)
    cong = None
    if anh:
        cong, gt = image_field(args.model, ["https://giu.cho/x.png"] * len(anh))
        gia_payload[cong] = gt
    gia_payload = fit(args.model, gia_payload)
    payload = {k: v for k, v in gia_payload.items() if k != cong}
    nut, ra = node_fal(args.model, payload, anh)
    kieu = "VIDEO" if la_video(args.model) else "IMAGE"
    if kieu not in ra:
        die(f"node {nut['class_type']} không trả {kieu}")
    n = str(len(g) + 1)
    g[n] = nut
    noi = [n, ra.index(kieu)]
    if kieu == "VIDEO":
        luu = {"class_type": "SaveVideo", "_meta": {"title": "Lưu video"},
               "inputs": {"video": noi, "filename_prefix": args.ten, "format": "auto", "format.codec": "auto"}}
    else:
        luu = {"class_type": "SaveImage", "_meta": {"title": "Lưu ảnh"}, "inputs": {"images": noi, "filename_prefix": args.ten}}
    g[str(len(g) + 1)] = luu
    os.makedirs(os.path.dirname(os.path.abspath(args.luu)), exist_ok=True)
    with open(args.luu, "w") as f:
        json.dump(g, f, ensure_ascii=False, indent=2)
    print(f"workflow: {args.luu} ({' → '.join(x['class_type'] for x in g.values())})")
    buoc.append((args.model, gia_payload))
    tong = 0
    for m, p in buoc:
        usd, vi = uoc_tinh(m, p, input_props(m))
        print(f"  {m}: {'?' if usd is None else f'{usd:.4f} USD'} — {vi}")
        tong = None if usd is None or tong is None else tong + usd
    print(f"tổng ước tính: {'?' if tong is None else f'{tong:.4f} USD'}")
    if args.thu or not args.chay:
        print("CHƯA chạy, chưa tốn tiền.")
        return
    if tong is None:
        if args.ok_gia is None:
            die("chưa ước được giá nên CHƯA chạy. Tự tính từ niêm yết rồi khai --ok-gia <USD>")
        tong = args.ok_gia
    if tong > args.toi_da:
        die(f"{tong:.2f} USD vượt trần {args.toi_da} USD nên CHƯA chạy")
    pid = comfy("/prompt", {"prompt": g})["prompt_id"]
    print(f"prompt_id {pid}", file=sys.stderr)
    for _ in range(360):
        h = comfy("/history/" + pid).get(pid)
        if h:
            if h["status"].get("status_str") != "success":
                loi = [m[1].get("exception_message") for m in h["status"].get("messages", []) if m[0] == "execution_error"]
                die(f"ComfyUI chạy lỗi: {loi}")
            for o in h["outputs"].values():
                for ds in o.values():
                    for f in ds if isinstance(ds, list) else []:
                        if isinstance(f, dict) and f.get("filename"):
                            print(f"đã lưu trong output ComfyUI: {os.path.join(f.get('subfolder', ''), f['filename'])}")
            return
        time.sleep(5)
    die(f"quá 30 phút; job vẫn chạy, xem {COMFY}/history/{pid} — KHÔNG gửi lại (mất tiền hai lần)")


def cmd_poll(args):
    url = args.url_or_id
    if not url.startswith("http"):
        die("cần status_url hoặc response_url đầy đủ (có trong output --no-wait)")
    if not url.startswith(QUEUE + "/"):         # request() gửi kèm khoá, chỉ được gửi tới fal
        die(f"URL phải bắt đầu bằng {QUEUE}/")
    st = request(url)
    if st.get("status") in ("IN_QUEUE", "IN_PROGRESS"):
        print(json.dumps(st, indent=2))
        return
    result = request(url.replace("/status", "")) if url.endswith("/status") else st
    finish(result, args)


def main():
    ap = argparse.ArgumentParser(prog="fal.py", description="fal.ai — tạo ảnh & video")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("-o", "--output", help="file hoặc thư mục để lưu kết quả")
        p.add_argument("-i", "--input", action="append", help="tham số thêm: key=value")
        p.add_argument("--json", action="store_true", help="in JSON đầy đủ")
        p.add_argument("--thu", action="store_true", help="chạy thử: kiểm tham số + in giá, KHÔNG gửi, không tốn tiền")
        p.add_argument("--toi-da", type=float, default=TRAN_USD, help=f"trần USD một lệnh (mặc định {TRAN_USD})")
        p.add_argument("--ok-gia", type=float, metavar="USD", help="script không ước được giá: khai số tự tính từ niêm yết")
        p.add_argument("-q", "--quiet", action="store_true", help="tắt log tiến trình")

    p = sub.add_parser("image", help="tạo/chỉnh ảnh")
    p.add_argument("prompt")
    p.add_argument("-m", "--model", default=None)
    p.add_argument("--image", action="append", help="ảnh tham chiếu (path hoặc URL); lặp lại được")
    p.add_argument("--size", help='vd: square_hd, landscape_16_9, {"width":1200,"height":600}')
    p.add_argument("--aspect", help="vd 16:9, 9:16, 1:1 (model đời mới dùng cái này thay --size)")
    p.add_argument("--resolution", help="vd 1k, 2k, 4k")
    p.add_argument("-n", type=int, help="số ảnh")
    p.add_argument("--seed", type=int)
    common(p)
    p.set_defaults(func=cmd_image)

    p = sub.add_parser("video", help="tạo video từ text hoặc từ ảnh")
    p.add_argument("prompt")
    p.add_argument("-m", "--model", default=None)
    p.add_argument("--image", action="append", help="ảnh đầu (path hoặc URL) → image-to-video; lặp lại cho model nhiều ảnh tham chiếu")
    p.add_argument("--image-cuoi", help="ảnh khung cuối, nếu model hỗ trợ")
    p.add_argument("--duration", help="độ dài, vd 5 hoặc '5s' tùy model")
    p.add_argument("--resolution", help="vd 480p, 720p, 1080p")
    p.add_argument("--aspect", help="vd 16:9, 9:16, 1:1")
    p.add_argument("--seed", type=int)
    common(p)
    p.set_defaults(func=cmd_video)

    p = sub.add_parser("run", help="gọi bất kỳ model nào với payload tự do")
    p.add_argument("model")
    p.add_argument("--prompt")
    p.add_argument("--file", action="append", help="key=path — nhúng file local thành data URI")
    p.add_argument("--no-wait", action="store_true", help="chỉ gửi, không chờ; in request_id")
    common(p)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("schema", help="xem input schema của một model")
    p.add_argument("model")
    p.set_defaults(func=cmd_schema)

    p = sub.add_parser("tim", help="tìm model theo từ khoá, xếp theo Elo (không mạng)")
    p.add_argument("tu_khoa", nargs="*")
    p.add_argument("--loai", help="text-to-image, image-to-image, text-to-video, image-to-video, video-to-video…")
    p.add_argument("--re", action="store_true", help="xếp rẻ trước thay vì Elo")
    p.add_argument("--toi-da-gia", type=float, help="USD/ảnh hoặc USD/giây")
    p.add_argument("--so", type=int, default=15)
    p.set_defaults(func=cmd_tim)

    p = sub.add_parser("gia", help="giá sống + niêm yết của model")
    p.add_argument("model", nargs="+")
    p.set_defaults(func=cmd_gia)

    p = sub.add_parser("comfy", help="dựng workflow ComfyUI cho một model; --chay để chạy")
    p.add_argument("model")
    p.add_argument("--prompt")
    p.add_argument("-i", "--input", action="append", help="tham số thêm: key=value")
    p.add_argument("--image", action="append", help="ảnh local đưa vào (LoadImage); tối đa 2")
    p.add_argument("--anh-prompt", help="tạo ảnh từ mô tả này trước, rồi nối làm đầu vào")
    p.add_argument("--anh-model", default=DEFAULT_IMAGE_MODEL, help="model cho bước tạo ảnh")
    p.add_argument("--thu", action="store_true", help="chỉ dựng file và báo giá")
    p.add_argument("--toi-da", type=float, default=TRAN_USD)
    p.add_argument("--ok-gia", type=float, metavar="USD")
    p.add_argument("--luu", default="workflow.json", help="file workflow ghi ra")
    p.add_argument("--ten", default="fal/ket-qua", help="tiền tố file trong output ComfyUI")
    p.add_argument("--chay", action="store_true", help="chạy luôn (tốn tiền)")
    p.set_defaults(func=cmd_comfy)

    p = sub.add_parser("poll", help="lấy kết quả của request đã gửi")
    p.add_argument("url_or_id", help="status_url hoặc response_url")
    common(p)
    p.set_defaults(func=cmd_poll)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
