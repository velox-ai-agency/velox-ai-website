#!/usr/bin/env python3
"""Daily AI Development & Automation Post for Velox-AI Telegram Channel."""

import asyncio
import json
import urllib.parse
import urllib.request
from datetime import datetime
from telegram import Bot

# Configuration
TOKEN_PATH = '/home/ubuntu/tawasol-ai-starter/.env'
CHAT_ID = -1003551438306

def load_token():
    with open(TOKEN_PATH) as f:
        for line in f:
            if line.startswith('TELEGRAM_BOT_TOKEN='):
                return line.split('=', 1)[1].strip()
    raise ValueError("TELEGRAM_BOT_TOKEN not found")

async def fetch_ai_news():
    """Fetch AI news using web search."""
    queries = [
        "AI agent automation news",
        "Anthropic Claude coding agent",
        "OpenAI Codex agent news"
    ]
    
    all_results = []
    
    for query in queries:
        try:
            params = urllib.parse.urlencode({'q': query, 'format': 'json', 'no_html': '1'})
            url = f"https://api.duckduckgo.com/?{params}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                for result in data.get("Results", [])[:2]:
                    title = result.get("Text", "")[:100]
                    link = result.get("FirstURL", "")
                    if title:
                        all_results.append((title, link))
        except Exception as e:
            print(f"Search error: {e}")
    
    return all_results[:5]

def format_post(items, date_str):
    """Format news items into Arabic post."""
    post = f"🚀 Daily AI Development & Automation — {date_str}\n"
    post += "═" * 25 + "\n\n"
    
    for i, (title, link) in enumerate(items, 1):
        post += f"{i}. {title}\n"
        if link:
            post += f"   🔗 {link}\n"
        post += "\n"
    
    post += "═" * 25 + "\n"
    post += "💡 تابعونا كل يوم الساعة 9 صباحاً"
    
    return post

async def main():
    token = load_token()
    bot = Bot(token=token)
    date_str = datetime.now().strftime("%B %d, %Y")
    
    print(f"Fetching AI news for {date_str}...")
    items = await fetch_ai_news()
    
    if not items:
        post_text = f"🚀 Daily AI Development & Automation — {date_str}\n\n⚠️ مفيش أخبار جديدة النهارده."
    else:
        post_text = format_post(items, date_str)
    
    try:
        message = await bot.send_message(chat_id=CHAT_ID, text=post_text)
        print(f"✅ Message sent! ID: {message.message_id}")
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
