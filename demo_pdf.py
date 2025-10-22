import io, base64, requests
from PIL import Image
from jinja2 import Template
from playwright.sync_api import sync_playwright
import tempfile, os

PUBLIC_IMAGE_BASE = "https://storage.googleapis.com/dyt-challenge-images"
UPLOAD_URL        = os.getenv("UPLOAD_URL", "https://pdf-upload-mld2s2qvcq-uc.a.run.app/upload")
BEARER_TOKEN      = os.getenv("CHALLENGE_TOKEN", "supersecret")

GALLERY_HTML = """
<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <title>Patagonia – Photo Set</title>
    <style>
      @page { size: A4; margin: 12mm; }
      body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color: #111; }
      h1 { font-size: 22px; margin: 0 0 10px; }
      .grid { display: grid; grid-template-columns: 1fr; gap: 12px; }
      .card { border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px; }
      .ph { width: 100%; height: auto; border-radius: 8px; display: block; }
      .cap { margin-top: 6px; font-size: 11px; color: #374151; text-align: center; }
      .footer { margin-top: 12px; font-size: 10px; color: #6b7280; text-align: right; }
    </style>
  </head>
  <body>
    <h1>Patagonia – Take a Glance</h1>
    <div class="grid">
      {% for item in images %}
      <div class="card">
        <img class="ph" src="{{ item.data_url }}" alt="{{ item.caption }}">
        <div class="cap">{{ item.caption }}</div>
      </div>
      {% endfor %}
    </div>
    <div class="footer">Generated for demo purposes</div>
  </body>
</html>
"""

def fetch_downscale_to_data_url(url: str, max_w=1600, jpeg_quality=80) -> str:
    """Download, downscale, and return data URL (JPEG)."""
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    img = Image.open(io.BytesIO(r.content)).convert("RGB")
    # Resize preserving aspect ratio if wider than max_w
    if img.width > max_w:
        new_h = int(img.height * (max_w / img.width))
        img = img.resize((max_w, new_h), Image.LANCZOS)
    buff = io.BytesIO()
    img.save(buff, format="JPEG", quality=jpeg_quality, optimize=True)
    b64 = base64.b64encode(buff.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"

def build_html(image_names):
    items = []
    for name in image_names:
        url = f"{PUBLIC_IMAGE_BASE}/{name}"
        data_url = fetch_downscale_to_data_url(url, max_w=1600, jpeg_quality=78)
        items.append({"data_url": data_url, "caption": name.replace('-', ' ').title()})
    return Template(GALLERY_HTML).render(images=items)

def html_to_pdf_bytes(html: str) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        f.write(html.encode("utf-8"))
        html_path = f.name
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            page = browser.new_page()
            page.goto(f"file://{html_path}", wait_until="load")
            pdf_bytes = page.pdf(
                format="A4",
                print_background=True,
                margin={"top":"10mm","bottom":"10mm","left":"10mm","right":"10mm"}
            )
            browser.close()
            return pdf_bytes
    finally:
        try: os.remove(html_path)
        except Exception: pass

def upload_pdf(pdf_bytes, candidate_id="tester", file_name="patagonia-demo.pdf", proposal_id="gallery-demo"):
    import requests
    files = {"pdf": (file_name, pdf_bytes, "application/pdf")}
    params = {"candidate_id": candidate_id, "file_name": file_name, "proposal_id": proposal_id}
    headers = {"Authorization": f"Bearer {BEARER_TOKEN}"}
    r = requests.post(UPLOAD_URL, params=params, files=files, headers=headers, timeout=120)
    r.raise_for_status()
    return r.json()

def main():
    print("[info] building HTML…")
    image_paths = ["cerro-castillo.jpg","river-patagonia.jpg","kayaking.jpg"]
    html = build_html(image_paths)

    print("[info] rendering PDF…")
    pdf = html_to_pdf_bytes(html)

    print("[info] uploading…")
    resp = upload_pdf(pdf, candidate_id="tester", file_name="patagonia-demo.pdf", proposal_id="gallery-demo")
    print("[ok] uploaded")
    print("GCS URI:", resp.get("gcs_uri"))
    print("URL    :", resp.get("url"))
    if resp.get("expires_at"):
        print("Expires:", resp["expires_at"])

if __name__ == "__main__":
    main()
