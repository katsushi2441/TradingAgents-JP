# TradingAgents-JP

日本株について複数の専門担当が独立評価し、強気・弱気の討論とリスク審査を経て、根拠付きの判断を保存するMVPです。

公開版: [https://tajp.exbridge.jp/](https://tajp.exbridge.jp/)

TradingAgents-JP produced by Kurageさん。Kurage AI VTuberの正式キャラクターと、Kurage Stock Brain（ksbrain）の正式アイコンを使用しています。

## 現在できること

- 東証4桁コードから日足価格系列を取得
- 移動平均、20日モメンタム、RSI、年率ボラティリティ、出来高比率を計算
- テクニカル、企業価値、ニュース、日本市場環境の4担当による評価
- 強気・弱気ディベート
- 積極・中立・保守のリスク委員会
- 買い検討、保有、売り検討の判断
- 判断、根拠、不足資料、データ時点をSQLiteへ保存
- Kurage Stock Brainへ証拠を登録し、根拠ID付きの4担当分析を取得

注文執行、証券口座接続、自動売買は実装していません。判断結果は必ず人間が確認する設計です。

## 設計上の位置づけ

TradingAgentsの「専門エージェント、強弱討論、リスク委員会」という公開された構成思想を参考にした、日本市場向けの独自実装です。TradingAgents-CNの`app/`や`frontend/`のコードは使用していません。

既定エンジンは`ksbrain`です。4担当がKurage Stock Brainの証拠優先APIを利用し、引用した証拠IDを結果へ残します。討論、リスク配分、最終ゲートはTradingAgents-JP側の決定的なコードで処理し、AIに注文権限を渡しません。検証用の`rules`と互換用途の`openai-compatible`も残しています。

## 起動

Python 3.10以上が必要です。割り当てポートは、作成時に実測した最若の空きポート`18337`です。

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
set -a; source .env; set +a
.venv/bin/python -m tradingagents_jp
```

ブラウザで `http://127.0.0.1:18337/` を開きます。

## Kurage Stock Brain連携

ksbrainの証拠登録APIと担当別分析APIを使用します。

```dotenv
TRADINGAGENTS_JP_LLM_PROVIDER=ksbrain
TRADINGAGENTS_JP_LLM_BASE_URL=http://127.0.0.1:18338/v1
TRADINGAGENTS_JP_LLM_MODEL=ksbrain-gemma4
TRADINGAGENTS_JP_LLM_API_KEY=ksbrain側のAPIキー
TRADINGAGENTS_JP_LLM_TIMEOUT=600
```

APIトークンはサーバー環境だけで保持し、ブラウザへ返しません。ksbrainはOllamaのGemma 4へ直接接続し、`think: false`を指定します。接続に失敗した場合はルールへ黙って切り替えず、分析全体を明示的なエラーにします。

## API

- `GET /api/health`
- `GET /api/market/{symbol}`
- `POST /api/analyses`
- `GET /api/analyses`
- `GET /api/analyses/{id}`
- `GET /docs`

`TRADINGAGENTS_JP_API_TOKEN`を設定した場合、市場データと分析APIには`X-TAJP-Token`ヘッダーが必要です。`/api/health`は稼働確認用として公開されます。

## 公開構成

公開ブラウザは`tajp.exbridge.jp/api.php`を経由してFastAPIへ接続します。APIトークンとksbrainトークンはブラウザへ渡しません。

- 公開分析は同一IPにつき2分に1回
- 公開全体で1日30回
- サーバー側の共有分析履歴APIは公開しない
- 公開画面の履歴は各ブラウザの`localStorage`へ最大10件保存
- LLM失敗時にルール版へ黙って切り替えない

デプロイ:

```bash
./scripts/deploy.sh
```

市場データを外部で用意する場合は、`POST /api/analyses`の`snapshot`へ時点と出典を含む値を渡せます。リクエスト銘柄とスナップショット銘柄が違う場合は拒否します。

## テスト

```bash
.venv/bin/pytest
```

テストでは外部市場データやLLMを呼び出しません。

## 既知の制約

- Yahoo Financeの非保証エンドポイントを価格系列取得に使うため、本番用途ではJ-Quants等の正式なデータ契約へ交換が必要です。
- 決算、TDnet、EDINET、為替、金利、TOPIXはまだ自動取得しません。
- `rules`の文章評価は限定的な明示キーワードであり、AI分析ではありません。
- バックテスト、ポートフォリオ、ペーパートレード、注文管理は未実装です。
- 売買単位、値幅制限、取引時間などの執行規則は、将来の独立したペーパートレード層で扱います。

## ライセンス

Apache License 2.0。詳細は`LICENSE`と`NOTICE`を参照してください。
