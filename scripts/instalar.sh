#!/usr/bin/env bash
# Instala o clipline num comando (macOS e Linux; também roda no Git Bash do Windows).
#
#   scripts/instalar.sh [--sim] [--idioma pt] [--canal "Nome do canal"] [--sem-painel] [--sem-atalho] [--dev]
#
# Deixa o computador pronto para fazer cortes: Python, pacotes, painel, pastas do canal, ffmpeg, modelos e músicas.
# Antes de baixar qualquer coisa grande, mostra o que é, de onde vem, o tamanho e a licença, e pergunta.
#
#   --sim          responde sim a tudo: baixa o que falta e cria o atalho sem perguntar
#   --idioma       idioma falado nos vídeos (pt, en, es...), para um canal novo
#   --canal        nome do canal, para um canal novo
#   --sem-painel   não prepara o painel (dispensa o Node)
#   --sem-atalho   não oferece o atalho na mesa (só no macOS)
#   --dev          instala também o que os testes do projeto usam
#
# Pode rodar de novo: o que já existe fica como está (nada é apagado nem sobrescrito).
# CLIPLINE_PYTHON=/caminho/do/python escolhe o interpretador.
set -euo pipefail

passo() { printf '\n==> %s\n' "$*"; }
erro() { printf 'Erro: %s\n' "$*" >&2; exit 1; }
uso() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; }

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAIZ="$(dirname "$REPO")"
SIM=0
SEM_PAINEL=0
SEM_ATALHO=0
DEV=0
CANAL=""
IDIOMA=""
while [ $# -gt 0 ]; do
  case "$1" in
    --sim) SIM=1 ;;
    --dev) DEV=1 ;;
    --sem-painel) SEM_PAINEL=1 ;;
    --sem-atalho) SEM_ATALHO=1 ;;
    --canal | --idioma)
      [ $# -ge 2 ] || erro "$1 precisa de um valor"
      if [ "$1" = --canal ]; then CANAL="$2"; else IDIOMA="$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]')"; fi
      shift
      ;;
    -h | --help) uso; exit 0 ;;
    *) erro "opção desconhecida: $1 (veja --help)" ;;
  esac
  shift
done
case "$IDIOMA" in
  "" | [a-z][a-z] | [a-z][a-z][a-z]) ;;
  *) erro "--idioma pede um código como pt, en ou es" ;;
esac
# Tudo roda de dentro do repositório: "python -m esteira" pega primeiro a pasta esteira/ do diretório atual.
cd "$REPO"

# Uma pergunta de sim ou não. Sem ninguém para responder (um agente, a CI), vale o não.
autorizado() {
  [ "$SIM" = 0 ] || return 0
  [ -t 0 ] && [ -t 1 ] || return 1
  local resposta=""
  read -r -p "$1 [S/n] " resposta || return 1
  case "$resposta" in "" | [sS] | [sS][iI][mM] | [yY] | [yY][eE][sS]) return 0 ;; esac
  return 1
}

# --- Python ----------------------------------------------------------------------------------------------------------

# O Debian e o Ubuntu entregam um Python sem o ensurepip, que não cria .venv: ele não serve sem o pacote python3-venv.
VERSAO_ACEITA='import sys, venv, ensurepip; sys.exit(0 if sys.version_info[:2] in ((3, 12), (3, 13)) else 1)'
versao_aceita() { "$@" -c "$VERSAO_ACEITA" >/dev/null 2>&1; }

python_guardado() {
  local candidato
  for candidato in "$REPO"/bin/python/cpython-3.13*/bin/python3.13; do
    if [ -x "$candidato" ] && versao_aceita "$candidato"; then
      printf '%s\n' "$candidato"
      return
    fi
  done
}

achar_python() {
  PYTHON=()
  if [ -n "${CLIPLINE_PYTHON:-}" ]; then
    versao_aceita "$CLIPLINE_PYTHON" || erro "CLIPLINE_PYTHON=$CLIPLINE_PYTHON não é Python 3.12 nem 3.13."
    PYTHON=("$CLIPLINE_PYTHON")
    return
  fi
  local candidato versao
  for candidato in python3.12 python3.13 python3 python; do
    # O /usr/bin/python3 do macOS é antigo demais e, sem as ferramentas da Apple, só abre uma janela para instalá-las.
    if [ "$(uname -s)" = Darwin ] && [ "$(command -v "$candidato")" = /usr/bin/python3 ]; then continue; fi
    if command -v "$candidato" >/dev/null 2>&1 && versao_aceita "$candidato"; then
      PYTHON=("$candidato")
      return
    fi
  done
  if command -v py >/dev/null 2>&1; then # lançador do Python no Windows (Git Bash)
    export PYTHON_MANAGER_AUTOMATIC_INSTALL=false # perguntar por uma versão não pode instalar nada
    for versao in 3.12 3.13; do
      if versao_aceita py "-$versao"; then
        PYTHON=(py "-$versao")
        return
      fi
    done
  fi
  candidato="$(python_guardado)"
  [ -z "$candidato" ] || PYTHON=("$candidato")
}

# Só entra em cena sem Python 3.12 nem 3.13. Versão e SHA-256 fixos, da página de lançamentos do uv.
UV_VERSAO=0.14.0
pacote_do_uv() {
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) echo "aarch64-apple-darwin 9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1" ;;
    Darwin-x86_64) echo "x86_64-apple-darwin 07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45" ;;
    Linux-x86_64) echo "x86_64-unknown-linux-gnu 5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9" ;;
    Linux-aarch64) echo "aarch64-unknown-linux-gnu 8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef" ;;
  esac
}

baixar_para() { # endereço, destino
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --retry 3 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$2" "$1"
  else
    erro "preciso do curl ou do wget para baixar. Instale um deles e rode de novo."
  fi
}

sha256_de() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}

# Um Python só para o clipline, em bin/python, trazido pelo uv. O Python que a pessoa já tem não muda.
trazer_python() {
  local pacote alvo sha pasta
  pacote="$(pacote_do_uv)"
  [ -n "$pacote" ] || erro "Python 3.12 ou 3.13 não encontrado. Instale pelo python.org e rode de novo."
  alvo="${pacote% *}"
  sha="${pacote#* }"
  echo "O clipline precisa do Python 3.12 ou 3.13 completo, e não achei nenhum dos dois neste computador."
  echo "Posso baixar o Python 3.13 só para o clipline, dentro desta pasta. Nada muda no resto do computador."
  echo "  - uv, que busca o Python: github.com/astral-sh/uv, 17 MB, licença MIT ou Apache 2.0"
  echo "  - Python 3.13: github.com/astral-sh/python-build-standalone, 32 MB, licença PSF"
  autorizado "Posso baixar?" ||
    erro "sem o Python não dá para continuar. Rode de novo e responda sim (ou use --sim), ou instale o Python 3.13."
  pasta="$REPO/bin/uv"
  mkdir -p "$pasta"
  baixar_para "https://github.com/astral-sh/uv/releases/download/$UV_VERSAO/uv-$alvo.tar.gz" "$pasta/uv.tar.gz" ||
    erro "não consegui baixar o uv. Confira a internet e rode de novo."
  if [ "$(sha256_de "$pasta/uv.tar.gz")" != "$sha" ]; then
    rm -f "$pasta/uv.tar.gz"
    erro "o uv chegou diferente do esperado (SHA-256 não bate) e foi apagado. Rode de novo."
  fi
  tar -xzf "$pasta/uv.tar.gz" -C "$pasta" --strip-components=1
  rm -f "$pasta/uv.tar.gz"
  UV_PYTHON_INSTALL_DIR="$REPO/bin/python" UV_CACHE_DIR="$pasta/cache" \
    "$pasta/uv" python install 3.13 --no-bin --no-config || erro "o uv não conseguiu trazer o Python."
  PYTHON=("$(python_guardado)")
  [ -n "${PYTHON[0]}" ] || erro "o Python veio, mas não abriu. Apague $REPO/bin/python e rode de novo."
}

# --- painel ----------------------------------------------------------------------------------------------------------

node_serve() {
  command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 || return 1
  node -e 'const [a, b] = process.versions.node.split(".").map(Number);
process.exit(a > 22 || (a === 22 && b >= 12) ? 0 : 1);'
}

# pronto: o build existe e vale; construir: o Node serve; antigo ou sem: segue sem fazer o build.
situacao_do_painel() {
  if "${PYTHON[@]}" "$REPO/scripts/painel_web.py" --conferir; then PAINEL=pronto; return; fi
  if node_serve; then PAINEL=construir; return; fi
  echo "Para montar o painel é preciso o Node.js 22.12 ou mais novo, e ele não está neste computador."
  if [ "$(uname -s)" = Darwin ] && command -v brew >/dev/null 2>&1; then
    echo "  - Node.js: pelo Homebrew, licença MIT. Vale para o computador todo."
    if autorizado "Posso instalar?" && brew install node && node_serve; then PAINEL=construir; return; fi
  fi
  if [ -f "$REPO/esteira/painel/estatico/index.html" ]; then PAINEL=antigo; else PAINEL=sem; fi
}

# --- ambiente e pastas -----------------------------------------------------------------------------------------------

python_do_venv() {
  if [ -x "$REPO/.venv/bin/python" ]; then
    printf '%s\n' "$REPO/.venv/bin/python"
  elif [ -x "$REPO/.venv/Scripts/python.exe" ]; then
    printf '%s\n' "$REPO/.venv/Scripts/python.exe"
  fi
}

layout_completo() {
  local pasta
  for pasta in "1 - Programas" "2 - Cortes" "3 - Identidade" "Contexto"; do
    [ -d "$RAIZ/$pasta" ] || return 1
  done
  [ -n "$(ls -A "$RAIZ/Contexto" 2>/dev/null)" ]
}

# =====================================================================================================================

passo "Python"
achar_python
[ ${#PYTHON[@]} -gt 0 ] || trazer_python
echo "$("${PYTHON[@]}" --version) (${PYTHON[*]})"

PAINEL=sem
if [ "$SEM_PAINEL" = 0 ]; then
  passo "Painel"
  situacao_do_painel
  case "$PAINEL" in
    pronto) echo "já vem pronto; não preciso do Node" ;;
    construir) echo "vou montar com o Node $(node --version), depois dos pacotes" ;;
    antigo) echo "fica o que já existe, que pode ser de uma versão anterior" ;;
    sem) echo "segue sem o painel: os cortes saem do mesmo jeito, pelo comando" ;;
  esac
fi

passo "Ambiente virtual (.venv)"
VENV_PY="$(python_do_venv)"
if [ -z "$VENV_PY" ]; then
  [ ! -e "$REPO/.venv" ] || erro "$REPO/.venv existe mas não tem Python. Apague essa pasta e rode de novo."
  "${PYTHON[@]}" -m venv "$REPO/.venv"
  VENV_PY="$(python_do_venv)"
  echo "criado em $REPO/.venv"
else
  versao_aceita "$VENV_PY" ||
    erro "o .venv existente usa $("$VENV_PY" --version 2>&1), e o projeto pede 3.12 ou 3.13." \
      "Apague $REPO/.venv e rode de novo."
  echo "já existe ($("$VENV_PY" --version)); só atualizo os pacotes"
fi

EXTRAS="painel,entrada"
[ "$DEV" = 0 ] || EXTRAS="$EXTRAS,dev"
passo "Pacotes do clipline ($EXTRAS), do pypi.org"
echo "Leva alguns minutos, sem mostrar nada."
# O pip enche a tela de avisos em inglês: o que ele disse só aparece se falhar.
SAIDA="$("$VENV_PY" -m pip install --quiet --disable-pip-version-check --upgrade pip 2>&1)" ||
  { printf '%s\n' "$SAIDA" >&2; erro "falhou a atualização do pip."; }
SAIDA="$("$VENV_PY" -m pip install --quiet -e ".[$EXTRAS]" 2>&1)" ||
  { printf '%s\n' "$SAIDA" >&2; erro "falhou a instalação do pacote. Confira a internet e rode de novo."; }
echo "instalados"

if [ "$PAINEL" = construir ]; then
  passo "Build do painel (painel-web/)"
  "$VENV_PY" scripts/painel_web.py || erro "falhou o build do painel."
fi

passo "Pastas do canal"
# Com clipline.toml ou CLIPLINE_RAIZ, quem escolhe as pastas é a configuração do dono; o doctor diz o que falta.
# Sem eles e com as pastas no lugar, nada roda: o esteira init criaria um clipline.toml onde hoje não há.
if [ -f "$REPO/clipline.toml" ] || [ -n "${CLIPLINE_RAIZ:-}" ]; then
  echo "definidas pelo clipline.toml ou pela CLIPLINE_RAIZ; nada mudou"
elif layout_completo; then
  echo "já existem em $RAIZ; nada mudou"
else
  ARGS=(init "$RAIZ" --sem-perguntas)
  [ -z "$CANAL" ] || ARGS+=(--canal "$CANAL")
  [ -z "$IDIOMA" ] || ARGS+=(--idioma "$IDIOMA")
  # Quem libera as fotos é o dono: com --sim ou sem ninguém no terminal, elas ficam esperando o ok dele.
  if [ "$SIM" = 0 ] && [ -t 0 ] && [ -t 1 ]; then
    echo "Fotos: a esteira ilustra a fala com fotos do Wikimedia Commons e da NASA. São grátis e de licença livre, que deixa usar"
    echo "em vídeo, também com anúncio, desde que o autor receba o crédito. O crédito vai sozinho no texto do post."
    RESPOSTA=""
    read -r -p "Posso pôr essas fotos nos seus cortes sem perguntar a cada vez? [s/N] " RESPOSTA || true
    case "$RESPOSTA" in [sS] | [sS][iI][mM] | [yY] | [yY][eE][sS]) ARGS+=(--fotos-livres --confirmar) ;; esac
  fi
  SAIDA="$("$VENV_PY" -m esteira "${ARGS[@]}" 2>&1)" || erro "falhou o esteira init: $SAIDA"
  echo "1 - Programas, 2 - Cortes, 3 - Identidade e Contexto prontas em $RAIZ. As escolhas do canal ficam em clipline.toml."
fi

passo "ffmpeg, modelos e músicas (esteira preparar)"
ARGS=(preparar)
[ "$SIM" = 0 ] || ARGS+=(--sim)
"$VENV_PY" -m esteira "${ARGS[@]}" || true # o que faltar aparece na conferência

passo "Conferência (esteira doctor)"
FALTA=0
"$VENV_PY" -m esteira doctor --so-faltas || FALTA=1

ATALHO=0
TEM_PAINEL=0
[ ! -f "$REPO/esteira/painel/estatico/index.html" ] || TEM_PAINEL=1
if [ "$TEM_PAINEL" = 1 ] && [ "$SEM_ATALHO" = 0 ] && [ "$(uname -s)" = Darwin ]; then
  passo "Atalho"
  if autorizado "Posso pôr um atalho do painel na mesa?"; then
    ! "$VENV_PY" scripts/criar_atalho.py || ATALHO=1
  else
    echo "sem atalho"
  fi
fi

echo
if ! FALTA_BAIXAR="$("$VENV_PY" -m esteira preparar --faltas)"; then
  printf '%s\n' "$FALTA_BAIXAR"
elif [ "$FALTA" != 0 ]; then
  echo "Instalado, mas ainda falta o que a conferência mostrou acima."
else
  echo "Tudo pronto."
fi
if [ "$ATALHO" = 1 ]; then
  echo "Próximo passo: abra o atalho Clipline na mesa, cole o link do episódio e clique em Fazer os cortes."
elif [ "$TEM_PAINEL" = 1 ]; then
  echo "Próximo passo: rode \"$VENV_PY\" \"$REPO/scripts/abrir_painel.py\", cole o link do episódio e clique em Fazer os cortes."
else
  echo "Próximo passo: rode \"$VENV_PY\" -m esteira fazer \"<link do episódio>\"."
fi
