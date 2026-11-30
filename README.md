# garbage-sorting-chatbot（ゴミ分別チャットボット）

LINE 連携のサーバー（Vercel）：https://garbage-sorting-chatbot.vercel.app/api/callback （LINE の Webhook の受け口。使える人は自分だけに限っています）

住んでいる自治体のゴミの分け方に答えるチャットボットです。[Dify](https://dify.ai) で作りました。
捨てたい物の名前を入れると、何ゴミか・どう出すか（出す回数・袋・注意点）を、自治体の公式サイトに書いてある内容だけを使って答えます。

![チャットボットの画面](docs/screenshot.png)

> 公開版では、自治体の名前・区の名前・電話番号・公式サイトの URL を伏せています（「〇〇市」「（市の公式サイトのURL）」など）。

## できること

- 品目名を一言入れるだけで、分類（例：【小物金属】）と出し方を答える。ひらがな（「すぷれーかん」）や別の呼び方（「蛍光灯」→ 品目表では「蛍光管」）でも見つける
- 材質や大きさで分類が変わる物（紙製／プラスチック製、30cm未満／以上 など）は、場合ごとに答える
- 品目表に無い物（低温調理器など）は、似た品目から当て推量はせず、公式サイトの分類のルール（電気で動く物・30cm・50cm など）から「参考」として答え、公式サイトでの確認を勧める
- ゴミと関係ない質問には答えない

## 使う技術

- **Dify**（クラウド版・無料の Sandbox プラン）：チャットボット（基本の型）とナレッジ（RAG：資料から探して答える仕組み）
- **Gemini API**：答えを作るモデル（軽いモデル、温度 0.2）と、資料を探すための埋め込みモデル（gemini-embedding-001）
- **Python 3**（`requests`・`python-dotenv`）：受け入れテスト用に、Dify の API へ質問をまとめて送るスクリプト
- **Claude Code**：公式サイトの品目表（HTML の表）を、1品目＝1かたまりの Markdown に変換

## ファイル

| ファイル | 中身 |
|---|---|
| `knowledge/ゴミ分別ナレッジ_1.md`〜`_3.md` | Dify に入れた資料。分類ごとの出し方と、50音順の品目表（249品目） |
| `Dify設定.md` | ナレッジの設定（チャンク・検索方法）と、チャットボットの手順（プロンプト）の文 |
| `要件定義書.md` | 何を作るか・なぜその作り方にしたか・受け入れテスト |
| `テスト結果.md` | 受け入れテスト20問の質問・正解・ボットの答えと、直していった経過 |
| `run_test.py` | テスト用スクリプト |

## 事前準備

1. Dify に登録し、「連携」→「モデルプロバイダー」で Gemini の API キーを入れる
2. 「ナレッジ」→「すぐに使えるナレッジベースを作成」で `knowledge/` の3つのファイルを**1つずつ、1分以上あけて**入れる（Gemini の埋め込みの無料枠は1分100回まで）
   - チャンク：汎用、区切り `\n\n`、最大 1000、URL を消す設定はオフ
   - インデックス：高品質、埋め込みモデル gemini-embedding-001、検索：**ベクトル検索**（ハイブリッド検索だと日本語の一言で結果が0件になることがあった）
3. 「スタジオ」→「チャットボット」を作り、`Dify設定.md` の手順を貼り、コンテキストにナレッジを追加する。アプリ側の「検索設定」もウェイト設定（セマンティック 1.0）にする
4. 「公開する」→「更新を公開」（API と Web アプリは、最後に公開した版で動く）

## 使い方

Dify の「公開する」→「アプリを実行」で開いたページ（スマホでも使える）で、捨てたい物の名前を入れます。

### テストを動かす（任意）

```
pip install requests python-dotenv
python run_test.py
```

答えは `test_answers.json` に保存されます。

## LINE で使う（課題2）

同じボットを LINE で使えるようにしました。LINE に品目名を送ると、Dify のボットの答えが返ってきます。

![LINE での画面（スプレー缶の答えとスタンプへの返事）](docs/line_spray_sticker.png)

```
スマホの LINE → LINE のサーバー →（Webhook）→ Vercel の api/callback.py → Dify のボット
                                   ← 答えを返す（リプライ）←
```

- `api/callback.py`：Vercel のサーバーレス関数。LINE からの知らせの署名を確かめ、許可したユーザー（自分）の質問だけを Dify に渡し、答えを返す。待つ間は「…」の動きを出す。スタンプには「文字で送って」、Dify につながらないときは「少し時間をおいて」と返す
- `tests/test_callback.py`：単体テスト（LINE・Dify には送らない）。`python -m unittest discover tests`
- 使う技術：Vercel（Hobby プラン）、LINE Messaging API、Dify の API、Python の `requests`・`hmac`
- 要件定義：`要件定義書_課題2.md`

### 公開の手順

1. LINE 公式アカウントを作り、Messaging API を有効にする。応答設定で「応答メッセージ」をオフ
2. Vercel でこのリポジトリを Import し、環境変数に次の4つを入れて Deploy
3. LINE Developers の「Messaging API設定」→ Webhook URL に `https://（Vercel の URL）/api/callback` を入れ、「Webhookの利用」をオン

## 秘密ファイルの用意の仕方

`run_test.py` と `api/callback.py` は鍵を使います。Dify のアプリの「API アクセス」→「API キー」で作ったキー（`app-` で始まる）を、このフォルダの `.env` に次の形で書いてください。`.env` は `.gitignore` に入っていて、GitHub には載りません。

```
DIFY_API_KEY=app-xxxxxxxx
LINE_CHANNEL_SECRET=（LINE の Channel secret）
LINE_CHANNEL_ACCESS_TOKEN=（LINE のチャネルアクセストークン（長期））
ALLOWED_USER_ID=（LINE Developers の「あなたのユーザーID」。U で始まる）
```

LINE で使うときは、同じ4つを Vercel の「Settings」→「Environment Variables」にも入れます。
