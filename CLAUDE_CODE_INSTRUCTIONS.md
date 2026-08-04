# LAN BENCH — Claude Code 作業指示書

## 概要
LAN内の帯域(iperf3)と経路(traceroute)を計測するWindows 11向けデスクトップアプリ。
Flask + pywebviewでネイティブウィンドウ表示、将来的にPyInstallerで単一exe化する。

- `lan_speedtest.py` … CLI版(先行プロトタイプ、参考実装)
- `lan_speedtest_gui.py` … GUI版(本命。今後はこちらをベースに開発を続ける)

両ファイルは `/mnt/user-data/uploads/` に置くので、まずそれをプロジェクトルートに配置し直すこと。

---

## 1. 環境構築 (pyenv + poetry)

```bash
# Pythonバージョン固定 (3.11系を想定)
pyenv install 3.11.9
pyenv local 3.11.9

# poetryプロジェクト初期化
poetry init --name lan-bench --python "^3.11" -n
poetry env use $(pyenv which python)
```

`pyproject.toml` に以下を追加(またはpoetry add で同等の状態にする):

```toml
[tool.poetry.dependencies]
python = "^3.11"
flask = "^3.1"
pywebview = "^5.3"

[tool.poetry.group.dev.dependencies]
pyinstaller = "^6.10"
pytest = "^8.0"
ruff = "^0.6"
```

```bash
poetry install
poetry run python lan_speedtest_gui.py   # 動作確認
```

`.python-version` (pyenv local が生成) と `pyproject.toml` / `poetry.lock` はリポジトリにコミットする。

---

## 2. ディレクトリ構成(推奨)

```
lan-bench/
├── .python-version
├── pyproject.toml
├── poetry.lock
├── README.md
├── src/
│   └── lan_bench/
│       ├── __init__.py
│       ├── gui.py          # 現lan_speedtest_gui.py。Flask定義・HTML文字列・pywebview起動
│       ├── cli.py           # 現lan_speedtest.py
│       ├── probes.py        # run_iperf / run_traceroute / find_exe など計測ロジックを分離
│       └── storage.py       # servers.json / results.csv の読み書き
├── static/                  # 可能ならHTML/CSS/JSを埋め込み文字列から外出しし、
│   └── index.html           # Jinja2テンプレート or 静的ファイル化する(保守性向上のため任意)
├── tests/
│   └── test_probes.py
└── build/
    └── LANBench.spec        # PyInstaller spec (後述)
```

現状 `lan_speedtest_gui.py` はHTML/CSS/JSを1ファイルに文字列埋め込みしている。
配布のしやすさは保てるが、今後UIを触るなら `probes.py`(iperf3/traceroute呼び出し)と
`gui.py`(Flaskルーティング・pywebview起動)だけは分離しておくと保守しやすい。
HTMLを外出しする場合はPyInstallerの `--add-data` 対応も忘れないこと(下記参照)。

---

## 3. 今回やってほしいこと(優先順)

### 3-1. リファクタリング
- [ ] `lan_speedtest_gui.py` を `src/lan_bench/` 配下に上記構成で分割
- [ ] `probes.py` の関数(`run_iperf`, `run_traceroute`, `find_exe`)に単体テストを追加(`tests/test_probes.py`)。
      実機のiperf3が無い環境でも通るよう、`subprocess.run` をモックすること
- [ ] `servers.json` / `results.csv` の保存先を `BASE_DIR` からユーザーの `%APPDATA%\LANBench\` 相当に変更(exe化後、Program Filesなど書き込み不可な場所に置かれる事故を防ぐため)

### 3-2. PyInstaller対応
- [ ] `poetry run pyinstaller --onefile --windowed --name LANBench src/lan_bench/gui.py` で単一exeが生成できることを確認
- [ ] HTMLを外出しした場合は `--add-data "static;static"` を追加し、`gui.py` 側で
      `sys._MEIPASS`(exe実行時の一時展開先)を考慮したパス解決に対応すること
- [ ] `iperf3.exe` は配布物に同梱しない方針(ライセンス上、別配布が無難)。
      README起動時チェックで「iperf3.exeがexeと同じフォルダにもPATHにも無い場合」に
      GUI上で分かりやすくエラー表示するようにする(現状は計測結果が黙ってNGになるだけなので改善対象)
- [ ] `build/LANBench.spec` をコミットし、`poetry run pyinstaller build/LANBench.spec` で
      再現ビルドできるようにする

### 3-3. 動作の改善(余裕があれば)
- [ ] traceroute/iperf3が両方失敗したときのエラーメッセージをGUIに表示(現状は`--`のまま無反応に見える)
- [ ] ゲージ上限(`MAX_MBPS = 1000`)を設定画面から変更できるようにする(1Gbps環境以外にも対応)
- [ ] 計測履歴(`results.csv`)をGUI内でグラフ表示するタブを追加

---

## 4. 制約・注意事項

- **Windows 11専用**を前提にしてよい(クロスプラットフォーム対応は不要)
- `subprocess` 呼び出し時の `creationflags=CREATE_NO_WINDOW` は維持すること(コンソール窓のチラつき防止)
- pywebviewはWindows上でWebView2ランタイム(Win11には標準搭載)に依存する。前提として明記するのみでよい
- iperf3.exeはユーザー自身に `https://iperf.fr/iperf-download.php` から取得してもらう前提(同梱しない)
- 既存のCSS/JS(アンバー・フォスファー風の計測器デザイン)のトンマナは維持すること。大幅な作り直しはしない

---

## 5. 完了の目安

1. `poetry install && poetry run python -m lan_bench.gui` でGUIが起動する
2. `poetry run pytest` が通る
3. `poetry run pyinstaller build/LANBench.spec` で `dist/LANBench.exe` が生成され、
   同フォルダに `iperf3.exe` を置いた状態で実測・経路表示まで一通り動く
