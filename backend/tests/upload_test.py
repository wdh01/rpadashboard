from __future__ import annotations

import io

import httpx
from PIL import Image

BASE = "http://127.0.0.1:8080"


def main() -> int:
    admin = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
    response = admin.post(
        "/api/auth/login", json={"username": "admin", "password": "Admin@12345"}
    )
    print("login", response.status_code)
    if response.status_code != 200:
        return 1
    admin.headers["X-CSRF-Token"] = admin.cookies.get("rpa_csrf") or ""

    flows = admin.get("/api/admin/flows").json()["flows"]
    if not flows:
        print("no flows")
        return 1
    flow_id = flows[0]["id"]

    image = Image.new("RGB", (200, 80), (37, 99, 235))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    image_bytes = buffer.getvalue()

    upload = admin.post(
        f"/api/admin/flows/{flow_id}/images",
        files={"file": ("test.png", image_bytes, "image/png")},
    )
    print("image upload", upload.status_code, upload.text[:300])
    if upload.status_code != 200:
        return 1
    image_url = upload.json()["url"]

    served = admin.get(image_url)
    print("image served", served.status_code, served.headers.get("content-type"), len(served.content))

    anonymous = httpx.Client(base_url=BASE, trust_env=False, timeout=10)
    anonymous_response = anonymous.get(image_url)
    print("image anonymous", anonymous_response.status_code)

    attachment = admin.post(
        f"/api/admin/flows/{flow_id}/attachments",
        files={"file": ("使用说明.txt", "hello attachment".encode("utf-8"), "text/plain")},
    )
    print("attachment upload", attachment.status_code, attachment.text[:300])
    if attachment.status_code == 200:
        download_url = attachment.json()["attachment"]["download_url"]
        downloaded = admin.get(download_url)
        print(
            "attachment download",
            downloaded.status_code,
            downloaded.headers.get("content-disposition"),
            downloaded.text[:50],
        )

    doc = admin.put(
        f"/api/admin/flows/{flow_id}/doc",
        json={
            "doc_html": (
                "<h2>图片测试</h2><p>正文</p><script>alert('xss')</script>"
                f'<img src="{image_url}" alt="test" />'
            )
        },
    )
    print("save doc", doc.status_code, doc.text[:300])
    doc_data = admin.get(f"/api/flows/{flow_id}/doc").json()
    print("doc has script:", "<script" in doc_data["doc_html"])
    print("doc has image:", image_url in doc_data["doc_html"])
    print("doc html:", doc_data["doc_html"][:500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
