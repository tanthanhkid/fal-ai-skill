#!/usr/bin/env python3
"""Quét lại danh mục + giá fal.ai + điểm Artificial Analysis → data/catalog.json và 4 trang Markdown (bang-gia/).

python3 cap_nhat_gia.py            # quét mạng (~3 phút), ghi catalog + trang Markdown. Không tốn tiền fal.
python3 cap_nhat_gia.py --ghi-lai  # không quét, chỉ dựng lại trang từ bản quét đã lưu
python3 cap_nhat_gia.py --chot-gia # sau khi đã sửa tay giá chuẩn trong ghep-xep-hang.json: ghi nhận giá mới
"""
import datetime, hashlib, json, os, re, sys, time, unicodedata
import urllib.error, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
RAW, CAT, GHEP = (os.path.join(DATA, f) for f in ("tho.json", "catalog.json", "ghep-xep-hang.json"))
NOI_GHI = os.path.expanduser(os.environ.get("FAL_BANG_GIA") or os.path.join(HERE, "bang-gia"))
LOAI = ["text-to-image", "image-to-image", "video-to-image", "text-to-video", "image-to-video",
        "video-to-video", "audio-to-video"]
AA = {"t2i": "image/leaderboard/text-to-image", "edit": "image/leaderboard/editing",
      "t2v": "video/leaderboard/text-to-video", "i2v": "video/leaderboard/image-to-video"}
BANG = {"t2i": "Tạo ảnh từ chữ", "edit": "Sửa ảnh", "t2v": "Video từ chữ (có tiếng)", "i2v": "Video từ ảnh (có tiếng)"}
NHOM = {"text-rendering": "Chữ trong ảnh/video", "human-anatomy": "Người, tay chân", "marketing-and-advertising": "Quảng cáo",
        "retail-and-ecommerce": "Sản phẩm, bán hàng", "social-media-and-creator-content": "Mạng xã hội",
        "animation-and-gaming": "Hoạt hình, game", "live-action-film": "Phim người thật", "uiux-design": "Giao diện UI/UX",
        "layout": "Bố cục, poster", "architecture-and-real-estate": "Kiến trúc, nhà đất", "physics": "Vật lý, chuyển động",
        "identity-preserving-edit": "Giữ mặt/nhân vật khi sửa", "text-or-symbol-edits": "Sửa chữ trong ảnh",
        "enhancement-and-restoration": "Phục chế, làm nét", "camera-control": "Điều khiển máy quay",
        "multi-scene-and-narrative": "Nhiều cảnh, kể chuyện", "dialogue-and-lip-sync": "Thoại, khớp môi",
        "audio-synchronization": "Tiếng khớp hình", "spatio-temporal-consistency": "Nhất quán xuyên suốt"}
DV = {"images": "ảnh", "megapixels": "megapixel", "processed megapixels": "megapixel (vào+ra)", "seconds": "giây",
      "videos": "video", "units": "đơn vị quy đổi", "compute seconds": "giây máy chạy", "generations": "lượt",
      "minutes": "phút", "1000 tokens": "1.000 token", "video segments": "đoạn video", "credits": "credit",
      "input seconds": "giây đầu vào", "": "đơn vị", "1": "lượt"}


def tai(url, key=None):
    h = {"User-Agent": "Mozilla/5.0"}
    if key:
        h["Authorization"] = "Key " + key
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (k + 1)); continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(3 * (k + 1))
    raise RuntimeError("không tải được " + url)


def quet():
    sys.path.insert(0, os.path.join(HERE, "scripts"))
    from fal import get_key
    key, models, trang = get_key(), [], 1
    while True:
        d = json.loads(tai(f"https://fal.ai/api/models?page={trang}&limit=100"))
        models += d["items"]
        if trang >= d["pages"] or not d["items"]:
            break
        trang += 1
    if len(models) < d["total"] * 0.98:
        raise RuntimeError(f"danh mục thiếu: {len(models)}/{d['total']}")
    models = [m for m in models if m["category"] in LOAI and not m.get("removed")]
    print(f"danh mục: {len(models)} model ảnh/video", file=sys.stderr)
    gia = {}

    def lay(ids):
        try:
            for p in json.loads(tai("https://api.fal.ai/v1/models/pricing?endpoint_id=" + ",".join(ids), key))["prices"]:
                gia[p["endpoint_id"]] = [p["unit_price"], p["unit"]]
        except urllib.error.HTTPError:          # một id lỗi làm hỏng cả lô → chia đôi
            if len(ids) > 1:
                lay(ids[:len(ids) // 2]); lay(ids[len(ids) // 2:])
    ids = [m["id"] for m in models]
    for i in range(0, len(ids), 50):
        lay(ids[i:i + 50])
    print(f"giá: {len(gia)}/{len(ids)}", file=sys.stderr)
    xh = {}
    for k, duong in AA.items():
        s = tai("https://artificialanalysis.ai/" + duong)
        t = "".join(json.loads(c) for c in re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', s))
        xh[k], het = {}, 0
        for m in re.finditer(r'\[\{"formatted":\{"rank":1,', t):
            truoc = t[max(het, m.start() - 80):m.start()]
            nhom = re.search(r'\["([a-z0-9-]+)",$', truoc)
            nhom = nhom.group(1) if nhom else "chung"
            if nhom == "chung" and "chung" in xh[k]:
                break                            # khối thứ hai = bảng không tiếng, bỏ
            ds, n = json.JSONDecoder().raw_decode(t[m.start():])
            het = m.start() + n
            xh[k][nhom] = [[r["values"]["name"], round(r["values"]["elo"]),
                            r["values"].get("pricePer1kImages") or r["values"].get("pricePerMinute"),
                            round(r["values"].get("ciDelta") or 0)] for r in ds]
        if len(xh[k].get("chung", [])) < 20:
            raise RuntimeError(f"Artificial Analysis đổi cấu trúc trang ({k}) — sửa quet()")
    bo = [{k: m.get(k) for k in ("id", "title", "category", "date", "modelLab", "pricingInfoOverride", "deprecated")} for m in models]
    json.dump({"ngay": datetime.date.today().isoformat(), "models": bo, "gia": gia, "xh": xh},
              open(RAW, "w"), ensure_ascii=False)


def van_tay(text, don_gia):
    return hashlib.md5(((text or "") + json.dumps(don_gia)).encode()).hexdigest()[:8]


def so(x):
    return f"{x:.4f}".rstrip("0").rstrip(".") if x < 1 else f"{x:.2f}".rstrip("0").rstrip(".")


def gon(text):
    cau = re.split(r"(?<=[.])\s+(?=[A-Z0-9*$])", re.sub(r"\s+", " ", text.replace("**", "")).strip())
    giu = [c for c in cau if not re.match(r"(For example|Similarly|For \$1|See the desc)", c)]
    return " ".join(giu or cau).replace("|", "\\|")


def goc(i):
    return re.sub(r"/(text-to-image|image-to-image|edit|edit-image|text-to-video|image-to-video|generate)$", "", i)


def dung():
    tho, ghep = json.load(open(RAW)), json.load(open(GHEP))
    M = {m["id"]: m for m in tho["models"]}
    cat, canh_bao, xep = {}, [], {k: [] for k in AA}
    for i, m in M.items():
        g = tho["gia"].get(i) or [None, None]
        t = m.get("pricingInfoOverride") or ""
        cat[i] = {"ten": m["title"], "loai": m["category"], "hang": m.get("modelLab") or "", "ngay": (m["date"] or "")[:10],
                  "gia_api": g[0], "don_vi": g[1], "mo_ta_gia": gon(t) if t else "",
                  "khuyen_mai": bool(re.search(r"\d+% off", t)), "cu": bool(m.get("deprecated"))}
    ten2id = {}
    for nhom, ds in (("anh", ghep["anh"]), ("video", ghep["video"])):
        for ten, o in ds.items():
            for k in AA:
                if k not in o:
                    continue
                e = o[k]
                if e["id"] not in M:
                    canh_bao.append(f"`{e['id']}` ({ten}) không còn trên fal"); continue
                vt = van_tay(M[e["id"]].get("pricingInfoOverride"), cat[e["id"]]["gia_api"])
                if "--chot-gia" in sys.argv:
                    e["van_tay"] = vt
                lech = vt != e["van_tay"]
                if lech:
                    canh_bao.append(f"`{e['id']}` đổi bảng giá — giá chuẩn {e['gia']} USD cần xem lại")
                ten2id[(k, ten)] = dict({"bac": o.get("bac"), "them": o.get("them")}, **e, muc=o.get("muc"), lech=lech)
    for k in AA:
        for hang, (ten, elo, gia_aa, ci) in enumerate(tho["xh"][k]["chung"], 1):
            e = ten2id.get((k, ten))
            xep[k].append({"hang": hang, "ten": ten, "elo": elo, "ci": ci, "gia_aa": gia_aa, "fal": e})
            if e:
                c = cat[e["id"]]
                if elo > c.get("elo", 0):
                    c.update(elo=elo, bang=k, hang_elo=f"{hang}/{len(tho['xh'][k]['chung'])}")
                    c.update(gia_chuan=None if e["lech"] else e["gia"], muc=e["muc"] or "1K", bang=k)
                    if not e["lech"]:
                        c.update({x: e[x] for x in ("bac", "phi_anh", "chat_luong") if e.get(x) is not None})
    for c in cat.values():                       # giá một mức, không cần gõ tay
        so_tien = {float(x) for x in re.findall(r"\$(\d*\.?\d+)", c["mo_ta_gia"])}
        if "gia_chuan" not in c and c["don_vi"] in ("images", "seconds") and c["gia_api"] and so_tien <= {c["gia_api"]}:
            c["gia_phang"] = c["gia_api"]
    # điểm "cùng họ": chỉ trong cùng bảng, không gán cho bản rút gọn hay công cụ
    BANG_LOAI = {"text-to-image": "t2i", "image-to-image": "edit", "text-to-video": "t2v", "image-to-video": "i2v"}
    KHAC = {"flash", "fast", "draft", "dev", "lite", "mini", "turbo", "realtime", "lora", "base", "distilled", "segment", "quality",
            "dense-perception", "upsample", "layer-decomposition", "svg-layering", "layerize", "standard", "tiling", "upscale",
            "camera-controls", "lip-sync", "outpaint", "inpaint", "controlnet", "expand", "long-image"}
    co = [(goc(i), c) for i, c in cat.items() if "elo" in c]
    for i, c in cat.items():
        b = BANG_LOAI.get(c["loai"])
        if "elo" in c or not b:
            continue
        ho = [(g, x) for g, x in co if x["bang"] == b and i.startswith(g + "/") and not KHAC & set(i[len(g) + 1:].split("/"))]
        if ho:
            g, x = max(ho, key=lambda y: (len(y[0]), y[1]["elo"]))
            c["cung_ho"] = f"{x['ten']} {x['elo']}"
    moi = [r["ten"] for k in AA for r in xep[k] if not r["fal"] and r["hang"] <= 25]
    json.dump(ghep, open(GHEP, "w"), ensure_ascii=False, indent=1)
    json.dump({"ngay": tho["ngay"], "model": cat}, open(CAT, "w"), ensure_ascii=False, separators=(",", ":"))
    return tho, cat, xep, ten2id, canh_bao, sorted(set(moi))


def gia_hien(c):
    api = f"{so(c['gia_api'])} USD / {DV.get(c['don_vi'], c['don_vi'])}" if c["gia_api"] is not None else ""
    return c["mo_ta_gia"] or api or "không công bố"


def viet(tho, cat, xep, ten2id, canh_bao, moi):
    os.makedirs(NOI_GHI, exist_ok=True)
    n, ngay = len(cat), tho["ngay"]
    dau = f"---\ntags: [ai, fal, bang-gia]\ncap-nhat: {ngay}\n---\n\n"

    def chat(c):
        if "elo" in c:
            return f"**{c['elo']}** (hạng {c['hang_elo']})"
        return f"cùng họ {c['cung_ho']}" if "cung_ho" in c else "chưa chấm"

    def bang(loais):
        o = []
        for l in loais:
            ds = sorted((i for i in cat if cat[i]["loai"] == l), key=lambda i: (-cat[i].get("elo", 0), i))
            o.append(f"\n## {l} ({len(ds)})\n\n| Model ID | Chất lượng (Elo) | Giá fal niêm yết (USD) | Ra mắt |\n|---|---|---|---|")
            for i in ds:
                c = cat[i]
                o.append(f"| `{i}`{' ⚠️ ngừng' if c['cu'] else ''} | {chat(c)} | {gia_hien(c)} | {c['ngay']} |")
        return "\n".join(o)
    chu = ("Quay lại [[Chọn model fal.ai]]. Cột giá là lời niêm yết của fal (giữ tiếng Anh để khỏi dịch sai), thiếu thì lấy đơn giá API. "
           "«Cùng họ» là điểm của bản khác cùng họ, KHÔNG phải điểm của chính model đó. «Chưa chấm» = không có trong bảng xếp hạng.\n")
    for ten, ls in (("Bảng giá fal.ai - ảnh", LOAI[:3]), ("Bảng giá fal.ai - video", LOAI[3:])):
        open(os.path.join(NOI_GHI, ten + ".md"), "w").write(f"{dau}# {ten}\n\n{chu}{bang(ls)}\n")

    skill = open(os.path.join(HERE, "SKILL.md")).read()
    chon = skill.split("<!-- chon -->")[1].strip()       # một nguồn duy nhất: bảng trong SKILL.md
    vn = lambda x: so(x).replace(".", ",")
    o = [dau + "# Chọn model fal.ai\n",
         f"Quét {ngay}: {n} model ảnh/video. Xem thêm: [[Xếp hạng model fal.ai]] (điểm và giá các model có người chấm) · "
         "[[Bảng giá fal.ai - ảnh]] · [[Bảng giá fal.ai - video]] (đủ từng model). Dùng bằng skill `fal-ai`.\n",
         "## Chọn nhanh\n", chon + "\n",
         "## Giá một clip video có tiếng (USD, niêm yết)\n\nNhóm đầu bảng ở bảng video từ chữ, cộng bản rẻ. «—» là model không có mức đó hoặc chưa rõ giá.\n\n"
         "| Model | Elo từ chữ | Elo từ ảnh | 5 giây 720p | 5 giây 1080p | 30 giây 720p | Ghi chú |\n|---|---|---|---|---|---|---|"]
    ei = {r["ten"]: r["elo"] for r in xep["i2v"]}
    for r in [r for r in xep["t2v"] if r["fal"] and (r["elo"] >= 1090 or r["ten"] == "Veo 3.1")]:
        e, b = r["fal"], r["fal"].get("bac") or {}
        p7 = b.get("720p") or b.get("768p")
        ghi = [x for x in (e.get("them"), "đang giảm 50%, xem ngày hết hạn ở bảng giá" if cat[e["id"]]["khuyen_mai"] else "",
                           "fal đắt hơn giá gốc lúc chấm" if r["gia_aa"] and not b.get("1080p") and e["gia"] > 1.4 * r["gia_aa"] / 60 else "") if x]
        f = lambda g, s_: vn(g * s_) if g else "—"
        o.append(f"| {r['ten']} | {r['elo']} | {ei.get(r['ten'], '—')} | {f(p7, 5)} | {f(b.get('1080p'), 5)} | {f(p7, 30)} | {'; '.join(ghi)} |")
    o.append("\n## Theo nhu cầu\n\nBa model điểm cao nhất có trên fal; cột cuối là model rẻ nhất mà điểm còn nằm trong khoảng sai số của hạng 1. Điểm thường chấm ở 1080p hoặc chất lượng cao nhất, còn giá ở đây là giá chuẩn (720p, 1K).\n\n"
             "| Nhu cầu | Loại | Điểm cao nhất (Elo ± sai số) | Rẻ nhất mà vẫn ngang | ID |\n|---|---|---|---|---|")
    for s_, nhan in NHOM.items():
        for k in AA:
            ds = [(t, el, ci, ten2id[(k, t)]) for t, el, _, ci in tho["xh"][k].get(s_, []) if (k, t) in ten2id and not ten2id[(k, t)]["lech"]]
            if not ds:
                continue
            dau1 = ds[0]
            re_ = min((d for d in ds if d[1] + d[2] >= dau1[1] - dau1[2]), key=lambda d: d[3]["gia"])
            dv = "/giây" if k in ("t2v", "i2v") else "/ảnh"
            o.append(f"| {nhan} | {BANG[k].replace(' (có tiếng)', '')} | " + " · ".join(f"{t} ({el} ±{ci})" for t, el, ci, _ in ds[:3]) +
                     f" | {re_[0]} ({re_[1]}), {vn(re_[3]['gia'])} USD{dv} | `{re_[3]['id']}` |")
    nguon = ("\nNguồn: [fal.ai/models](https://fal.ai/models), API giá fal, [Artificial Analysis](https://artificialanalysis.ai/). "
             "Cập nhật: `python3 scripts/cap_nhat_gia.py`.\n")
    o.append("\n## Cần xem lại\n")
    o += ["- " + c for c in canh_bao] or ["- Không có model nào đổi giá từ lần chốt gần nhất."]
    open(os.path.join(NOI_GHI, "Chọn model fal.ai.md"), "w").write("\n".join(o) + "\n" + nguon)

    o = [dau + "# Xếp hạng model fal.ai\n\nQuay lại [[Chọn model fal.ai]].\n",
         "- **Elo**: người xem chấm mù từng cặp trên Artificial Analysis. Hai khoảng ± chồng lên nhau thì coi như ngang. Không so Elo giữa các bảng.\n"
         "- **Elo là điểm của cột «Giá lúc chấm»**, thường 1080p hoặc chất lượng cao nhất. Chạy ở giá chuẩn có thể kém hơn điểm này.\n"
         "- **Giá chuẩn**: 1 ảnh 1K (sửa ảnh = 1 vào + 1 ra), hoặc 5 giây video 720p có tiếng; mức khác ghi trong ngoặc. Giá niêm yết, chưa trừ khuyến mãi.\n"
         "- Nhiều model mặc định chạy 1080p hoặc 2K, đắt hơn giá chuẩn. Skill báo giá đúng mức trước khi gửi.\n"]
    for k in AA:
        video = k in ("t2v", "i2v")
        o.append(f"## {BANG[k]}\n\n| Hạng | Model | Elo | Giá chuẩn {'5 giây' if video else '1 ảnh'} (USD) | Giá lúc chấm (USD) | ID trên fal | Thêm khi gọi |\n|---|---|---|---|---|---|---|")
        for r in xep[k]:
            e = r["fal"]
            if not e:
                continue
            g = e["gia"] * (5 if video else 1) + (e.get("phi_anh") or 0) * video
            muc = f" ({e['muc']})" if e["muc"] and e["muc"] != "720p" else ""
            aa = r["gia_aa"] and vn(r["gia_aa"] * 5 / 60 if video else r["gia_aa"] / 1000)
            o.append(f"| {r['hang']} | {r['ten']} | {r['elo']} ±{r['ci']} | {'⚠️ giá đổi, xem lại' if e['lech'] else vn(g) + muc} | {aa or '—'} | `{e['id']}` | {e.get('them') or ''} |")
        o.append("\nKhông có trên fal ở loại này: " + ", ".join(f"{r['ten']} ({r['elo']})" for r in xep[k] if not r["fal"]) + ".\n")
    open(os.path.join(NOI_GHI, "Xếp hạng model fal.ai.md"), "w").write("\n".join(o) + nguon)
    print(f"đã ghi {n} model → {NOI_GHI}\ncảnh báo giá: {len(canh_bao)}\n" + "\n".join(canh_bao[:20]) +
          f"\ntop 25 chưa ghép ID fal: {', '.join(moi)}")


if __name__ == "__main__":
    if not {"--ghi-lai", "--chot-gia"} & set(sys.argv):
        quet()
    viet(*dung())
