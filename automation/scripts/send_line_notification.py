#!/usr/bin/env python3
"""FieldRise AI秘書 - LINE通知スクリプト

定時報告（日付別のbriefings/YYYY-MM-DD.md）の要約をLINE公式アカウント「FieldRise Secretary」
からブロードキャスト配信する。

必要な環境変数:
    LINE_CHANNEL_ACCESS_TOKEN: Messaging APIのチャネルアクセストークン（長期）

無料枠: 月200通（定時報告1日1通なら約30通/月で余裕）
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BRIEFING_DIR = Path(REPO_ROOT) / "projects/project-001-ai-secretary/briefings"
BRIEFING_URL = (
    "https://github.com/FieldRiseJapan/FieldRise/blob/main/"
    "projects/project-001-ai-secretary/briefings/latest.md"
)
AI_CONTROL_DASHBOARD_URL = "https://fieldrisejapan.github.io/FieldRise/ai-control-dashboard/"
FIELDRISE_HOME_URL = "https://fieldrisejapan.github.io/FieldRise/"
RUNAGIRL8215_PAGE_URL = "https://fieldrisejapan.github.io/FieldRise.RunaGirl8215/"
SOCIAL_REPORT_BASE_URL = "https://github.com/FieldRiseJapan/FieldRise/blob/main/automation/social_analytics/reports"
API_URL = "https://api.line.me/v2/bot/message/broadcast"
MAX_LEN = 4800  # LINEテキストメッセージ上限5000文字の安全マージン


def extract_summary(md_text: str, report_date: date | None = None) -> str:
    """定時報告Markdownから通知用の要約テキストを組み立てる。"""
    lines = md_text.splitlines()
    sections: dict[str, list[str]] = {}
    current = ""
    for line in lines:
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current:
            sections[current].append(line)

    parts: list[str] = []
    today = (report_date or datetime.now(JST).date()).strftime("%Y年%m月%d日")
    parts.append(f"おはようございます、社長。\nFieldRise 秘書の桃花です。{today}の定時報告をお届けします。")
    parts.append(f"📊 FieldRise AI Control Dashboard\n{AI_CONTROL_DASHBOARD_URL}")
    parts.append(f"🌐 FieldRiseホームページ\n{FIELDRISE_HOME_URL}")
    parts.append(f"🎵 Runa-Girl8215｜Café Series\n{RUNAGIRL8215_PAGE_URL}")
    parts.append(
        "■ SNS分析レポート\n"
        f"・総合: {SOCIAL_REPORT_BASE_URL}/latest_report.md\n"
        f"・TikTok: {SOCIAL_REPORT_BASE_URL}/tiktok_full_analysis.md\n"
        f"・Instagram: {SOCIAL_REPORT_BASE_URL}/instagram_full_analysis.md\n"
        f"・YouTube: {SOCIAL_REPORT_BASE_URL}/youtube_full_analysis.md"
    )

    weather_key = next((k for k in sections if "天気" in k or "気象" in k), None)
    if weather_key:
        body = "\n".join(sections[weather_key])
        body = re.sub(r"\*\*(.+?)\*\*", r"\1", body)
        body = "\n".join(
            l for l in body.splitlines() if l.strip() and not l.strip().startswith("|--")
        )
        parts.append(f"■ まんのう町の天気\n{body[:1200]}")

    alert_key = next((k for k in sections if "アラート" in k or "注意" in k), None)
    if alert_key:
        body = "\n".join(l for l in sections[alert_key] if l.strip())
        body = re.sub(r"\*\*(.+?)\*\*", r"\1", body)
        if body.strip():
            parts.append(f"■ 農業アラート\n{body[:800]}")

    news_key = next((k for k in sections if "ニュース" in k or "News" in k), None)
    if news_key:
        items = []
        for l in sections[news_key]:
            m = re.match(r"^\s*(?:[-*]|\d+\.)\s+\[?(.+?)\]?\((https?://\S+)\)", l)
            if m:
                items.append(f"・{m.group(1)}")
            elif re.match(r"^\s*(?:[-*]|\d+\.)\s+", l):
                items.append("・" + re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", l).strip())
            if len(items) >= 5:
                break
        if items:
            parts.append("■ AIニュース（主要5件）\n" + "\n".join(items))

    parts.append(f"詳細はこちら:\n{BRIEFING_URL}")
    cafe_report_path = os.path.join(REPO_ROOT, "data", "latest_report.txt")
    if os.path.exists(cafe_report_path):
        with open(cafe_report_path, encoding="utf-8") as f:
            cafe_report = f.read()
        parts.append(cafe_report)

    text = "\n\n".join(parts)
    return text[:MAX_LEN]


def can_send(report_date: date, now: datetime) -> bool:
    local = now.astimezone(JST)
    return local.date() == report_date and local.hour >= 7


def send_broadcast(token: str, text: str, report_date: date, attempts: int) -> bool:
    payload = json.dumps({"messages": [{"type": "text", "text": text}]}).encode("utf-8")
    retry_key = uuid.uuid5(uuid.NAMESPACE_URL, f"{BRIEFING_URL}#daily-line:{report_date}")
    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Line-Retry-Key": str(retry_key),
        },
        method="POST",
    )
    for attempt in range(attempts):
        if not can_send(report_date, datetime.now(JST)):
            print("LINE送信対象のJST日付または時刻が範囲外です。", file=sys.stderr)
            return False
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                print(f"LINE broadcast: HTTP {response.status}")
                return response.status == 200
        except urllib.error.HTTPError as error:
            with error:
                if error.code == 409 and error.headers.get("x-line-accepted-request-id"):
                    print("LINE broadcast: HTTP 409、同じリトライキーの受理済みを確認しました。")
                    return True
                print(f"LINE broadcast: HTTP {error.code}", file=sys.stderr)
                if not 500 <= error.code < 600:
                    return False
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            print(f"LINE broadcast: 通信エラー ({type(error).__name__})", file=sys.stderr)
        if attempt + 1 < attempts:
            time.sleep(2 ** (attempt + 1))
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Send the dated JST daily briefing")
    parser.add_argument("report_date", type=date.fromisoformat)
    parser.add_argument("--attempts", type=int, choices=range(1, 4), default=1)
    args = parser.parse_args()
    if not can_send(args.report_date, datetime.now(JST)):
        print("LINE送信対象のJST日付または時刻が範囲外です。", file=sys.stderr)
        return 1
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    if not token:
        print("ERROR: LINE_CHANNEL_ACCESS_TOKEN が設定されていません", file=sys.stderr)
        return 1
    briefing = BRIEFING_DIR / f"{args.report_date}.md"
    if not briefing.is_file() or briefing.stat().st_size == 0:
        print(f"ERROR: 当日分の定時報告が見つかりません: {briefing.name}", file=sys.stderr)
        return 1
    text = extract_summary(briefing.read_text(encoding="utf-8"), args.report_date)
    return 0 if send_broadcast(token, text, args.report_date, args.attempts) else 1


if __name__ == "__main__":
    sys.exit(main())
