# JPFL TX System

JPFL TX System — MLIT river telemetry bridge to Meshtastic: per-station water-level threshold exceedances, in English.

国土交通省「川の防災情報」（river.go.jp）が公開している河川テレメトリー情報（観測所ごとの水位と、各観測所に定められた基準水位の超過状況）を取得し、英語に整形して Meshtastic の JPFL チャンネルへ送信する単独システムです。

JPEQ TX System とは情報源も粒度も異なります。JPEQ が気象庁の情報を一次細区分という地域単位で扱うのに対し、JPFL が扱うのは観測所単位の実測水位です。

## 動作

- 「川の防災情報」の最新観測時刻（rwCrntTime）を確認し、全国50支部分の「基準超過観測所一覧」（overobs）を600秒ごとに走査します
- 超過した観測所については観測所マスタ（master）から基準水位（氾濫危険水位・避難判断水位・氾濫注意水位・堤防天端高）を取得します
- 水位レベルを国交省の名称に対応づけます
  - LEVEL 5 EMERGENCY（堤防天端高超過）
  - LEVEL 4 URGENT（氾濫危険水位超過）
  - LEVEL 3 ALERT（避難判断水位超過）
  - LEVEL 2 ADVISORY（氾濫注意水位超過）
- 状態を flood_state.json に保持し、変化があった場合のみ送信します（既定では LEVEL 3 以上を送信）
- 送信先は Meshtastic（シリアル接続の LoRa デバイス、または MQTT）と Discord（任意）です

送信文の例:

```text
[WX-WL] OT:2026/09/23 13:29 <LEVEL 4 URGENT> OP: Nishizawa River Nishizawabashi, YAMANASHI [via MLIT]
```

## 必要なもの

- Python 3.10 以上
- 外部ライブラリ: requests / paho-mqtt / pycryptodome / meshtastic

```bash
pip install requests paho-mqtt pycryptodome meshtastic
```

- data/jpeq_dict.json（河川名・観測所名の英訳辞書。同梱）

## 起動

```bash
python3 jpeq_flood.py
```

## 設定

設定は jpeq_flood.py 冒頭の「設定」セクションで変更します。

- チャンネル名: JPFL（PSK は Meshtastic 標準のデフォルト "AQ=="）
- Discord へも送る場合は、環境変数 JPEQ_DISCORD_WEBHOOK に Webhook URL を設定し、ENABLE_DISCORD を True にします。Webhook URL をコードに直接書かないでください

実行時に生成される flood_state.json と flood.log は .gitignore で除外しています。

## ライセンス

MIT License
