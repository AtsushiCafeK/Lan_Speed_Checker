# LAN BENCH

LAN 内の **帯域(iperf3)**・**経路(traceroute)**・**疎通(ping)** を計測する Windows 11 向けデスクトップアプリ。
Flask + [pywebview](https://pywebview.flowrl.com/) でネイティブウィンドウに表示し、PyInstaller で単一 exe に固められます。
UI はアンバー・フォスファー(琥珀色 CRT)風の計測器デザイン。

---

## 主な機能

| タブ | できること |
| --- | --- |
| **計測** | iperf3 で UP / DOWN(`-R`)方向の帯域を円弧ゲージ表示 + `tracert` で経路表示 |
| **Ping** | 登録先へ**連続 ping**。RTT(min/avg/max)・ロス率・応答ログをライブ表示。STOP で経路を自動取得しセッション記録として保存 |
| **一括** | `IP,メモ` を**複数行で一括登録** + 登録済み**全 IP へ指定回数ずつ一括 Ping**(台ごとに OK/NG 判定・記録保存) |
| **履歴** | 帯域計測の履歴を推移グラフ + 一覧で表示 |
| **設定** | ゲージ上限(1G/2.5G/10G…)の変更、登録サーバーの管理、iperf3 検出状況の確認 |

- 帯域計測ができない機器(L2スイッチ / AP / 家庭用ルーター等)でも、**Ping・一括タブで疎通確認**が可能
- 設定・履歴は `%APPDATA%\LANBench\` に保存(exe を `Program Files` 等に置いても動作)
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

- `LANBench.exe`(開発時はリポジトリのルート)と**同じフォルダ**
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

`poetry run python -m lan_speed_checker.gui` で起動します。ウィンドウ上部のタブで切り替えます。

### 計測(帯域 + 経路)

1. 「登録サーバー」から選ぶ、または「ホスト / IP」に直接入力
2. **方向**(UP=アップロード / DOWN=`-R` ダウンロード)・**秒数**を指定
3. **▶ MEASURE** — ゲージに Mbps、下に UP/DOWN 値とホップ数、経路パネルに `tracert` 結果
4. 失敗時はエラーバナー表示(iperf3 未検出・接続不可・経路失敗などを区別)

### Ping(疎通確認)

1. 相手を選択 / 入力、必要なら **間隔(ms)** と **メモ**(例「会議室AP 疎通確認」)を設定
2. **▶ START** — 連続 ping。送信 / 受信 / **ロス%** / min・avg・max・現在 RTT をライブ集計、RTT スパークライン(ロスは赤バー)と応答ログを表示
3. **■ STOP** — 経路(`tracert`)を自動取得し、そのセッションを「記録」に保存

### 一括(まとめて登録 + 全台 Ping)

**一括登録**: テキストエリアに 1 行 1 件で貼り付け → **＋一括登録**

```
192.168.1.1,コアルーター
192.168.1.2 L2スイッチ 1F        # スペース区切りも可
10.0.0.5:5202,計測サーバー        # IP:ポート も可
# 行頭 # と空行は無視
```

**一括 Ping**: **回数/台** と **タイムアウト(ms)** を設定 → **▶ 一括Ping開始**
登録済みの全 IP へ順に ping し、台ごとに 送/受・ロス率・avg RTT・**判定(OK / 一部ロス / NG)** を一覧表示。
完了時にサマリを表示し、「記録に保存」ON なら各台を `ping_results.csv` に保存。**■ 中止**で途中停止できます。

### 履歴 / 設定

- **履歴**: 帯域計測の Mbps 推移グラフと明細一覧
- **設定**: ゲージ上限(Mbps)の変更、登録サーバーの一覧・削除、iperf3 検出状況

---

## 開発(pyenv + Poetry)

```bash
pyenv install 3.12.10      # 既に導入済みなら不要
pyenv local 3.12.10
poetry install
```

### 起動

```bash
poetry run python -m lan_speed_checker.gui        # GUI
```

```bash
# CLI(ヘッドレス)
poetry run python -m lan_speed_checker.cli measure 192.168.1.10 -t 10   # 上り + 経路
poetry run python -m lan_speed_checker.cli measure 192.168.1.10 -R      # 下り
poetry run python -m lan_speed_checker.cli add-server office 192.168.1.10 5201
poetry run python -m lan_speed_checker.cli servers
```

### テスト / Lint

```bash
poetry run pytest                    # subprocess をモックするので実機 iperf3 不要
poetry run ruff check src tests
```

---

## exe のビルド(PyInstaller)

```bash
poetry run pyinstaller build/LANBench.spec
```

`dist/LANBench.exe`(単一 exe)が生成されます。配布時は iperf3 を PATH に通すか、`LANBench.exe` と同じフォルダに `iperf3.exe` を置いてください。

> `gui.py` は相対 import を使うため、PyInstaller のエントリには `build/lanbench_entry.py` を指定しています。spec を使わずワンライナーで試す場合:
> ```bash
> poetry run pyinstaller --onefile --windowed --name LANBench \
>   --add-data "src/lan_speed_checker/static;lan_speed_checker/static" \
>   build/lanbench_entry.py
> ```

---

## 仕様(アーキテクチャ)

- **バックエンド**: Flask アプリを `127.0.0.1` の空きポートで起動(バックグラウンドスレッド)。フロントは同一オリジンの JSON API を叩きます。
- **フロントエンド**: `static/index.html`(HTML/CSS/JS を 1 ファイルに内包)。pywebview のネイティブウィンドウで表示。ウィンドウを閉じると Flask も停止します。
- **計測ロジック**(`probes.py`): iperf3(`-J` JSON 解析)/ `tracert` / `ping` を `subprocess` で実行。全て `CREATE_NO_WINDOW`。`tracert`/`ping` の出力は OEM コードページでデコード(日本語 Windows 対応)。
- **保存**(`storage.py`): データは `%APPDATA%\LANBench\`。環境変数 `LANBENCH_DATA_DIR` で上書き可(テストで使用)。

### API エンドポイント

| メソッド | パス | 用途 |
| --- | --- | --- |
| GET | `/api/state` | 登録サーバー・設定・iperf3 検出状況 |
| POST | `/api/measure` | 帯域(iperf3)+ 経路(tracert) |
| POST | `/api/ping` | 単発 ping(1 回) |
| POST | `/api/ping/batch` | 指定回数 ping の集計(一括タブ) |
| POST | `/api/traceroute` | 経路のみ取得 |
| POST | `/api/ping/save` | ping セッションを記録に保存 |
| GET | `/api/ping/results` | ping 記録の取得 |
| GET | `/api/results` | 帯域計測履歴の取得 |
| POST | `/api/servers` / DELETE | サーバー追加 / 削除 |
| POST | `/api/servers/bulk` | サーバー一括登録 |
| POST | `/api/settings` | ゲージ上限などの保存 |

### データの保存先

| ファイル | 内容 | 場所 |
| --- | --- | --- |
| `servers.json` | 登録サーバー | `%APPDATA%\LANBench\` |
| `results.csv` | 帯域計測の履歴 | `%APPDATA%\LANBench\` |
| `ping_results.csv` | Ping / 一括のセッション記録 | `%APPDATA%\LANBench\` |
| `settings.json` | ゲージ上限など | `%APPDATA%\LANBench\` |

### ディレクトリ構成

```
lan-speed-checker/
├── pyproject.toml / poetry.lock
├── README.md
├── src/lan_speed_checker/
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
    ├── lanbench_entry.py   # PyInstaller エントリ
    └── LANBench.spec       # 再現ビルド用 spec
```

---

## ライセンス

MIT。iperf3 本体は同梱せず、利用者が別途取得してください(上記「iperf3 のセットアップ」参照)。
