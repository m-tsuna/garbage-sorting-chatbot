"""
受け入れテスト用：Dify のチャットボットに質問をまとめて送り、答えを保存する。

使い方：python run_test.py
- .env に DIFY_API_KEY（Dify の「API アクセス」で作った app- で始まる鍵）を入れておく
- 答えは test_answers.json に保存する（テスト結果.md の表に書き写す材料）
"""

import json
import sys
import time

import requests
from dotenv import dotenv_values

# ===== 設定 =====
ENV_FILE = ".env"
API_URL = "https://api.dify.ai/v1/chat-messages"  # Dify クラウド版の接続先
OUTPUT_FILE = "test_answers.json"
WAIT_SECONDS = 4  # Gemini の無料枠（1分あたりの回数）にかからないよう、1問ごとに待つ
QUESTIONS = [
    "ペットボトル",
    "新聞紙",
    "卵のパック",
    "ティッシュの箱",
    "保冷剤",
    "スプレー缶",
    "乾電池",
    "モバイルバッテリー",
    "蛍光灯",
    "フライパン",
    "すぷれーかん",
    "ペットボトルのふた",
    "かさ",
    "カセットテープ",
    "ドローン",
    "今日の天気は？",
    "低温調理器",
    "ヨガマット",
    "電動歯ブラシ",
]


def load_api_key():
    """ .env から鍵を読む。無ければ、どうすればよいかを伝えて終わる """
    key = dotenv_values(ENV_FILE).get("DIFY_API_KEY")
    if not key:
        sys.exit("鍵が見つかりません → .env に DIFY_API_KEY=app-… を書いてください")
    return key


def ask(key, question):
    """ 1問だけ送り、答えの文と、引用された資料の品目名を返す。会話は毎回新しく始める """
    response = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {key}"},
        json={
            "inputs": {},
            "query": question,
            "response_mode": "blocking",  # 答えが全部できてから受け取る
            "user": "acceptance-test",
        },
        timeout=60,
    )
    if response.status_code == 401:
        sys.exit("鍵が正しくありません → Dify の「API アクセス」で鍵を作り直して .env に入れてください")
    response.raise_for_status()
    data = response.json()
    # 返事の形：{"answer": "答えの文", "metadata": {"retriever_resources": [{"content": "使った資料のかたまり"}, …]}}
    sources = [
        r.get("content", "").split("\n")[0]
        for r in data.get("metadata", {}).get("retriever_resources", [])
    ]
    return data["answer"], sources


def main():
    key = load_api_key()
    results = []
    for i, question in enumerate(QUESTIONS, 1):
        print(f"{len(QUESTIONS)}問中{i}問目：{question}")
        try:
            answer, sources = ask(key, question)
        except requests.RequestException as error:
            answer, sources = f"（通信エラー：{type(error).__name__}）", []
        results.append({"no": i, "question": question, "answer": answer, "sources": sources})
        time.sleep(WAIT_SECONDS)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"保存しました：{OUTPUT_FILE}")


if __name__ == "__main__":
    main()
