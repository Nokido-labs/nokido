# Nokido -- install.ps1 (Windows)
# Run: Set-ExecutionPolicy Bypass -Scope Process; .\install.ps1
# Optional flags:
#   -ML                 install heavy ML deps (torch, sentence-transformers)
#   -Docker             prefer Docker compose path (skips native checks)
#   -WithSandboxUsers   create LaForgeSbxOnline / LaForgeSbxOffline /
#                       LaForgeTrustedRunners local accounts + ACLs (admin)
#   -WithAtRest         provision VeraCrypt at-rest container for RAG/embeddings.db
#                       (encrypted-at-rest, key in DPAPI vault) + boot auto-mount
#   -WithRedteam        clone optional offensive / dual-use laforge-redteam repo
#   -DockerUp           bring up the Docker container stack after install
#   -DockerProfile <p>  which stack: core | full | all (default core)
param(
    [switch]$Docker,
    [switch]$ML,
    [switch]$WithSandboxUsers,
    [switch]$WithRedteam,
    [switch]$WithAtRest,
    [switch]$DockerUp,
    [string]$DockerProfile
)

$ErrorActionPreference = "Stop"
$NokidoDir = $PSScriptRoot

function Ok   { param($msg) Write-Host "  [OK] $msg" -ForegroundColor Green }
function Warn { param($msg) Write-Host "  [!]  $msg" -ForegroundColor Yellow }
function Die  { param($msg) Write-Host "  [X]  $msg" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Nokido -- Sovereign AI Orchestrator"      -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# -- Python --------------------------------------------------------------------
$Python = $null
foreach ($candidate in @("python3.12","python3","python")) {
    try {
        $ver = & $candidate -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        $major, $minor = $ver.Split(".")
        if ([int]$major -ge 3 -and [int]$minor -ge 12) { $Python = $candidate; break }
    } catch {}
}
if (-not $Python) {
    # Check miniforge3 default location
    $miniforge = "C:\Users\$env:USERNAME\miniforge3\python.exe"
    if (Test-Path $miniforge) {
        $Python = $miniforge
    } else {
        Die "Python 3.12+ required. Get Miniforge: https://github.com/conda-forge/miniforge"
    }
}
Ok "Python: $Python ($( & $Python --version))"

# -- Pip install ---------------------------------------------------------------
$ReqFile = Join-Path $NokidoDir "requirements.txt"
Write-Host "  Installing core dependencies..."
& $Python -m pip install --quiet --upgrade pip
& $Python -m pip install --quiet -r $ReqFile
Ok "Core deps installed"
# Organisme complet (2026-10-09) : ce que les services du superviseur importent au demarrage en plus du coeur
# (pywin32 du lanceur runAs, qdrant-client, textual-serve, torch). Owner : aucune concession sur les services.
Write-Host "  Installing organism dependencies (requirements-organisme.txt)..."
& $Python -m pip install --quiet -r (Join-Path $NokidoDir "requirements-organisme.txt")
if ($LASTEXITCODE -eq 0) { Ok "Organism deps installed" }
else { Warn "Organism deps NOT installed (rc=$LASTEXITCODE) : some supervisor services will not start." }
# Composants natifs EPINGLES (2026-10-09) : llama.cpp, Qdrant, Caddy (+ certificat local), Ollama, dispatcher Go --
# telecharges, sommes verifiees, poses a leur emplacement standard par tools\forge_composants.py.
Write-Host "  Installing pinned native components (forge_composants --tout)..."
& $Python (Join-Path $NokidoDir "tools\forge_composants.py") --tout
if ($LASTEXITCODE -eq 0) { Ok "Native components installed" }
else { Warn "Some native components NOT installed (rc=$LASTEXITCODE) : see the lines above." }

if ($ML) {
    Write-Host "  Installing ML deps (torch, sentence-transformers)..."
    & $Python -m pip install --quiet -r (Join-Path $NokidoDir "requirements-ml.txt")
    Ok "ML deps installed"
}

# -- Nokido.env ---------------------------------------------------------------
$EnvFile = Join-Path $NokidoDir "Nokido.env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $NokidoDir "Nokido.env.example") $EnvFile
    $token = & $Python -c "import secrets; print(secrets.token_urlsafe(32))"
    (Get-Content $EnvFile) -replace "votre_token_secret_ici", $token | Set-Content $EnvFile
    Ok "Nokido.env created (token auto-generated)"
    Warn "Edit Nokido.env to set API keys and model names"
} else {
    Ok "Nokido.env already exists"
}

# -- Docker --------------------------------------------------------------------
$DockerOk = $false
try {
    docker info 2>$null | Out-Null
    $DockerOk = $true
    Ok "Docker available"
} catch {
    Warn "Docker not found -- install: https://www.docker.com/products/docker-desktop"
}

# -- Ollama --------------------------------------------------------------------
$OllamaOk = (Get-Command ollama -ErrorAction SilentlyContinue) -ne $null
if ($OllamaOk) {
    Ok "Ollama: $(ollama --version 2>$null)"
} elseif ($DockerOk) {
    Warn "Ollama not installed locally -- Docker will provide it"
} else {
    Warn "Ollama not found. Install: https://ollama.com/download"
}

# -- Bootstrap RAG seeds (fresh clones only) ----------------------------------
$RagDb = Join-Path $NokidoDir "RAG\embeddings.db"
if (-not (Test-Path $RagDb) -or (Get-Item $RagDb).Length -lt 1MB) {
    Write-Host "  Fresh DB detected -- bootstrapping from seed/*.jsonl..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Path (Join-Path $NokidoDir "RAG") -Force | Out-Null
    try {
        & $Python (Join-Path $NokidoDir "tools\forge_db_bootstrap.py")
        Ok "RAG seeds imported (~3k chunks bootstrap)"
        Warn "Embeddings are generated lazily by brain_worker -- first searches may be slow"
    } catch {
        Warn "Seed bootstrap failed -- run manually: python tools/forge_db_bootstrap.py"
    }
} else {
    Ok "RAG/embeddings.db already populated -- skipping bootstrap"
}

# -- .mcp.json bootstrap (Claude Code / Cline / VSCode MCP clients) ----------
# .mcp.json.example ships with placeholder bearers. forge_mcp_json_sync.py
# reads vault DPAPI -> writes the real Bearer tokens per agent.
$McpJson    = Join-Path $NokidoDir ".mcp.json"
$McpExample = Join-Path $NokidoDir ".mcp.json.example"
if (-not (Test-Path $McpJson) -and (Test-Path $McpExample)) {
    Write-Host "  Creating .mcp.json from template..." -ForegroundColor Cyan
    Copy-Item -Path $McpExample -Destination $McpJson
    try {
        & $Python (Join-Path $NokidoDir "tools\forge_mcp_json_sync.py") --path $McpJson
        Ok ".mcp.json bootstrapped (Bearer tokens read from vault DPAPI)"
    } catch {
        Warn ".mcp.json created but vault tokens missing -- run vault seed first:"
        Warn "  $Python tools/forge_vault_seed_agent_tokens.py --from-env-file Nokido.env"
        Warn "  $Python tools/forge_mcp_json_sync.py --path $McpJson"
    }
}

# -- Propagate MCP to ALL installed CLIs (.mcp.json above = Claude Code/Cline/VSCode only) --
# forge_client_bootstrap propagates to the OTHERS: Gemini/agy, Codex, Claude Desktop.
$propMcp = $true
if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    $a = Read-Host "  Propager la config MCP Nokido a tes autres CLI (Gemini/agy, Codex, Claude Desktop) ? [Y/n]"
    if ($a -match '^[nN]') { $propMcp = $false }
}
if ($propMcp) {
    Write-Host "  Propagation MCP -> CLI installes (forge_client_bootstrap --apply)..." -ForegroundColor Cyan
    & $Python (Join-Path $NokidoDir "tools\forge_client_bootstrap.py") --apply
    if ($LASTEXITCODE -eq 0) { Ok "Config MCP propagee (token + config MCP + skills par CLI detecte)." }
    else { Warn "Bootstrap partiel - relance: $Python tools/forge_client_bootstrap.py --apply" }
} else { Write-Host "  Propagation MCP CLI sautee." }

# -- Comptes d'execution des services runAs (admin) ---------------------------
# Decision owner du 2026-10-08 : l'INSTALLEUR cree les comptes, jamais de repli sous le compte courant.
# LaForgeSbxOffline (loopback seul), LaForgeSbxOnline (sortie reseau), LaForgeTrusted (tier trusted), leurs groupes,
# le droit d'ouverture en batch, les ACL du depot et de l'interpreteur, le pare-feu, et les mots de passe scelles
# en DPAPI machine (sandbox\.sandbox_creds) que le lanceur runAs relit.
# Une seule implementation : tools\forge_sandbox_setup.py (idempotent). La version qui vivait ici perdait les mots
# de passe (aucun compte n'etait ouvrable par le lanceur), ne creait ni LaForgeTrusted ni le droit batch, et passait
# un NOM la ou le SDDL du pare-feu attend un SID, erreur avalee (2026-10-09). -WithSandboxUsers reste accepte.
$isAdmin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
    Write-Host "  Comptes d'execution + ACL (forge_sandbox_setup)..." -ForegroundColor Cyan
    & $Python (Join-Path $NokidoDir "tools\forge_sandbox_setup.py")
    if ($LASTEXITCODE -eq 0) { Ok "Comptes LaForgeSbxOffline / LaForgeSbxOnline / LaForgeTrusted et ACL poses." }
    else { Warn "Provisionnement des comptes en echec (rc=$LASTEXITCODE) : les services runAs ne demarreront pas." }
    # Coffre d'une machine NEUVE (decision owner du 2026-10-09) : secrets generes au coffre RESERVE sous SYSTEM (jamais
    # affiches), cle persona TPM, jetons d'agents ; codes d'appariement des pairs affiches UNE fois, puis effaces.
    & $Python (Join-Path $NokidoDir "tools\install_boot_hook.py") --amorcer
    if ($LASTEXITCODE -eq 0) { Ok "Coffre amorce (secrets generes au coffre reserve, jamais affiches)." }
    else { Warn "Amorcage du coffre incomplet (rc=$LASTEXITCODE) : voir le journal ci-dessus." }
    $aNoter = Join-Path $env:ProgramData "Nokido\appariement_a_noter.txt"
    if (Test-Path $aNoter) {
        Write-Host ""
        Get-Content $aNoter | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow }
        Remove-Item $aNoter -Force
        Write-Host "  (affiches une seule fois : notez-les maintenant)" -ForegroundColor Yellow
        Write-Host ""
    }
    # Superviseur en tache planifiee SYSTEM au demarrage (decision owner du 2026-10-09) : seul SYSTEM peut lancer un
    # service sous un autre compte (CreateProcessAsUser). Refuse si le service NSSM LaForge-Master existe deja.
    & $Python (Join-Path $NokidoDir "tools\install_boot_hook.py") --installer
    if ($LASTEXITCODE -eq 0) { Ok "Superviseur LaForge-Master : tache planifiee SYSTEM enregistree et demarree." }
    else { Warn "Tache du superviseur NON enregistree (rc=$LASTEXITCODE) : voir le message ci-dessus." }
} else {
    Warn "Comptes d'execution NON crees : relancer install.ps1 en administrateur. Sans eux, les services runAs ne demarrent pas."
}

# -- Optional: bring up the Docker stack (containers by profile) -- opt-in / proposed --
$ComposeFile = Join-Path $NokidoDir "docker\nokido\docker-compose.yml"
$dcProfile = $DockerProfile
$dcUp = [bool]$DockerUp -or [bool]$dcProfile
$dcSearx = $false
if (-not $dcUp -and $DockerOk -and (Test-Path $ComposeFile) -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    Write-Host ""
    Write-Host "  Stack Docker Nokido (containers par profil) :" -ForegroundColor Cyan
    Write-Host "    core = laforge-hub + ollama"
    Write-Host "    full = core + deno-webhub + brain-worker"
    Write-Host "    all  = full + netcfg-agent + searxng + adminer"
    $c = Read-Host "  Demarrer la stack Docker maintenant ? [core/full/all/N]"
    if ($c -match '^(core|full|all)$') { $dcUp = $true; $dcProfile = $Matches[1] }
    if ($dcUp -and $dcProfile -ne "all") {
        $s = Read-Host "  Ajouter SearXNG (web_search/veille local) ? [y/N]"
        if ($s -match '^[yY]') { $dcSearx = $true }
    }
}
if ($dcUp) {
    if (-not $dcProfile) { $dcProfile = "core" }
    if (-not $DockerOk) {
        Warn "Docker indisponible -- installe Docker Desktop puis relance avec -DockerUp -DockerProfile $dcProfile."
    } elseif (-not (Test-Path $ComposeFile)) {
        Warn "Compose introuvable : $ComposeFile"
    } else {
        Write-Host "  docker compose --profile $dcProfile up -d ..." -ForegroundColor Cyan
        docker compose -f $ComposeFile --profile $dcProfile up -d
        if ($dcSearx) { docker compose -f $ComposeFile up -d searxng }
        if ($LASTEXITCODE -eq 0) {
            Ok "Stack Docker '$dcProfile' demarree."
            Write-Host "  Modele LLM : docker exec laforge-ollama ollama pull qwen2.5-coder:latest"
        } else { Warn "docker compose a renvoye une erreur -- verifie 'docker compose ... up -d' a la main." }
        Warn "  exegol (offensif) n'est PAS dans cette stack : il vient avec laforge-redteam (opt-in ci-dessous)."
    }
}

# -- Optional: at-rest encryption (VeraCrypt container for RAG/embeddings.db) -- opt-in / proposed --
$vcInstall = [bool]$WithAtRest
if (-not $vcInstall -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    Write-Host ""
    Warn "Module OPTIONNEL : chiffrement AT-REST (conteneur VeraCrypt pour RAG/embeddings.db + secrets)."
    Warn "  Protege tes donnees au repos (disque vole / backup). Cle au vault DPAPI, jamais en clair sur disque."
    $p = Read-Host "  Activer le chiffrement at-rest maintenant ? [y/N]"
    if ($p -match '^[yY]') { $vcInstall = $true }
}
if ($vcInstall) {
    $vcBin = "C:\Program Files\VeraCrypt\VeraCrypt.exe"
    if (-not (Test-Path $vcBin)) {
        Warn "VeraCrypt introuvable. Installe-le, puis relance avec -WithAtRest :"
        Warn "  winget install -e --id IDRIX.VeraCrypt"
        Warn "  (ou https://www.veracrypt.fr/en/Downloads.html)"
    } else {
        Write-Host "  Provisioning conteneur at-rest (init-key -> create -> migrate -> boot mount)..." -ForegroundColor Cyan
        & $Python (Join-Path $NokidoDir "tools\forge_at_rest_veracrypt.py") --init-key
        & $Python (Join-Path $NokidoDir "tools\forge_at_rest_veracrypt.py") --create --size-gb 16
        if ($LASTEXITCODE -eq 0) {
            & $Python (Join-Path $NokidoDir "tools\forge_at_rest_veracrypt.py") --migrate
            & $Python (Join-Path $NokidoDir "tools\forge_install_boot_mount.py") --install
            Ok "Chiffrement at-rest actif (conteneur monte au boot via tache SYSTEM)."
        } else {
            Warn "Creation du conteneur echouee. Relance manuellement :"
            Warn "  $Python tools\forge_at_rest_veracrypt.py --init-key"
            Warn "  $Python tools\forge_at_rest_veracrypt.py --create --size-gb 16"
            Warn "  $Python tools\forge_at_rest_veracrypt.py --migrate"
            Warn "  $Python tools\forge_install_boot_mount.py --install"
        }
    }
}

# -- Optional: laforge-redteam (OFFENSIVE / dual-use) -- opt-in / proposed --------
$rtInstall = [bool]$WithRedteam
if (-not $rtInstall -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    Write-Host ""
    Warn "Module OPTIONNEL : laforge-redteam (offensif / dual-use, depot prive, MCP dedie)."
    $p = Read-Host "  L'installer maintenant ? [y/N]"
    if ($p -match '^[yY]') { $rtInstall = $true }
}
if ($rtInstall) {
    Write-Host ""
    Warn "=== laforge-redteam -- OFFENSIVE / DUAL-USE MODULE ==="
    Warn "  exegol / CTF / exploit dev / recon / CVE -- separate PRIVATE repo, dedicated MCP (LAFORGE_REDTEAM_MCP_PORT)."
    Warn "  * AUTHORIZED USE ONLY: systems you own, with explicit written authorization,"
    Warn "    CTF, or security research. Unauthorized scanning/exploitation is ILLEGAL --"
    Warn "    you assume FULL legal responsibility."
    Warn "  * LLM POLICY: many providers (cloud + some local) REFUSE or degrade offensive"
    Warn "    requests. Redteam features routed to such models may be BLOCKED at the model"
    Warn "    layer -- prefer local uncensored models or expect refusals."
    Warn "  * NOT bundled by default -- installing it is your explicit choice."
    $consent = Read-Host "  Type EXACTLY 'I-UNDERSTAND' to install laforge-redteam"
    if ($consent -ceq "I-UNDERSTAND") {
        # Private repository: no default address (publication would rewrite it and break this file's published sha256).
        $repo = $env:LAFORGE_REDTEAM_REPO
        $dest = Join-Path (Split-Path $NokidoDir -Parent) "laforge-redteam"
        if (-not $repo) {
            Warn "LAFORGE_REDTEAM_REPO is not set: set it to the repository address you were given, then retry."
        } else {
            Write-Host "  Cloning $repo -> $dest (private; needs your git access)..."
            git clone $repo $dest
            if ($LASTEXITCODE -eq 0) { Ok "laforge-redteam cloned. Finish: cd $dest; .\install.ps1 (wires its dedicated MCP + token)." }
            else { Warn "Clone failed (access? URL?). Check LAFORGE_REDTEAM_REPO and retry, or clone manually." }
        }
    } else {
        Write-Host "  laforge-redteam skipped (no consent)."
    }
}

# -- Summary -------------------------------------------------------------------
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Installation complete."
Write-Host ""
Write-Host " Option A -- Docker (recommended):"
Write-Host "   cd docker\nokido"
Write-Host "   docker compose up -d"
Write-Host "   docker exec laforge-ollama ollama pull qwen2.5-coder:latest"
Write-Host ""
Write-Host " Option B -- Native (Windows):"
Write-Host "   ollama serve"
Write-Host "   $Python tools\nokido_hub.py"
Write-Host ""
Write-Host " Hub: http://localhost:8766"
Write-Host "========================================" -ForegroundColor Cyan
