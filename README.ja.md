# pool-filter：スクリーナー + ノードプール一体型

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 慎重に使用してください。本ツールが選別するのは無料のボランティアノードであり、安定性や純度は保証されず、有料プロキシサービスや自前回線の完全な代替にはなりません。重要なアカウントを本プールに依存しないでください。ノードはいつでも失効する可能性があるため、使用前に更新してください。

📡 Telegram 監視グループ：https://t.me/pool_filter_watch —— 更新のたびに自動ブロードキャスト（成功／住宅／データセンター／米国ノード数など）。参加すればプールの状態をリアルタイムで確認できます。

🌐 ステータスページ：https://cheneva283-ops.github.io/pool-filter/ —— 現在のプール状態、国別分布、住宅ノード一覧をブラウザで確認できます。

## 初心者向け：2つの方法から選択

> [!IMPORTANT]
> 注意：`nodes.txt` はノード行の原材料であり、プロキシクライアントに直接追加できる購読ではありません。まず自分の購読集約／変換（例：edgetunnel のカスタム購読）を通してクライアント用購読を生成する必要があります。`nodes.txt` を Shadowrocket などのクライアントに直接追加しても使えません。

### 方法1：自前で構築（推奨、自動更新）

1. **本リポジトリを Fork** して自分の GitHub アカウントにコピーします。
2. **Actions を有効化**：自分のリポジトリの Actions ページで workflow を有効化し、`SSTP Pool` を手動で1回 Run します（初回実行で `gh-pages` ブランチが生成されます）。
3. **Pages を有効化**：Settings → Pages で、ソースに `gh-pages` ブランチのルートを選択します。その後、あなたのステータスページは `https://<ユーザー>.github.io/pool-filter/`、ノード原材料は同ディレクトリの `nodes.txt` になります——それを自分の集約／変換ツールに入れて購読を生成し、クライアントに追加して「住宅」ノードを優先してください。以後は約3時間ごとに自動更新されます（GitHub の定時実行は遅延する場合があります、下記参照）。

### 方法2：Release zip をダウンロードしてローカル実行

Windows ユーザーは [Releases](https://github.com/cheneva283-ops/pool-filter/releases) から `pool-filter-windows.zip` をダウンロードし、解凍して `pool-filter.exe` をダブルクリックするだけです。**Python やランタイムのインストールは不要**です。exe は 64 ビット版で Windows 10/11 64 ビット用です。Windows 7 と 32 ビットシステムには対応していません。Linux には UI 版があります：`pool-filter-linux-ui.tar.gz` をダウンロードして解凍し、`./pool-filter` を実行してください（64 ビット x86_64、グラフィカルデスクトップ必須、Ubuntu 22.04+ など；必要なら `chmod +x pool-filter`）。Linux ターミナル版も引き続き利用できます：`node-pool-linux.zip` をダウンロードし、Python 3.10+ で `./run.sh` を実行、結果は `output/` です。

パラメータ（国ごとのノード数、並行数など）を変えたい場合は `config.json` の数値を編集するだけです。

## これは何か

1つのリポジトリで「取得 → 実測 → 選別 → 公開」を完結：

| 部分 | 内容 |
|---|---|
| SSTP メインプール `sstp/sstp_pool.py` | VPN Gate 候補を取得し、チェッカーで実測（接続性／遅延／出口）、二次再テスト + ip-api 住宅再確認を行い、`nodes.txt` / `data.json` を出力 |
| 一体型スクリーナー `pool.py` | VPN Gate OpenVPN（TCP）+ ProxyIP 公開候補、TCP 実測 + ip-api 住宅推定、`mihomo.yaml`、`proxyip.txt`、`stats.json`、ローカル `index.html` を出力 |
| OpenVPN プール `ovpn/ovpn_pool.py` | OpenVPN 住宅プール選別コード（リポジトリに同梱。現在の定時 workflow では実行されていません） |
| Telegram ブロードキャスト `sstp/tg_notify.py` | 更新ごとに詳細ログを監視グループへ送信（自前の Secrets が必要、下記参照） |

## ディレクトリ構成

```
pool-filter/
├── pool.py            # 一体型スクリーナー本体（純標準ライブラリ、Windows/Linux）
├── config.json        # 設定（数値を編集するだけ）
├── LICENSE            # MIT
├── README.md / README.en.md / README.ja.md / README.ko.md / README.ru.md
├── sstp/
│   ├── sstp_pool.py   # SSTP メインプール選別（定時実行）
│   ├── tg_notify.py   # Telegram ブロードキャスト
│   └── README.md
├── ovpn/
│   └── ovpn_pool.py   # OpenVPN 住宅プール選別コード
└── .github/workflows/sstp-pool.yml   # 定時更新し gh-pages ルートへ公開
```

注意：27.1.2 の Windows zip には `pool-filter.exe` だけが入っています（単一ファイル、ランタイム不要）。リポジトリ内の `exe/` がそのソースとパッケージ設定です。

## 両プラットフォームでの実行方法

- **Windows（exe、推奨）**：Release の `pool-filter-windows.zip` をダウンロードして解凍 → `pool-filter.exe` をダブルクリック。Python/ランタイム不要。Windows 10/11 64 ビット用で、Windows 7 と 32 ビットには対応していません。
- **Linux UI 版**：`pool-filter-linux-ui.tar.gz` → 解凍 → `./pool-filter`（x86_64 グラフィカルデスクトップ）。
- **Linux ターミナル版**：`node-pool-linux.zip` → Python 3.10+ → `./run.sh` → `output/`。
- リポジトリをクローンしてルートで直接 `python pool.py` / `python3 pool.py` も可能。出力は `output/` へ。
- 環境変数で設定を上書き可能。例：`MAX_PER_COUNTRY=10 python3 pool.py`（Windows は先に `set MAX_PER_COUNTRY=10` してから実行）。

## GitHub Actions 自動更新

`.github/workflows/sstp-pool.yml` が SSTP メインプール選別を定時実行します。cron は UTC `17 */3 * * *`、`47 */3 * * *`、`7 1/3 * * *` の3つのずらしスロット（約3時間に1回）で、手動トリガーも可能です。プールが2時間未満の新しさの場合、定時実行は自動でスキップされ、無駄な再実行を避けます。注意：GitHub Actions の schedule は公式に best-effort と明示されており、高負荷時は遅延（実測1〜3時間遅れ）したり、その回が丸ごと破棄されたりします。定時性も毎回の実行も保証されません。更新の即時性が重要な場合は、セルフホストするか外部タイマーで workflow をトリガーしてください。

成果物は `gh-pages` ブランチのルートへ公開されます（`keep_files: true`）：`nodes.txt`（ノード行の原材料、集約／変換用でクライアント購読ではありません）、`data.json`（データ）、`index.html`（ステータスページ）。前提条件：リポジトリの Pages ソースが `gh-pages` ブランチであること。自分の fork では `<ユーザー>` を自分のユーザー名に置き換えてください：`https://<ユーザー>.github.io/pool-filter/nodes.txt`。それを自分の集約／変換ツールに入れて購読を生成し、クライアントに直接追加しないでください。

任意の Telegram ブロードキャスト：リポジトリ Settings → Secrets に `TG_BOT_TOKEN` と `TG_CHAT_ID` を自分で保存すれば（誰にも送らないこと）、更新ごとに自動でグループへ通知されます。

## 制限（先に明示）

- **住宅判定は推定**：ASN の帰属と hosting/proxy フラグに基づく判断で、ネイティブ・クリーン・低リスクは保証されません。
- **ノードは失効しやすい**：VPN Gate はボランティア中継で、いつでもオフラインになります。使用前に更新してください。GitHub の定時更新は定時性が保証されないため（上記参照）、プールは想定より古い場合があり、米国ノードは特に少なく 0 の場合もあります。
- **ProxyIP は Cloudflare ホスティング対象にのみ有効**：対象サイトが CF の背後にない場合、ProxyIP 出口は通りません。公開候補の多くはデータセンター帯域であり、住宅推定は参考程度です。
- **VPN Gate のログポリシー**：公式に接続ログを数か月保持します。銀行や重要アカウントなど機密性の高い用途には使わないでください。
- **クライアント要件**：OpenVPN 着地には新しい Mihomo コア（openvpn アウトバウンド対応）が必要で、TCP / IPv4 のみ。Shadowrocket/FlClash はこの着地方式に対応していません。
- 取得または実測がすべて失敗した場合、プログラムは終了コード2で終了し、旧成果物を上書きしません。良いプールを空に流してしまうことを防ぎます。

> [!IMPORTANT]
> 本プログラムはオープンソースで、ウイルスやバックドアはありません。ウイルス対策ソフトやSmartScreenが警告する場合は、未署名の新しいプログラムに対する通常の誤検知です。無視して実行してください。不安な場合はSHA256を確認するか、ソースからビルドしてください。
