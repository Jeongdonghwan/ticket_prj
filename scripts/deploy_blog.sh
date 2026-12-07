#!/usr/bin/env bash
# 사용법: bash scripts/deploy_blog.sh   — content/webblog → out_blog 생성·점검 → deploy-blog 브랜치 force push (NO_PUSH=1 이면 생성·점검만, BUILD_DATE=YYYY-MM-DD 로 날짜 지정)
# 서버(211.45.175.195) 갱신: cd /var/www/ticket_blog && git fetch -q --depth 1 origin deploy-blog && git reset -q --hard origin/deploy-blog
set -euo pipefail
BLOG=${BLOG_URL:-https://blog.xn--b02b03nv4dg7o.com}
cd "$(dirname "$0")/.."
BLOG_URL=$BLOG ${PYTHON:-python} -I scripts/build_webblog.py
grep -q "<loc>$BLOG/blog/" out_blog/sitemap.xml || { echo "sitemap에 블로그 주소가 없음"; exit 1; }
grep -q "Sitemap: $BLOG/sitemap.xml" out_blog/robots.txt || { echo "robots.txt 에 Sitemap 줄이 없음"; exit 1; }
grep -q 'data-webblog-home' out_blog/index.html || { echo "블로그 홈이 없음"; exit 1; }
[ "${NO_PUSH:-}" = 1 ] && { echo "NO_PUSH=1 — 올리지 않음"; exit 0; }
REMOTE=$(git remote get-url origin)
cd out_blog
git init -q -b deploy-blog && git add -A
git -c user.name="$(git -C .. config user.name)" -c user.email="$(git -C .. config user.email)" commit -q -m "deploy-blog: $(date +%F)"
git push -q -f "$REMOTE" deploy-blog
rm -rf ./.git
echo "deploy-blog 브랜치 갱신 완료: 글 $(find blog -mindepth 1 -maxdepth 1 -type d | wc -l)편"
