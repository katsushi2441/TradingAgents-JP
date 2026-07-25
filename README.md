# TradingAgents-JP

日本株について複数の専門担当が独立評価し、強気・弱気の討論とリスク審査を経て、根拠付きの判断を保存するMVPです。

公開版: [https://tajp.exbridge.jp/](https://tajp.exbridge.jp/)

TradingAgents-JP produced by Kurageさん。Kurage AI VTuberの正式キャラクターと、kcbrainの正式アイコンを使用しています。

## 現在できること

- 東証4桁コードから日足価格系列を取得
- 移動平均、20日モメンタム、RSI、年率ボラティリティ、出来高比率を計算
- テクニカル、企業価値、ニュース、日本市場環境の4担当による評価
- 強気・弱気ディベート
- 積極・中立・保守のリスク委員会
- 買い検討、保有、売り検討の判断
- 判断、根拠、不足資料、データ時点をSQLiteへ保存
- kcbrainを含むOpenAI互換Chat Completions APIへの切り替え

注文執行、証券口座接続、自動売買は実装していません。判断結果は必ず人間が確認する設計です。

## 設計上の位置づけ

TradingAgentsの「専門エージェント、強弱討論、リスク委員会」という公開された構成思想を参考にした、日本市場向けの独自実装です。TradingAgents-CNの`app/`や`frontend/`のコードは使用していません。

このMVPの既定エンジンは、動作確認可能な`rules`です。画面にも「ルールMVP」と表示され、AIとは表示しません。`openai-compatible`へ変更すると、4担当がそれぞれ独立してLLMを呼び出します。討論、リスク配分、最終ゲートは決定的なコードで処理し、LLMに注文権限を渡しません。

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

## kcbrain連携

kcbrainの`POST /v1/chat/completions`を使用します。

```dotenv
TRADINGAGENTS_JP_LLM_PROVIDER=openai-compatible
TRADINGAGENTS_JP_LLM_BASE_URL=http://127.0.0.1:18328/v1
TRADINGAGENTS_JP_LLM_MODEL=kcbrain-gemma4
TRADINGAGENTS_JP_LLM_API_KEY=kcbrain側と同じトークン
TRADINGAGENTS_JP_LLM_TIMEOUT=600
```

APIトークンはサーバー環境だけで保持し、ブラウザへ返しません。kcbrainのGemma 4に対する`think: false`はkcbrain側が担当します。LLM接続に失敗した場合はルールへ黙って切り替えず、分析全体を明示的なエラーにします。

## API

- `GET /api/health`
- `GET /api/market/{symbol}`
- `POST /api/analyses`
- `GET /api/analyses`
- `GET /api/analyses/{id}`
- `GET /docs`

`TRADINGAGENTS_JP_API_TOKEN`を設定した場合、市場データと分析APIには`X-TAJP-Token`ヘッダーが必要です。`/api/health`は稼働確認用として公開されます。

## 公開構成

公開ブラウザは`tajp.exbridge.jp/api.php`を経由してFastAPIへ接続します。APIトークンとkcbrainトークンはブラウザへ渡しません。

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
