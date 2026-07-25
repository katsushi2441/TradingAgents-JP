#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
set -a
. /home/kojima/work/aixec/.env
set +a

remote="/web/tajp_exbridge_jp"
files=(
  "src/tradingagents_jp/static/index.html:index.html"
  "src/tradingagents_jp/static/style.css:assets/style.css"
  "src/tradingagents_jp/static/app.js:assets/app.js"
  "src/tradingagents_jp/static/kurage-avatar.webp:assets/kurage-avatar.webp"
  "src/tradingagents_jp/static/ksbrain-icon.png:assets/ksbrain-icon.png"
  "src/tradingagents_jp/static/tradingagents-jp-ogp.png:assets/tradingagents-jp-ogp.png"
  "public/api.php:api.php"
  "public/.htaccess:.htaccess"
  "public/robots.txt:robots.txt"
  "public/sitemap.xml:sitemap.xml"
)

if [[ -f public/api_config.php ]]; then
  files+=("public/api_config.php:api_config.php")
fi

for item in "${files[@]}"; do
  local_path="${item%%:*}"
  remote_path="${item#*:}"
  curl --fail --ftp-create-dirs -T "$local_path" \
    "ftp://${FTP_USER}:${FTP_PASS}@${FTP_HOST}${remote}/${remote_path}"
  echo "deployed: ${remote_path}"
done

echo "https://tajp.exbridge.jp/"
