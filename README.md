# SEO Google Search Tool

Tool tự động search Google bằng **Chrome thật** (CDP), proxy **VPSTTT** xoay IP, ghi lại thứ hạng và toàn bộ hành vi human-like (scroll, click, bôi đen...).

## Yêu cầu

- Windows với Google Chrome đã cài
- Python 3.11+

## Cài đặt

```bash
cd seo_google_search
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy config.example.yaml config.yaml
# Sửa config.yaml: VPSTTT_API_TOKEN, proxy_id...
```

## Chạy

```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8766 --reload
```

Mở http://127.0.0.1:8766

SQLite nằm ở root project: `seo.db` (cấu hình qua `app.db_file` trong `config.yaml`).

## Lưu ý

- Google có thể hiện CAPTCHA — tool ghi log `captcha_blocked`, không bypass CAPTCHA.
- Thứ hạng phụ thuộc geo IP proxy — mỗi snapshot lưu kèm `proxy_ip`.
- Proxy VPSTTT dùng **whitelist auth** — cần whitelist IP máy chạy tool trên VPSTTT (giống dự án crawl).
- Hành vi giả lập giúp giảm bot signal nhưng không đảm bảo 100% — cần variance timing + rotate IP.

## Test nhanh

```bash
cd backend
..\.venv\Scripts\python -m unittest tests.test_smoke -v
..\.venv\Scripts\python scripts\smoke_chrome.py
```
