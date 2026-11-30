"""
api/callback.py の単体テスト。LINE と Dify には本当には送らず、送る部分（requests.post）をにせものに置き換えて確かめる。

動かし方：python -m unittest discover tests
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import unittest
from unittest import mock

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
import callback  # noqa: E402

# テスト用のにせの鍵（本物ではない）
FAKE_ENV = {
    "LINE_CHANNEL_SECRET": "test-secret",
    "LINE_CHANNEL_ACCESS_TOKEN": "test-token",
    "DIFY_API_KEY": "app-test",
    "ALLOWED_USER_ID": "U" + "a" * 32,
}
ME = FAKE_ENV["ALLOWED_USER_ID"]
STRANGER = "U" + "b" * 32


def make_body(events):
    return json.dumps({"destination": "x", "events": events}).encode()


def sign(body, secret="test-secret"):
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


def text_event(text, user_id=ME):
    return {"type": "message", "replyToken": "r-token", "source": {"userId": user_id},
            "message": {"type": "text", "text": text}}


class FakeResponse:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}
        self.text = json.dumps(self._data)

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


@mock.patch.dict(os.environ, FAKE_ENV)
class TestCallback(unittest.TestCase):

    def run_webhook(self, events, dify_response=None, dify_error=None, signature=None):
        """ 知らせを1回処理し、(状態番号, 送った先と中身のリスト) を返す """
        sent = []

        def fake_post(url, headers=None, json=None, timeout=None):
            sent.append((url, json))
            if url == callback.DIFY_CHAT_URL:
                if dify_error:
                    raise dify_error
                return dify_response or FakeResponse(200, {"answer": "【小物金属】\n- **月2回**"})
            return FakeResponse(200, {})

        body = make_body(events)
        with mock.patch.object(callback.requests, "post", side_effect=fake_post):
            status = callback.handle_webhook(body, signature if signature is not None else sign(body))
        return status, sent

    def replies(self, sent):
        return [j["messages"][0]["text"] for url, j in sent if url == callback.LINE_REPLY_URL]

    def test_T1_自分の質問にDifyの答えを返す(self):
        status, sent = self.run_webhook([text_event("フライパン")])
        self.assertEqual(status, 200)
        dify = [j for url, j in sent if url == callback.DIFY_CHAT_URL]
        self.assertEqual(dify[0]["query"], "フライパン")
        self.assertEqual(self.replies(sent), ["【小物金属】\n- 月2回"])  # ** は消える

    def test_T3_答える前に考え中の動きを出す(self):
        _, sent = self.run_webhook([text_event("傘")])
        urls = [url for url, _ in sent]
        self.assertLess(urls.index(callback.LINE_LOADING_URL), urls.index(callback.DIFY_CHAT_URL))

    def test_T4_スタンプには文字で送ってと返す(self):
        event = {"type": "message", "replyToken": "r", "source": {"userId": ME},
                 "message": {"type": "sticker"}}
        _, sent = self.run_webhook([event])
        self.assertEqual(self.replies(sent), [callback.MESSAGE_NOT_TEXT])
        self.assertNotIn(callback.DIFY_CHAT_URL, [url for url, _ in sent])

    def test_T5_許可していない人には断り_Difyを呼ばない(self):
        _, sent = self.run_webhook([text_event("スプレー缶", user_id=STRANGER)])
        self.assertEqual(self.replies(sent), [callback.MESSAGE_NOT_ALLOWED])
        self.assertNotIn(callback.DIFY_CHAT_URL, [url for url, _ in sent])

    def test_T6_署名が合わないと400で何もしない(self):
        status, sent = self.run_webhook([text_event("スプレー缶")], signature="にせの署名")
        self.assertEqual(status, 400)
        self.assertEqual(sent, [])

    def test_T7_Difyの鍵が違うとつながらないと返す(self):
        _, sent = self.run_webhook([text_event("傘")], dify_response=FakeResponse(401, {}))
        self.assertEqual(self.replies(sent), [callback.MESSAGE_DIFY_ERROR])

    def test_T7_Difyが時間切れでもつながらないと返す(self):
        _, sent = self.run_webhook([text_event("傘")], dify_error=requests.Timeout())
        self.assertEqual(self.replies(sent), [callback.MESSAGE_DIFY_ERROR])

    def test_LINEの検証ボタン_eventsが空でも200(self):
        status, sent = self.run_webhook([])
        self.assertEqual(status, 200)
        self.assertEqual(sent, [])

    def test_友だち追加の知らせには返事をしない(self):
        _, sent = self.run_webhook([{"type": "follow", "replyToken": "r", "source": {"userId": ME}}])
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
