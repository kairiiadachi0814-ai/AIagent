"""設定管理。

非秘密設定は config/config.json、秘密情報は環境変数から読む（NFR-01）。
- ANTHROPIC_API_KEY      : Claude APIキー
- CHATWORK_API_TOKEN     : エージェント専用アカウントのAPIトークン
- CHATWORK_WEBHOOK_TOKEN : Webhook署名検証用トークン
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "config.json"

_DEFAULTS: dict[str, Any] = {
    "agent_name": "経理財務アシスタント",
    "model": "claude-opus-5",
    "effort": "medium",
    # claude-opus-5は思考がデフォルトONで、max_tokensは思考+本文の合計上限。
    # 小さくしすぎるとJSONが途中で切れるため16000を下限の目安とする。
    "max_tokens": 16000,
    "context_message_count": 20,
    "allowed_room_ids": [],
    "admin_room_id": None,
    # 書き込みを伴う依頼（予定の登録・取り消し）を受け付けるアカウント。
    # Chatworkの「管理者」役割は部署の多くが持つため、役割ではなくIDで絞る
    "admin_account_ids": [],
    # 経理財務部メンバーのアカウントID。ここに無い人には社内の手順・ナレッジを
    # 返さない（ハンドブックをプロンプトに載せない）。空なら制限しない
    "member_account_ids": [],
    # アシスタントが聞き返した直後の返信は、メンバー以外でも通常フローで扱う。
    # 会話を途中で打ち切らないための猶予（分）
    "guest_followup_minutes": 30,
    "agent_account_id": None,
    "handbook": {
        "roots": ["."],
        "include": ["*.md"],
        "exclude": [],
    },
    "handbook_cache_ttl_seconds": 300,
    "prompt_cache_ttl": "1h",
    "fallback_enabled": True,
    "web_fetch_enabled": False,
    "web_fetch_allowed_domains": [],
    "web_fetch_max_uses": 3,
    "web_fetch_max_content_tokens": 30000,
    "legal_enabled": False,
    "body_url_allowlist": [],
    "monthly_cost_limit_jpy": 10000,
    "cost_alert_threshold": 0.7,
    "usd_jpy_rate": 155.0,
    "pricing_usd_per_mtok": {
        "input": 5.0,
        "output": 25.0,
        "cache_read": 0.5,
        "cache_write_5m": 6.25,
        "cache_write_1h": 10.0,
    },
    "audit_log_dir": "logs",
    "audit_log_retention_days": 90,
    "state_dir": "state",
    "webhook_async": True,
    "webhook_max_concurrency": 2,
    "webhook_max_queue": 10,
    # 文書つき雑務依頼（会議ファイルの議事録作成・要約など）
    "doc_task": {
        "enabled": False,
        "max_file_mb": 20,
        # PDFはbase64化で約1.33倍になるため、APIの32MB上限に収まる範囲に抑える
        "max_pdf_mb": 15,
        "max_pdf_pages": 50,
        "max_text_chars": 120000,
        # 「さっきのファイル」を探すときだけ、文脈用より広くメッセージを遡る
        "search_message_count": 60,
        # 一度読んだ文書をルーム単位で覚えておく時間（分）。会話の途中から入った
        # 人が添付し直さずに続きを聞けるようにする（既定24時間）
        "remember_minutes": 1440,
    },
    # ひな形からの書類作成（送付状・FAX送付状）。ひな形の実体は templates/ に同梱
    "doc_build": {
        "enabled": False,
        # 作れる書類は 送付状 / FAX送付状 の2種類。差出人の会社は
        # templates/companies.json で管理する（契約書は作らない。
        # 締結前のリーガルチェックが必須のため）
        "templates_dir": "templates",
        "max_items": 20,
        "attach_to_chatwork": True,
    },
    # 予定の照会・登録と朝の通知。トヨクモ スケジューラーは読み取り専用のため、
    # 読みは iCal（トヨクモ）＋Googleカレンダー、書きはGoogleカレンダーのみ
    "schedule": {
        "enabled": False,
        "owner_name": "",
        "notify_room_id": None,
        "notify_account_id": None,
        "notify_weekdays_only": True,
        "ics_labels": ["トヨクモ スケジューラー"],
        # トヨクモは外部から予定を登録できず、取り込みも一度きりで自動更新されない。
        # Googleにしか無い予定はトヨクモの画面に出ないため、印で示す
        "unsynced_source": "Googleカレンダー",
        "unsynced_note": "（トヨクモ未反映）",
        "register_note": "",
        "greeting": "おはようございます。",
        # 予定を見に行ける社内メンバー。name（苗字）・account_id・work_days（0=月）・
        # work_hours・skip_holidays・any_time（曜日・時間帯の制限なし。まず通常の
        # 時間帯で探し、無ければ時間外・土日祝へ広げる）。本人の予定は環境変数
        # SCHEDULE_ICS_URL_<account_id>（トヨクモのiCal）か google_calendar_id から読む。
        # 無ければ勤務日だけで見る
        "members": [],
        # 空き時間の提案と複数人の日程調整。候補の日時はコードで決める
        "proposal": {
            "enabled": False,
            "work_hours": {"start": "09:00", "end": "18:00"},
            "lunch": {"start": "12:00", "end": "13:00"},
            # 予定の前後に空ける余白（分）。移動や準備の時間
            "buffer_minutes": 15,
            "default_minutes": 60,
            # 期間の指定が無いときに探す日数
            "horizon_days": 14,
            "max_candidates": 3,
            "per_day": 2,
            # 祝日を候補から外す（メンバー個別の設定は members[].skip_holidays）
            "skip_holidays": True,
            # 終日予定のうち、その日を丸ごと塞ぐとみなす言葉（本人が居ない予定）。
            # 「[予定入力NG]」のような覚え書きは塞がず、候補に注記として添える
            "all_day_block_words": ["休", "出張", "外出", "不在", "旅行", "研修", "欠勤", "有給", "年休", "帰省"],
            # 空きが無かったとき、日ごとの空きの実態を書く期間の上限（日）
            "explain_days": 3,
            # 今から何分後以降を候補にするか
            "lead_minutes": 60,
            "grid_minutes": 30,
            # 出した候補を「1番で登録して」で使える時間（分）
            "remember_minutes": 1440,
        },
    },
    # 定型の受け答えに揺らぎを持たせる（社交辞令の部分だけ。回答本文・出典・
    # 免責文・金額などは対象外）。false にすると固定の言い回しに戻る
    "phrasing": {"vary_openings": True},
    # TaskRising（社内タスク管理）への登録。Supabaseを直接叩く。
    # 経費支払いタスク・振込用CSV等が揃うまでは無効のまま置く
    "taskrising": {
        "enabled": False,
        "url": "https://dldtjyyypmltylllhqdv.supabase.co",
        "tasks_table": "tasks",
        "timeout_seconds": 30,
        # 依頼文の項目 → テーブルの列。スキーマが分かってから埋める
        "field_map": {},
    },
    # レターパックの手配依頼。送付状を作ったら総務へ取り次ぐ。
    # supplies_room_id は許可ルーム（Q&Aの対象）に入れない。投稿と巡回だけに使い、
    # 他部署のルームへ社内ナレッジが流れる経路を作らないため
    "letterpack": {
        "enabled": False,
        # 差出人の会社ごとの依頼先。company_id で引き、無ければ default を使う。
        # ライズは総務あて、楽天軒は経理財務部の担当者あて、と送り先が違う
        "routes": {},
        # 総務の返信を巡回で拾う（備品ルームはwebhookの対象外のため）
        "follow_up": True,
        # 「2枚で」「送信」といった短い返事を、いつまで続きとみなすか
        "reply_window_minutes": 120,
        # 先方からの質問に依頼者が答えるまでの猶予。相手の都合があるので長めに取る
        "answer_window_hours": 48,
        # こちらが答え終えたあと、動きがないまま閉じるまでの時間。
        # リアクションだけで済まされた場合もここで静かに閉じる
        "settle_hours": 24,
        # 一度も返事をもらえていない依頼を、依頼者へ知らせるまでの時間。
        # 土日は数えない（金曜夕方の依頼に土曜の朝「返事がない」と言わない）
        "no_reply_hours": 6,
        # 催促の経過時間を数える時間帯。夜間は相手が見られないので数えない
        "office_hours": {"start": 9, "end": 18},
        # 返信が来ないまま放置されたやり取りを閉じるまでの日数
        "max_open_days": 7,
    },
    # チャットの過去ログを貯めて、そこから答える。ChatworkのAPIは直近100件しか
    # 返さないため、巡回のたびに書き写して積み上げる。検索は質問が来たルーム内だけ
    "chat_archive": {
        "enabled": False,
        "room_ids": [],
        # 保存期間（日）。パスワードのように変更が稀な値を追えるよう長めに取る
        "retention_days": 730,
        # 1回の照会でモデルに読ませる発言の数
        "max_hits": 8,
    },
    # FAX受信の見張り。通知ボットが流すPDFを読んで、差出人と内容を知らせる。
    # room_id は許可ルーム（Q&Aの対象）に入れない。巡回と投稿だけに使う
    "fax_watch": {
        "enabled": False,
        "room_id": 0,
        # 通知ボット（通知管理くん）のアカウントID。この発言だけを見る
        "notifier_account_id": 0,
        # 知らせる相手。notify_recipients（account_id・name・work_days 0=月）があれば
        # 勤務日の人にだけ To を付ける。無ければ notify_account_ids に毎日 To を付ける
        "notify_recipients": [],
        "notify_account_ids": [],
        # To を付けて呼び出す文書の性質（category）または表題。注文は常に To 付き。
        # 案内・広告・その他は To 無しでルームに置くだけ
        "mention_kinds": ["注文", "請求", "見積", "納品", "発注書", "注文書", "請求書", "見積書", "納品書"],
        # 表題にこの語があれば、モデルの判定に関わらず注文として扱う（見落とし防止の保険）
        "order_words": ["注文", "発注", "直送", "申込", "サンプル", "入荷"],
        # 差出人と表題がこれに当たれば、注文でも To と対応完了の確認を付けずに置くだけにする
        # （既に届いた発注書の確認書、毎日の定例表など）。sender・title は部分一致、
        # reason は通知に添える理由（省略可）。実例 2026-09-10: G7の「発注書 情報確認表」
        "quiet_rules": [],
        # こちら（受信側）のグループ会社の名前。差出人にこれが読まれたら宛先との取り違えなので
        # 読み直させ、要約からも「当社より」「当社へ発注」の言い回しを外す（実例 2026-09-10）
        "own_company_words": [
            "ライズクリエイション", "ライズクリエーション", "RAKUTENKEN", "楽天軒", "樂天軒", "ラクテンケン",
            "ヤマトライジング", "イノベイト", "ohirome", "ライズホールディングス",
        ],
        # 急ぎの注文（表題・要約・備考・納期・品名に words の語、またはモデルが急ぎと読んだ）は、
        # 経理のほかに extra_recipients（account_id・name）にも To を付けて知らせる。
        # 実例 2026-09-23: 「セール急ぎ分」の発注看板を楽天軒の森さん・藤田さんにも
        "urgent": {
            "words": ["急ぎ", "至急", "早急", "大至急", "緊急", "特急", "急いで", "急ぐ", "ASAP"],
            "extra_recipients": [],
        },
        # 一度に複数件知らせるとき（時間外・土日に控えた分が朝にまとめて出るとき）は1通に
        # まとめ、番号（①②…）を振る。長すぎれば max_chars ごとに分ける（番号は続き）
        "batch": {"enabled": True, "max_chars": 6000},
        # 通知管理くんのメンションを合図に、その場で読みに行く（5分の巡回を待たない）。
        # 通知本文とPDFが別々に届くことがあるので delay_seconds 待ってから見る
        "on_mention": {"enabled": True, "delay_seconds": 5, "retry_seconds": 10},
        # FAX番号→取引先名の台帳（Googleスプレッドシートの公開CSV書き出し）
        "directory_csv_url": "",
        "max_pdf_mb": 15,
        # 迷惑FAXが大量に来ても費用が青天井にならないよう、1日の処理数を切る
        "max_per_day": 50,
        # 知らせる時間帯（月〜金）。外れた分は取っておき、次の時間帯の頭に知らせる。
        # 土日は流さない。祝日は平日と同じに扱う（祝日も業務があるため）
        "notify_window": {"start": "08:30", "end": "19:30"},
        # 発注書・注文書の見届け。「対応完了」の返事が無ければ翌営業日の check_time に
        # 済んだかを聞き、それにも返事が無ければ recheck_time にもう一度だけ聞く。
        # evening_time には対応待ちの一覧を出して確認を求める（残りが無ければ出さない）。
        # 完了の返事が無いまま max_open_days 経ったものは一覧から外す
        "follow_up": {
            "enabled": True,
            "check_time": "09:00",
            "recheck_time": "12:00",
            "evening_time": "19:00",
            "max_open_days": 14,
        },
    },
    # 期日の進捗確認（資料の修正期限・アポの期日など）。使うのは room_id の1ルームだけ。
    # 営業日（平日・祝日除く）で数え、check_days_before の各営業日前と当日の check_time に
    # 担当者へ進捗を尋ねる。期日を過ぎたら overdue_days 営業日は毎朝尋ねる
    "deadline": {
        "enabled": False,
        "room_id": 0,
        "check_days_before": [3, 1, 0],
        "check_time": "09:00",
        "overdue_days": 3,
        # 済んだ・取り消した控えを残す日数
        "remember_days": 60,
    },
    # マニュアルリンク集の自動更新と、新しいマニュアルの転記ファイルの自動作成（linksync.py）。
    # 目次シート（collections）を毎日 check_time 以降に1回取り込み、違いがあれば更新した
    # ファイルを管理者ルームへ添付して提示し、「承認」で反映する。新しいGoogleドキュメントの
    # マニュアルは本文を取り込んで転記ファイルを作り、同じく承認を経て加える。
    # 反映先は state_dir/handbook（Config.handbook_roots の先頭。同名はリポジトリ側より優先）
    "handbook_sync": {
        "enabled": False,
        "check_time": "07:30",
        # name・spreadsheet_id・file（リンク集のファイル名）・title・skip_sheets（転記しないタブ）・notes（冒頭の注記）
        "collections": [],
        "transcribe": {"enabled": True, "max_per_run": 3, "max_source_chars": 120000},
    },
    # 発行請求書の確認（FR-15）。段階1は手動実行だけ（python -m raizuinu.invoicecheck --case …）。
    # issuers は当社グループの発行者と登録番号（請求書の登録番号をこれと照合する）。
    # shipping_evidence は出荷の裏付けが無い行の扱い: risk=同じ注文に品切・入荷待ち・取消が
    # あるときだけ要確認（それ以外は留意）／always=常に要確認／off=見ない。
    # checklist は確認事項の一覧（モデルの所見に渡す。管理者が項目を足せる）。
    # shipment_log は卸の出荷管理表（Googleスプレッドシート。月ごとのタブに発送依頼を1行1件）。
    # 注文ごとに出荷の行を結び、未発送の請求・翌月の出荷・資料に無い注文の出荷を見る。
    # spreadsheet_id が空なら使わない。case_file は依頼のフォルダに置いた写しの名前（あれば取得しない）。
    # aliases は取引先名の読み替え（{"フォルダ名": ["表での書き方"]}。略称は自動で当たる）。
    # days_before／days_after は、請求書と注文書の日付の前後どこまでの行を見るか。
    # unattributed は、どの注文とも結べない出荷の扱い: confirm=要確認／note=留意／off=見ない
    "invoice_check": {
        "enabled": False,
        "model": None,  # None なら全体の model を使う
        "effort": "medium",
        "issuers": [],
        "shipping_evidence": "risk",
        "shipment_log": {
            "enabled": True,
            "spreadsheet_id": "",
            "case_file": "出荷管理表.xlsx",
            "aliases": {},
            "days_before": 7,
            "days_after": 14,
            "unattributed": "confirm",
        },
        "max_file_mb": 20,
        "max_text_chars": 60000,
        "max_source_files": 40,
        "checklist": [],
    },
    # Box の資料の読み取り（発行請求書の確認の段階2）。Box のアプリ（サーバー認証）として入り、
    # サービスアカウントがビューアーで招待されたフォルダ（root_folder_id）の下だけを読む。
    # 書き込みの機能は持たない。接続確認は python tools/check_box.py
    "box": {
        "enabled": False,
        "api_url": "https://api.box.com",
        "root_folder_id": "",
        "timeout_seconds": 30,
        "max_file_mb": 20,
    },
    # AnthropicのAPIキーの見張り。巡回に相乗りして check_minutes おきにキーを確かめ（料金のかからない
    # モデル一覧のAPI）、認証エラーなら管理者ルームへ一度だけ知らせる。戻ったときも一度だけ
    "key_alert": {
        "enabled": True,
        "check_minutes": 15,
    },
    # 支払通知書の月次発行。業務委託先の証憑を受け付け、支払通知書を作り、承認者1名の承認を得て交付する。
    # live が false の間はリハーサル（承認依頼も交付も管理者ルーム）だけが動く。
    # 委託先のルームは許可ルーム（Q&Aの対象）に入れない
    "payment_notice": {
        "enabled": False,
        "live": False,
        # 承認を取るルームと承認者（account_id・name）。承認者のうち1名の「承認」で交付する
        "approval_room_id": 0,
        "approvers": [],
        # 交付と同時に振込の依頼を出すルーム（room_id・room_name・recipients）。room_id が 0 なら出さない
        "payment_request": {"room_id": 0, "room_name": "", "recipients": []},
        # 作成する時刻（翌月の第1営業日）と、承認待ちを催促する時刻
        "create_time": "09:00",
        "remind_time": "09:00",
        # 交付の期限（締日の翌日から起算した営業日数。契約で決まる）
        "issue_within_business_days": 5,
        # 祝日のほかに営業日から外す日（"2026-12-29/2027-01-03" のように範囲でも書ける）
        "closed_days": [],
        # 通知（承認依頼・催促・交付・振込の依頼）の頭に置く挨拶。全体でその日1回だけ（最初の通知）に入れる。空なら入れない。
        # 年始の最初の営業日は new_year_greeting に替わる
        "daily_greeting": "",
        "new_year_greeting": "",
        "max_read_attempts": 3,
        "max_tokens": 4000,
        # 契約ごとの設定（id・payee・room_id・account_id・spreadsheet_id・template_sheet・fee など）。
        # 契約が増えたら1件足す
        "contracts": [],
    },
    # 営業メールの見張り。通知ボットが流す「新着メール」のうち、取引先の担当者からのメールだけを
    # 宛名の担当者へ知らせ、返信と期日を追う。room_id は許可ルーム（Q&Aの対象）に入れない
    "mail_watch": {
        "enabled": False,
        "room_id": 0,
        "notifier_account_id": 0,
        # 知らせる時間帯（月〜金）。時間外に届いた分は次の時間帯の頭に知らせる
        "notify_window": {"start": "08:30", "end": "19:30"},
        # 当社のドメイン。ここからのメールは「返信が済んだか」の確認に使う
        "own_domains": [],
        # 読まずに外す差出人（広告・システムの自動通知）。ドメインか、アドレスそのもの
        "skip_senders": [],
        # 当社の担当者（name＝宛名に書かれる苗字・account_id・addresses＝本人の送信アドレス）。
        # only_named: true の人には、本人あてと分かるメールだけを知らせる（誰あてか分からないメールの「全員」に含めない）
        "staff": [],
        # 担当者以外で営業のメールを送る社員（name・addresses）。返信者の名前の表示にだけ使う
        "colleagues": [],
        # 毎朝の一覧と、期日当日の確認の時刻
        "morning_time": "09:00",
        "final_time": "15:00",
        # 返信は要らないが期日のあるメールを、朝の一覧に載せ始める日数
        "deadline_only_days_before": 3,
        # そのメールを、期日を過ぎて何日で一覧から外すか
        "deadline_only_days_after": 3,
        # 朝の一覧がこの件数を超えたら、急ぐ分だけ詳しく書き、残りは1件1行にする
        "list_detail_max": 10,
        # 当社の返信1通について、返信先のほかに、同じ人から届いた別のメールも確かめる件数の上限
        "max_extra_checks": 5,
        # これを過ぎたら一覧から外す（期日がまだ先のものは残す）
        "max_open_days": 30,
        "max_per_run": 15,
        "max_read_attempts": 3,
        "max_tokens": 2000,
        # 1通の知らせの長さの上限（超えたら分ける）
        "max_chars": 6000,
        "numbering": {"restart_after": 30},
        # メールサーバーを直接読む（IMAP・読み取り専用）。mailboxes のうち、password_env の環境変数が
        # 入っている箱だけ読む。入っていない箱は通知ルームの通知で見張る
        "imap": {
            "enabled": True,
            # モデルへ渡す本文の長さ（今回書かれた部分／引用された過去のやり取り）
            "max_body_chars": 4000,
            "max_quoted_chars": 2000,
            "max_fetch_per_folder": 30,
            # これより前に送られたメールは読まない（後からフォルダへ整理されただけの古いメール）
            "max_age_days": 7,
            # 続けてこの回数読めなかったら、管理者ルームへ知らせる（1日1回）
            "alert_after_failures": 3,
        },
        # 受信箱（name・address・host・port・password_env。任意で user・sent_folder・skip_folders・tls.pin_sha256・
        # webmail_url＝WEBメールで1通を開くURL。{uid} に受信箱での番号が入る）
        "mailboxes": [],
    },
    # 議論ウォッチャー（5分ごとのタイマーで実行。modeは shadow=管理者へ内報のみ / live=ルームへ投稿）
    "discussion_watch": {
        "enabled": False,
        "room_ids": [],
        "mode": "shadow",
        "max_interventions_per_day": 3,
        # 2段目の裏取りはハンドブック全文を載せるため1回が高い。介入に至らない
        # 分も消費するので、介入回数とは別に日次の上限を持つ
        "max_verifications_per_day": 10,
        "min_message_chars": 10,
        "max_batch_messages": 30,
    },
}


@dataclass
class Config:
    """アプリ設定。値の出所は config.json → 既定値の順。"""

    data: dict[str, Any] = field(default_factory=dict)
    base_dir: Path = field(default_factory=Path.cwd)

    @classmethod
    def load(cls, path: str | os.PathLike | None = None) -> "Config":
        config_path = Path(path) if path else DEFAULT_CONFIG_PATH
        merged = json.loads(json.dumps(_DEFAULTS))  # deep copy
        if config_path.exists():
            with open(config_path, encoding="utf-8") as f:
                loaded = json.load(f)
            _deep_merge(merged, loaded)
            base_dir = config_path.resolve().parents[1]
        else:
            base_dir = Path.cwd()
        # デプロイ環境向けの上書き（Cloud RunでGCSマウント先を指す等）
        for env_name, key in (
            ("RAIZUINU_STATE_DIR", "state_dir"),
            ("RAIZUINU_AUDIT_LOG_DIR", "audit_log_dir"),
        ):
            value = os.environ.get(env_name)
            if value:
                merged[key] = value
        return cls(data=merged, base_dir=base_dir)

    def __getattr__(self, name: str) -> Any:
        try:
            return self.data[name]
        except KeyError:
            raise AttributeError(name) from None

    def resolve_path(self, relative: str) -> Path:
        p = Path(relative)
        return p if p.is_absolute() else self.base_dir / p

    @property
    def handbook_sync_dir(self) -> Path:
        """自動更新されたハンドブック（承認済み）の置き場。状態ディレクトリ配下"""
        return self.resolve_path(self.state_dir) / "handbook"

    @property
    def handbook_roots(self) -> list[Path]:
        """ハンドブックの参照ルート。自動更新が有効なら、その置き場を先頭に置く
        （同名のファイルはそちらを優先。HandbookLoader は先に見つかった方を採る）"""
        roots = [self.resolve_path(r) for r in self.handbook["roots"]]
        if (self.data.get("handbook_sync") or {}).get("enabled"):
            roots = [self.handbook_sync_dir] + roots
        return roots

    # --- 秘密情報（環境変数のみ。コード・設定ファイルへの直書き禁止） ---

    @property
    def anthropic_api_key(self) -> str | None:
        return os.environ.get("ANTHROPIC_API_KEY")

    @property
    def chatwork_api_token(self) -> str | None:
        return os.environ.get("CHATWORK_API_TOKEN")

    @property
    def chatwork_webhook_token(self) -> str | None:
        return os.environ.get("CHATWORK_WEBHOOK_TOKEN")

    # TaskRising（Supabase）。ボットユーザーで入るための3点。
    # service_role キーは使わない（行レベルの権限制御を素通りするため）
    @property
    def taskrising_api_key(self) -> str | None:
        return os.environ.get("TASKRISING_API_KEY")

    @property
    def taskrising_bot_email(self) -> str | None:
        return os.environ.get("TASKRISING_BOT_EMAIL")

    @property
    def taskrising_bot_password(self) -> str | None:
        return os.environ.get("TASKRISING_BOT_PASSWORD")

    @property
    def taskrising_bot_refresh_token(self) -> str | None:
        """ボットのGoogleアカウントで一度だけ手動ログインして得た更新トークン。

        メール＋パスワードを使わない場合の入り口。使うたびに入れ替わるため、
        以後は状態ファイル側が正となる（環境変数は最初の1回だけ効く）。
        """
        return os.environ.get("TASKRISING_BOT_REFRESH_TOKEN")

    # Box（読み取り用アプリ）。アプリの ID・シークレットと、アプリを作ったアカウントの Enterprise ID
    @property
    def box_client_id(self) -> str | None:
        return _env("BOX_CLIENT_ID")

    @property
    def box_client_secret(self) -> str | None:
        return _env("BOX_CLIENT_SECRET")

    @property
    def box_enterprise_id(self) -> str | None:
        return _env("BOX_ENTERPRISE_ID")


def _env(name: str) -> str | None:
    """環境変数の値。手で貼った値の前後の空白と引用符は外す。"""
    return (os.environ.get(name) or "").strip().strip("\"'").strip() or None


def _deep_merge(base: dict, override: dict) -> None:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
