import os
import json
import hashlib
import mimetypes
import requests
import zipfile
from datetime import datetime, timezone

# ===== 配置 =====
MEMOS_JSON = "memos.json"        # 你的 Memos 导出文件
ARCHIVE_DIR = "archive"          # 输出目录
ZIP_NAME = "memos-archive.zip"   # 打包 zip 文件
ACTOR_URL = "https://memos.example.com/users/memos"  # 伪造的 Actor 地址
USERNAME = "1900"               # 账号用户名
DISPLAY_NAME = "1900"    # 账号显示名
AVATAR_URL = None                # 可选：用户头像 URL（留空则不生成）
TIMEZONE = timezone.utc          # 时间统一转 UTC

# ===== 工具函数 =====
def isoformat(ts: int) -> str:
    """把 Unix 时间戳转换为 ISO8601"""
    return datetime.fromtimestamp(ts, tz=TIMEZONE).isoformat().replace("+00:00", "Z")

def sha_path(name: str) -> str:
    """用 sha256 生成多层目录路径"""
    h = hashlib.sha256(name.encode("utf-8")).hexdigest()
    parts = [h[i:i+3] for i in range(0, 18, 3)]
    return os.path.join("media_attachments", "files", *parts, "original")

def download_file(url: str, suggested_name=None):
    """下载文件到 archive/media_attachments，保持 Mastodon 风格的多层级目录"""
    try:
        r = requests.get(url, timeout=30, stream=True)
        r.raise_for_status()
    except Exception as e:
        print(f"[WARN] 下载失败 {url}: {e}")
        return None, None

    content_type = (
        r.headers.get("Content-Type")
        or mimetypes.guess_type(url)[0]
        or "application/octet-stream"
    )
    ext = mimetypes.guess_extension(content_type) or os.path.splitext(url)[1] or ""
    fname = (suggested_name or os.path.basename(url.split("?")[0]) or "file") + ext

    dest_dir = os.path.join(ARCHIVE_DIR, sha_path(url))
    # ✅ 关键：确保完整父目录存在
    os.makedirs(dest_dir, exist_ok=True)

    dest_path = os.path.join(dest_dir, fname)
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)  # ✅ 这里保证多层目录存在

    with open(dest_path, "wb") as f:
        for chunk in r.iter_content(65536):
            f.write(chunk)

    rel_path = "/" + os.path.relpath(dest_path, ARCHIVE_DIR).replace("\\", "/")
    return rel_path, content_type

# ===== 主流程 =====
def main():
    os.makedirs(ARCHIVE_DIR, exist_ok=True)

    with open(MEMOS_JSON, "r", encoding="utf-8") as f:
        memos = json.load(f)

    ordered_items = []

    for memo in memos:
        memo_id = str(memo["id"])
        published = isoformat(memo["createdTs"])
        content_html = "<p>" + memo["content"].replace("\n", "<br>") + "</p>"

        obj = {
            "id": f"{ACTOR_URL}/statuses/{memo_id}",
            "type": "Note",
            "published": published,
            "attributedTo": ACTOR_URL,
            "content": content_html,
            "to": ["https://www.w3.org/ns/activitystreams#Public"],
            "cc": [],
            "attachment": [],
        }

        # 附件处理
        for res in memo.get("resourceList", []):
            url = res.get("externalLink")
            name = res.get("filename") or f"res-{res.get('id','')}"
            rel_url, media_type = download_file(url, name)
            if rel_url:  # 只有下载成功才生成附件
                att = {
                    "type": "Document",
                    "mediaType": media_type,
                    "url": rel_url,
                    "name": name,
                }
                obj["attachment"].append(att)
                # 如果是图片，也插入到正文里
                if media_type.startswith("image/"):
                    obj["content"] += f'<p><img src="{rel_url}" alt="{name}"></p>'
            else:
                print(f"[WARN] 附件下载失败，跳过：{url}")

        activity = {
            "id": obj["id"],
            "type": "Create",
            "actor": ACTOR_URL,
            "published": published,
            "to": ["https://www.w3.org/ns/activitystreams#Public"],
            "object": obj,
        }
        ordered_items.append(activity)

    # actor.json
    actor = {
        "@context": "https://www.w3.org/ns/activitystreams",
        "id": ACTOR_URL,
        "type": "Person",
        "preferredUsername": USERNAME,
        "name": DISPLAY_NAME,
        "url": ACTOR_URL,
    }
    if AVATAR_URL:
        rel_url, media_type = download_file(AVATAR_URL, "avatar")
        if rel_url:
            actor["icon"] = {
                "type": "Image",
                "mediaType": media_type,
                "url": rel_url,
            }

    with open(os.path.join(ARCHIVE_DIR, "actor.json"), "w", encoding="utf-8") as f:
        json.dump(actor, f, ensure_ascii=False, indent=2)

    # outbox.json
    outbox = {
        "@context": "https://www.w3.org/ns/activitystreams",
        "id": ACTOR_URL + "/outbox",
        "type": "OrderedCollection",
        "totalItems": len(ordered_items),
        "orderedItems": ordered_items,
    }
    with open(os.path.join(ARCHIVE_DIR, "outbox.json"), "w", encoding="utf-8") as f:
        json.dump(outbox, f, ensure_ascii=False, indent=2)

    # 空 map 文件
    for name in ("status-map.json", "attachment-map.json"):
        with open(os.path.join(ARCHIVE_DIR, name), "w") as f:
            f.write("{}")

    # 打包 zip
    with zipfile.ZipFile(ZIP_NAME, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(ARCHIVE_DIR):
            for file in files:
                path = os.path.join(root, file)
                arcname = os.path.relpath(path, ARCHIVE_DIR)
                zipf.write(path, arcname)

    print(f"✅ 导出完成: {ZIP_NAME} (共 {len(ordered_items)} 条 memo)")

if __name__ == "__main__":
    main()
