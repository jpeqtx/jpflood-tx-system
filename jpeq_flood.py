#!/usr/bin/env python3
"""
============================================================================
JPFL TX System
============================================================================
国交省「川の防災情報」から河川水位の基準超過情報を取得し、
Meshtastic JPFL チャンネルおよび Discord へ送信する単独システム。

----------------------------------------------------------------------------
【動作要件】
----------------------------------------------------------------------------
- Python 3.10 以上
- 外部ライブラリ（下記「インストール方法」参照）
- Meshtastic デバイスがシリアル接続されていること（SERIAL_ENABLED=True の場合）
- インターネット接続（国交省API、MQTTブローカー、Discordへの接続に必要）

----------------------------------------------------------------------------
【インストール方法】
----------------------------------------------------------------------------
本プログラムは、以下の外部ライブラリを必要とする。

  requests       : 国交省API への HTTP リクエスト、Discord Webhook への POST
  paho-mqtt      : Meshtastic MQTT への接続
  pycryptodome   : Meshtastic MQTT の AES-CTR 暗号化
  meshtastic     : LoRa デバイスへのシリアル接続（protobuf 等を内包）

インストールコマンド:

  Windows (PowerShell):

    C:\\Users\\<user>\\Documents\\Python\\.venv\\Scripts\\python.exe -m pip install ^
        requests paho-mqtt pycryptodome meshtastic

  Linux / Mac:

    python3 -m pip install requests paho-mqtt pycryptodome meshtastic

参考: requirements.txt を作成する場合、以下の内容を保存する。

    requests
    paho-mqtt
    pycryptodome
    meshtastic

----------------------------------------------------------------------------
【起動方法】
----------------------------------------------------------------------------
  Windows (PowerShell):

    cd C:\\Users\\<user>\\Documents\\Python\\JPEQ
    C:\\Users\\<user>\\Documents\\Python\\.venv\\Scripts\\python.exe jpeq_flood.py

  Linux / Mac:

    cd ~/JPEQ
    python3 jpeq_flood.py

----------------------------------------------------------------------------
【フォルダ構成】
----------------------------------------------------------------------------
  JPEQ/
  ├── jpeq_flood.py         # 本プログラム
  ├── data/
  │   └── jpeq_dict.json      # 辞書ファイル（JPEQ本体と共有）
  ├── flood_state.json        # 状態ファイル（自動生成）
  └── flood.log               # ログファイル（自動生成）

----------------------------------------------------------------------------
【設定】
----------------------------------------------------------------------------
設定値は本ファイル冒頭の「設定」セクションで変更する。

■ シリアル・チャンネル設定

  SERIAL_PORT      : LoRaデバイスのシリアルポート（ハードコード）
                     例: "COM5"（Windows）, "/dev/ttyACM0"（Linux）
                     環境に応じて書き換えること。
  CHANNEL_INDEX    : Meshtastic チャンネルスロット番号（0〜7）
  CHANNEL_NAME     : チャンネル名（例: "JPFL"）
  CHANNEL_PSK      : チャンネルPSK（Base64形式）

■ 送信経路スイッチ

  SERIAL_ENABLED   : シリアル接続の有効/無効（True/False）
                     False の場合、シリアルポートを開かない。
                     同一PC上で JPEQ 本体が LoRa を占有している場合に使用する。
  USE_LORA_TX      : LoRa送信の有効/無効（True/False）
  USE_MQTT         : MQTT送信の有効/無効（True/False）

■ Discord 設定

  ENABLE_DISCORD      : Discord送信の有効/無効（True/False）
  DISCORD_WEBHOOK_URL : Discord Webhook URL
                        環境変数 JPEQ_DISCORD_WEBHOOK から読み込む。
                        未設定の場合、Discord への送信はスキップされる。
  DISCORD_MAX_CHARS   : Discord の 1 メッセージ最大文字数（既定: 1950）

■ MQTT 接続設定

  LORA_MQTT_BROKER : MQTTブローカーのホスト名（既定: mqtt.meshtastic.org）
  LORA_MQTT_PORT   : MQTTブローカーのポート（既定: 1883）
  LORA_MQTT_TLS    : TLS 使用の有無（既定: False）
  LORA_MQTT_USER   : MQTTユーザー名（既定: meshdev）
  LORA_MQTT_PASS   : MQTTパスワード（既定: large4cats）
  MQTT_TOPIC_TX    : 送信トピックのプレフィックス（既定: msh/JP/）
  LORA_NODE_ID     : ノードID。SERIAL_ENABLED=True の場合、LoRa接続時に
                     自動検出したノードIDで上書きされる。
                     SERIAL_ENABLED=False の場合は、この値がそのまま使用される。

■ 送信制御設定

  MAX_CHUNK_CHARS  : 1メッセージの最大バイト数（既定: 200）
  SPLIT_WAIT_SEC   : 分割チャンク間の待機秒数（既定: 5秒）
  MSG_INTERVAL_SEC : メッセージ間の待機秒数（既定: 5秒）

■ 巡回・閾値設定

  FETCH_INTERVAL_SEC : 巡回間隔（秒）。既定は600秒（10分）
  MIN_SEND_LEVEL     : 送信閾値。既定は80（避難判断水位）
  LOG_ALL_LEVEL      : ログ出力閾値。既定は30（氾濫注意水位）

■ 状態ファイルバージョン

  STATE_VERSION    : 状態ファイルのバージョン（現在: 2）
                     値を変更すると、旧形式ファイルは自動検出され、
                     状態がリセットされる。

----------------------------------------------------------------------------
【再起動時の状態引き継ぎ】
----------------------------------------------------------------------------
本システムは、前回の実行時の観測所状態を flood_state.json に保存し、
再起動時に自動的に読み込む。これにより、以下の動作が可能となる。

  (1) 前回送信済みの観測所について、レベル変化がない限り再送信しない
  (2) レベル上昇（U/G）・下降（D/G）・降格解除（LIFTED D/G）・
      氾濫注意水位未満への降格（ADVISORY LIFTED）を正しく検出できる

■ FORCE_SEND_ALL_ON_STARTUP スイッチ

  True  : 起動直後の初回スキャン時、現在発令中の全件（レベル80以上）を
          強制的に送信する。状態ファイルは一旦無視される。
          用途: 運用開始直後、テスト時、状態ファイル破損時のリカバリ。

  False : 起動直後の初回スキャン時、状態ファイルを参照し、
          レベル変化があった観測所のみを送信する。
          用途: 通常運用時。無駄な再送信を抑止したい場合。

■ 状態ファイル（flood_state.json）の構造

  version     : 状態ファイルのバージョン（現在: 2）
  observations: 観測所コードをキーとした辞書

    {
      "<観測所コード>": {
        "level"      : レベル値（30/80/90/100など）,
        "stg"        : 現在水位（m）,
        "obs_time"   : 観測時刻,
        "river_jp"   : 河川名（日本語）,
        "obs_jp"     : 観測所名（日本語）,
        "pref_jp"    : 都道府県名（日本語）,
        "lat"        : 緯度（完全桁）,
        "lon"        : 経度（完全桁）,
        "topendHght" : 堤防天端高（レベル5の閾値用）,
        "last_sent_at" : 最終送信時刻
      }
    }

■ 状態ファイルのリセット方法

  以下のいずれかの方法で、状態を初期化できる。

  (1) FORCE_SEND_ALL_ON_STARTUP = True に変更して起動する
      → 全件を再送信した上で、状態ファイルが上書きされる。

  (2) flood_state.json を削除してから起動する
      → 全観測所が「新規」として扱われる。

  (3) STATE_VERSION の値を変更する（例: 2 → 3）
      → 旧形式として自動検出され、状態がリセットされる。

----------------------------------------------------------------------------
【送信仕様】
----------------------------------------------------------------------------
- 全国50支部を10分間隔で巡回
- レベル30以上を全てログ出力
- レベル80以上の状態変化で送信
    - 新規発表       : <LEVEL N ...>
    - レベル上昇     : <U/G LEVEL N ...>
    - レベル下降     : <D/G LEVEL N ...>
    - 降格解除       : <LIFTED D/G>
    - 氾濫注意未満   : <ADVISORY LIFTED>
- レベル5の閾値には topendHght（堤防天端高）、
  レベル4には fldStg（氾濫危険水位）を使用
- 都道府県名は PREF_EN でハードコード変換
- 河川名・観測所名の翻訳関数は将来の統合用に保持（現状は日本語のまま）
- 送信文: 国交省の水位名称・状況行動に準拠（3行構成）
- 観測所名の全角スペースは半角スペースに変換
- JPEQ本体の送信ロジック（send_text → _do_send → _send_text_internal）に準拠
- 1行目の末尾には、200バイト以内に収まる場合に限り [via MLIT] を付加する。
  MLIT = Ministry of Land, Infrastructure, Transport and Tourism（国土交通省）。

----------------------------------------------------------------------------
【送信文フォーマット】
----------------------------------------------------------------------------
  [WX-WL] OT:<観測時刻> <タグ> OP: <観測所名>, <都道府県> [via MLIT]
  [WX-WL] <状況行動> | WL:<現在水位>m / <閾値水位>m | Margin: <余裕度> | Trend: <上昇率>
  [WX-WL] OP URL https://jpeqtx.github.io/map/map.html?lat=<緯度>&lng=<経度>&type=flood&level=<レベル>

  例:
  [WX-WL] OT:2026/09/23 13:29 <LEVEL 4 URGENT> OP: 西沢川 西沢川橋, YAMANASHI [via MLIT]
  [WX-WL] Evacuation Order | WL:833.04m / 831.77m | Margin: +1.27m above Danger | Trend: +0.05m/10min since 13:10
  [WX-WL] OP URL https://jpeqtx.github.io/map/map.html?lat=35.8591667&lng=138.3061111&type=flood&level=90

----------------------------------------------------------------------------
【送信先別の送信単位】
----------------------------------------------------------------------------
  MQTT / LoRa : 1行ずつ送信（3通の独立メッセージ）
  Discord     : 3行を改行で連結した1メッセージとして送信

----------------------------------------------------------------------------
【出力ファイル】
----------------------------------------------------------------------------
  flood.log        : 実行ログ（INFO / WARNING / ERROR）
                     追記モード。ローテーションは未実装。
  flood_state.json : 観測所の状態（再起動時の引き継ぎ用）

----------------------------------------------------------------------------
【動作確認方法】
----------------------------------------------------------------------------
  1. 起動直後のログを確認:
       === JPEQ Flood System ===
       Loaded jpeq_dict.json: N entries
       SERIAL_ENABLED = False. Skipping serial connection (MQTT-only mode).
       MQTT will start with node ID: !xxxxxxxx
       MQTT connected

  2. 初回スキャン時のログを確認:
       === Scan YYYYMMDD HHMM ===
       Total observations (level>=30): N
       Send targets: new=N u/g=0 d/g=0 lifted_d/g=0 lifted=0
       [TX-MQTT/JPFL] ...
       [TX-Discord] ...

  3. 受信側（Meshtastic デバイス、Discordチャンネル）で電文を確認。

  4. 2回目以降のスキャンで、レベル変化のない観測所が
     再送信されないことを確認する。

----------------------------------------------------------------------------
【終了方法】
----------------------------------------------------------------------------
  Ctrl + C を押すと、終了処理（MQTT切断・LoRa切断・Discord停止）を
  実行して停止する。

----------------------------------------------------------------------------
【既知の制約・注意事項】
----------------------------------------------------------------------------
  - 二重起動防止機能は未実装。同一マシンで複数起動しないこと。
  - ログのローテーションは未実装。flood.log は追記され続ける。
  - MQTT パスワードは本ファイル内にハードコードされている。
    セキュリティが要求される環境では、環境変数等への移行を推奨する。
  - Discord Webhook URL は環境変数 JPEQ_DISCORD_WEBHOOK から読み込む。
  - 国交省APIの仕様変更により、予告なく動作しなくなる可能性がある。
  - 商用・大規模利用の場合は、河川情報センターの「水防災オープンデータ
    提供サービス」の利用を検討すること。
  - 「ADVISORY LIFTED」は、レベル2（氾濫注意水位）未満になったことを
    意味する。レベル1（水防団待機水位）継続中か平常かは区別できない。

----------------------------------------------------------------------------
【ライセンス・免責事項】
----------------------------------------------------------------------------
  本プログラムは、防災情報の参考として提供されるものであり、
  国交省の公式発表ではない。防災上の判断は、必ず国交省および
  気象庁の公式情報を参照すること。

  本プログラムの利用により生じたいかなる損害についても、
  作者は一切の責任を負わない。

============================================================================
"""

import base64
import json
import logging
import os
import queue
import random
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

# ============================================================
# 設定
# ============================================================
SERIAL_PORT = "COM11"
CHANNEL_INDEX = 4
CHANNEL_NAME = "JPFL"
CHANNEL_PSK = "AQ=="

# LoRa/MQTT 送信フラグ
USE_LORA_TX = True
USE_MQTT = False

# シリアル接続スイッチ
# True  : シリアル接続を試みる（LoRa送信を使う場合）
# False : シリアル接続を行わない（MQTT専用モード）
#         同一PC上で JPEQ 本体が LoRa を占有している場合に使用する。
SERIAL_ENABLED = True

# 起動時の全件送信設定
FORCE_SEND_ALL_ON_STARTUP = True

# MQTT 設定
LORA_MQTT_BROKER = "mqtt.meshtastic.org"
LORA_MQTT_PORT = 1883
LORA_MQTT_TLS = False
LORA_MQTT_USER = "meshdev"
LORA_MQTT_PASS = "large4cats"
MQTT_TOPIC_TX = "msh/JP/"
LORA_NODE_ID = "!3fd8dcf4"

# Discord 設定
# 環境変数 JPEQ_DISCORD_WEBHOOK が設定されていれば、その値を使用する。
# 未設定の場合、Discord への送信はスキップされる。
ENABLE_DISCORD = False
DISCORD_WEBHOOK_URL = os.environ.get("JPEQ_DISCORD_WEBHOOK", "")
DISCORD_MAX_CHARS = 1950  # Discord の 1 メッセージ上限（安全余裕を含む）

# チャンク・送信間隔（JPEQ本体準拠）
MAX_CHUNK_CHARS = 200
SPLIT_WAIT_SEC = 5         # チャンク間隔
MSG_INTERVAL_SEC = 5       # メッセージ間隔

# 巡回・送信閾値
FETCH_INTERVAL_SEC = 600
MIN_SEND_LEVEL = 80
LOG_ALL_LEVEL = 30

# 状態ファイルバージョン
STATE_VERSION = 2

# パス
# 辞書ファイルはスクリプトと同一階層の data/jpeq_dict.json を参照する。
# Windows / Mac / Linux いずれの環境でも動作するよう、Path(__file__) を基点とする。
SCRIPT_DIR = Path(__file__).resolve().parent
JPEQ_DICT_PATH = SCRIPT_DIR / "data" / "jpeq_dict.json"
STATE_PATH = SCRIPT_DIR / "flood_state.json"
LOG_PATH = SCRIPT_DIR / "flood.log"

HEADERS = {"User-Agent": "JPEQ-Flood/0.1 (disaster info)"}
# 国交省「川の防災情報」のファイル配信元は2系統ある
#   - /file/files/ : overobs, master などのデータファイル
#   - /file/system/: rwCrntTime.json などのシステムファイル
BASE_URL        = "https://www.river.go.jp/kawabou/file/files"
SYSTEM_BASE_URL = "https://www.river.go.jp/kawabou/file/system"

# 全国50支部コード
PREF_CODES = [
    ("102", "北海道"), ("103", "北海道"), ("104", "北海道"), ("105", "北海道"),
    ("201", "青森県"), ("301", "岩手県"), ("401", "宮城県"),
    ("501", "秋田県"), ("601", "山形県"), ("701", "福島県"),
    ("801", "茨城県"), ("901", "栃木県"), ("1001", "群馬県"),
    ("1101", "埼玉県"), ("1201", "千葉県"), ("1301", "東京都"),
    ("1401", "神奈川県"), ("1501", "新潟県"), ("1601", "富山県"),
    ("1701", "石川県"), ("1801", "福井県"), ("1901", "山梨県"),
    ("2001", "長野県"), ("2101", "岐阜県"), ("2201", "静岡県"),
    ("2301", "愛知県"), ("2401", "三重県"), ("2501", "滋賀県"),
    ("2601", "京都府"), ("2701", "大阪府"), ("2801", "兵庫県"),
    ("2901", "奈良県"), ("3001", "和歌山県"), ("3101", "鳥取県"),
    ("3201", "島根県"), ("3301", "岡山県"), ("3401", "広島県"),
    ("3501", "山口県"), ("3601", "徳島県"), ("3701", "香川県"),
    ("3801", "愛媛県"), ("3901", "高知県"), ("4001", "福岡県"),
    ("4101", "佐賀県"), ("4201", "長崎県"), ("4301", "熊本県"),
    ("4401", "大分県"), ("4501", "宮崎県"), ("4601", "鹿児島県"),
    ("4701", "沖縄県"),
]

# ============================================================
# レベル閾値定義（国交省の名称に準拠）
# ============================================================
# 正式名称:
#   Lv5 Flood Occurrence Water Level      / Flood Occurring
#   Lv4 Flood Danger Water Level          / Evacuation Order
#   Lv3 Evacuation Judgment Water Level   / Evacuation of the Elderly etc.
#   Lv2 Flood Advisory Water Level        / Check Evacuation Behavior
#   Lv1 Flood Fighting Corps Standby      / Standby
#
# threshold_key は master のフィールド名:
#   - topendHght: 堤防天端高（レベル5用）
#   - fldStg:     氾濫危険水位（レベル4用）
#   - dngStg:     避難判断水位（レベル3用）
#   - strtStg:    氾濫注意水位（レベル2用）
LEVEL_THRESHOLDS = [
    (100, "LEVEL 5 EMERGENCY", "FLOODING", "topendHght", "Flooding", "Flood Occurring"),
    (90,  "LEVEL 4 URGENT",    "DANGER",   "fldStg",     "Danger",   "Evacuation Order"),
    (80,  "LEVEL 3 ALERT",     "ALERT",    "dngStg",     "Alert",    "Evacuation of the Elderly etc."),
    (30,  "LEVEL 2 ADVISORY",  "ADVISORY", "strtStg",    "Advisory", "Check Evacuation Behavior"),
]


def level_to_info(level):
    """
    レベル値から (タグ, ラベル, 閾値キー, 閾値ラベル, 状況・行動) を返す。
    範囲判定により、100, 95, 90 などの値すべてに対応する。
    """
    for threshold, tag, label, key, key_label, situation in LEVEL_THRESHOLDS:
        if level >= threshold:
            return tag, label, key, key_label, situation
    return "LEVEL 1", "NORMAL", None, "Standby", "Standby"


def _get_threshold_value(key, fld, dng, strt, topend):
    """
    閾値キーから実際の水位値を取得する。
    topendHght が未取得の場合、fldStg にフォールバックする。
    """
    if key == "topendHght":
        return topend if topend else fld
    elif key == "fldStg":
        return fld
    elif key == "dngStg":
        return dng
    elif key == "strtStg":
        return strt
    return 0


def normalize_obs_name(name):
    """観測所名の全角スペースを半角スペースに変換する。"""
    if not name:
        return name
    return name.replace("　", " ").replace("  ", " ")


# ============================================================
# 都道府県名の英訳（ハードコード）
# ============================================================
# 将来、辞書整備完了後に DICT["pref"] 参照へ移行予定。
# それまでの暫定措置として、47都道府県をハードコードする。
PREF_EN = {
    # 北海道
    "北海道":   "HOKKAIDO",
    # 東北
    "青森県": "AOMORI",    "岩手県": "IWATE",     "宮城県": "MIYAGI",
    "秋田県": "AKITA",      "山形県": "YAMAGATA", "福島県": "FUKUSHIMA",
    # 関東
    "茨城県": "IBARAKI",   "栃木県": "TOCHIGI",   "群馬県": "GUNMA",
    "埼玉県": "SAITAMA",   "千葉県": "CHIBA",     "東京都": "TOKYO",
    "神奈川県": "KANAGAWA",
    # 中部
    "新潟県": "NIIGATA",   "富山県": "TOYAMA",    "石川県": "ISHIKAWA",
    "福井県": "FUKUI",     "山梨県": "YAMANASHI", "長野県": "NAGANO",
    "岐阜県": "GIFU",      "静岡県": "SHIZUOKA",  "愛知県": "AICHI",
    # 近畿
    "三重県": "MIE",       "滋賀県": "SHIGA",     "京都府": "KYOTO",
    "大阪府": "OSAKA",     "兵庫県": "HYOGO",     "奈良県": "NARA",
    "和歌山県": "WAKAYAMA",
    # 中国
    "鳥取県": "TOTTORI",   "島根県": "SHIMANE",   "岡山県": "OKAYAMA",
    "広島県": "HIROSHIMA", "山口県": "YAMAGUCHI",
    # 四国
    "徳島県": "TOKUSHIMA", "香川県": "KAGAWA",    "愛媛県": "EHIME",
    "高知県": "KOCHI",
    # 九州・沖縄
    "福岡県": "FUKUOKA",   "佐賀県": "SAGA",      "長崎県": "NAGASAKI",
    "熊本県": "KUMAMOTO",  "大分県": "OITA",      "宮崎県": "MIYAZAKI",
    "鹿児島県": "KAGOSHIMA", "沖縄県": "OKINAWA",
}


def translate_pref(pref_jp):
    """
    都道府県名の英訳。ハードコード辞書 PREF_EN を参照する。
    辞書整備完了後は DICT["pref"] 参照に切り替える予定。
    """
    return PREF_EN.get(pref_jp, pref_jp)


# ============================================================
# ロギング
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("jpeq_flood")

# ============================================================
# 辞書読み込み（将来の統合用に保持）
# ============================================================
def load_dict():
    """
    jpeq_dict.json を読み込む。
    現状は DICT["pref"] 以外を参照していないが、将来の統合用に保持する。
    """
    if not JPEQ_DICT_PATH.exists():
        log.warning(f"jpeq_dict.json not found: {JPEQ_DICT_PATH}")
        return {}
    try:
        with JPEQ_DICT_PATH.open("r", encoding="utf-8") as f:
            d = json.load(f)
        total = sum(len(v) for v in d.values() if isinstance(v, dict))
        log.info(f"Loaded jpeq_dict.json: {total} entries")
        return d
    except Exception as e:
        log.warning(f"Failed loading jpeq_dict.json: {e}")
        return {}

DICT = load_dict()


def translate_river(river_jp):
    """
    河川名の英訳（将来の統合用に保持）。
    現状は辞書未整備のため、日本語のまま返すケースが大半。
    """
    entry = DICT.get("river_names", {}).get(river_jp)
    if isinstance(entry, dict):
        return entry.get("en", river_jp) or river_jp
    return river_jp


def translate_obs(obs_jp):
    """
    観測所名の英訳（将来の統合用に保持）。
    現状は辞書未整備のため、日本語のまま返すケースが大半。
    """
    val = DICT.get("obs_point", {}).get(obs_jp)
    if val:
        return val
    return obs_jp


# ============================================================
# HTTP
# ============================================================
def request_json(url, retries=3, backoff=2.0, timeout=10):
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        if attempt < retries - 1:
            time.sleep(backoff * (2 ** attempt))
    return None


def get_latest_time():
    """
    最新の観測時刻を取得する。
    rwCrntTime.json は /file/system/ 配下にあるため、SYSTEM_BASE_URL を使用する。
    失敗した場合、/file/files/system/ の旧 URL でも試行する（後方互換）。
    """
    # 正規URL
    data = request_json(f"{SYSTEM_BASE_URL}/rwCrntTime.json")
    if data:
        return data.get("crntRwTime")

    # 旧URLフォールバック
    data = request_json(f"{BASE_URL}/system/rwCrntTime.json")
    if data:
        return data.get("crntRwTime")

    return None

def fetch_overobs(pref_cd, date_str, time_str):
    url = f"{BASE_URL}/overobs/pref/{date_str}/{time_str}/{pref_cd}.json"
    data = request_json(url, retries=2)
    if data is None:
        return None
    return data.get("tmOverListResult", {}).get("swStg", [])


def fetch_master(swobs_cd):
    url = f"{BASE_URL}/master/obs/swstg/{swobs_cd}.json"
    data = request_json(url, retries=2)
    if data is None:
        return {}
    return data.get("obsInfo", {})


def resolve_valid_time():
    """最新時刻で404の場合、60分前まで遡って有効時刻を探す"""
    crnt = get_latest_time()
    if not crnt:
        now = datetime.now()
        rounded = now.replace(
            minute=(now.minute // 10) * 10,
            second=0,
            microsecond=0,
        )
        log.warning(f"rwCrntTime failed. Using local clock: {rounded}")
        dt = rounded
    else:
        dt = datetime.strptime(crnt, "%Y/%m/%d %H:%M")

    for offset in range(0, 61, 5):
        attempt = dt - timedelta(minutes=offset)
        date_str = attempt.strftime("%Y%m%d")
        time_str = attempt.strftime("%H%M")
        for check_pref in ("1301", "801", "1901"):
            check = fetch_overobs(check_pref, date_str, time_str)
            if check is not None:
                return date_str, time_str
    return None, None


# ============================================================
# 状態管理
# ============================================================
def load_state():
    if not STATE_PATH.exists():
        return {"version": STATE_VERSION, "observations": {}}
    try:
        with STATE_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("version") != STATE_VERSION:
            log.info(f"Old state format detected (version={data.get('version')}). Resetting to version {STATE_VERSION}.")
            return {"version": STATE_VERSION, "observations": {}}
        return data
    except Exception:
        return {"version": STATE_VERSION, "observations": {}}


def save_state(state):
    try:
        with STATE_PATH.open("w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.warning(f"Failed saving state: {e}")


# ============================================================
# Meshtastic MQTT
# ============================================================
try:
    from meshtastic.protobuf import mesh_pb2, mqtt_pb2, portnums_pb2
    _HAS_PROTO = True
except Exception:
    _HAS_PROTO = False

try:
    import paho.mqtt.client as mqtt
    _HAS_MQTT = True
except Exception:
    _HAS_MQTT = False

try:
    from Crypto.Cipher import AES
    _HAS_CRYPTO = True
except Exception:
    _HAS_CRYPTO = False


def _xor_hash(data: bytes) -> int:
    h = 0
    for b in data:
        h ^= b
    return h & 0xFF


def _expand_psk(psk_b64: str) -> bytes:
    DEFAULT_PSK = bytes([0xd4, 0xf1, 0xbb, 0x3a, 0x20, 0x29, 0x07, 0x59,
                         0xf0, 0xbc, 0xff, 0xab, 0xcf, 0x4e, 0x69, 0x01])
    raw = base64.b64decode(psk_b64 + "==")
    if len(raw) <= 1:
        if len(raw) == 0 or raw[0] == 0:
            return b""
        kb = bytearray(DEFAULT_PSK)
        kb[15] = (kb[15] + raw[0] - 1) & 0xFF
        return bytes(kb)
    if len(raw) in (16, 32):
        return raw
    return (raw + b"\x00" * 16)[:16]


def _aes_ctr(key: bytes, packet_id: int, from_node: int, data: bytes) -> bytes:
    from Crypto.Util import Counter
    nonce = ((packet_id & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
             + (from_node & 0xFFFFFFFF).to_bytes(4, "little")
             + b"\x00\x00\x00\x00")
    ctr = Counter.new(128, initial_value=int.from_bytes(nonce, "big"))
    return AES.new(key, AES.MODE_CTR, counter=ctr).encrypt(data)


class MeshtasticMqtt:
    def __init__(self):
        self._client = None
        self._running = False
        self._node_num = self._parse_node_id(LORA_NODE_ID)
        self._refresh_channel_key()

    def _refresh_channel_key(self):
        self._key = _expand_psk(CHANNEL_PSK)
        self._channel_hash = (_xor_hash(CHANNEL_NAME.encode())
                              ^ _xor_hash(self._key)) & 0xFF

    @staticmethod
    def _parse_node_id(nid: str) -> int:
        try:
            return int(nid.lstrip("!"), 16)
        except Exception:
            return 0

    @staticmethod
    def _set_packet_from(packet, node_num: int):
        if hasattr(packet, "from_"):
            packet.from_ = node_num
        else:
            setattr(packet, "from", node_num)

    def start(self, node_id: str):
        if not (USE_MQTT and _HAS_MQTT):
            return
        self._node_num = self._parse_node_id(node_id)
        self._refresh_channel_key()
        self._client = mqtt.Client(
            client_id=f"jpeq-flood-{random.randint(1000, 9999)}",
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        )
        self._client.username_pw_set(LORA_MQTT_USER, LORA_MQTT_PASS)
        if LORA_MQTT_TLS:
            self._client.tls_set()
        self._client.on_connect = self._on_connect
        try:
            self._client.connect(LORA_MQTT_BROKER, LORA_MQTT_PORT, 60)
            self._client.loop_start()
            log.info(f"MQTT connecting to {LORA_MQTT_BROKER}:{LORA_MQTT_PORT}")
        except Exception as e:
            log.error(f"MQTT connect failed: {e}")

    def stop(self):
        self._running = False
        if self._client:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass

    def _on_connect(self, client, userdata, flags, rc, *args):
        if rc == 0:
            self._running = True
            log.info("MQTT connected")
        else:
            self._running = False
            log.warning(f"MQTT connect rc={rc}")

    def send_text(self, text: str) -> bool:
        if not self._running or not self._client:
            log.warning(f"MQTT not running, drop: {text[:50]}")
            return False
        if not _HAS_PROTO or not _HAS_CRYPTO:
            return False
        try:
            data = mesh_pb2.Data()
            data.portnum = portnums_pb2.PortNum.TEXT_MESSAGE_APP
            data.payload = text.encode("utf-8")
            data_bytes = data.SerializeToString()
            packet_id = random.getrandbits(32)
            ciphertext = _aes_ctr(self._key, packet_id, self._node_num, data_bytes)
            packet = mesh_pb2.MeshPacket()
            self._set_packet_from(packet, self._node_num)
            packet.to = 0xFFFFFFFF
            packet.channel = self._channel_hash
            packet.id = packet_id
            packet.want_ack = False
            packet.hop_limit = 3
            packet.via_mqtt = True
            packet.hop_start = 3
            packet.encrypted = ciphertext
            envelope = mqtt_pb2.ServiceEnvelope()
            envelope.packet.CopyFrom(packet)
            envelope.channel_id = CHANNEL_NAME
            envelope.gateway_id = LORA_NODE_ID
            topic = f"{MQTT_TOPIC_TX}2/e/{CHANNEL_NAME}/{LORA_NODE_ID}"
            info = self._client.publish(topic, envelope.SerializeToString(), qos=0)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                log.error(f"MQTT publish failed: rc={info.rc}")
                return False
            return True
        except Exception as e:
            log.error(f"MQTT send failed: {e}")
            return False


# ============================================================
# メッセージ分割（JPEQ本体準拠）
# ============================================================
def split_message(text, max_bytes=None):
    """JPEQ本体の split_message を単独システム用に簡略化した版"""
    if max_bytes is None:
        max_bytes = MAX_CHUNK_CHARS
    TAG_RESERVE = 10
    limit = max_bytes - TAG_RESERVE

    if len(text.encode("utf-8")) <= max_bytes:
        return [text]

    lines = text.split("\n")
    chunks = []
    current_lines = []
    current_len = 0

    for line in lines:
        line_bytes = len(line.encode("utf-8"))

        if line_bytes > limit:
            if current_lines:
                chunks.append("\n".join(current_lines))
                current_lines = []
                current_len = 0
            remaining = line
            while len(remaining.encode("utf-8")) > limit:
                cut = 0
                byte_count = 0
                for i, ch in enumerate(remaining):
                    ch_bytes = len(ch.encode("utf-8"))
                    if byte_count + ch_bytes > limit:
                        break
                    byte_count += ch_bytes
                    cut = i + 1
                if cut == 0:
                    cut = 1
                part = remaining[:cut]
                idx = part.rfind(" | ")
                if idx > 0:
                    cut = idx
                chunks.append(remaining[:cut].strip())
                remaining = remaining[cut:].strip()
            if remaining:
                current_lines.append(remaining)
                current_len = len(remaining.encode("utf-8"))
            continue

        if not current_lines:
            current_lines.append(line)
            current_len = line_bytes
        else:
            combined = current_len + 1 + line_bytes
            if combined <= limit:
                current_lines.append(line)
                current_len = combined
            else:
                chunks.append("\n".join(current_lines))
                current_lines = [line]
                current_len = line_bytes

    if current_lines:
        chunks.append("\n".join(current_lines))

    if len(chunks) == 1:
        return chunks

    total = len(chunks)
    final_chunks = []
    for i, chunk in enumerate(chunks, start=1):
        tag = f" <{i}/{total}>"
        tagged = chunk + tag
        if len(tagged.encode("utf-8")) <= max_bytes:
            final_chunks.append(tagged)
        else:
            final_chunks.append(chunk)
    return final_chunks


# ============================================================
# Meshtastic 送信
# ============================================================
class MeshtasticSender:
    def __init__(self):
        global LORA_NODE_ID
        self.iface = None
        self.mqtt = MeshtasticMqtt()
        node_id = LORA_NODE_ID

        # Discord キューと専用ワーカースレッド
        self._discord_queue = queue.Queue()
        self._discord_stop = threading.Event()
        self._discord_thread = threading.Thread(
            target=self._discord_worker,
            daemon=True,
            name="discord_worker",
        )
        self._discord_thread.start()

        # シリアル接続（SERIAL_ENABLED が True の場合のみ）
        if SERIAL_ENABLED:
            try:
                import meshtastic.serial_interface
                self.iface = meshtastic.serial_interface.SerialInterface(devPath=SERIAL_PORT)
                log.info(f"LoRa connected: {SERIAL_PORT}")
                node_info = self.iface.getMyNodeInfo()
                node_num = node_info.get("num") if node_info else None
                if node_num:
                    detected_id = "!" + format(int(node_num), "08x")
                    log.info(f"LoRa Node ID (detected): {detected_id}")
                    node_id = detected_id
            except Exception as e:
                log.error(f"LoRa init failed: {e}")
                self.iface = None
        else:
            log.info("SERIAL_ENABLED = False. Skipping serial connection (MQTT-only mode).")
            if not node_id:
                log.warning("LORA_NODE_ID is empty. MQTT may fail.")

        if USE_MQTT:
            if node_id:
                LORA_NODE_ID = node_id
                log.info(f"MQTT will start with node ID: {node_id}")
                self.mqtt.start(node_id)
            else:
                log.warning("MQTT init skipped: node ID not available")

    def send_text(self, text):
        """JPEQ本体準拠のエントリポイント。"""
        if not text:
            return
        self._do_send(text)

    def _do_send(self, text):
        """JPEQ本体の _do_send と同一構造。"""
        chunks = split_message(text)
        for i, chunk in enumerate(chunks):
            self._send_text_internal(chunk)
            time.sleep(MSG_INTERVAL_SEC if i == len(chunks) - 1 else SPLIT_WAIT_SEC)

    def _send_text_internal(self, text):
        """JPEQ本体の _send_text_internal と同一構造。"""
        if USE_MQTT and self.mqtt:
            if self.mqtt.send_text(text):
                log.info(f"[TX-MQTT/{CHANNEL_NAME}] {text}")
            else:
                log.warning(f"MQTT send failed: {text[:60]}")

        if USE_LORA_TX and self.iface:
            try:
                self.iface.sendText(text, channelIndex=CHANNEL_INDEX)
                log.info(f"[TX-LoRa/{CHANNEL_NAME}] {text}")
            except Exception as e:
                log.error(f"LoRa send failed: {e}")

    def send_discord(self, text, urgent=False):
        """
        Discord キューへ投入する。
        1観測点につき、3行を改行で連結した1メッセージを送信する。
        """
        if not ENABLE_DISCORD or not DISCORD_WEBHOOK_URL:
            return
        self._discord_queue.put((text, urgent))

    def _discord_worker(self):
        """
        Discord キューから取得し、HTTP POST で送信する。
        DISCORD_MAX_CHARS を超える場合、改行位置で分割する。
        urgent=True の場合、失敗時に1秒待機して最大2回リトライする。
        """
        while not self._discord_stop.is_set():
            try:
                text, urgent = self._discord_queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                MAX_CHARS = DISCORD_MAX_CHARS
                chunks = []
                remaining = text
                while len(remaining) > MAX_CHARS:
                    split_at = remaining.rfind('\n', 0, MAX_CHARS)
                    if split_at == -1:
                        split_at = MAX_CHARS
                    chunks.append(remaining[:split_at])
                    remaining = remaining[split_at:].lstrip()
                if remaining:
                    chunks.append(remaining)

                for i, chunk in enumerate(chunks):
                    max_attempts = 2 if urgent else 1
                    for attempt in range(max_attempts):
                        try:
                            r = requests.post(
                                DISCORD_WEBHOOK_URL,
                                json={"content": chunk},
                                timeout=10,
                            )
                            if r.status_code in (200, 204):
                                log.info(f"[TX-Discord] {chunk}")
                                break
                            log.warning(f"Discord send failed: {r.status_code}")
                        except Exception as e:
                            log.warning(f"Discord send error: {e}")
                        if attempt < max_attempts - 1:
                            time.sleep(1.0)
                    if i < len(chunks) - 1:
                        time.sleep(1.0)
            finally:
                self._discord_queue.task_done()

    def close(self):
        # Discord ワーカーの停止
        self._discord_stop.set()
        if self._discord_thread and self._discord_thread.is_alive():
            self._discord_thread.join(timeout=2)

        if self.iface:
            try:
                self.iface.close()
            except Exception:
                pass
        if self.mqtt:
            self.mqtt.stop()


# ============================================================
# 電文生成（状態変化対応）
# ============================================================
def _calc_trend(stg, obs_time, prev_state):
    """前回値との比較から上昇率を計算する"""
    trend_str = "N/A (initial)"
    prev_stg = prev_state.get("stg")
    prev_time = prev_state.get("obs_time", "")
    if prev_stg is not None and prev_time and obs_time:
        try:
            t_now = datetime.strptime(obs_time, "%Y/%m/%d %H:%M")
            t_prev = datetime.strptime(prev_time, "%Y/%m/%d %H:%M")
            dt_min = (t_now - t_prev).total_seconds() / 60.0
            if dt_min > 0:
                delta = stg - prev_stg
                rate_10min = delta * (10.0 / dt_min)
                sign = "+" if rate_10min >= 0 else ""
                trend_str = f"{sign}{rate_10min:.2f}m/10min"
                try:
                    prev_hhmm = prev_time.split(" ")[1][:5]
                except Exception:
                    prev_hhmm = prev_time
                trend_str += f" since {prev_hhmm}"
        except Exception:
            pass
    return trend_str


def _make_url(lat, lon, level):
    """マップURLを生成する（座標は完全桁）"""
    if lat is None or lon is None:
        return ""
    return (f"https://jpeqtx.github.io/map/map.html"
            f"?lat={lat}&lng={lon}&type=flood&level={level}")


def build_messages(item, master, prev_state, event_type):
    """
    送信電文を生成する。各行を独立したメッセージとして送信するため、
    プレフィックス付きの文字列リストを返す（3行構成）。

    event_type:
      - "new":        新規発表
      - "upgrade":    レベル上昇 (U/G)
      - "downgrade":  レベル下降 (D/G)
      - "lifted_dg":  80以上→30以上80未満 (LIFTED D/G)
      - "lifted":     80以上→レベル2（氾濫注意水位）未満への降格
                      ※ 「完全解除」ではなく「氾濫注意水位を下回った」の意。
                      レベル1（水防団待機水位）は overobs に含まれないため、
                      レベル1継続中か平常かの区別はできない。

    レベル5の閾値は topendHght、レベル4は fldStg を使用する（A+B統合案）。

    1行目の末尾には、200バイト以内に収まる場合に限り [via MLIT] を付加する。
    MLIT = Ministry of Land, Infrastructure, Transport and Tourism（国土交通省）。
    """
    if item is not None:
        level = item.get("swstgOvlvl", 0)
        river_jp = item.get("swrvrNm", "")
        obs_jp = normalize_obs_name(item.get("swobsNm", ""))
        stg = item.get("stg", 0)
        fld = item.get("fldStg", 0)
        dng = item.get("dngStg", 0)
        strt = item.get("strtStg", 0)
        obs_time = item.get("obsTime", "")
        pref_jp = master.get("prefNm", "") if master else ""
        lat = master.get("lat") if master else None
        lon = master.get("lon") if master else None
        topend = master.get("topendHght") if master else None
    else:
        level = 0
        river_jp = prev_state.get("river_jp", "")
        obs_jp = normalize_obs_name(prev_state.get("obs_jp", ""))
        stg = 0
        fld = 0
        dng = 0
        strt = 0
        obs_time = prev_state.get("obs_time", "")
        pref_jp = prev_state.get("pref_jp", "")
        lat = prev_state.get("lat")
        lon = prev_state.get("lon")
        topend = prev_state.get("topendHght")

    river_en = translate_river(river_jp) if river_jp else river_jp
    pref_en = translate_pref(pref_jp)

    if obs_jp:
        op_name = obs_jp
    else:
        op_name = river_en or river_jp

    # 観測時刻の整形（"2026/09/23 13:29" の形式で取得済み）
    ot_str = f"OT:{obs_time} " if obs_time else ""

    prev_level = prev_state.get("level", 0)
    if prev_level > 0:
        _, prev_label, _, _, _ = level_to_info(prev_level)
    else:
        prev_label = "N/A"

    # ===================================
    # [via MLIT] 付加ヘルパー
    # 200バイト以内に収まる場合のみ、末尾に [via MLIT] を付加する。
    # ===================================
    def _append_via_mlit(line):
        via_tag = " [via MLIT]"
        if len((line + via_tag).encode("utf-8")) <= MAX_CHUNK_CHARS:
            return line + via_tag
        return line

    # ===================================
    # 氾濫注意水位未満への降格 (ADVISORY LIFTED)
    # レベル2（氾濫注意水位）未満になったことを通知する。
    # レベル1（水防団待機水位）継続中か平常かは区別できない。
    # ===================================
    if event_type == "lifted":
        line1 = _append_via_mlit(
            f"[WX-WL] {ot_str}<ADVISORY LIFTED> OP: {op_name}, {pref_en}"
        )
        line2 = f"[WX-WL] Below Flood Advisory Level | Previous Level: {prev_label}"
        # 現在のレベルは氾濫注意水位未満（レベル1相当）のため、
        # URLのlevelには 1（NORMAL）を使用する。
        url = _make_url(lat, lon, 1)
        line3 = f"[WX-WL] OP URL {url}" if url else ""
        lines = [line1, line2]
        if line3:
            lines.append(line3)
        return lines

    # ===================================
    # レベルタグの決定（lifted_dg / new / upgrade / downgrade）
    # ===================================
    tag_lv, label, threshold_key, threshold_label, situation = level_to_info(level)
    threshold = _get_threshold_value(threshold_key, fld, dng, strt, topend)

    if event_type == "lifted_dg":
        tag = "<LIFTED D/G>"
    elif event_type == "new":
        tag = f"<{tag_lv}>"
    elif event_type == "upgrade":
        tag = f"<U/G {tag_lv}>"
    elif event_type == "downgrade":
        tag = f"<D/G {tag_lv}>"
    else:
        tag = f"<{tag_lv}>"

    # 余裕度
    margin = stg - threshold
    if margin >= 0:
        margin_str = f"+{margin:.2f}m above {threshold_label}"
    else:
        margin_str = f"{margin:.2f}m below {threshold_label}"

    # 上昇率
    trend_str = _calc_trend(stg, obs_time, prev_state)

    # 3行構成
    line1 = _append_via_mlit(
        f"[WX-WL] {ot_str}{tag} OP: {op_name}, {pref_en}"
    )
    line2 = (f"[WX-WL] {situation} | WL:{stg}m / {threshold}m "
             f"| Margin: {margin_str} | Trend: {trend_str}")
    url = _make_url(lat, lon, level)
    line3 = f"[WX-WL] OP URL {url}" if url else ""

    lines = [line1, line2]
    if line3:
        lines.append(line3)
    return lines


# ============================================================
# スキャン処理
# ============================================================
def scan_once(sender, state, force_all=False):
    date_str, time_str = resolve_valid_time()
    if not date_str:
        log.warning("No valid observation time found")
        return

    log.info(f"=== Scan {date_str} {time_str} ===")

    all_obs = []
    for pref_cd, pref_name_jp in PREF_CODES:
        items = fetch_overobs(pref_cd, date_str, time_str)
        if items is None:
            log.debug(f"  {pref_name_jp} ({pref_cd}): fetch failed")
            continue
        for item in items:
            item["_pref_jp"] = pref_name_jp
            all_obs.append(item)
        time.sleep(0.3)

    log.info(f"Total observations (level>=30): {len(all_obs)}")

    for item in all_obs:
        level = item.get("swstgOvlvl", 0)
        if level < LOG_ALL_LEVEL:
            continue
        name = normalize_obs_name(item.get("swobsNm", "?"))
        pref = item.get("_pref_jp", "")
        log.info(f"  [Lv{level}] {name} ({pref})")

    # 今回検出された観測所コードの集合
    seen_codes = set()
    for item in all_obs:
        swobs_cd = str(item.get("swobsCd", ""))
        if swobs_cd:
            seen_codes.add(swobs_cd)

    # ===================================
    # 送信対象の抽出
    # ===================================
    send_targets = []

    if force_all:
        for item in all_obs:
            level = item.get("swstgOvlvl", 0)
            if level < MIN_SEND_LEVEL:
                continue
            swobs_cd = str(item.get("swobsCd", ""))
            if not swobs_cd:
                continue
            prev = state["observations"].get(swobs_cd, {})
            send_targets.append((item, swobs_cd, prev, "new"))
    else:
        for item in all_obs:
            level = item.get("swstgOvlvl", 0)
            swobs_cd = str(item.get("swobsCd", ""))
            if not swobs_cd:
                continue
            prev = state["observations"].get(swobs_cd, {})
            prev_level = prev.get("level", 0)

            if level >= MIN_SEND_LEVEL:
                if prev_level == 0:
                    send_targets.append((item, swobs_cd, prev, "new"))
                elif level > prev_level:
                    send_targets.append((item, swobs_cd, prev, "upgrade"))
                elif level < prev_level:
                    send_targets.append((item, swobs_cd, prev, "downgrade"))
            else:
                if prev_level >= MIN_SEND_LEVEL:
                    send_targets.append((item, swobs_cd, prev, "lifted_dg"))

        # 完全解除
        for swobs_cd, prev in list(state["observations"].items()):
            if swobs_cd not in seen_codes:
                prev_level = prev.get("level", 0)
                if prev_level >= MIN_SEND_LEVEL:
                    send_targets.append((None, swobs_cd, prev, "lifted"))

    # 種別カウント
    counts = {"new": 0, "upgrade": 0, "downgrade": 0, "lifted_dg": 0, "lifted": 0}
    for _, _, _, et in send_targets:
        counts[et] = counts.get(et, 0) + 1
    log.info(
        f"Send targets: new={counts['new']} "
        f"u/g={counts['upgrade']} "
        f"d/g={counts['downgrade']} "
        f"lifted_d/g={counts['lifted_dg']} "
        f"lifted={counts['lifted']}"
    )

    # ===================================
    # 送信 + state 更新
    # ===================================
    for item, swobs_cd, prev_state, event_type in send_targets:
        if item is not None:
            master = fetch_master(swobs_cd)
        else:
            master = {}

        messages = build_messages(item, master, prev_state, event_type)
        # MQTT / LoRa: 行単位で送信
        for line in messages:
            sender.send_text(line)
        # Discord: 3行を改行で連結して1メッセージとして送信
        combined = "\n".join(messages)
        sender.send_discord(combined)

        if event_type == "lifted":
            state["observations"].pop(swobs_cd, None)
            log.info(f"  [LIFTED] {swobs_cd} removed from state")
        else:
            state["observations"][swobs_cd] = {
                "level": item.get("swstgOvlvl", 0),
                "stg": item.get("stg", 0),
                "obs_time": item.get("obsTime", ""),
                "river_jp": item.get("swrvrNm", ""),
                "obs_jp": normalize_obs_name(item.get("swobsNm", "")),
                "pref_jp": master.get("prefNm", "") if master else "",
                "lat": master.get("lat") if master else None,
                "lon": master.get("lon") if master else None,
                "topendHght": master.get("topendHght") if master else None,
                "last_sent_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }

    # ===================================
    # 送信対象外の観測所の state 更新
    # ===================================
    sent_codes = {t[1] for t in send_targets}
    for item in all_obs:
        swobs_cd = str(item.get("swobsCd", ""))
        if not swobs_cd:
            continue
        if swobs_cd in sent_codes:
            continue
        prev = state["observations"].get(swobs_cd, {})
        if prev:
            prev["level"] = item.get("swstgOvlvl", 0)
            prev["stg"] = item.get("stg", 0)
            prev["obs_time"] = item.get("obsTime", "")

    save_state(state)


# ============================================================
# メイン
# ============================================================
def main():
    log.info("=== JPEQ Flood System ===")
    log.info(f"Channel: {CHANNEL_NAME} (index={CHANNEL_INDEX})")
    log.info(f"Serial: {SERIAL_PORT}")
    log.info(f"SERIAL_ENABLED: {SERIAL_ENABLED}")
    log.info(f"LoRa TX: {'ON' if USE_LORA_TX else 'OFF'}")
    log.info(f"MQTT: {'ON' if USE_MQTT else 'OFF'} ({LORA_MQTT_BROKER}:{LORA_MQTT_PORT})")
    log.info(f"Discord: {'ON' if (ENABLE_DISCORD and DISCORD_WEBHOOK_URL) else 'OFF'}")
    log.info(f"Send threshold: level >= {MIN_SEND_LEVEL}")
    log.info(f"Log threshold: level >= {LOG_ALL_LEVEL}")
    log.info(f"Force send all on startup: {'ON' if FORCE_SEND_ALL_ON_STARTUP else 'OFF'}")
    log.info(f"Chunk: max={MAX_CHUNK_CHARS} bytes, split_wait={SPLIT_WAIT_SEC}s, msg_interval={MSG_INTERVAL_SEC}s")
    log.info(f"Interval: {FETCH_INTERVAL_SEC}s")

    sender = MeshtasticSender()

    startup_msg = f"[WX-WL] <BOOT> JPEQ Flood System started. Channel: {CHANNEL_NAME}"
    sender.send_text(startup_msg)
    sender.send_discord(startup_msg)

    state = load_state()

    first_scan = True
    try:
        while True:
            try:
                force = first_scan and FORCE_SEND_ALL_ON_STARTUP
                scan_once(sender, state, force_all=force)
                first_scan = False
            except Exception as e:
                log.exception(f"Scan error: {e}")

            log.info(f"Sleeping {FETCH_INTERVAL_SEC}s...")
            time.sleep(FETCH_INTERVAL_SEC)
    except KeyboardInterrupt:
        log.info("Interrupted by user")
    finally:
        sender.close()
        log.info("Shutdown complete")


if __name__ == "__main__":
    main()