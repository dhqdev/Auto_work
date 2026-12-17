#!/usr/bin/env bash
# Instalação local do Auto_work (Linux, macOS e Windows via WSL ou Git Bash).
#
# Dentro da pasta do projeto:      ./install.sh
# Ou direto do GitHub:             curl -fsSL https://raw.githubusercontent.com/dhqdev/Auto_work/main/install.sh | bash
#
# Opções:
#   --dir PASTA        onde clonar o projeto quando rodado fora dele (padrão: ~/Auto_work)
#   --deps             instala também as bibliotecas de sistema do Chromium (Linux, usa sudo)
#   --sem-navegador    não baixa o Chromium do Playwright (use um Chrome seu via AUTOWORK_CHROMIUM_PATH)
#   --abrir            abre o painel no fim
#   -h, --help         esta ajuda
#
# O que faz: confere o Python (3.11+), cria o ambiente virtual .venv, instala o Auto_work, baixa o
# Chromium, compila o front-end (ou baixa o pronto da última versão), prepara config.yaml e .env e
# deixa o comando `autowork` pronto. Rodar de novo atualiza tudo sem apagar seus dados.
set -euo pipefail

REPO_URL="https://github.com/dhqdev/Auto_work.git"
REPO_API="https://api.github.com/repos/dhqdev/Auto_work"
TARGET_DIR="${AUTOWORK_DIR:-$HOME/Auto_work}"
WITH_DEPS=0
WITH_BROWSER=1
OPEN_PANEL=0

if [ -t 1 ]; then
  BOLD=$'\033[1m'; DIM=$'\033[2m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'; RED=$'\033[31m'; CYAN=$'\033[36m'; RESET=$'\033[0m'
else
  BOLD=""; DIM=""; GREEN=""; YELLOW=""; RED=""; CYAN=""; RESET=""
fi
step() { printf '\n%s==>%s %s%s%s\n' "$CYAN" "$RESET" "$BOLD" "$*" "$RESET"; }
ok() { printf '  %s✓%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '  %s!%s %s\n' "$YELLOW" "$RESET" "$*"; }
die() { printf '\n%s✗ %s%s\n' "$RED" "$*" "$RESET" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --dir) TARGET_DIR="${2:?informe a pasta}"; shift 2 ;;
    --deps) WITH_DEPS=1; shift ;;
    --sem-navegador) WITH_BROWSER=0; shift ;;
    --abrir) OPEN_PANEL=1; shift ;;
    -h|--help)
      printf 'Uso: ./install.sh [--dir PASTA] [--deps] [--sem-navegador] [--abrir]\n'
      printf '  --dir PASTA      onde clonar quando rodado fora do projeto (padrão: ~/Auto_work)\n'
      printf '  --deps           instala as bibliotecas de sistema do Chromium (Linux, sudo)\n'
      printf '  --sem-navegador  não baixa o Chromium do Playwright\n'
      printf '  --abrir          abre o painel no fim\n'
      exit 0 ;;
    *) die "Opção desconhecida: $1 (veja --help)" ;;
  esac
done

printf '%s\n' "${BOLD}Auto_work${RESET} ${DIM}— busca de vagas e candidaturas com IA${RESET}"

# ------------------------------------------------------------------ sistema
OS="$(uname -s 2>/dev/null || echo desconhecido)"
case "$OS" in
  Linux*) PLATFORM=linux ;;
  Darwin*) PLATFORM=macos ;;
  MINGW*|MSYS*|CYGWIN*) PLATFORM=windows ;;
  *) PLATFORM=outro ;;
esac
ok "Sistema: $OS"

# ------------------------------------------------------------------ o código
step "Código do projeto"
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
if [ -n "$SCRIPT_DIR" ] && grep -q '^name = "autowork"' "$SCRIPT_DIR/pyproject.toml" 2>/dev/null; then
  PROJECT_DIR="$SCRIPT_DIR"
  ok "Usando a pasta atual: $PROJECT_DIR"
elif grep -q '^name = "autowork"' "$PWD/pyproject.toml" 2>/dev/null; then
  PROJECT_DIR="$PWD"
  ok "Usando a pasta atual: $PROJECT_DIR"
else
  have git || die "Preciso do git para baixar o projeto. Instale (ex.: sudo apt install git / brew install git) e rode de novo."
  PROJECT_DIR="$TARGET_DIR"
  if [ -d "$PROJECT_DIR/.git" ]; then
    git -C "$PROJECT_DIR" pull --ff-only || warn "Não consegui atualizar $PROJECT_DIR (alterações locais?). Sigo com o que está lá."
    ok "Atualizado: $PROJECT_DIR"
  else
    git clone --depth 1 "$REPO_URL" "$PROJECT_DIR"
    ok "Baixado em $PROJECT_DIR"
  fi
fi
cd "$PROJECT_DIR"

# ------------------------------------------------------------------ Python
step "Python 3.11 ou mais novo"
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3 python; do
  if have "$candidate" && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PYTHON="$(command -v "$candidate")"
    break
  fi
done
USE_UV=0
if [ -z "$PYTHON" ]; then
  warn "Não achei Python 3.11+. Vou usar o uv (gerenciador de Python da Astral) para instalar um, só para este projeto."
  if ! have uv; then
    have curl || die "Preciso do curl para baixar o uv. Ou instale o Python 3.12: https://www.python.org/downloads/"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  fi
  have uv || die "O uv não ficou disponível. Instale o Python 3.12 (https://www.python.org/downloads/) e rode de novo."
  USE_UV=1
  ok "uv $(uv --version 2>/dev/null | awk '{print $2}')"
else
  ok "$("$PYTHON" --version) em $PYTHON"
fi

# ------------------------------------------------------------------ ambiente virtual e pacote
step "Ambiente virtual (.venv) e dependências"
if [ "$PLATFORM" = windows ]; then VENV_BIN=".venv/Scripts"; else VENV_BIN=".venv/bin"; fi
if [ ! -x "$VENV_BIN/python" ] && [ ! -x "$VENV_BIN/python.exe" ]; then
  if [ "$USE_UV" = 1 ]; then
    uv venv --python 3.12 .venv
  else
    "$PYTHON" -m venv .venv || die "Não consegui criar o .venv. No Ubuntu/Debian: sudo apt install python3-venv"
  fi
fi
VENV_PY="$VENV_BIN/python"
[ -x "$VENV_PY" ] || VENV_PY="$VENV_BIN/python.exe"
if [ "$USE_UV" = 1 ]; then
  uv pip install --python "$VENV_PY" -q -e .
else
  "$VENV_PY" -m pip --version >/dev/null 2>&1 || "$VENV_PY" -m ensurepip --upgrade >/dev/null
  "$VENV_PY" -m pip install -q --upgrade pip
  PYTHONWARNINGS=ignore "$VENV_PY" -m pip install -q -e .
fi
ok "Auto_work $("$VENV_PY" -c 'import autowork; print(autowork.__version__)') instalado"

# ------------------------------------------------------------------ navegador
step "Navegador do robô (Chromium)"
if [ "$WITH_BROWSER" = 1 ]; then
  if [ "$WITH_DEPS" = 1 ] && [ "$PLATFORM" = linux ]; then
    if [ "$(id -u)" = 0 ]; then
      "$VENV_PY" -m playwright install --with-deps chromium
    else
      "$VENV_PY" -m playwright install chromium
      sudo "$VENV_PY" -m playwright install-deps chromium
    fi
  else
    "$VENV_PY" -m playwright install chromium
  fi
  ok "Chromium pronto"
  if [ "$PLATFORM" = linux ] && [ "$WITH_DEPS" = 0 ]; then
    printf '  %sSe o navegador não abrir, rode: ./install.sh --deps (instala as bibliotecas do sistema com sudo)%s\n' "$DIM" "$RESET"
  fi
else
  warn "Pulei o Chromium. Aponte AUTOWORK_CHROMIUM_PATH para um Chrome/Chromium instalado."
fi

# ------------------------------------------------------------------ front-end
step "Painel (front-end)"
DIST="autowork/web/dist"
node_ok() {
  have node && have npm && node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=12)||(a===20&&b>=19)?0:1)' 2>/dev/null
}
if node_ok; then
  (cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build --silent)
  ok "Front-end compilado com Node $(node --version)"
elif [ -f "$DIST/index.html" ]; then
  ok "Front-end já compilado (sem Node: mantive o que está em $DIST)"
else
  warn "Node 20.19+ não encontrado: baixando o front-end pronto da última versão no GitHub."
  have curl || die "Preciso do curl (ou do Node 20.19+ para compilar o front-end)."
  ASSET_URL="$(curl -fsSL "$REPO_API/releases/latest" | grep -o '"browser_download_url": *"[^"]*autowork-frontend-[^"]*\.tar\.gz"' | head -n1 | sed 's/.*"\(https[^"]*\)"/\1/')" || true
  if [ -n "${ASSET_URL:-}" ]; then
    mkdir -p "$DIST"
    curl -fsSL "$ASSET_URL" | tar -xz -C "$DIST"
    ok "Front-end baixado: $(basename "$ASSET_URL")"
  else
    warn "Não achei uma versão publicada. Instale o Node 22 (https://nodejs.org) e rode ./install.sh de novo."
  fi
fi

# ------------------------------------------------------------------ pasta de trabalho
step "Sua pasta de trabalho"
AUTOWORK_HOME="$PROJECT_DIR" "$VENV_BIN/autowork" iniciar >/dev/null
ok "config.yaml e .env em $PROJECT_DIR (seus dados ficam em data/, fora do Git)"

# ------------------------------------------------------------------ atalho
step "Comando autowork"
LAUNCHER_DIR="$HOME/.local/bin"
if [ "$PLATFORM" != windows ]; then
  mkdir -p "$LAUNCHER_DIR"
  cat > "$LAUNCHER_DIR/autowork" <<LAUNCHER
#!/usr/bin/env bash
# Atalho criado pelo install.sh do Auto_work.
export AUTOWORK_HOME="\${AUTOWORK_HOME:-$PROJECT_DIR}"
exec "$PROJECT_DIR/$VENV_BIN/autowork" "\$@"
LAUNCHER
  chmod +x "$LAUNCHER_DIR/autowork"
  ok "Atalho: $LAUNCHER_DIR/autowork"
  case ":$PATH:" in
    *":$LAUNCHER_DIR:"*) ;;
    *) warn "Adicione $LAUNCHER_DIR ao PATH (ex.: echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc) ou use $PROJECT_DIR/$VENV_BIN/autowork" ;;
  esac
fi

printf '\n%s%sTudo pronto!%s\n\n' "$BOLD" "$GREEN" "$RESET"
printf '  Abra o painel:   %sautowork painel%s   %s(ou %s/%s/autowork painel)%s\n' "$BOLD" "$RESET" "$DIM" "$PROJECT_DIR" "$VENV_BIN" "$RESET"
printf '  No painel:       Configurações → chave da OpenRouter · Meu perfil → envie o currículo · Fontes → Buscar agora\n'
printf '  Atualizar:       rode ./install.sh de novo\n\n'

if [ "$OPEN_PANEL" = 1 ]; then
  exec env AUTOWORK_HOME="$PROJECT_DIR" "$VENV_BIN/autowork" painel
elif [ -t 0 ] && [ -t 1 ]; then
  read -r -p "Abrir o painel agora? [S/n] " answer || answer="n"
  case "${answer:-s}" in
    [sSyY]*) exec env AUTOWORK_HOME="$PROJECT_DIR" "$VENV_BIN/autowork" painel ;;
  esac
fi
