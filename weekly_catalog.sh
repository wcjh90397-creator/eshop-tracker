#!/bin/zsh
# 每週由 Mac 的 launchd 執行：更新遊戲目錄並上傳 GitHub
set -e
export PATH=/opt/homebrew/bin:/usr/bin:/bin
cd "${0:A:h}"
echo "== $(date '+%F %T') 開始"
# 剛喚醒時網路可能還沒連上
for i in {1..10}; do git ls-remote origin >/dev/null 2>&1 && break; sleep 30; done
git pull -q --rebase
python3 update.py --catalog
git add data/catalog.json data/details.json
git commit -q -m "更新遊戲目錄 $(date +%F)" -- data/catalog.json data/details.json
git push -q || { git pull -q --rebase && git push -q; }
echo "== $(date '+%F %T') 完成"
