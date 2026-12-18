#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
#  RAHATOVSKI VPN — установка на чистый сервер одной командой.
#  Запуск (на сервере, из папки проекта):
#      bash deploy.sh
#  Скрипт спросит домен и токен, всё запишет и поднимет бота
#  с автоматическим https-сертификатом.
# ═══════════════════════════════════════════════════════════
set -euo pipefail

bold() { printf '\033[1m%s\033[0m\n' "$1"; }
warn() { printf '\033[33m%s\033[0m\n' "$1"; }
die()  { printf '\033[31m%s\033[0m\n' "$1"; exit 1; }

cd "$(dirname "$0")"

bold ""
bold "  🦅 RAHATOVSKI VPN — установка"
bold ""

# ── 1. проверки ────────────────────────────────────────────
[[ $EUID -eq 0 ]] || die "Запусти от root: sudo bash deploy.sh"

if [[ ! -f .env.example ]]; then
  die "Нет файла .env.example — запусти скрипт из папки проекта."
fi

# ── 2. вопросы ─────────────────────────────────────────────
read -rp "Домен для приложения (например vpn.mydomain.ru): " DOMAIN
DOMAIN="${DOMAIN#http://}"; DOMAIN="${DOMAIN#https://}"; DOMAIN="${DOMAIN%/}"
[[ -n "$DOMAIN" ]] || die "Домен обязателен: без него Telegram не покажет приложение."

read -rp "BOT_TOKEN от @BotFather: " BOT_TOKEN
[[ "$BOT_TOKEN" == *:* ]] || die "Токен выглядит неверно — он должен быть вида 123456789:AAH..."

read -rp "Твой Telegram ID (от @userinfobot): " ADMIN_IDS
[[ "$ADMIN_IDS" =~ ^[0-9]+$ ]] || die "ID — это число."

read -rp "Ник поддержки без @ (можно пропустить): " SUPPORT || true
SUPPORT="${SUPPORT#@}"

# ── 3. .env ────────────────────────────────────────────────
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Создан .env из .env.example"
else
  cp .env ".env.bak.$(date +%s)"
  echo "Старый .env сохранён рядом как .env.bak.*"
fi

set_env() {
  local key="$1" value="$2" esc
  esc=$(printf '%s' "$value" | sed -e 's/[\/&|]/\\&/g')
  if grep -qE "^${key}=" .env; then
    sed -i "s|^${key}=.*|${key}=${esc}|" .env
  else
    printf '%s=%s\n' "$key" "$value" >> .env
  fi
}

set_env BOT_TOKEN "$BOT_TOKEN"
set_env ADMIN_IDS "$ADMIN_IDS"
set_env DOMAIN "$DOMAIN"
set_env WEBAPP_URL "https://${DOMAIN}"
set_env WEB_PORT "8080"
[[ -n "${SUPPORT:-}" ]] && set_env SUPPORT_CONTACT "@${SUPPORT}"

chmod 600 .env
echo "Настройки записаны в .env"

# ── 4. Docker ──────────────────────────────────────────────
if ! command -v docker >/dev/null 2>&1; then
  bold "Устанавливаю Docker…"
  curl -fsSL https://get.docker.com | sh
fi

if docker compose version >/dev/null 2>&1; then
  COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  die "Docker Compose не найден. Установи: apt install docker-compose-plugin"
fi

# ── 5. запуск ──────────────────────────────────────────────
bold "Собираю и запускаю бота + https…"
$COMPOSE -f docker-compose.prod.yml up -d --build

bold ""
bold "Готово. Что дальше:"
echo "  1) Открой бота в Telegram и напиши /start"
echo "  2) Проверь приложение: https://${DOMAIN}"
echo "  3) В @BotFather: /newapp → URL https://${DOMAIN} → short name rahatovski"
echo ""
echo "Логи:      $COMPOSE -f docker-compose.prod.yml logs -f"
echo "Перезапуск: $COMPOSE -f docker-compose.prod.yml restart"
echo "Остановка:  $COMPOSE -f docker-compose.prod.yml down"
echo ""
warn "Если домен ещё не указывает на этот сервер, сертификат не выдастся."
warn "Проверь A-запись и запусти: $COMPOSE -f docker-compose.prod.yml restart caddy"
