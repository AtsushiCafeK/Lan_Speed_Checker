# NetSonde

LAN 内の **帯域(iperf3)**・**経路(traceroute)**・**疎通(ping)** を計測する Windows 11 向けデスクトップアプリ。
Flask + [pywebview](https://pywebview.flowrl.com/) でネイティブウィンドウに表示し、PyInstaller で単一 exe に固められます。
UI はアンバー・フォスファー(琥珀色 CRT)風の計測器デザイン(スキン切替で明るいライト等にも変更可)。

## スクリーンショット

| 計測タブ(アンバー既定) | Ping タブ(ライトスキン) |
| --- | --- |
| ![計測タブ](docs/screenshot-measure.png) | ![Pingタブ・ライトスキン](docs/screenshot-ping-light.png) |

---

## 主な機能

| タブ | できること |
| --- | --- |
| **計測** | iperf3 で UP / DOWN(`-R`)/ 両方の帯域を円弧ゲージ表示(速度計測専用)。**実行時間を秒/分で指定**(5分・10分などの長時間計測)、**開始時刻の予約実行**、同タブ内に**推移グラフ + 計測履歴 + TXTエクスポート** |
| **Ping** | **単一**の連続 ping(RTT・ロス率・応答ログをライブ表示、STOP で経路も記録)＋**全登録先への一括 Ping**(台ごとに OK/NG 判定)。**開始時刻の予約実行**、**疎通比較用TXT**(最新1回分の到達可否のみ)で NW 変更前後の疎通差分を確認 |
| **経路** | `tracert` を独立実行。**単一IP**と**全登録先への一括実行**(並列)、到達/未到達判定、記録・**TXTエクスポート**。最大ホップ数を指定可。**ルート比較用TXT**(時刻・応答時間を除いた hop→IP のみ)で NW 変更前後の経路差分を確認 |
| **一括登録** | `IP,メモ` を**複数行でまとめて登録**(`IP:ポート` も可)。登録先への一括 Ping は Ping タブ、一括 tracert は経路タブから実行 |
| **設定** | ゲージ上限(1G/2.5G/10G…)の変更、**スキン切替**(アンバー / ライト / グリーン)、登録サーバーの管理、iperf3 検出状況の確認 |

- 帯域計測ができない機器(L2スイッチ / AP / 家庭用ルーター等)でも、**Ping・一括タブで疎通確認**が可能
- 設定・履歴は `%APPDATA%\NetSonde\` に保存(exe を `Program Files` 等に置いても動作)
- `subprocess` 実行時にコンソール窓を出さない(`CREATE_NO_WINDOW`)

---

## 動作要件

- **Windows 11 専用**(クロスプラットフォーム対応は行いません)
- **WebView2 ランタイム** — Windows 11 標準搭載。pywebview がこれを利用します
- **iperf3**(帯域計測を使う場合のみ)— 下記「iperf3 のセットアップ」を参照
- 開発する場合: **Python 3.12**(pyenv)+ **Poetry**

> Ping / 一括 / 経路表示は iperf3 なしで動作します。iperf3 が必要なのは「計測」タブの帯域計測だけです。

---

## iperf3 のセットアップ(Chocolatey 推奨)

ライセンスの都合で iperf3 本体はアプリに**同梱していません**。Windows では [Chocolatey](https://chocolatey.org/) で入れるのが最も簡単です。

### 1. Chocolatey を導入(未導入の場合)

**管理者権限の PowerShell** で、[公式手順](https://chocolatey.org/install)のインストールコマンドを実行します。導入済みなら不要です。

### 2. iperf3 をインストール

**管理者権限の PowerShell** で:

```powershell
choco install iperf3 -y
```

更新するときは:

```powershell
choco upgrade iperf3 -y
```

### 3. 確認

新しいターミナルを開いて:

```powershell
where iperf3
iperf3 --version
```

`C:\ProgramData\chocolatey\bin\iperf3.exe` が表示されれば PATH が通っています。
この状態でアプリを起動すると、画面右上が「**iperf3 OK**」になり、設定タブに検出パスが表示されます。

### 手動で入れる場合(Chocolatey を使わない代替)

<https://iperf.fr/iperf-download.php> の Windows 版 zip を取得し、`iperf3.exe` を次のいずれかに置きます:

- `NetSonde.exe`(開発時はリポジトリのルート)と**同じフォルダ**
- `PATH` の通ったフォルダ

> ⚠️ iperf.fr の zip には `iperf3.exe` と **`cygwin1.dll`** が入っています。**必ず 2 つセットで同じフォルダ**に置いてください(dll が無いと起動しません)。Chocolatey 版はこの依存を自動で解決するため不要です。

### 帯域計測に必要なもの(両端構成)

iperf3 は「クライアント ↔ サーバー」の 2 台構成です。**計測したい相手側**でサーバーを起動しておきます:

```powershell
iperf3 -s
```

その後、このアプリ(クライアント側)から相手の IP を指定して計測します。
※ 相手が L2スイッチ / AP / 家庭用ルーター等で iperf3 を動かせない場合、帯域計測はできません(Ping・経路は可能)。

---

## 使い方

`poetry run python -m netsonde.gui` で起動します。ウィンドウ上部のタブで切り替えます。

### 計測(帯域・速度専用)

経路(tracert)はこのタブでは行いません(経路タブへ)。

1. 「登録サーバー」から選ぶ、または「ホスト / IP」に直接入力
2. **方向**(**UP**=上り / **DOWN**=下り `-R` / **両方**)・**実行時間**を指定。実行時間は単位を **秒 / 分** で切り替えられ、**5分・10分**などの長時間計測も可能(内部で iperf3 `-t` の秒数に換算)。
   iperf3 の1回のテストは片方向のみを測るため、**両方**は上り・下りを **2回に分けて計測**します(所要時間は約2倍)。結果パネルの「上り Upload / 下り Download」は実測した方向のみ数値表示、未計測の方向は「—」
3. **▶ MEASURE** — 計測中はゲージの針・数字が**毎秒リアルタイム更新**(iperf3 `--json-stream` を利用)。完了で確定値を表示
4. **開始予約**: 「開始予約 (時刻)」に時刻を入れて **予約** → 指定時刻に自動で計測開始(カウントダウン表示、**予約取消**で解除。アプリは開いたままにしておく)
5. **履歴**: 同じタブ下部に **帯域の推移グラフ + 計測履歴の一覧**を表示。「TXTエクスポート」で保存、「フォルダを開く」で出力先へ
6. 失敗時はエラーバナー表示(iperf3 未検出・接続不可などを区別)

### Ping(疎通確認)

1. 相手を選択 / 入力、必要なら **間隔(ms)** と **メモ**(例「会議室AP 疎通確認」)を設定
2. **▶ START** — 連続 ping。送信 / 受信 / **ロス%** / min・avg・max・現在 RTT をライブ集計、RTT スパークライン(ロスは赤バー)と応答ログを表示
3. **■ STOP** — セッションを「記録」に保存。**「tracert も実行」に☑**を入れておくと、STOP 時に経路も取得して記録に含め、**TXTエクスポートにも経路ログが出力**されます(未チェックなら tracert は実行しません)
4. **開始予約**: 時刻を指定して **予約** すると、その時刻に自動で連続 ping を START
5. **一括Ping(登録先すべてへ)**: **回数/台** と **タイムアウト(ms)** を設定 → **▶ 一括Ping開始**。登録済みの全 IP へ順に ping し、台ごとに 送/受・ロス率・avg RTT・**判定(OK / 一部ロス / NG)** を一覧表示。「記録に保存」ON で各台を `ping_results.csv` に保存、**■ 中止**で途中停止
6. **疎通比較用TXT(NW変更の前後確認)**: 記録セクションの「疎通比較用TXT」で、登録先ごとに**最新1回分の到達可否(到達/未到達)だけ**を出力(応答時間・実行時刻・損失数などの変動値は除外)。経路の「ルート比較用TXT」と同じ発想で、**変更前後の2ファイルを diff すれば差分＝疎通状態の変化**。手順:「一括Ping開始」→「疎通比較用TXT」で before → NW 変更 → 同手順で after → diff
7. 通常の全項目出力は「TXTエクスポート」、保存先は「フォルダを開く」から(記録セクション右上)

### 経路(tracert)

Ping とは独立した経路計測タブです。

- **単一実行**: ホストを選択/入力 → **▶ 実行** で経路(ホップ一覧)を表示。「記録に保存」☑ならメモ付きで記録
- **一括実行**: **▶ 全登録先へ実行** で登録済み全 IP へ tracert を**並列**実行。台ごとに ホップ数・**到達/未到達**を一覧表示(IP 宛は「その IP がホップに現れたか」で到達判定)
- **最大ホップ**: 既定 30。**未到達ホストは tracert が最大ホップまで試すため時間がかかる**ので、LAN 中心なら 10〜15 に下げると高速
- **記録 / TXTエクスポート**: セッションを `trace_results.csv` に保存し、経路ログ付きで TXT 出力
- **ルート比較用TXT(NW変更の前後確認)**: 登録先すべての**最新経路を1ファイルにマージ**し、**実行時刻・応答時間(変動値)を除いて `hop→IP` だけ**を出力。内容は決定的なので、変更前後で保存した2ファイルを `fc` / WinMerge 等で **diff すれば差分＝経路の変化**。手順:「全登録先へ実行」→「ルート比較用TXT」で before を保存 → NW 変更 → 同じ手順で after → 2つを diff

### 一括登録

計測先をまとめて登録するタブです。テキストエリアに 1 行 1 件で貼り付け → **＋一括登録**:

```
192.168.1.1,コアルーター
192.168.1.2 L2スイッチ 1F        # スペース区切りも可
10.0.0.5:5202,計測サーバー        # IP:ポート も可
# 行頭 # と空行は無視
```

登録先への**一括 Ping は Ping タブ**、**一括 tracert は経路タブ**から実行します(登録内容は各タブで共有)。

### 設定

- **設定**: ゲージ上限(Mbps)の変更、**スキン(見た目)切替**、登録サーバーの一覧・削除、iperf3 検出状況
- **スキン**: 「アンバー(既定・CRT風)/ ライト(明るいクリーム)/ グリーン(蛍光管風)」から選択。選ぶと即時に切り替わり自動保存(`settings.json`)
- 帯域計測の履歴は **計測タブ**、Ping / 経路 の記録は各タブ内で確認・エクスポートします

> エクスポートした `.txt` は **`ドキュメント\NetSonde\exports\`**(`%USERPROFILE%\Documents\NetSonde\exports`)に保存されます(「フォルダを開く」ボタンで一発表示)。UTF-8(BOM 付き)+ CRLF なので、メモ帳でそのまま開けます。

---

## 開発(pyenv + Poetry)

```bash
pyenv install 3.12.10      # 既に導入済みなら不要
pyenv local 3.12.10
poetry install
```

### 起動

```bash
poetry run python -m netsonde.gui        # GUI
```

```bash
# CLI(ヘッドレス)
poetry run python -m netsonde.cli measure 192.168.1.10 -t 10   # 上り + 経路
poetry run python -m netsonde.cli measure 192.168.1.10 -R      # 下り
poetry run python -m netsonde.cli add-server office 192.168.1.10 5201
poetry run python -m netsonde.cli servers
```

### テスト / Lint

```bash
poetry run pytest                    # subprocess をモックするので実機 iperf3 不要
poetry run ruff check src tests
```

---

## exe のビルド(PyInstaller)

```bash
poetry run pyinstaller build/NetSonde.spec
```

`dist/NetSonde.exe`(単一 exe)が生成されます。配布時は iperf3 を PATH に通すか、`NetSonde.exe` と同じフォルダに `iperf3.exe` を置いてください。

> `gui.py` は相対 import を使うため、PyInstaller のエントリには `build/netsonde_entry.py` を指定しています。spec を使わずワンライナーで試す場合:
> ```bash
> poetry run pyinstaller --onefile --windowed --name NetSonde \
>   --add-data "src/netsonde/static;netsonde/static" \
>   build/netsonde_entry.py
> ```

---

## 仕様(アーキテクチャ)

- **バックエンド**: Flask アプリを `127.0.0.1` の空きポートで起動(バックグラウンドスレッド)。フロントは同一オリジンの JSON API を叩きます。
- **フロントエンド**: `static/index.html`(HTML/CSS/JS を 1 ファイルに内包)。pywebview のネイティブウィンドウで表示。ウィンドウを閉じると Flask も停止します。
- **計測ロジック**(`probes.py`): iperf3(`--json-stream` で毎秒の区間値を逐次取得、`-J` 一括版も保持)/ `tracert` / `ping` を `subprocess` で実行。全て `CREATE_NO_WINDOW`。`tracert`/`ping` の出力は OEM コードページでデコード(日本語 Windows 対応)。
- **ライブ計測**: `/api/measure/start` がバックグラウンドスレッドで iperf3 を回し、フロントは `/api/measure/progress` をポーリングしてゲージを毎秒更新。
- **保存**(`storage.py`): データは `%APPDATA%\NetSonde\`。環境変数 `NETSONDE_DATA_DIR` で上書き可(テストで使用)。

### API エンドポイント

| メソッド | パス | 用途 |
| --- | --- | --- |
| GET | `/api/state` | 登録サーバー・設定・iperf3 検出状況 |
| POST | `/api/measure/start` | 計測を開始(バックグラウンド実行) |
| GET | `/api/measure/progress` | 計測の進捗・区間値・最終結果(ポーリング) |
| POST | `/api/measure` | 帯域(iperf3)+ 経路(tracert)。ブロッキング版(CLI/後方互換) |
| POST | `/api/ping` | 単発 ping(1 回) |
| POST | `/api/ping/batch` | 指定回数 ping の集計(一括タブ) |
| POST | `/api/traceroute` | 経路のみ取得(`max_hops` 指定可) |
| POST | `/api/trace/save` / GET `/api/trace/results` | 経路セッションの保存 / 取得 |
| POST | `/api/export/trace` | 経路記録を TXT に書き出し |
| POST | `/api/export/routes` | ルート比較用 TXT(hop→IP のみ・変動値除外)を書き出し |
| POST | `/api/ping/save` | ping セッションを記録に保存 |
| GET | `/api/ping/results` | ping 記録の取得 |
| GET | `/api/results` | 帯域計測履歴の取得 |
| POST | `/api/export/history` / `/api/export/ping` | 履歴 / 記録を TXT に書き出し |
| POST | `/api/export/ping-compare` | 疎通比較用 TXT(到達可否のみ・変動値除外)を書き出し |
| POST | `/api/export/reveal` | エクスポートフォルダを開く |
| POST | `/api/servers` / DELETE | サーバー追加 / 削除 |
| POST | `/api/servers/bulk` | サーバー一括登録 |
| POST | `/api/settings` | ゲージ上限などの保存 |

### データの保存先

| ファイル | 内容 | 場所 |
| --- | --- | --- |
| `servers.json` | 登録サーバー | `%APPDATA%\NetSonde\` |
| `results.csv` | 帯域計測の履歴 | `%APPDATA%\NetSonde\` |
| `ping_results.csv` | Ping / 一括のセッション記録 | `%APPDATA%\NetSonde\` |
| `trace_results.csv` | 経路(tracert)のセッション記録 | `%APPDATA%\NetSonde\` |
| `settings.json` | ゲージ上限など | `%APPDATA%\NetSonde\` |
| `exports\*.txt` | TXT エクスポート出力 | `ドキュメント\NetSonde\exports\`(`%USERPROFILE%\Documents\NetSonde\exports`) |

### ディレクトリ構成

```
netsonde/
├── pyproject.toml / poetry.lock
├── README.md
├── src/netsonde/
│   ├── gui.py          # Flask ルーティング + pywebview 起動
│   ├── cli.py          # CLI 版
│   ├── probes.py       # iperf3 / tracert / ping・find_exe
│   ├── storage.py      # servers / results / ping_results / settings
│   └── static/
│       └── index.html  # アンバー・フォスファー風 UI(HTML/CSS/JS)
├── tests/
│   ├── test_probes.py
│   └── test_storage.py
└── build/
    ├── netsonde_entry.py   # PyInstaller エントリ
    └── NetSonde.spec       # 再現ビルド用 spec
```

---

## ライセンス

MIT。iperf3 本体は同梱せず、利用者が別途取得してください(上記「iperf3 のセットアップ」参照)。
