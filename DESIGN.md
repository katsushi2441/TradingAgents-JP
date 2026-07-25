# TradingAgents-JP Design

## Direction

- 日本株の調査画面として、信頼感と読みやすさを優先する。
- White Studio基調。白、淡い青緑、薄い青を使い、暗い金融端末風にはしない。
- 結論より先に証拠の状態が分かることを重視する。

## Palette

- Ink: `#18334b`
- Muted: `#6b8092`
- Primary: `#13a6a6`
- Primary Dark: `#087d83`
- Background: `#f5fbfc`
- Surface: `#ffffff`
- Border: `#dbe8ee`
- Positive: `#14876d`
- Negative: `#e9685d`

## Typography

本文は `Inter, "Noto Sans JP", "Hiragino Kaku Gothic ProN", "Yu Gothic", sans-serif`。
日本語本文の行間は1.7を基本とする。

## Integrity UI

- 使用エンジンを常時表示する。
- ルールベースをAIと表記しない。
- 未取得の資料は「証拠不足」と表示する。
- 注文を送信しないこと、人間の承認が必要なことを明示する。
- 参考価格とデータ時点、データ提供元を表示する。

## Brand Assets

- Kurage AI VTuber: `src/tradingagents_jp/static/kurage-avatar.webp`
- Kurage Stock Brain: `src/tradingagents_jp/static/ksbrain-icon.png`
- OGP: `src/tradingagents_jp/static/tradingagents-jp-ogp.png`（1200×630）
- 公開画面には`TradingAgents-JP produced by Kurageさん`を表示する。
