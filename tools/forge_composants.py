"""forge_composants -- pose sur CETTE machine les composants natifs EPINGLES (distribution/packs/local-llm.toml).

Pourquoi un outil du produit (2026-10-09) : jusqu'ici seul le banc de mesure (tools/forge_install_acceptance.py)
savait telecharger, verifier et poser llama.cpp, Qdrant, Caddy et Ollama ; nokido-doctor ne faisait que les nommer
(« build epinglee a extraire dans runtime/ »). Une installation en une commande ne peut pas reposer sur un banc de
test : le banc appelle desormais CET outil, et mesure donc le produit. Rien n'est invente : chaque archive est
refusee si sa somme sha256 ou sa taille differe du manifeste.

Emplacements standard (ceux que nokido-doctor --ecrire-vars et services.toml attendent) :
  llama.cpp -> runtime/llama          Qdrant -> runtime/qdrant         Ollama -> runtime/ollama
  Caddy     -> sandbox/caddy[.exe] (+ certificat local et Caddyfile par les outils du produit)
  dispatcher Go -> go_services/forge_dispatcher/forge_dispatcher[.exe], construit avec le Go du PATH s'il existe,
                   sinon le toolchain epingle (runtime/go) ; module sans dependance, construction reproductible.

GARDE CHIFFREMENT AT-REST (decision owner du 2026-10-20). Avant TOUT poseur, l'outil verifie que VeraCrypt ou
cryptsetup est installe OU qu'un refus a deja ete consigne. Sans les deux : rc 2, rien de pose, et le message nomme
`--sans-chiffrement`. Avec ce drapeau, le refus est ECRIT (date, compte, motif via --motif-refus) puis l'installation
continue — c'est une decision de l'utilisateur, pas un silence. `--desinstaller` n'est jamais bloque : on ne refuse
pas de rendre ce qui existe deja.

   LAFORGE_PYTHON tools/forge_composants.py --tout
   LAFORGE_PYTHON tools/forge_composants.py --composant caddy --composant dispatcher
   LAFORGE_PYTHON tools/forge_composants.py --tout --sans-chiffrement --motif-refus "disque chiffre par le BIOS"
"""
from __future__ import annotations

__FORGE_COLOR__ = "infra/config : pose les composants natifs epingles (llama.cpp, Qdrant, Caddy, Ollama, dispatcher Go)"

import argparse
import hashlib
import http.client
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIN = os.name == "nt"
EXE = ".exe" if WIN else ""
DL = ROOT / "runtime" / "dl"
COMPOSANTS = ("deno", "llama", "qdrant", "caddy", "ollama", "dispatcher", "modeles", "connaissances", "jetons",
              "reglage_gpu")

_PREREQUIS = None


def prerequis():
    """Registre des prerequis externes (app/forge_install_prerequis.py), charge une fois par son chemin.

    C'est LUI qui sonde VeraCrypt/cryptsetup (mesure a trois etats) et qui range la fiche de refus : un seul endroit
    connait ces deux etats — ni copie ici, ni second fichier.
    """
    global _PREREQUIS
    if _PREREQUIS is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("forge_install_prerequis",
                                                      ROOT / "app" / "forge_install_prerequis.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _PREREQUIS = m
    return _PREREQUIS


def chiffrement_present() -> bool:
    """VeraCrypt / cryptsetup INSTALLES ici ? Seul PRESENT prouve ; un refus consigne compte pour le passeur."""
    m = prerequis()
    entree = next(e for e in m.PREREQUIS if e["cle"] == "chiffrement_at_rest")
    etat, _ = m._sonde_binaire(tuple(entree["binaires"]), tuple(entree.get("chemins_usuels", ())))
    return etat == m.PRESENT


def refus_chiffrement() -> dict | None:
    """Le refus du chiffrement at-rest deja consigne (fiche date/compte/motif), ou None."""
    return prerequis().refus_chiffrement()


def refus_perime() -> dict | None:
    """Refus consigne mais perime (30 jours) : la garde redemande."""
    return prerequis().refus_perime()


def consigner_refus_chiffrement(motif: str):
    """Ecrit la fiche du refus explicite — appele UNIQUEMENT derriere `--sans-chiffrement`."""
    return prerequis().consigner_refus_chiffrement(motif)


EXECUTEUR = subprocess.run  # substituable par les tests : aucune installation reelle sous NR


def systeme_nom() -> str:
    return platform.system()


def installer_chiffrement() -> tuple[bool, str]:
    """Provisionnement OPT-IN (drapeau --installer-chiffrement) : reutilise provisionner_chiffrement, qui n'agit
    qu'en CI ; ici le drapeau explicite fournit l'environnement CI. La commande est AFFICHEE avant d'etre jouee,
    puis chiffrement_present() est resonde."""
    spec = importlib.util.spec_from_file_location("forge_install_acceptance_prov",
                                                  ROOT / "tools" / "forge_install_acceptance.py")
    acc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(acc)

    def annonce(cmd, **kw):
        print("commande de provisionnement du chiffrement : %s" % " ".join(cmd))
        return EXECUTEUR(cmd, **kw)
    res = acc.provisionner_chiffrement(systeme_nom(), executer=annonce, env={"CI": "true"})
    if not res.get("tente"):
        return False, "aucune commande (%s)" % res.get("raison")
    if res.get("rc") != 0:
        return False, "commande en echec rc=%s %s" % (res.get("rc"), res.get("raison"))
    if not chiffrement_present():
        return False, "commande jouee (rc=0) mais chiffrement toujours ABSENT a la resonde"
    return True, "chiffrement pose"


def plateforme() -> str:
    machine = platform.machine().lower()
    if sys.platform == "darwin":
        return "macos-arm64" if machine in ("arm64", "aarch64") else "macos-x64"
    return ("windows" if WIN else "linux") + "-x64"


def composant(cid: str, pack: str = "local-llm") -> dict:
    with open(ROOT / "distribution" / "packs" / ("%s.toml" % pack), "rb") as fh:
        for c in tomllib.load(fh).get("composant", []):
            if c.get("id") == cid:
                return c
    raise LookupError("%s absent de %s.toml (non epingle)" % (cid, pack))


ESSAIS_TELECHARGEMENT = 6
DELAI_LECTURE_S = 120


def _recevoir(c: dict, dest: Path) -> None:
    """Recoit l'archive dans `<dest>.partiel`, REPREND ou la connexion s'est coupee, puis renomme.

    Mesure du 2026-12-23 (Installation complete, Windows) : Ollama coupe a 964 Mo sur 1 459 Mo, et `urlretrieve`
    perdait toute l'installation. Essais bornes ; un serveur qui ignore `Range` (200) fait repartir de zero.
    """
    partiel = dest.with_name(dest.name + ".partiel")
    partiel.unlink(missing_ok=True)   # un reste d'une autre version ne se melange pas a celle-ci
    recu, cause = 0, "aucune erreur, flux clos trop tot"
    for essai in range(ESSAIS_TELECHARGEMENT):
        if essai:
            time.sleep(min(2 ** essai, 30))
        req = urllib.request.Request(c["url"], headers={"Range": "bytes=%d-" % recu} if recu else {})
        try:
            with urllib.request.urlopen(req, timeout=DELAI_LECTURE_S) as r:
                reprise = recu > 0 and getattr(r, "status", None) == 206
                with open(partiel, "ab" if reprise else "wb") as fh:
                    while bloc := r.read(1 << 20):
                        fh.write(bloc)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code not in (408, 416, 429):
                raise                 # 403, 404 : reessayer n'y changera rien
            if e.code == 416:
                partiel.unlink(missing_ok=True)
            cause = "HTTP %d" % e.code
        except (OSError, http.client.HTTPException) as e:
            cause = "%s: %s" % (type(e).__name__, str(e)[:160])
        recu = partiel.stat().st_size if partiel.is_file() else 0
        if recu >= c["taille"]:
            os.replace(partiel, dest)   # la somme et la taille exacte sont jugees par `telecharger`
            return
    partiel.unlink(missing_ok=True)
    raise OSError("telechargement incomplet de %s : %d octets sur %d apres %d essais (%s)"
                  % (c["id"], recu, c["taille"], ESSAIS_TELECHARGEMENT, cause))


def telecharger(c: dict, dossier: Path = DL) -> Path:
    """Telecharge (en flux, sur disque) puis REFUSE toute somme ou taille differente du manifeste."""
    dest = dossier / Path(c["url"]).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not (dest.is_file() and dest.stat().st_size == c["taille"]):
        _recevoir(c, dest)
    h = hashlib.sha256()
    with open(dest, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 22), b""):
            h.update(b)
    if h.hexdigest() != c["sha256"] or dest.stat().st_size != c["taille"]:
        dest.unlink(missing_ok=True)
        raise ValueError("somme ou taille FAUSSE pour %s (refus, archive effacee)" % c["id"])
    return dest


def sh(cmd: list, timeout: int = 600, cwd=None, env=None) -> tuple:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, cwd=cwd,
                           env=None if env is None else dict(os.environ, **env))
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "%s: %s" % (type(e).__name__, e)


def extraire(arch: Path, cible: Path) -> None:
    """zip ; tar.gz/tgz (tarfile, filtre `data`) ; tar.zst (tar du systeme : Python 3.12 n'a pas zstd)."""
    cible.mkdir(parents=True, exist_ok=True)
    if arch.suffix == ".zip":
        zipfile.ZipFile(arch).extractall(cible)
    elif arch.name.endswith(".tar.zst"):
        rc, out = sh(["tar", "--zstd", "-xf", str(arch), "-C", str(cible)], timeout=1800)
        if rc:
            raise RuntimeError("tar --zstd : %s" % out[-400:])
    else:
        with tarfile.open(arch) as t:
            t.extractall(cible, filter="data")


def _executable(p: Path) -> None:
    if not WIN:
        p.chmod(0o755)


def poser_llama(dl: Path = DL) -> tuple:
    c = composant("llama-server-%s-cpu" % plateforme())
    extrait = dl / "llama_extrait"
    extraire(telecharger(c, dl), extrait)
    trouve = next(extrait.rglob("llama-server" + EXE), None)
    if not trouve:
        return False, "llama-server absent de l'archive"
    cible = ROOT / "runtime" / "llama"
    shutil.copytree(trouve.parent, cible, dirs_exist_ok=True)
    if not WIN:
        for p in cible.iterdir():
            p.chmod(0o755)
    exe = cible / trouve.name
    rc, out = sh([str(exe), "--version"], timeout=60, cwd=exe.parent)
    return rc == 0, {"binaire": str(exe), "version": out.strip()[-300:]}


def poser_qdrant(dl: Path = DL) -> tuple:
    cible = ROOT / "runtime" / "qdrant"
    extraire(telecharger(composant("qdrant-%s" % plateforme()), dl), cible)
    exe = cible / ("qdrant" + EXE)
    if not exe.is_file():
        return False, "binaire absent de l'archive : %s" % sorted(p.name for p in cible.iterdir())[:20]
    _executable(exe)
    rc, out = sh([str(exe), "--version"], timeout=60, cwd=cible)
    return rc == 0, out.strip()[-300:]


def poser_caddy(dl: Path = DL) -> tuple:
    """Binaire dans sandbox/ (ou l'attendent services.toml et forge_tls_caddy), puis les OUTILS du produit :
    certificat local (forge_gen_tls_cert) et Caddyfile en loopback (forge_tls_caddy --write-config)."""
    extrait = dl / "caddy_extrait"
    extraire(telecharger(composant("caddy-%s" % plateforme()), dl), extrait)
    trouve = next(extrait.rglob("caddy" + EXE), None)
    if not trouve:
        return False, "caddy%s absent de l'archive" % EXE
    exe = ROOT / "sandbox" / ("caddy" + EXE)
    exe.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(trouve, exe)
    _executable(exe)
    rc_c, out_c = sh([sys.executable, "tools/forge_gen_tls_cert.py"], timeout=120, cwd=ROOT)
    rc_w, out_w = sh([sys.executable, "tools/forge_tls_caddy.py", "--write-config"], timeout=60, cwd=ROOT)
    rc_v, out_v = sh([str(exe), "version"], timeout=60)
    ok = rc_c == 0 and rc_w == 0 and rc_v == 0
    return ok, {"version": out_v.strip()[-120:], "certificat_rc": rc_c, "caddyfile_rc": rc_w,
                "detail": (out_c + out_w)[-400:] if not ok else ""}


def poser_ollama(dl: Path = DL) -> tuple:
    cible = ROOT / "runtime" / "ollama"
    extraire(telecharger(composant("ollama-%s" % plateforme()), dl), cible)
    nom = "ollama" + EXE
    exe = next((p for p in (cible / nom, cible / "bin" / nom) if p.is_file()), None) or next(cible.rglob(nom), None)
    if not exe:
        return False, "%s absent de l'archive" % nom
    _executable(exe)
    rc, out = sh([str(exe), "--version"], timeout=60)
    return rc == 0, {"binaire": str(exe.relative_to(ROOT)), "version": out.strip()[-160:]}


def _go(dl: Path = DL) -> tuple:
    """Le Go du PATH s'il existe, sinon le toolchain epingle extrait dans runtime/go. Rend (chemin, provenance)."""
    trouve = shutil.which("go")
    if trouve:
        return trouve, "PATH"
    exe = ROOT / "runtime" / "go" / "bin" / ("go" + EXE)
    if not exe.is_file():
        extraire(telecharger(composant("go-toolchain-%s" % plateforme()), dl), ROOT / "runtime")
    return str(exe), "toolchain epingle (runtime/go)"


def construire_dispatcher(dl: Path = DL) -> tuple:
    """Construit go_services/forge_dispatcher (module SANS dependance) : -trimpath et -buildvcs=false rendent la
    construction reproductible et independante du proprietaire du depot (git « dubious ownership », 2026-09-18)."""
    src = ROOT / "go_services" / "forge_dispatcher"
    sortie = src / ("forge_dispatcher" + EXE)
    go, provenance = _go(dl)
    env = {"GOCACHE": str(ROOT / "sandbox" / "gocache"), "CGO_ENABLED": "0"}
    rc, out = sh([go, "build", "-trimpath", "-buildvcs=false", "-o", str(sortie), "."], timeout=900, cwd=src, env=env)
    ok = rc == 0 and sortie.is_file()
    return ok, {"go": provenance, "binaire": str(sortie.relative_to(ROOT)) if ok else None,
                "detail": "" if ok else out[-600:]}


def poser_deno(dl: Path = DL) -> tuple:
    """Deno epingle (superviseur de l'organisme) a son emplacement STANDARD, ~/.deno/bin -- celui de l'installeur
    officiel, ou nokido-doctor et --ecrire-vars le cherchent deja. Un deno deja present n'est pas remplace."""
    present = shutil.which("deno")
    cible = Path.home() / ".deno" / "bin"
    exe = Path(present) if present else cible / ("deno" + EXE)
    if not exe.is_file():
        extraire(telecharger(composant("deno-%s" % plateforme()), dl), cible)
    if not exe.is_file():
        return False, "binaire absent de l'archive : %s" % sorted(p.name for p in cible.iterdir())[:20]
    _executable(exe)
    rc, out = sh([str(exe), "--version"], timeout=60)
    return rc == 0, "%s%s" % ("deja present, " if present else "", out.strip()[-200:])


MODELES = ("bge-m3-Q8_0.gguf", "bge-reranker-v2-m3-Q8_0.gguf")


def poser_modeles(dl: Path = DL) -> tuple:
    """Les modeles de poids EPINGLES (embedder :8099, reranking), la ou nokido-doctor et services.toml les
    attendent. Jusqu'au 13/10 seul le banc de mesure savait les poser : un utilisateur pip n'avait aucune commande."""
    cible = ROOT / "data" / "llm_models"
    poses = []
    for cid in MODELES:
        c = composant(cid)
        if Path(c["url"].split("?", 1)[0]).name != cid:
            return False, "l'URL de %s ne finit pas par son nom : %s" % (cid, c["url"][-90:])
        telecharger(c, cible)
        poses.append(cid)
    return True, "sommes verifiees, poses dans %s : %s" % (cible, poses)


def poser_connaissances(dl: Path = DL) -> tuple:
    """Le Knowledge Pack (fragments PROUVES publics, vecteurs bge-m3 precalcules) dans la base RAG. Owner 13/10 :
    « certains elements du RAG doivent etre presents via l'installeur ». Schema d'abord (forge_db_bootstrap),
    puis import depuis la release publique (la derniere, ou NOKIDO_PACK_VERSION). Juge sur « inserted », pas sur rc."""
    rc, out = sh([sys.executable, str(ROOT / "tools" / "forge_db_bootstrap.py")], timeout=900, cwd=ROOT)
    if rc:
        return False, "schema de la base : %s" % out[-500:]
    # Pack CANDIDAT (owner 16/10 : livrables 3 OS fonctionnels E2E) : la repetition importe le fichier de la release
    # BROUILLON, recupere par le workflow, et non une release publiee -- 0.20.12 a ete essayee avec le pack 0.20.9.
    fichier = os.environ.get("NOKIDO_PACK_FICHIER", "")
    imp = [sys.executable, str(ROOT / "tools" / "forge_knowledge_pack_import.py")]
    if fichier:
        if not Path(fichier).is_file():
            return False, "pack candidat ABSENT : NOKIDO_PACK_FICHIER=%s" % fichier
        sha = os.environ.get("NOKIDO_PACK_SHA256", "")
        rc, out = sh(imp + ["--from", fichier] + (["--expect-sha256", sha] if sha else []), timeout=1800, cwd=ROOT)
        return rc == 0 and '"inserted"' in out, "pack CANDIDAT %s : %s" % (Path(fichier).name, out[-560:])
    version = os.environ.get("NOKIDO_PACK_VERSION", "")
    rc, out = sh(imp + ["--download"] + (["--version", version] if version else []), timeout=1800, cwd=ROOT)
    return rc == 0 and '"inserted"' in out, out[-600:]


# Decision owner 13/10 : l'humain d'une installation neuve recoit une identite EXISTANTE de rang 2 (ask exige 2 ; un
# appelant anonyme local est au rang 3). Rien ne s'ouvre aux anonymes.
AGENT_LOCAL = "EDITOR"


def poser_jetons(dl: Path = DL) -> tuple:
    """Le jeton DERIVE du premier client humain (FORGE_TOKEN_EDITOR) seme au coffre s'il manque : jamais ecrase,
    jamais affiche, relu sans sortir du processus. Le CLI `nokido` le presente lui-meme : l'utilisateur n'a aucun
    jeton a copier. Le hub lit les jetons a son DEMARRAGE : semer avant de le lancer."""
    # --from-registre : EDITOR vit dans config/agent_identities.json, PAS dans la liste figee du generateur. Sans lui,
    # le semis rendait rc 0 en ne posant RIEN (« AGENT(S) NON TROUVE(S) ») -- parcours paquet 3 OS du 13/10.
    seme = [sys.executable, str(ROOT / "tools" / "forge_vault_seed_agent_tokens.py"),
            "--generate-missing", "--from-registre", "--agents", AGENT_LOCAL]
    rc, out = sh(seme, timeout=180, cwd=ROOT)
    relu = "from nokido_agent.app.forge_secrets import get_secret as g; import sys; sys.exit(0 if g(%r) else 3)" % (
        "FORGE_TOKEN_" + AGENT_LOCAL)
    rc2, _ = sh([sys.executable, "-c", relu], timeout=120, cwd=ROOT)
    etat = {0: "PRESENT", 3: "ABSENT"}.get(rc2, "ILLISIBLE (rc %s)" % rc2)
    return rc == 0 and rc2 == 0, "semis rc %s ; jeton %s %s ; %s" % (rc, AGENT_LOCAL, etat, out[-240:])


# ── Reglage GPU automatique (29/10, GO owner) : proposer() promu, applique a la distribution ─────────────────────
# Retour arriere : retirer la cle OLLAMA_IGPU_ENABLE (et les autres cles posees) du bloc NokidoOllama du services.toml
# INSTALLE, puis recreer chaque fiche depuis runtime/reglage_gpu/fiche_avant_<modele>.json (POST /api/create avec les
# parametres sauvegardes). Le services.toml du DEPOT de developpement n'est jamais ecrit.
def _parametres_fiche(texte: str) -> dict:
    """/api/show `parameters` (« cle   valeur » par ligne) -> dict ; `stop` repete -> liste."""
    import json as _j
    out: dict = {}
    for ligne in (texte or "").splitlines():
        p = ligne.strip().split(None, 1)
        if len(p) != 2:
            continue
        k, v = p
        if v.startswith('"'):
            v = _j.loads(v)
        else:
            try:
                v = int(v)
            except ValueError:
                try:
                    v = float(v)
                except ValueError:  # muet-ok : valeur non numerique conservee telle quelle (texte)
                    pass
        if k in out:
            out[k] = (out[k] if isinstance(out[k], list) else [out[k]]) + [v]
        else:
            out[k] = v
    return out


def _bloc_ollama(lignes: list) -> tuple:
    """(debut_nom, fin_exclu, index_ligne_env|None) du bloc [[service]] NokidoOllama."""
    deb = next((i for i, l in enumerate(lignes) if l.strip().replace(" ", "") == 'name="NokidoOllama"'), None)
    if deb is None:
        raise ValueError("bloc NokidoOllama absent du services.toml")
    fin = next((i for i in range(deb + 1, len(lignes)) if lignes[i].startswith("[[")), len(lignes))
    env = next((i for i in range(deb, fin) if lignes[i].lstrip().startswith("env") and "{" in lignes[i]), None)
    return deb, fin, env


def _env_ollama(services: Path) -> dict:
    lignes = services.read_text(encoding="utf-8").splitlines()
    _, _, ie = _bloc_ollama(lignes)
    return tomllib.loads(lignes[ie].strip())["env"] if ie is not None else {}


def _refuser_depot_de_dev(services: Path) -> None:
    if services.resolve() == (ROOT / "proxy_deno" / "core" / "services.toml").resolve() and (ROOT / ".git").exists():
        raise ValueError("services.toml du depot de developpement : jamais ecrit par l'installation")


def _http_ollama(chemin: str, charge: dict) -> dict:
    import json as _j
    hote = os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434"
    base = hote if hote.startswith("http") else "http://" + hote
    req = urllib.request.Request(base.rstrip("/") + chemin, data=_j.dumps(charge).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return _j.loads(r.read() or b"{}")


def appliquer_reglage_gpu(proposition: dict, services: Path, http=None, journal: Path | None = None) -> dict:
    """Applique {env, num_gpu_par_modele, motifs} : env -> services.toml INSTALLE, num_gpu -> fiches (/api/create,
    parametres existants CONSERVES, fiche d'avant sauvegardee). Idempotent. Rien a regler -> rien d'ecrit, motif dit."""
    import json as _j
    services = Path(services)
    _refuser_depot_de_dev(services)
    http = http or _http_ollama
    journal = Path(journal) if journal else ROOT / "runtime" / "reglage_gpu"
    motifs = list(proposition.get("motifs") or [])
    res = {"env_ecrit": [], "fiches": [], "motifs": motifs, "inchange": True}
    env = proposition.get("env") or {}
    if env:
        lignes = services.read_text(encoding="utf-8").splitlines()
        _, fin, ie = _bloc_ollama(lignes)
        actuel = tomllib.loads(lignes[ie].strip())["env"] if ie is not None else {}
        nouveau = {k: str(v) for k, v in env.items() if actuel.get(k) != str(v)}
        if nouveau:
            fusion = {**actuel, **nouveau}
            ligne = "env = { %s }" % ", ".join("%s = %s" % (k, _j.dumps(v)) for k, v in fusion.items())
            if ie is None:
                lignes.insert(fin, ligne)
            else:
                lignes[ie] = ligne
            services.write_text("\n".join(lignes) + "\n", encoding="utf-8")
            res["env_ecrit"] = sorted(nouveau)
            res["inchange"] = False
            motifs.append("services.toml installe : cles posees %s" % sorted(nouveau))
    for modele, ng in (proposition.get("num_gpu_par_modele") or {}).items():
        try:
            params = _parametres_fiche(http("/api/show", {"model": modele}).get("parameters", ""))
        except Exception as e:  # noqa: BLE001 -- fiche illisible : on ne touche pas, motif dit
            motifs.append("fiche de %s illisible (%s) : num_gpu non applique" % (modele, type(e).__name__))
            continue
        if params.get("num_gpu") == ng:
            continue
        journal.mkdir(parents=True, exist_ok=True)
        (journal / ("fiche_avant_%s.json" % modele.replace(":", "_").replace("/", "_"))).write_text(
            _j.dumps({"model": modele, "parameters": params}, ensure_ascii=False, indent=1), encoding="utf-8")
        http("/api/create", {"model": modele, "from": modele, "parameters": {**params, "num_gpu": ng}, "stream": False})
        res["fiches"].append(modele)
        res["inchange"] = False
        motifs.append("fiche %s : num_gpu %s (parametres conserves)" % (modele, ng))
    if not env and not proposition.get("num_gpu_par_modele"):
        motifs.append("aucun reglage a appliquer")
    return res


def verifier_reglage_gpu(proposition: dict, services: Path, http=None, journal_ollama: str | None = None) -> dict:
    """Recette du livrable : (a) services.toml installe contient la proposition ; (b) fiches portent num_gpu attendu ;
    (c) library=Vulkan vu au journal d'Ollama quand l'iGPU est active. Ecart = FAIL."""
    http = http or _http_ollama
    ecarts = []
    try:
        actuel = _env_ollama(Path(services))
    except Exception as e:  # noqa: BLE001
        actuel = {}
        ecarts.append("services.toml illisible (%s)" % type(e).__name__)
    for k, v in (proposition.get("env") or {}).items():
        if actuel.get(k) != str(v):
            ecarts.append("(a) %s attendu %s, installe %s" % (k, v, actuel.get(k)))
    for modele, ng in (proposition.get("num_gpu_par_modele") or {}).items():
        try:
            vu = _parametres_fiche(http("/api/show", {"model": modele}).get("parameters", "")).get("num_gpu")
        except Exception as e:  # noqa: BLE001
            vu = "illisible (%s)" % type(e).__name__
        if vu != ng:
            ecarts.append("(b) %s num_gpu attendu %s, vu %s" % (modele, ng, vu))
    if (proposition.get("env") or {}).get("OLLAMA_IGPU_ENABLE") == "1":
        if journal_ollama is None or "library=Vulkan" not in journal_ollama:
            ecarts.append("(c) library=Vulkan absent du journal d'Ollama")
    return {"etat": "FAIL" if ecarts else "PASS", "ecarts": ecarts,
            "detail": "; ".join(ecarts) or "proposition presente, fiches conformes"}


def poser_reglage_gpu(dl: Path = DL) -> tuple:
    """Poseur : proposer() sur la machine cible -> services.toml installe + fiches. GPU inconnu / modeles illisibles :
    aucun reglage, motif dit."""
    try:
        from nokido_agent.app.forge_host_capabilities import proposer
    except ImportError:
        spec = importlib.util.spec_from_file_location("forge_host_capabilities", ROOT / "app" / "forge_host_capabilities.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        proposer = mod.proposer
    prop = proposer()["proposition"]
    res = appliquer_reglage_gpu(prop, ROOT / "proxy_deno" / "core" / "services.toml")
    journal = ROOT / "runtime" / "reglage_gpu"
    journal.mkdir(parents=True, exist_ok=True)
    import json as _j
    (journal / "proposition.json").write_text(_j.dumps({"proposition": prop, "resultat": res}, ensure_ascii=False,
                                                         indent=1), encoding="utf-8")
    return True, {"env_ecrit": res["env_ecrit"], "fiches": res["fiches"], "motifs": res["motifs"][-6:]}


POSEURS = {"llama": poser_llama, "qdrant": poser_qdrant, "caddy": poser_caddy, "ollama": poser_ollama,
           "dispatcher": construire_dispatcher, "modeles": poser_modeles, "connaissances": poser_connaissances,
           "deno": poser_deno, "jetons": poser_jetons, "reglage_gpu": poser_reglage_gpu}


def desinstaller(purger: bool = False) -> int:
    """Avant `pip uninstall` (README) : retire les liens de donnees du paquet et ce que l'installeur a CONSTRUIT dans
    son dossier (binaire du dispatcher) ; `purger` efface aussi les donnees de l'utilisateur. Refuse dans un clone :
    le poste de developpement n'a rien a desinstaller."""
    from nokido_agent.app.forge_db_path import _installe, retirer_donnees

    if not _installe(ROOT):
        print("clone de developpement (%s) : rien a desinstaller" % ROOT)
        return 2
    construit = ROOT / "go_services" / "forge_dispatcher" / ("forge_dispatcher" + EXE)
    if construit.is_file():
        construit.unlink()
        print("  dispatcher  binaire construit retire")
    fait = retirer_donnees(ROOT, purger=purger)
    for cle, valeur in fait.items():
        print("  %-11s %s" % (cle, valeur))
    rate = [v for v in fait.values() if str(v).startswith(("ECHEC", "REFUSEE", "PARTIELLE"))]
    return 1 if rate else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tout", action="store_true", help="tous les composants de cette plateforme")
    ap.add_argument("--composant", action="append", choices=COMPOSANTS, default=[])
    ap.add_argument("--desinstaller", action="store_true",
                    help="avant `pip uninstall` : retire les liens de donnees et les binaires construits dans le paquet")
    ap.add_argument("--purger", action="store_true", help="avec --desinstaller : efface aussi les donnees de l'utilisateur")
    ap.add_argument("--sans-chiffrement", action="store_true",
                    help="refus EXPLICITE du chiffrement at-rest : la decision est consignee (date, compte, motif) "
                         "puis l'installation continue")
    ap.add_argument("--installer-chiffrement", action="store_true",
                    help="provisionne VeraCrypt (windows/macos) ou cryptsetup (linux) AVANT la garde : la commande est "
                         "affichee puis jouee, jamais d'installation sans ce drapeau")
    ap.add_argument("--motif-refus", default="",
                    help="motif du refus, ecrit avec --sans-chiffrement : un refus sans raison ecrite n'est pas une "
                         "decision")
    a = ap.parse_args(argv)
    if a.desinstaller:
        return desinstaller(a.purger)
    if a.purger:
        ap.error("--purger s'emploie avec --desinstaller")
    noms = list(COMPOSANTS) if a.tout else a.composant
    if not noms:
        ap.error("--tout ou --composant")
    print("plateforme : %s" % plateforme())
    # Garde chiffrement at-rest (decision owner 20/10) : TOUJOURS avant le premier poseur — un composant pose en
    # clair apres un autre n'est deja plus corrigeable proprement. La desinstallation n'est jamais soumise a la garde.
    fiche_refus = refus_chiffrement()
    if a.installer_chiffrement and not chiffrement_present():
        ok_inst, detail_inst = installer_chiffrement()
        if not ok_inst:
            print("--installer-chiffrement ECHEC : %s ; installation ARRETEE avant tout poseur." % detail_inst,
                  file=sys.stderr)
            return 2
    if not chiffrement_present() and not fiche_refus:
        if not a.sans_chiffrement:
            vieux = refus_perime()
            if vieux:
                print("refus du chiffrement at-rest PERIME : prononce le %s, echeance le %s (duree %s jours). "
                      "Chiffrez, ou renouvelez avec --sans-chiffrement et un motif." % (
                          vieux.get("date"), vieux.get("echeance"), prerequis().DUREE_REFUS_JOURS),
                      file=sys.stderr)
            print("chiffrement at-rest ABSENT (VeraCrypt ou cryptsetup) et aucun refus consigne : installation "
                  "ARRETEE avant tout poseur. Installez VeraCrypt (windows/macos) ou cryptsetup (linux), "
                  "demandez le provisionnement avec --installer-chiffrement, ou "
                  "prononcez un refus explicite avec --sans-chiffrement (il sera consigne : date, compte, motif).",
                  file=sys.stderr)
            return 2
        consigner_refus_chiffrement(a.motif_refus or "refus explicite (--sans-chiffrement)")
    elif fiche_refus:
        print("refus du chiffrement at-rest DEJA CONSIGNE (motif : %s, le %s) : il reste visible dans le bilan, "
              "ici on pose." % (fiche_refus.get("motif"), fiche_refus.get("date")))
    rc = 0
    for nom in noms:
        try:
            ok, detail = POSEURS[nom]()
        except Exception as e:  # noqa: BLE001 -- un composant en echec est DIT, les autres continuent
            ok, detail = False, "%s: %s" % (type(e).__name__, str(e)[:300])
        print("  %-11s %s  %s" % (nom, "OK" if ok else "ECHEC", str(detail)[:300]))
        rc = rc or (0 if ok else 1)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
