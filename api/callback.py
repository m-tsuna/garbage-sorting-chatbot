"""
LINE と Dify をつなぐサーバーレス関数（Vercel で動く）。

処理の流れ：
1. LINE にメッセージが届くと、LINE がこの URL（/api/callback）に知らせ（Webhook）を送ってくる
2. 署名を確かめて、本当に LINE からの知らせかを確認する（偽物は 400 で断る）
3. 送った人が自分（許可したユーザー）かを確かめる
4. 「…」の動き（ローディング）を出してから、Dify のボットに質問を渡す
5. Dify の答えを LINE に返す（リプライ）
"""

import base64
import hashlib
import hmac
import json
import os
import re
from http.server import BaseHTTPRequestHandler

import requests

# ===== 設定 =====
LINE_REPLY_URL = "https://api.line.me/v2/bot/message/reply"
LINE_LOADING_URL = "https://api.line.me/v2/bot/chat/loading/start"
DIFY_CHAT_URL = "https://api.dify.ai/v1/chat-messages"
DIFY_TIMEOUT_SECONDS = 50  # Dify の答えをこれ以上待たない
LOADING_SECONDS = 30  # 「…」を出しておく長さ（5の倍数、最大60）。答えを返すと自動で消える
LINE_TEXT_LIMIT = 5000  # LINE の1通に入る文字数の上限

MESSAGE_NOT_ALLOWED = "このボットは使える人を限っています。"
MESSAGE_NOT_TEXT = "捨てたい物の名前を文字で送ってください。例）スプレー缶"
MESSAGE_DIFY_ERROR = "いまボットにつながりません。\n→ 少し時間をおいて、もう一度送ってください。"


def get_setting(name):
    """ 環境変数（手元は .env、Vercel は管理画面）から鍵などを読む """
    return os.environ.get(name, "")


def is_valid_signature(body, signature, channel_secret):
    """ LINE からの本物の知らせかを確かめる。
    本文を Channel secret で計算した値（HMAC-SHA256 を Base64 にしたもの）が、
    LINE が付けてきた署名（x-line-signature）と同じなら本物 """
    if not signature or not channel_secret:
        return False
    digest = hmac.new(channel_secret.encode(), body, hashlib.sha256).digest()
    expected = base64.b64encode(digest)
    # 日本語などが入ったにせの署名でも止まらないよう、バイト列にして比べる
    return hmac.compare_digest(expected, signature.encode("utf-8"))


def clean_answer(text):
    """ Dify の答えを LINE で読みやすくする。太字の記号（**）を消し、長すぎたら切る """
    text = text.replace("**", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:LINE_TEXT_LIMIT]


def ask_dify(question, user_id, api_key):
    """ Dify のボットに1問だけ聞いて、答えの文を返す。会話は毎回新しく始める（1問ずつで足りるため） """
    response = requests.post(
        DIFY_CHAT_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "inputs": {},
            "query": question,
            "response_mode": "blocking",  # 答えが全部できてから受け取る
            "user": user_id,  # Dify のログで誰の質問か分かるように
        },
        timeout=DIFY_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    # 返事の形：{"answer": "答えの文", "conversation_id": "…", "metadata": {…}}
    return response.json()["answer"]


def show_loading(user_id, access_token):
    """ LINE の画面に「…」の動きを出す。失敗しても答えは返したいので、エラーは無視する """
    try:
        requests.post(
            LINE_LOADING_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"chatId": user_id, "loadingSeconds": LOADING_SECONDS},
            timeout=5,
        )
    except requests.RequestException:
        pass


def reply(reply_token, text, access_token):
    """ LINE に返事を送る（リプライは無料の月200通に数えない） """
    response = requests.post(
        LINE_REPLY_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        json={"replyToken": reply_token, "messages": [{"type": "text", "text": text}]},
        timeout=10,
    )
    if response.status_code != 200:
        # Vercel のログ（Logs）に残す。鍵は出さない
        print(f"LINE への返事に失敗：{response.status_code} {response.text[:200]}")


def make_answer(event, settings):
    """ 1つの知らせ（event）に対して、返す文を決める。
    返すものが無い知らせ（友だち追加など）は None を返す """
    if event.get("type") != "message":
        return None
    user_id = event.get("source", {}).get("userId", "")
    if user_id != settings["ALLOWED_USER_ID"]:
        return MESSAGE_NOT_ALLOWED  # Dify は呼ばない（無料枠を守る）
    message = event.get("message", {})
    if message.get("type") != "text":
        return MESSAGE_NOT_TEXT
    show_loading(user_id, settings["LINE_CHANNEL_ACCESS_TOKEN"])
    try:
        answer = ask_dify(message.get("text", ""), user_id, settings["DIFY_API_KEY"])
    except (requests.RequestException, KeyError, ValueError) as error:
        print(f"Dify への質問に失敗：{type(error).__name__}")
        return MESSAGE_DIFY_ERROR
    return clean_answer(answer) or MESSAGE_DIFY_ERROR


def handle_webhook(body, signature):
    """ 知らせ全体を処理して、LINE に返す HTTP の状態番号（200 / 400）を返す """
    settings = {
        name: get_setting(name)
        for name in ["LINE_CHANNEL_SECRET", "LINE_CHANNEL_ACCESS_TOKEN", "DIFY_API_KEY", "ALLOWED_USER_ID"]
    }
    if not is_valid_signature(body, signature, settings["LINE_CHANNEL_SECRET"]):
        print("署名が合わない知らせを断りました")
        return 400
    events = json.loads(body.decode("utf-8")).get("events", [])
    # LINE Developers の「検証」ボタンは events が空で届く → 200 を返すだけ
    for event in events:
        text = make_answer(event, settings)
        if text and event.get("replyToken"):
            reply(event["replyToken"], text, settings["LINE_CHANNEL_ACCESS_TOKEN"])
    return 200


class handler(BaseHTTPRequestHandler):
    """ Vercel がこのクラスを使って、届いた HTTP の知らせを渡してくれる """

    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        body = self.rfile.read(length)
        status = handle_webhook(body, self.headers.get("x-line-signature", ""))
        self.send_response(status)
        self.end_headers()
        self.wfile.write(b"OK" if status == 200 else b"Bad Request")

    def do_GET(self):
        # ブラウザで開いたときに、置けているかを確かめられるように
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("LINE の Webhook の受け口です（POST で使います）".encode("utf-8"))
