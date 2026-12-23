# -*- coding: utf-8 -*-
"""Front ACP du web hub : sessions, flux, permissions.

Lit les journaux de tools/forge_acp_router.py (logs/acp_router/<session>.jsonl) et la file
sandbox/acp_permissions/<id>.json. Seule ecriture : la decision d'une permission, deleguee a
forge_acp_router.decider(). Cette ecriture exige un jeton ADMIN, sans derogation loopback :
un agent local ne doit pas approuver sa propre demande.

Livraison CLAUDE_HEADLESS f18445701 (ROUGE 4a468da9a), integree par governed_edit.
"""
from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app.web_hub.auth import origine_ecriture, schema_ecriture

log = logging.getLogger("nokido.hub.acp")

router = APIRouter()

ROOT = Path(__file__).resolve().parents[2]   # CODE (tools/) : suit le paquet


def _racine_donnees() -> Path:
    """Les DONNEES (journaux, permissions, tasks.db) suivent forge_db_path.racine_donnees(), jamais
    __file__ (cliquet racine_donnees)."""
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
    except ImportError:
        from forge_db_path import racine_donnees
    return racine_donnees()


_DONNEES = _racine_donnees()
LOG_DIR = _DONNEES / "logs" / "acp_router"
PERMISSIONS_DIR = _DONNEES / "sandbox" / "acp_permissions"
TASKS_DB = _DONNEES / "sandbox" / "tasks.db"  # taches ANTIGRAVITY (hors ACP), lues en lecture seule
# Pouls du worker qui tient les sessions vivantes (tools/forge_acp_worker.py `_heartbeat` -> beat_daemon).
WORKER_HEARTBEAT = _DONNEES / "sandbox" / "acp_worker.heartbeat"
WORKER_VIVANT_S = 120  # la boucle du worker bat toutes les ~3 s : 2 min sans pouls = pas vivant
FERMANTS = ("fermee",)
OUVRANTS = ("ouverte", "reprise", "pool_reutilisee")
MAX_HISTO = 20
MAX_LECTURE = 2 * 1024 * 1024  # octets lus au plus par journal
_BLOC = 64 * 1024
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")


def _id_valide(ident: str) -> bool:
    return bool(ident) and ".." not in ident and bool(_ID_RE.match(ident))


def _est_admin(request: Request) -> bool:
    """Owner prouve, aucune exception d'adresse source : jeton admin brut, OU session JWT (delivree seulement
    apres login au jeton admin) REVERIFIEE ici -- jamais l'en-tete X-LaForge-User. Auth desactivee = refus.
    Recette owner 28/10 : le jeton brut seul rendait 401 a la session du navigateur."""
    from app.web_hub import app as hub  # import tardif : app.py inclut ce module

    jeton = hub.extract_token(dict(request.headers), request.cookies)
    if not jeton:
        return False
    if hub.admin_token_ok(hub.AUTH_CFG, jeton):
        return True
    if not getattr(hub.AUTH_CFG, "enabled", False):
        return False
    return bool(hub.verify_token(hub.AUTH_CFG, jeton))


def _par_cookie(request: Request) -> bool:
    """Vrai si l'authentification vient du cookie de session (navigateur), pas d'un en-tete Authorization."""
    if not request.cookies:
        return False
    from app.web_hub import app as hub  # import tardif : app.py inclut ce module

    nom = getattr(hub, "_COOKIE_NAME", None)
    if not nom or nom not in request.cookies:
        return False
    return not (request.headers.get("authorization") or "").strip()


def _meme_origine(request: Request) -> bool:
    """Defense CSRF d'une ecriture authentifiee par cookie (owner 28/10 « conforme RFC, n'abaisse pas la
    securite ») : SameSite=Lax ne protege pas d'une page servie sur 127.0.0.1:<autre port> (meme SITE). Origine
    EXACTE exigee (RFC 6454 : schema + hote + port) et Fetch Metadata `Sec-Fetch-Site: same-origin` si present."""
    ok, _ = origine_ecriture(
        request.method,
        dict(request.headers),
        schema_ecriture(request.url.scheme, request.url.netloc),
        request.url.netloc,
        strict=True,
    )
    return ok


def _lire_queue(path, n: int) -> list:
    """n dernieres lignes JSON, lues depuis la fin, au plus MAX_LECTURE octets."""
    n = max(1, int(n))
    with open(path, "rb") as f:
        f.seek(0, 2)
        pos = f.tell()
        buf = b""
        lu = 0
        while pos > 0 and lu < MAX_LECTURE and buf.count(b"\n") <= n:
            taille = min(_BLOC, pos, MAX_LECTURE - lu)
            pos -= taille
            f.seek(pos)
            buf = f.read(taille) + buf
            lu += taille
    lignes = buf.split(b"\n")
    if pos > 0:
        lignes = lignes[1:]  # premiere ligne probablement tronquee
    out = []
    for brut in lignes[-(n + 1):]:
        if not brut.strip():
            continue
        try:
            out.append(json.loads(brut.decode("utf-8", "replace")))
        except ValueError:
            log.warning("ligne de journal illisible ignoree dans %s", str(path).replace("\r", "\\r").replace("\n", "\\n"))
    return out[-n:]


# Audit CF19C F-48de4f996b : /api/acp/sessions recomptait chaque journal jusqu'a EOF a chaque requete.
# Cache par chemin : (octets deja comptes, mtime_ns, lignes). Journal append-only : on ne relit que la suite ;
# un journal plus court que la part comptee (tronque, remplace) est recompte depuis le debut.
_CACHE_COMPTE: dict = {}
_CACHE_COMPTE_MAX = 512


def _compter_lignes(path) -> int:
    """Comptage incremental par blocs de 64 Ko : memoire constante, seuls les octets ajoutes sont relus."""
    cle = str(path)
    st = Path(path).stat()
    prec = _CACHE_COMPTE.get(cle)
    if prec and prec[0] == st.st_size and prec[1] == st.st_mtime_ns:
        return prec[2]
    decalage, total = (prec[0], prec[2]) if prec and prec[0] <= st.st_size else (0, 0)
    with open(path, "rb") as f:
        f.seek(decalage)
        while True:
            bloc = f.read(_BLOC)
            if not bloc:
                break
            total += bloc.count(b"\n")
            decalage += len(bloc)
    if len(_CACHE_COMPTE) >= _CACHE_COMPTE_MAX and cle not in _CACHE_COMPTE:
        _CACHE_COMPTE.clear()
    _CACHE_COMPTE[cle] = (decalage, st.st_mtime_ns, total)
    return total


def _etat_session(queue: list) -> str:
    """FERMEE si le journal porte `fermee` apres la derniere ouverture/reprise ; sinon NON FERMEE (le journal seul
    ne prouve pas qu'elle vit : le nombre de sessions VIVANTES vient du pouls du worker, /api/acp/etat)."""
    for ligne in reversed(queue):
        kind = ligne.get("kind") if isinstance(ligne, dict) else None
        if kind in FERMANTS:
            return "FERMEE"
        if kind in OUVRANTS:
            return "NON FERMEE"
    return "NON FERMEE"


def _etat_croise(etat_journal: str, pouls: dict) -> str:
    """Croise l'etat du JOURNAL avec le pouls du worker (08/12, NR test_acp_sessions_orphelines_nr).

    Liste BLANCHE : « NON FERMEE » (peut vivre) seulement si le worker est vivant ET porte au moins une session.
    Worker muet ou zero session vive = ORPHELINE (le routeur repond « session inconnue » a op=fermer).
    Pouls illisible = ILLISIBLE : ni vivante ni morte.
    """
    if etat_journal != "NON FERMEE":
        return etat_journal
    if not pouls.get("lisible"):
        return "ILLISIBLE"
    try:
        vives = int(pouls.get("sessions") or 0)
    except (TypeError, ValueError):  # muet-ok : compte de sessions illisible -> etat ILLISIBLE affiche, jamais avale
        return "ILLISIBLE"
    return "NON FERMEE" if pouls.get("vivant") and vives > 0 else "ORPHELINE"


def _pouls_worker() -> dict:
    """Pouls REEL du worker ACP ; absent ou illisible = dit, jamais un faux zero."""
    import time as _t
    from datetime import datetime

    try:
        j = json.loads(WORKER_HEARTBEAT.read_text(encoding="utf-8"))
        age = _t.time() - datetime.strptime(str(j.get("ts")), "%Y-%m-%dT%H:%M:%S").timestamp()
    except FileNotFoundError:
        return {"lisible": False, "raison": "pouls absent (%s) : worker jamais lance ici" % WORKER_HEARTBEAT.name}
    except (OSError, ValueError, TypeError) as e:
        from app.web_hub import erreur_publique
        return {"lisible": False, "raison": erreur_publique(e, "pouls illisible")}
    return {"lisible": True, "source": str(WORKER_HEARTBEAT.name), "ts": j.get("ts"), "age_s": round(age, 1),
            "vivant": age <= WORKER_VIVANT_S, "sessions": j.get("sessions"), "jobs_en_vol": j.get("jobs_en_vol"),
            "pid": j.get("pid")}


def _historique() -> list:
    """Permissions deja tranchees (DECIDE / EXPIRE), les plus recentes d'abord, bornees."""
    out = []
    for p in PERMISSIONS_DIR.glob("*.json") if PERMISSIONS_DIR.is_dir() else []:
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.warning("permission illisible, ecartee de l'historique : %s (%s)", p.name, type(e).__name__)
            continue
        if not isinstance(j, dict) or j.get("etat") == "EN_ATTENTE":
            continue
        req = j.get("request") if isinstance(j.get("request"), dict) else {}
        tc = req.get("toolCall") if isinstance(req.get("toolCall"), dict) else {}
        out.append({"id": j.get("id"), "session": j.get("session"), "agent": j.get("agent"), "ts": j.get("ts"),
                    "etat": j.get("etat"), "outil": tc.get("title"), "decision": j.get("decision")})
    out.sort(key=lambda d: d.get("ts") or 0, reverse=True)
    return out[:MAX_HISTO]


@router.get("/api/acp/etat")
async def api_etat():
    return JSONResponse({"worker": _pouls_worker(), "permissions_historique": _historique()})


@router.get("/api/acp/sessions")
async def api_sessions():
    out = []
    pouls = _pouls_worker()
    for p in sorted(LOG_DIR.glob("*.jsonl")) if LOG_DIR.is_dir() else []:
        try:
            queue = _lire_queue(p, 50)
            der = queue[-1:]
            out.append({"session": p.stem, "agent": der[0].get("agent") if der else None,
                        "dernier_ts": der[0].get("ts") if der else None,
                        "lignes": _compter_lignes(p), "acp": True, "etat": _etat_croise(_etat_session(queue), pouls)})
        except OSError:
            log.exception("journal illisible : %s", p)
    from app.web_hub import acp_harness

    acp_harness.DB_PATH = TASKS_DB
    out.extend(acp_harness.sessions_agy())
    return JSONResponse({"sessions": out})


@router.get("/api/acp/sessions/{sid}")
async def api_session(sid: str, n: int = 200):
    if not _id_valide(sid):
        return JSONResponse({"erreur": "identifiant invalide"}, status_code=400)
    p = LOG_DIR / f"{sid}.jsonl"
    n = min(max(n, 1), 1000)
    if not p.is_file():
        from app.web_hub import acp_harness

        acp_harness.DB_PATH = TASKS_DB
        agy = acp_harness.session_agy(sid, n)
        if agy is not None:
            return JSONResponse(agy)
        return JSONResponse({"erreur": "session inconnue"}, status_code=404)
    return JSONResponse({"session": sid, "lignes": _lire_queue(p, n)})


def _en_attente() -> list:
    out = []
    for p in sorted(PERMISSIONS_DIR.glob("*.json")) if PERMISSIONS_DIR.is_dir() else []:
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("permission illisible ignoree : %s", p)
            continue
        if isinstance(j, dict) and j.get("etat") == "EN_ATTENTE":
            out.append(j)
    return out


@router.get("/api/acp/permissions")
async def api_permissions():
    return JSONResponse({"permissions": _en_attente()})


@router.post("/api/acp/permissions/{pid}")
async def api_decider(pid: str, request: Request):
    if not _est_admin(request):
        return JSONResponse({"erreur": "jeton admin requis"}, status_code=401)
    if not _id_valide(pid):
        return JSONResponse({"erreur": "identifiant invalide"}, status_code=400)
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype != "application/json":
        # JSON strict : un formulaire ou un text/plain d'une autre origine passe sans preflight CORS
        return JSONResponse({"erreur": "Content-Type application/json exige"}, status_code=415)
    if _par_cookie(request) and not _meme_origine(request):
        return JSONResponse({"erreur": "origine refusee (CSRF) : meme origine exigee"}, status_code=403)
    try:
        corps = await request.json()
    except ValueError:
        return JSONResponse({"erreur": "JSON invalide"}, status_code=400)
    if not isinstance(corps, dict):
        return JSONResponse({"erreur": "objet JSON attendu"}, status_code=400)
    chemin = PERMISSIONS_DIR / f"{pid}.json"
    try:
        demande = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return JSONResponse({"erreur": "demande introuvable"}, status_code=404)
    refuser = bool(corps.get("refuser"))
    option = corps.get("option")
    ids = {o.get("optionId") for o in demande.get("options", []) if isinstance(o, dict)}
    if not refuser and option not in ids:
        return JSONResponse({"erreur": "option non annoncee", "options": sorted(map(str, ids))},
                            status_code=400)
    tools_dir = str(ROOT / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import forge_acp_router as R

    from app.web_hub import app as hub  # import tardif

    jeton = hub.extract_token(dict(request.headers), request.cookies)  # celui que _est_admin a verifie
    # repli direct seulement si CE processus lit la cle (hub SYSTEM) ; sinon le hub :8766 signe apres revérification
    signer = R.signer_hub if R._importer_hub().cle_signature() else R.signer_par_hub(jeton)
    try:
        decision = R.decider(pid, option=None if refuser else option, refuser=refuser,
                             dossier=PERMISSIONS_DIR, signer=signer)
    except ValueError as e:
        from app.web_hub import erreur_publique
        return JSONResponse({"erreur": erreur_publique(e, "Requête invalide")}, status_code=409)
    except RuntimeError as e:  # cle privee du hub illisible depuis ce compte : decision NON ecrite
        from app.web_hub import erreur_publique
        return JSONResponse({"erreur": erreur_publique(e, "Signature impossible")}, status_code=503)
    return JSONResponse({"ok": True, "decision": decision})


_PAGE = """<!doctype html>
<html lang="fr" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ACP — Nokido</title>
<link rel="icon" type="image/svg+xml" href="/static/nokido-favicon.svg">
<link rel="stylesheet" href="/static/nokido.css">
<style>
.acp-h2{font-size:12px;text-transform:uppercase;letter-spacing:.6px;color:var(--text-secondary);margin:16px 0 8px}
#perms .p{background:var(--bg-2);border:1px solid var(--border);border-left:3px solid var(--yellow);border-radius:var(--radius-md);padding:12px;margin:6px 0}
#sessions{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;min-width:0}
.s{background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius-md);padding:12px;min-width:0;overflow-wrap:anywhere}
.s b{display:block;margin-bottom:6px;color:var(--text-primary);font-size:12.5px}
.acp-actions{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.acp-etat{font-family:var(--font-mono);font-size:10.5px;padding:1px 7px;border-radius:var(--radius-pill);border:1px solid var(--border);margin-left:6px}
.acp-etat.ok{color:var(--green);border-color:var(--green)} .acp-etat.off{color:var(--text-dim)} .acp-etat.warn{color:var(--yellow);border-color:var(--yellow)}
.acp-meta{font-size:11px;font-family:var(--font-mono);color:var(--text-dim);overflow-wrap:anywhere}
.acp-ev{font-size:11.5px;font-family:var(--font-mono);color:var(--text-secondary);padding:3px 0;border-bottom:1px solid var(--border-subtle);overflow-wrap:anywhere}
.acp-ev i{font-style:normal;color:var(--blue)}
#perms-histo div{font-size:11.5px;font-family:var(--font-mono);color:var(--text-secondary);padding:3px 0;border-bottom:1px solid var(--border-subtle);overflow-wrap:anywhere}
code.acp-cmd{display:block;margin-top:6px;font-size:11px;color:var(--purple);overflow-wrap:anywhere}
pre{background:var(--bg-0);border:1px solid var(--border-subtle);border-radius:var(--radius-sm);padding:6px 8px;color:var(--text-secondary);white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;margin:4px 0;font-size:11.5px}
</style></head><body>
<header class="nk-console-head">
  <div class="nk-console-title"><strong>ACP</strong><span>passerelle Agent Client Protocol · /api/acp/*</span></div>
</header>
<main class="nk-console-main">
<h2 class="acp-h2">Worker ACP</h2><div id="worker" class="s">chargement…</div>
<h2 class="acp-h2">Permissions en attente</h2><div id="perms"></div>
<h2 class="acp-h2">Permissions tranchées (récentes)</h2><div id="perms-histo"></div>
<h2 class="acp-h2">Sessions ACP (journal du routeur logs/acp_router)</h2>
<p class="nk-muted">Une session non fermée se pilote par l'outil hub <code>acp</code> (ring 1, cf. tools/hub_middleware.py) :
la commande est donnée sur chaque carte. Le journal brut (stderr de l'agent) est masqué par défaut.</p>
<div id="sessions"></div>
<details id="hors-acp"><summary class="acp-h2">Hors ACP : tâches AGY (tasks.db, lecture seule)</summary>
<p class="nk-muted">AGY ne parle pas ACP : ses tâches ANTIGRAVITY sont projetées ici, à part. AGY n'émet pas de permission.</p>
<div id="agy"></div></details>
</main>
@@OPEN@@
function el(tag, text, cls){var e=document.createElement(tag);
  if(text!==undefined){e.textContent=String(text);} if(cls){e.className=cls;} return e;}
async function jget(u){var r=await fetch(u,{credentials:'same-origin'});
  if(!r.ok){throw new Error(u+' '+r.status);} return r.json();}
function quand(ts){return (typeof ts==='number')?new Date(ts*1000).toISOString().replace('T',' ').slice(0,19):String(ts||'—');}
async function decider(id,body){
  var r=await fetch('/api/acp/permissions/'+encodeURIComponent(id),{method:'POST',
    credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok){alert('Refuse: '+r.status);} tick();}
function permission(p){
  var d=el('div',undefined,'p');
  var tc=(p.request&&p.request.toolCall)||{};
  d.appendChild(el('div',(tc.title||'outil ?')+' — '+(p.agent||'?')+' / '+(p.session||'?')+' · '+quand(p.ts)));
  if(tc.rawInput){d.appendChild(el('pre',JSON.stringify(tc.rawInput,null,1)));}
  var act=el('div',undefined,'acp-actions');
  (p.options||[]).forEach(function(o){
    var b=el('button',o.name||o.optionId,'lf-btn lf-btn--sm lf-btn--primary');
    b.addEventListener('click',function(){decider(p.id,{option:o.optionId});});
    act.appendChild(b);});
  var n=el('button','Refuser','lf-btn lf-btn--sm lf-btn--danger');
  n.addEventListener('click',function(){decider(p.id,{refuser:true});});
  act.appendChild(n); d.appendChild(act); return d;}
function resume(l){var p=l.payload||{};
  var t=p.send!=null?p.send:(p.output!=null?p.output:(p.msg!=null?p.msg:(Object.keys(p).length?JSON.stringify(p):'')));
  if(typeof t!=='string'){t=JSON.stringify(t);} return t.length>400?t.slice(0,400)+'… (tronqué)':t;}
function evenement(l){var d=el('div',undefined,'acp-ev');d.appendChild(el('i',quand(l.ts)+' '+l.kind));
  d.appendChild(document.createTextNode(' '+resume(l)));return d;}
async function carte(s){
  var c=el('div',undefined,'s');
  var t=el('b',s.session);
  t.appendChild(el('span',s.etat||'—','acp-etat '+(s.etat==='FERMEE'||s.etat==='TERMINE'?'off':(s.etat==='ILLISIBLE'||s.etat==='ORPHELINE'?'warn':'ok'))));
  c.appendChild(t);
  c.appendChild(el('div',(s.agent||'?')+' · '+s.lignes+' lignes · dernier '+quand(s.dernier_ts),'acp-meta'));
  try{
    var fl=(await jget('/api/acp/sessions/'+encodeURIComponent(s.session)+'?n=200')).lignes||[];
    var utiles=fl.filter(function(l){return l.kind!=='log';}).slice(-12);
    var bruts=fl.filter(function(l){return l.kind==='log';});
    utiles.forEach(function(l){c.appendChild(evenement(l));});
    if(!utiles.length){c.appendChild(el('div','— aucun échange (prompt/réponse) dans les 200 dernières lignes','acp-meta'));}
    if(bruts.length){
      var b=el('button',bruts.length+' ligne(s) de journal brut masquée(s) — afficher','lf-btn lf-btn--sm');
      b.addEventListener('click',function(){var pre=el('pre',bruts.map(function(l){return quand(l.ts)+' '+resume(l);}).join('\\n'));
        b.replaceWith(pre);});
      c.appendChild(b);}
  }catch(e){c.appendChild(el('pre','erreur: '+e.message));}
  if(s.agent!=='agy'&&s.etat==='NON FERMEE'){c.appendChild(el('code','acp op=envoyer sid='+s.session+' prompt="…"  |  acp op=fermer sid='+s.session,'acp-cmd'));}
  return c;}
var occupe=false;
async function tick(){
  if(occupe){return;} occupe=true;
  try{
    var et=await jget('/api/acp/etat'); var w=et.worker||{};
    var wd=document.getElementById('worker');
    if(w.lisible){
      wd.replaceChildren(el('b',(w.vivant?'vivant':'muet')+' — '+w.sessions+' session(s) ouverte(s) · '+w.jobs_en_vol+' job(s) en vol'),
        el('div','pouls '+w.source+' · '+w.ts+' (il y a '+Math.round(w.age_s)+' s) · pid '+w.pid,'acp-meta'));
    } else { wd.replaceChildren(el('b','— '),el('div',w.raison||'pouls inconnu','acp-meta')); }
    var hd=document.getElementById('perms-histo');
    var h=(et.permissions_historique||[]).map(function(x){var dec=x.decision||{};
      return el('div',quand(x.ts)+' '+x.etat+' '+(dec.optionId||dec.outcome||'')+' — '+(x.outil||'?')+' — '+(x.agent||'?')+' / '+(x.session||'?'));});
    if(!h.length){h=[el('div','— aucune permission tranchée')];}
    hd.replaceChildren.apply(hd,h);
    var perms=(await jget('/api/acp/permissions')).permissions;
    var pd=document.getElementById('perms');
    var pc=perms.map(permission);
    if(!pc.length){pc=[el('div','— aucune permission en attente','acp-meta')];}
    pd.replaceChildren.apply(pd,pc);
    var ss=(await jget('/api/acp/sessions')).sessions;
    ss.sort(function(a,b){return (b.dernier_ts||0)-(a.dernier_ts||0);});
    var acp=[], agy=[];
    for(var i=0;i<ss.length;i++){ (ss[i].agent==='agy'?agy:acp).push(await carte(ss[i])); }
    if(!acp.length){acp=[el('div','— aucune session ACP journalisée','acp-meta')];}
    var sd=document.getElementById('sessions'); sd.replaceChildren.apply(sd,acp);
    var ad=document.getElementById('agy'); ad.replaceChildren.apply(ad,agy);
  }catch(e){document.getElementById('perms').replaceChildren(el('pre','erreur: '+e.message));}
  finally{occupe=false;}
}
tick(); setInterval(tick, 3000);
@@CLOSE@@</body></html>
""".replace("@@OPEN@@", "<scr" + "ipt>").replace("@@CLOSE@@", "</scr" + "ipt>")


@router.get("/acp", response_class=HTMLResponse)
async def page_acp():
    return HTMLResponse(_PAGE)
