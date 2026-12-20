# unified-pool：スクリーナー + ノードプール一体型

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 慎重に使用してください。本ツールが選別するのは無料のボランティアノードであり、安定性や純度は保証されず、有料プロキシサービスや自前回線の完全な代替にはなりません。重要なアカウントを本プールに依存しないでください。ノードはいつでも失効する可能性があるため、使用前に更新してください。

📡 Telegram 監視グループ：https://t.me/pool_filter_watch

🌐 状态页 / Status: https://cheneva283-ops.github.io/pool-filter/ —— 更新のたびにブロードキャスト（成功／住宅／データセンター／米国ノード数など）。参加すればプールの状態をリアルタイムで確認できます。

## 初心者向け3ステップ

1. **Python 3.10+ をインストール**：Windows は [python.org](https://www.python.org/downloads/) からダウンロード（*Add python.exe to PATH* にチェック）。Linux は通常標準搭載、なければ `sudo apt install python3`。
2. **ワンクリック実行**：Windows は `windows/` フォルダで `run.bat` をダブルクリック。Linux は `linux/` フォルダで `./run.sh` を実行。コード変更は不要です。
3. **結果を確認**：同じフォルダの `output/` を開く——`mihomo.yaml` を Mihomo/Clash にインポート、`index.html` をダブルクリックでステータスページ、`proxyip.txt` が選別済み ProxyIP です。

パラメータ（国ごとのノード数、並行数など）を変えたい場合は `config.json` の数値を編集するだけです。

## これは何か

1つのリポジトリで「取得 → 実測 → 選別 → 公開」を完結：

| 層 | 内容 |
|---|---|
| 取得 | VPN Gate 公式中継表（OpenVPN 設定を解析、TCP のみ）+ ProxyIP 公開候補（`ProxyIP.US.CMLiussss.net`、`proxyip.leilaomi.cc.cd` の DNS レコードを解決、単一ソース失敗時は自動スキップ） |
| 実測 | 並行 TCP 接続性と遅延の測定 |
| 選別 | ip-api で ASN / hosting / proxy フラグを一括照会し住宅属性を推定。総合スコア = 住宅 40 + 遅延 30 + ソーススコア 20 + セッション 10（米国 +5）。国ごとに上限付きで出力 |
| 公開 | `mihomo.yaml`（OpenVPN 着地グループ 🏠 住宅着地）、`proxyip.txt`、`stats.json`、`index.html` ステータスページ |

## ディレクトリ構成

```
unified/
├── pool.py            # コアコード（唯一のソース、純標準ライブラリ）
├── config.json        # 設定（数値を編集するだけ）
├── windows/           # Windows 版：pool.py コピー + run.bat + 使用说明.txt
├── linux/             # Linux 版：pool.py コピー + run.sh + 使用说明.txt
└── .github/workflows/pool.yml   # 定時更新（時刻は保証されません、下記参照）、gh-pages/unified/ へ公開
```

`windows/` と `linux/` 内の `pool.py` はルートのコアコードのコピーで、フォルダごとコピーして使えるようにしています。
コードを変更する際はルートの `pool.py` を編集し、2つのコピーにも同期してください（3つを一致させること）。

## 両プラットフォームでの実行方法

- **Windows**：Python 3.10+ をインストール（PATH にチェック）→ `windows/run.bat` をダブルクリック → `windows/output/` を確認。
- **Linux**：`cd linux && ./run.sh`（初回、権限がなければ `chmod +x run.sh`）→ `linux/output/` を確認。
- ルートで直接 `python pool.py` / `python3 pool.py` も可能。出力は `output/` へ。
- 環境変数で設定を上書き可能。例：`MAX_PER_COUNTRY=10 python3 pool.py`（Windows は先に `set MAX_PER_COUNTRY=10` してから実行）。

## GitHub Actions 自動更新

`.github/workflows/pool.yml` の cron は3時間ごと（UTC の41分、すなわち北京時間で3時間ごとの :41）に実行され、手動トリガーも可能です。注意：GitHub Actions の schedule は公式に best-effort と明示されており、高負荷時は遅延（実測1〜3時間遅れ）したり、その回が丸ごと破棄されたりします。定時性も毎回の実行も保証されません。更新の即時性が重要な場合は、セルフホストするか外部タイマーで workflow をトリガーしてください。
成果物は `gh-pages` ブランチの `unified/` サブディレクトリへ公開されます（`keep_files: true`）。
同ブランチ下の SSTP プールや ovpn プールのファイルは上書きしません。前提条件：リポジトリの Pages ソースが `gh-pages` ブランチであること。
公開後のステータスページ URL は `https://<ユーザー>.github.io/<リポジトリ>/unified/` の形式です。

## 制限（先に明示）

- **住宅判定は推定**：ASN の帰属と hosting/proxy フラグに基づく判断で、ネイティブ・クリーン・低リスクは保証されません。
- **ノードは失効しやすい**：VPN Gate はボランティア中継で、いつでもオフラインになります。使用前に更新してください。GitHub の定時更新は定時性が保証されないため（上記参照）、プールは想定より古い場合があります。
- **ProxyIP は Cloudflare ホスティング対象にのみ有効**：対象サイトが CF の背後にない場合、ProxyIP 出口は通りません。公開候補の多くはデータセンター帯域であり、住宅推定は参考程度です。
- **VPN Gate のログポリシー**：公式に接続ログを数か月保持します。銀行や重要アカウントなど機密性の高い用途には使わないでください。
- **クライアント要件**：OpenVPN 着地には新しい Mihomo コア（openvpn アウトバウンド対応）が必要で、TCP / IPv4 のみ。Shadowrocket/FlClash はこの着地方式に対応していません。
- 取得または実測がすべて失敗した場合、プログラムは終了コード2で終了し、旧成果物を上書きしません。良いプールを空に流してしまうことを防ぎます。
