import os
import requests
from flask import Flask, request

app = Flask(__name__)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ALLOWED_USER_ID = os.getenv("TELEGRAM_ALLOWED_USER_ID", "")  # your numeric id as string

SHOP_DOMAIN = os.getenv("SHOPIFY_SHOP_DOMAIN", "")           # e.g. kntocinco.myshopify.com
SHOPIFY_TOKEN = os.getenv("SHOPIFY_ADMIN_TOKEN", "")         # Shopify Admin API token
SHOPIFY_API_VER = os.getenv("SHOPIFY_API_VERSION", "2025-01")


def tg_send(chat_id: int, text: str):
    if not TELEGRAM_TOKEN:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=30)


def is_allowed(message: dict) -> bool:
    user_id = str(message.get("from", {}).get("id", ""))
    return user_id == str(ALLOWED_USER_ID)


def shopify_headers():
    return {
        "X-Shopify-Access-Token": SHOPIFY_TOKEN,
        "Content-Type": "application/json",
    }


def list_blogs():
    url = f"https://{SHOP_DOMAIN}/admin/api/{SHOPIFY_API_VER}/blogs.json"
    r = requests.get(url, headers=shopify_headers(), timeout=30)
    r.raise_for_status()
    return r.json().get("blogs", [])


def create_article(blog_id: int, title: str, body_html: str, tags: str = ""):
    url = f"https://{SHOP_DOMAIN}/admin/api/{SHOPIFY_API_VER}/blogs/{blog_id}/articles.json"
    payload = {
        "article": {
            "title": title,
            "body_html": body_html,
            "tags": tags,
            "published": False,  # DRAFT ONLY
        }
    }
    r = requests.post(url, headers=shopify_headers(), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()["article"]


def simple_blog_draft(topic: str):
    title = topic.strip()
    tags = "KntoCinco, Davao, Coffee"
    body = f"""
    <h1>{title}</h1>
    <p><strong>Draft (placeholder):</strong> Next we’ll connect AI writing + your brand voice.</p>
    <p><em>Topic:</em> {topic}</p>
    <h2>Key Points</h2>
    <ul>
      <li>What makes Knto Cinco different</li>
      <li>Location + parking details</li>
      <li>Signature drinks + Mt. Apo beans</li>
      <li>Call to action</li>
    </ul>
    """
    return title, body, tags


@app.get("/")
def health():
    return {"ok": True}


@app.post("/telegram/webhook")
def telegram_webhook():
    update = request.json or {}
    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return {"ok": True}

    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()

    if not is_allowed(msg):
        tg_send(chat_id, "Not authorized.")
        return {"ok": True}

    if text in ("/start", "start"):
        tg_send(chat_id, "KntoCinco Agent online ✅\nCommands:\n/blogs\n/draft <topic>")
        return {"ok": True}

    if text.startswith("/blogs"):
        try:
            if not SHOP_DOMAIN or not SHOPIFY_TOKEN:
                tg_send(chat_id, "Shopify not connected yet (missing env vars).")
                return {"ok": True}

            blogs = list_blogs()
            if not blogs:
                tg_send(chat_id, "No blogs found in Shopify.")
            else:
                lines = ["Blogs found:"]
                for b in blogs:
                    lines.append(f"- {b['title']} (id: {b['id']})")
                tg_send(chat_id, "\n".join(lines))
        except Exception as e:
            tg_send(chat_id, f"Error fetching blogs: {e}")
        return {"ok": True}

    if text.startswith("/draft"):
        parts = text.split(" ", 1)
        if len(parts) < 2:
            tg_send(chat_id, "Usage: /draft <topic>")
            return {"ok": True}

        if not SHOP_DOMAIN or not SHOPIFY_TOKEN:
            tg_send(chat_id, "Shopify not connected yet (missing env vars).")
            return {"ok": True}

        topic = parts[1].strip()

        try:
            blogs = list_blogs()
            if not blogs:
                tg_send(chat_id, "No blogs found. Create a blog in Shopify first.")
                return {"ok": True}

            blog_id = blogs[0]["id"]  # default first blog
            title, body_html, tags = simple_blog_draft(topic)
            article = create_article(blog_id, title, body_html, tags)

            tg_send(
                chat_id,
                "Draft created ✅\n"
                f"Title: {article['title']}\n"
                f"Shopify Article ID: {article['id']}\n"
                "Status: DRAFT",
            )
        except Exception as e:
            tg_send(chat_id, f"Error creating draft: {e}")

        return {"ok": True}

    tg_send(chat_id, "Unknown command. Try /blogs or /draft <topic>")
    return {"ok": True}
