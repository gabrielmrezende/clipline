<#
.SYNOPSIS
    Instala o clipline num comando no Windows.

.DESCRIPTION
    Deixa o computador pronto para fazer cortes: Python, pacotes, painel, pastas do canal, ffmpeg, modelos e músicas.
    Antes de baixar qualquer coisa grande, mostra o que é, de onde vem, o tamanho e a licença, e pergunta.
    Pode rodar de novo: o que já existe fica como está (nada é apagado nem sobrescrito).
    A variável CLIPLINE_PYTHON escolhe o interpretador.

.PARAMETER Sim
    Responde sim a tudo: baixa o que falta e cria o atalho sem perguntar.

.PARAMETER Idioma
    Idioma falado nos vídeos, como pt, en ou es. Repassado ao "esteira init" de um canal novo.

.PARAMETER Canal
    Nome do canal, repassado ao "esteira init" de um canal novo.

.PARAMETER SemPainel
    Não prepara o painel (dispensa o Node).

.PARAMETER SemAtalho
    Não oferece o atalho na área de trabalho.

.PARAMETER Dev
    Instala também o que os testes do projeto usam. Só para quem vai mexer no código.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1 -Idioma pt
#>
[CmdletBinding()]
param(
    [switch]$Sim,
    [ValidatePattern('^[A-Za-z]{2,3}$')][string]$Idioma,
    [string]$Canal,
    [switch]$SemPainel,
    [switch]$SemAtalho,
    [switch]$Dev
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$Repo = Split-Path -Parent $PSScriptRoot
$Raiz = Split-Path -Parent $Repo
$PastasDoCanal = @('1 - Programas', '2 - Cortes', '3 - Identidade')
$Interativo = [Environment]::UserInteractive -and -not [Console]::IsInputRedirected
# Só entra em cena sem Python 3.12 nem 3.13. Versão e SHA-256 fixos, da página de lançamentos do uv.
$UvVersao = '0.14.0'
$UvSha256 = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'
# Os acentos do Python e deste script no mesmo código, também quando a saída vai para um arquivo ou para um agente.
$CodigoDeAntes = [Console]::OutputEncoding
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { $CodigoDeAntes = $null }

function Devolver-Terminal {
    if ($CodigoDeAntes) { [Console]::OutputEncoding = $CodigoDeAntes }
}

function Passo([string]$Texto) {
    Write-Host ''
    Write-Host "==> $Texto" -ForegroundColor Cyan
}

function Falhar([string]$Texto) {
    Write-Host "Erro: $Texto" -ForegroundColor Red
    Devolver-Terminal
    exit 1
}

# Uma pergunta de sim ou não. Sem ninguém para responder (um agente, a CI), vale o não.
function Autorizado([string]$Pergunta) {
    if ($Sim) { return $true }
    if (-not $Interativo) { return $false }
    try { $resposta = Read-Host "$Pergunta [S/n]" } catch { return $false }
    return ($resposta.Trim() -match '^(s|sim|y|yes)?$')
}

# O Windows PowerShell 5.1 transforma o stderr de um programa em erro quando $ErrorActionPreference é 'Stop'.
# Por isso os programas rodam com 'Continue': o aviso do pip ou do npm só aparece na tela.

# Roda um programa com a saída direto na tela; o código de saída fica em $LASTEXITCODE.
function Rodar {
    param([string]$Programa, [string[]]$Argumentos = @())
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $Programa @Argumentos } finally { $ErrorActionPreference = $anterior }
}

function Exigir {
    param([string]$Programa, [string[]]$Argumentos, [string]$Mensagem)
    Rodar $Programa $Argumentos
    if ($LASTEXITCODE -ne 0) { Falhar "$Mensagem (código $LASTEXITCODE)" }
}

# Para o pip, que enche a tela de avisos em inglês: o que ele disse só aparece se falhar.
function Exigir-Calado {
    param([string]$Programa, [string[]]$Argumentos, [string]$Mensagem)
    $saida = Rodar $Programa $Argumentos 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) {
        Write-Host $saida
        Falhar "$Mensagem (código $LASTEXITCODE)"
    }
}

# Roda calado e diz só se deu certo.
function Funciona {
    param([string]$Programa, [string[]]$Argumentos = @())
    if (-not (Get-Command $Programa -ErrorAction SilentlyContinue)) { return $false }
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Programa @Argumentos *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $anterior
    }
}

# --- Python ----------------------------------------------------------------------------------------------------------

$VersaoAceita = 'import sys, venv, ensurepip; sys.exit(0 if sys.version_info[:2] in ((3, 12), (3, 13)) else 1)'

function Aceita([string]$Programa, [string[]]$Antes = @()) {
    return Funciona $Programa ($Antes + @('-c', $VersaoAceita))
}

# O interpretador e os argumentos dele; vazio se não há nenhum que sirva.
function Achar-Python {
    if ($env:CLIPLINE_PYTHON) {
        if (Aceita $env:CLIPLINE_PYTHON) { return , @($env:CLIPLINE_PYTHON) }
        Falhar "CLIPLINE_PYTHON=$($env:CLIPLINE_PYTHON) não é Python 3.12 nem 3.13."
    }
    $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'  # perguntar por uma versão não pode instalar nada
    foreach ($versao in @('3.12', '3.13')) {
        if (Aceita 'py' @("-$versao")) { return , @('py', "-$versao") }
    }
    if (Aceita 'python') { return , @('python') }
    $guardado = Python-Guardado
    if ($guardado) { return , @($guardado) }
    return , @()
}

function Python-Guardado {
    $achado = Get-ChildItem -Path (Join-Path $Repo 'bin\python\cpython-3.13*\python.exe') -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($achado -and (Aceita $achado.FullName)) { return $achado.FullName }
}

# Um Python só para o clipline, em bin\python, trazido pelo uv. O Python que a pessoa já tem não muda.
function Trazer-Python {
    Write-Host 'O clipline precisa do Python 3.12 ou 3.13, e não achei nenhum dos dois neste computador.'
    Write-Host 'Posso baixar o Python 3.13 só para o clipline, dentro desta pasta. Nada muda no resto do computador.'
    Write-Host '  - uv, que busca o Python: github.com/astral-sh/uv, 17 MB, licença MIT ou Apache 2.0'
    Write-Host '  - Python 3.13: github.com/astral-sh/python-build-standalone, 22 MB, licença PSF'
    if (-not (Autorizado 'Posso baixar?')) {
        Falhar ('sem o Python não dá para continuar. Rode de novo e responda sim (ou use -Sim), ou instale o Python 3.13 ' +
            'pelo python.org.')
    }
    $pasta = Join-Path $Repo 'bin\uv'
    New-Item -ItemType Directory -Force -Path $pasta | Out-Null
    $zip = Join-Path $pasta 'uv.zip'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'  # a barra do PowerShell 5.1 deixa o download muito mais lento
    try {
        Invoke-WebRequest -UseBasicParsing -OutFile $zip -Uri (
            "https://github.com/astral-sh/uv/releases/download/$UvVersao/uv-x86_64-pc-windows-msvc.zip")
    } catch {
        Falhar "não consegui baixar o uv ($($_.Exception.Message)). Confira a internet e rode de novo."
    }
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $UvSha256) {
        Remove-Item -LiteralPath $zip -Force
        Falhar 'o uv chegou diferente do esperado (SHA-256 não bate) e foi apagado. Rode de novo.'
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $pasta -Force
    Remove-Item -LiteralPath $zip -Force
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Repo 'bin\python'
    $env:UV_CACHE_DIR = Join-Path $pasta 'cache'
    # x86_64 até no Windows ARM: lá roda por emulação, e só para ele existem os pacotes da transcrição
    Exigir (Join-Path $pasta 'uv.exe') @('python', 'install', 'cpython-3.13-windows-x86_64-none', '--no-bin',
        '--no-registry', '--no-config') 'o uv não conseguiu trazer o Python' | Out-Host
    $python = Python-Guardado
    if (-not $python) { Falhar "o Python veio, mas não abriu. Apague $(Join-Path $Repo 'bin\python') e rode de novo." }
    return , @($python)
}

# --- painel ----------------------------------------------------------------------------------------------------------

function Node-Serve {
    if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) {
        return $false
    }
    $partes = (& node --version).TrimStart('v').Split('.')
    return ([int]$partes[0] -gt 22 -or ([int]$partes[0] -eq 22 -and [int]$partes[1] -ge 12))
}

# A janela aberta não vê o que o winget acabou de pôr no PATH.
function Atualizar-Path {
    $novas = foreach ($onde in @('Machine', 'User')) { [Environment]::GetEnvironmentVariable('Path', $onde) }
    $env:Path = (@($env:Path) + $novas | Where-Object { $_ }) -join ';'
}

# "pronto": o build existe e vale; "construir": o Node serve; "antigo" ou "sem": segue sem fazer o build.
function Situacao-Do-Painel {
    Rodar $PythonExe ($PythonArgs + @((Join-Path $Repo 'scripts\painel_web.py'), '--conferir'))
    if ($LASTEXITCODE -eq 0) { return 'pronto' }
    if (Node-Serve) { return 'construir' }
    $temAntigo = Test-Path -LiteralPath (Join-Path $Repo 'esteira\painel\estatico\index.html')
    Write-Host 'Para montar o painel é preciso o Node.js 22.12 ou mais novo, e ele não está neste computador.'
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host '  - Node.js LTS: nodejs.org, pelo winget, 30 MB, licença MIT. Vale para o computador todo.'
        if (Autorizado 'Posso instalar?') {
            Rodar 'winget' @('install', '--id', 'OpenJS.NodeJS.LTS', '--exact', '--source', 'winget',
                '--accept-source-agreements', '--accept-package-agreements') | Out-Host
            Atualizar-Path
            if (Node-Serve) { return 'construir' }
            Write-Host 'O Node não ficou pronto nesta janela. Feche, abra outra e rode o instalador de novo.' -ForegroundColor Yellow
        }
    }
    if ($temAntigo) { return 'antigo' }
    return 'sem'
}

# --- pastas do canal -------------------------------------------------------------------------------------------------

function Pasta-Vazia([string]$Pasta) {
    return -not (Get-ChildItem -LiteralPath $Pasta -Force | Select-Object -First 1)
}

function Layout-Completo {
    foreach ($pasta in $PastasDoCanal + @('Contexto')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Raiz $pasta) -PathType Container)) { return $false }
    }
    return -not (Pasta-Vazia (Join-Path $Raiz 'Contexto'))
}

# =====================================================================================================================

Passo 'Python'
$Python = Achar-Python
if ($Python.Count -eq 0) { $Python = Trazer-Python }
$PythonExe = $Python[0]
$PythonArgs = @($Python | Select-Object -Skip 1)
Write-Host "$(& $PythonExe @PythonArgs --version) ($($Python -join ' '))"

$Painel = 'sem'
if (-not $SemPainel) {
    Passo 'Painel'
    $Painel = Situacao-Do-Painel
    switch ($Painel) {
        'pronto' { Write-Host 'já vem pronto; não preciso do Node' }
        'construir' { Write-Host "vou montar com o Node $(& node --version), depois dos pacotes" }
        'antigo' { Write-Host 'fica o que já existe, que pode ser de uma versão anterior' -ForegroundColor Yellow }
        'sem' { Write-Host 'segue sem o painel: os cortes saem do mesmo jeito, pelo comando' -ForegroundColor Yellow }
    }
}

Passo 'Ambiente virtual (.venv)'
$Venv = Join-Path $Repo '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
if (Test-Path -LiteralPath $VenvPy) {
    if (-not (Aceita $VenvPy)) {
        Falhar ("o .venv existente usa $(& $VenvPy --version), e o projeto pede 3.12 ou 3.13. " +
            "Apague $Venv e rode de novo.")
    }
    Write-Host "já existe ($(& $VenvPy --version)); só atualizo os pacotes"
} else {
    if (Test-Path -LiteralPath $Venv) { Falhar "$Venv existe mas não tem Python. Apague essa pasta e rode de novo." }
    Exigir $PythonExe ($PythonArgs + @('-m', 'venv', $Venv)) 'não consegui criar o .venv'
    Write-Host "criado em $Venv"
}

$Extras = if ($Dev) { 'painel,entrada,dev' } else { 'painel,entrada' }
Passo "Pacotes do clipline ($Extras), do pypi.org"
Write-Host 'Leva alguns minutos, sem mostrar nada.'
Push-Location $Repo
try {
    Exigir-Calado $VenvPy @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--upgrade', 'pip') `
        'falhou a atualização do pip'
    Exigir-Calado $VenvPy @('-m', 'pip', 'install', '--quiet', '-e', ".[$Extras]") `
        'falhou a instalação do pacote; confira a internet e rode de novo'
} finally {
    Pop-Location
}
Write-Host 'instalados'

if ($Painel -eq 'construir') {
    Passo 'Build do painel (painel-web\)'
    Exigir $VenvPy @((Join-Path $Repo 'scripts\painel_web.py')) 'falhou o build do painel'
}

Passo 'Pastas do canal'
# Com clipline.toml ou CLIPLINE_RAIZ, quem escolhe as pastas é a configuração do dono; o doctor diz o que falta.
# Sem eles e com as pastas no lugar, nada roda: o esteira init criaria um clipline.toml onde hoje não há.
# Dentro do repositório: "python -m esteira" pega primeiro a pasta esteira\ do diretório atual.
Push-Location $Repo
try {
    if ((Test-Path -LiteralPath (Join-Path $Repo 'clipline.toml')) -or $env:CLIPLINE_RAIZ) {
        Write-Host 'definidas pelo clipline.toml ou pela CLIPLINE_RAIZ; nada mudou'
    } elseif (Layout-Completo) {
        Write-Host "já existem em $Raiz; nada mudou"
    } else {
        $argumentos = @('-m', 'esteira', 'init', $Raiz, '--sem-perguntas')
        if ($Canal) { $argumentos += @('--canal', $Canal) }
        if ($Idioma) { $argumentos += @('--idioma', $Idioma.ToLowerInvariant()) }
        # Quem libera as fotos é o dono: com -Sim ou sem ninguém no terminal, elas ficam esperando o ok dele.
        if ($Interativo -and -not $Sim) {
            Write-Host 'Fotos: a esteira ilustra a fala com fotos do Wikimedia Commons e da NASA. São grátis e de licença livre, que deixa usar'
            Write-Host 'em vídeo, também com anúncio, desde que o autor receba o crédito. O crédito vai sozinho no texto do post.'
            $resposta = Read-Host 'Posso pôr essas fotos nos seus cortes sem perguntar a cada vez? [s/N]'
            if ($resposta.Trim() -match '^(s|sim|y|yes)$') { $argumentos += @('--fotos-livres', '--confirmar') }
        }
        $saida = Rodar $VenvPy $argumentos 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) { Falhar "falhou o esteira init: $saida" }
        Write-Host "1 - Programas, 2 - Cortes, 3 - Identidade e Contexto prontas em $Raiz."
        Write-Host 'As escolhas do canal ficam em clipline.toml.'
    }

    Passo 'ffmpeg, modelos e músicas (esteira preparar)'
    $argumentos = @('-m', 'esteira', 'preparar')
    if ($Sim) { $argumentos += '--sim' }
    Rodar $VenvPy $argumentos

    Passo 'Conferência (esteira doctor)'
    Rodar $VenvPy @('-m', 'esteira', 'doctor', '--so-faltas')
    $FaltaAlgo = $LASTEXITCODE -ne 0
} finally {
    Pop-Location
}

$TemPainel = Test-Path -LiteralPath (Join-Path $Repo 'esteira\painel\estatico\index.html')
$ComAtalho = $false
if ($TemPainel -and -not $SemAtalho) {
    Passo 'Atalho'
    if (Autorizado 'Posso pôr um atalho do painel na área de trabalho?') {
        Rodar $VenvPy @((Join-Path $Repo 'scripts\criar_atalho.py'))
        $ComAtalho = $LASTEXITCODE -eq 0
    } else {
        Write-Host 'sem atalho'
    }
}

Write-Host ''
Push-Location $Repo
try {
    $FaltaBaixar = (Rodar $VenvPy @('-m', 'esteira', 'preparar', '--faltas') | Out-String).Trim()
    if ($LASTEXITCODE -eq 0) { $FaltaBaixar = '' }
} finally {
    Pop-Location
}
if ($FaltaBaixar) {
    Write-Host $FaltaBaixar -ForegroundColor Yellow
} elseif ($FaltaAlgo) {
    Write-Host 'Instalado, mas ainda falta o que a conferência mostrou acima.' -ForegroundColor Yellow
} else {
    Write-Host 'Tudo pronto.' -ForegroundColor Green
}
$E = if ($VenvPy.Contains(' ')) { "& `"$VenvPy`"" } else { $VenvPy }
if ($ComAtalho) {
    Write-Host 'Próximo passo: abra o atalho Clipline na área de trabalho, cole o link do episódio e clique em Fazer os cortes.'
} elseif ($TemPainel) {
    $abrir = Join-Path $Repo 'scripts\abrir_painel.py'
    if ($abrir.Contains(' ')) { $abrir = "`"$abrir`"" }
    Write-Host "Próximo passo: rode $E $abrir, cole o link do episódio e clique em Fazer os cortes."
} else {
    Write-Host "Próximo passo: rode $E -m esteira fazer `"<link do episódio>`"."
}
Devolver-Terminal
