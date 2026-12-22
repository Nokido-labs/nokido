"""forge_ci_proof.py — transformer un verdict de CI en PREUVE PORTABLE.

Le SHA identifie le SUJET. Il ne dit pas ce qui a ete juge sur ce sujet, ni selon
quelles regles. Mesure du 2026-09-19 qui a rendu cette distinction necessaire :
`e5ab874eb` (certifie) et `01ad657eb` (publie) different par **une seule entree de
`PURE_TESTS`**. Aucun fichier produit ne change entre les deux, et pourtant les
deux arbres ne declarent pas le meme perimetre de test. Sans empreinte du PLAN,
ces deux certifications seraient indiscernables tout en n'ayant pas juge la meme
chose -- et c'est exactement le raisonnement « meme produit, donc meme
certification » que ce module existe pour rendre impossible.

Trois empreintes DISTINCTES, parce qu'elles repondent a trois questions :

    test_plan_hash       qu'est-ce qui DEVAIT etre execute ?
    ci_contract_hash     selon quelles REGLES l'execution devient-elle un verdict ?
    dependency_lock_hash avec quelles DEPENDANCES ? (chantier B ; None aujourd'hui,
                         et DECLARE non couvert plutot que tu)

Le manifeste est strictement DECLARATIF : des identifiants et des hashes, jamais
une copie de l'environnement. Et `certifie()` est une CONJONCTION CALCULEE, jamais
un drapeau recopie : un booleen qu'on transporte finit toujours par survivre a la
raison qui l'a rendu vrai.
"""
from __future__ import annotations

__FORGE_COLOR__ = "qualite/preuve-de-certification"

import hashlib
import json
import os
from pathlib import Path

# v2 (2026-09-19) : `verdict` portait TROIS semantiques — « la suite n'a pas ete
# jugee », « l'identite du sujet est invalide », « la suite a ete jugee et voici
# son etat ». Deux dimensions les separent, comme `verdict_bloc` l'a fait au
# niveau des blocs. Et `source_sha` devient `target_sha` + `observed_head` : le
# premier est DEMANDE, le second MESURE — un manifeste d'echec portant
# `source_sha` se lirait « le sujet mesure etait S », ce qui serait faux.
# v3 (2026-12-17, lot C2) : `execution_id` devient REQUIS (PROV-EXEC-001) ; champs `observed_parents`, `materials`,
# `dependency_lock_hash_v2`. NON RETROACTIF : une preuve schema 2, ecrite et signee avant ce lot sans identifiant
# d'execution, reste lue et certifiable avec les exigences de SON schema (`_CHAMPS_REQUIS_PAR_SCHEMA`) ; mais aucune
# NOUVELLE signature n'est donnee sans `execution_id` (`signer`). Tout autre schema est refuse.
SCHEMA = 3
SCHEMAS_LUS = (2, 3)

# Ce que le PROCESSUS DE PREUVE a pu faire. Rien a voir avec un resultat de test.
PROCESS_STATES = ("NO_CAPTURE", "CAPTURE_REFUSED", "CAPTURED")

# Ce que la CERTIFICATION vaut. `SUITE_COMPLETE` est impossible tant que le
# processus n'a pas atteint `CAPTURED` — l'incoherence est DECLAREE, jamais
# corrigee en douce : reecrire la donnee ferait disparaitre le defaut.
# `SUITE_PARTIELLE` en fait partie : `--impacte` le produit LEGITIMEMENT, et le
# rabattre sur NON_CERTIFIANT perdrait l'information « on a choisi de ne jouer
# qu'un sous-ensemble » — qui n'est pas « on n'a pas pu mesurer ».
CERTIFICATION_STATES = ("NON_CERTIFIANT", "SUITE_PARTIELLE", "SUITE_INCOMPLETE",
                        "SUITE_COMPLETE")

# Ce que `certifie()` exige par defaut. `dependency_lock_hash` n'y est PAS : il
# arrive avec le chantier B. L'omettre en silence serait le pretendre couvert ;
# il figure donc dans `non_couvert`, et un appelant plus exigeant (la promotion
# dist) le reclame explicitement via `exiger=`.
_CHAMPS_REQUIS_V2 = ("target_sha", "observed_head", "test_plan_hash",
                     "ci_contract_hash", "environment_fingerprint",
                     "process_state", "certification_state")
# PROV-EXEC-001 : sans identifiant d'execution, la preuve n'est rattachable a aucun run.
CHAMPS_REQUIS = _CHAMPS_REQUIS_V2 + ("execution_id",)
_CHAMPS_REQUIS_PAR_SCHEMA = {2: _CHAMPS_REQUIS_V2, 3: CHAMPS_REQUIS}


def hash_canonique(objet) -> str:
    """sha256 d'une representation CANONIQUE : tri des clefs, separateurs fixes.

    Sans forme canonique, deux plans IDENTIQUES declares dans un ordre different
    rendraient deux empreintes -- et l'empreinte cesserait de mesurer le plan
    pour mesurer la facon de l'ecrire.
    """
    brut = json.dumps(objet, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def hash_plan(pure_tests, blocs_isoles=(), exclusions=()) -> str:
    """Empreinte de ce qui DEVAIT etre execute (le perimetre DECLARE).

    Les exclusions explicites en font partie : un test retire du plan change le
    plan autant qu'un test ajoute, et le taire rendrait un retrait invisible.
    """
    return hash_canonique({
        "pure_tests": sorted({str(t) for t in (pure_tests or ())}),
        "blocs_isoles": sorted({str(c[0] if isinstance(c, (tuple, list)) else c)
                                for c in (blocs_isoles or ())}),
        "exclusions": sorted({str(e) for e in (exclusions or ())}),
    })


def hash_contrat(chemins, racine=None):
    """(empreinte, illisibles) — les REGLES qui transforment l'execution en verdict.

    Un fichier illisible n'est pas un fichier absent : on ne l'ignore pas, on le
    NOMME et l'appelant decide. Hacher ce qu'on a pu lire en se taisant sur le
    reste produirait une empreinte qui a l'air complete.

    INDEPENDANT DE L'EMPLACEMENT (2026-10-14). Les cles etaient les chemins ABSOLUS et le contenu les octets
    BRUTS : la reference (worktree sous `nokido_proof\\ci-reference-<h>`, LF) et le runner (checkout
    `C:\\laforge-runner\\_work\\...`, CRLF par autocrlf) ne pouvaient JAMAIS concorder au meme sha -- mesure sur
    973191f54 : c819c46f... contre 2a87803a..., reprise refusee. Avec `racine`, la cle est le chemin RELATIF
    (posix) et le contenu est normalise CRLF -> LF : ce qui change le verdict, pas l'endroit ni l'encodage des
    fins de ligne. Un fichier hors `racine` garde son chemin absolu -- la cle dit alors elle-meme qu'elle est
    propre a une machine.
    """
    parts, illisibles = {}, []
    base = Path(racine) if racine else None
    for c in sorted({str(x) for x in (chemins or ())}):
        cle = c
        if base is not None:
            try:
                cle = Path(c).relative_to(base).as_posix()
            except ValueError:
                cle = c
        try:
            parts[cle] = hashlib.sha256(Path(c).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        except OSError as e:
            illisibles.append("%s (%s)" % (c, type(e).__name__))
    return hash_canonique(parts), illisibles


def contexte_reprise(contexte):
    """Empreinte de REPRISE du contexte d'environnement (`ci_local.empreinte_contexte`), HORS compte -- ou None.

    `environment_fingerprint` hache aussi le compte, different par construction entre le runner et l'owner : il ne
    peut donc pas juger une reprise, et `reprenable()` l'ignorait (SPEC_CI_ACCELEREE_2026-12-12 l.104). Cette
    projection garde ce qui fait diverger un verdict -- interpreteur, env, empreintes des postes du profil -- et
    retire le compte et les textes libres (motifs, NON_COUVERT), qui ne jugent rien. Un contexte qui n'est pas un
    dict est ILLISIBLE : None, jamais un hash de substitution (la reprise le lit NON_MESURE et refuse).

    PROV-CTX-FAIT-001 (22/12) : un poste qui porte `fait_juge` entre par ce fait et non par ses octets -- une note
    ajoutee a MEMORY.md refusait la preuve. Un poste non mesure ou ILLISIBLE rend None : deux aveugles ne sont pas
    identiques."""
    if not isinstance(contexte, dict):
        return None
    postes = {nom: (d.get("fait_juge", d.get("empreinte")) if isinstance(d, dict) else d)
              for nom, d in (contexte.get("postes") or {}).items()}
    if any(v is None or str(v).startswith("ILLISIBLE") for v in postes.values()):
        return None
    return hash_canonique({"postes": postes, "interpreteur": contexte.get("interpreteur"),
                           "env": contexte.get("env"), "env_empreinte": contexte.get("env_empreinte")})


# Modules dont la PRESENCE change ce qu'une suite peut exercer. On sonde le
# module, jamais la capacite : mesure du 2026-08-30, `crawl4ai` cherche par
# find_spec dans trois environnements rendait ABSENT alors qu'il est
# CONTENEURISE. L'empreinte dit donc `module_absent`, pas « capacite absente ».
_MODULES_SUBSTRAT = ("torch", "faiss", "onnxruntime", "onnxruntime_directml",
                     "amd_ipu_util")


def empreinte_substrat() -> dict:
    """CPU, parallelisme et modules d'acceleration — en TROIS etats.

    Deux runs du meme sha sur des substrats differents ne sont pas la meme
    experience : un verdict obtenu avec 16 fils et un NPU disponible ne dit pas
    la meme chose qu'un verdict obtenu sans. `empreinte_contexte` couvrait le
    compte, l'interpreteur et des empreintes de FICHIERS — le materiel n'y
    figurait meme pas en angle mort declare (owner, 2026-09-19).

    Ne sonde RIEN qui charge des DLL d'accelerateur : interroger un provider
    ONNX/DirectML a un cout et un effet de bord, et une empreinte ne doit pas
    modifier ce qu'elle mesure.
    """
    import importlib.util as _u
    import os as _os
    import platform as _pl

    sub = {
        "arch": _pl.machine(),
        "processeur": _pl.processor() or "INCONNU",
        "cpu_count": _os.cpu_count(),
        "os": "%s %s" % (_pl.system(), _pl.release()),
        "modules": {},
    }
    try:
        import winreg as _wr
        _k = _wr.OpenKey(_wr.HKEY_LOCAL_MACHINE,
                         r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        sub["modele_cpu"] = _wr.QueryValueEx(_k, "ProcessorNameString")[0].strip()
    except Exception as e:  # noqa: BLE001
        # ILLISIBLE n'est pas ABSENT : sur un compte bride ou hors Windows, on
        # ne sait pas, et le dire vaut mieux que rendre "INCONNU" en silence.
        sub["modele_cpu"] = "ILLISIBLE(%s)" % type(e).__name__
    for m in _MODULES_SUBSTRAT:
        try:
            sub["modules"][m] = "present" if _u.find_spec(m) else "module_absent"
        except Exception as e:  # noqa: BLE001
            sub["modules"][m] = "ILLISIBLE(%s)" % type(e).__name__
    sub["NON_COUVERT"] = [
        "capacites SERVICE ou CONTENEURISEES : l'absence d'un module ne les mesure pas",
        "etat REEL des accelerateurs au runtime (non sonde : charger un provider "
        "aurait un cout et un effet de bord sur ce qu'on mesure)",
        "frequence, thermique et bridage — deux runs du meme CPU peuvent differer",
    ]
    return sub


def manifeste(target_sha, process_state, certification_state, test_plan_hash,
              ci_contract_hash, environment_fingerprint, observed_head=None,
              failure_stage=None, proof_root=None, execution_id=None,
              dependency_lock_hash=None, dependency_match=None,
              contrat_illisible=(), extra=None, substrat=None,
              proof_write_error=None, observed_tree=None, contexte_reprise_hash=None,
              observed_parents=None, materials=None, dependency_lock_hash_v2=None) -> dict:
    """Le manifeste, sans jugement : il DECLARE, `certifie()` decide.

    Il s'ecrit sur TOUS les chemins de sortie, y compris rouges : une preuve qui
    dit pourquoi elle ne certifie pas vaut mieux qu'une absence de preuve, et
    l'absence d'artefact ne doit plus signifier « echec » quand le contrat est
    justement de conserver une preuve NEGATIVE.
    """
    substrat = empreinte_substrat() if substrat is None else substrat
    m = {
        "schema_version": SCHEMA,
        # DEMANDE vs MESURE. Sur un echec avant capture, `observed_head` est None :
        # on ne sait pas quel arbre a tourne, et le taire serait pretendre le savoir.
        "target_sha": str(target_sha or "") or None,
        "observed_head": str(observed_head or "") or None,
        # `HEAD^{tree}` : l'identite du CONTENU suivi. Un sha change avec le message, l'auteur, la date ; l'arbre
        # non. Deux sha du meme arbre jugent les memes fichiers (verdict par arbre, owner 2026-11-10).
        "observed_tree": str(observed_tree or "") or None,
        # PROV-GIT-001 : parents du commit juge (None = non mesure, jamais [] qui dirait « commit racine »).
        "observed_parents": list(observed_parents) if observed_parents is not None else None,
        # PROV-FILI-001 : attestations AMONT citees ({uri, digest}) ; [] = aucune citee.
        "materials": list(materials or ()),
        "process_state": process_state,
        "certification_state": certification_state,
        # OBSERVATION, pas synthese : ne transforme jamais un echec d'IDENTITE en
        # echec de TEST (`CAPTURE_REFUSED/HEAD_MISMATCH` n'est pas un test rouge).
        "failure_stage": failure_stage,
        "proof_root": str(proof_root) if proof_root else None,
        "execution_id": execution_id,
        "test_plan_hash": test_plan_hash,
        "ci_contract_hash": ci_contract_hash,
        "dependency_lock_hash": dependency_lock_hash,
        # PROV-LOCKH-001 : empreinte VERSIONNEE couvrant aussi les --hash= et les index (`forge_ci_lock.hash_lock_v2`).
        # `dependency_lock_hash` (v1, paquets + racines) reste GELE : le changer aurait rendu DIVERGENTES toutes les
        # preuves et toutes les cles d'env existantes.
        "dependency_lock_hash_v2": dependency_lock_hash_v2,
        # Le hash dit QUEL environnement est requis ; il ne dit rien sur celui
        # qui a servi. `dependency_match` porte cette seconde affirmation —
        # CONFORME | DIVERGENT | ILLISIBLE — sans laquelle le hash serait une
        # affirmation sur un FICHIER, pas sur l'environnement (owner 2026-09-19).
        "dependency_match": dependency_match,
        # Le substrat REJOINT l'identite d'environnement : sinon deux verdicts
        # obtenus sur des materiels differents porteraient la meme empreinte.
        "environment_fingerprint": hash_canonique(
            {"contexte": environment_fingerprint, "substrat": substrat}),
        # Garde la forme LISIBLE a cote du hash : un hash seul ne se diagnostique
        # pas, et « les empreintes different » n'apprend rien sans le detail.
        "substrate": substrat,
        # Le contexte HORS compte (`contexte_reprise`) : la seule part de l'empreinte d'env qu'une reprise peut
        # comparer entre deux comptes. Absent = la preuve n'est pas reprenable (NON_MESURE), jamais « pareil ».
        "contexte_reprise_hash": contexte_reprise_hash or None,
        # Secondaire, JAMAIS substitut du motif initial : si l'ecriture de la
        # preuve echoue, la cause principale reste l'echec de CI.
        "proof_write_error": proof_write_error,
        "contrat_illisible": list(contrat_illisible or ()),
    }
    # Les contradictions sont DITES, pas corrigees : normaliser en silence ferait
    # disparaitre le defaut au lieu de le signaler.
    inc = []
    if process_state not in PROCESS_STATES:
        inc.append("process_state %r hors vocabulaire" % process_state)
    if certification_state not in CERTIFICATION_STATES:
        inc.append("certification_state %r hors vocabulaire" % certification_state)
    if certification_state == "SUITE_COMPLETE" and process_state != "CAPTURED":
        inc.append("SUITE_COMPLETE avec process_state=%s : une suite ne peut pas "
                   "etre complete si la capture n'a pas abouti" % process_state)
    if observed_head and target_sha and not str(observed_head).startswith(str(target_sha)[:12]):
        inc.append("observed_head %s ne commence pas par target_sha %s"
                   % (str(observed_head)[:12], str(target_sha)[:12]))
    m["incoherences"] = inc
    # LE DENOMINATEUR du manifeste lui-meme. Une preuve muette sur ses angles
    # morts se lit comme exhaustive -- meme regle que `empreinte_contexte`.
    m["non_couvert"] = [c for c in ("dependency_lock_hash", "contexte_reprise_hash") if not m.get(c)]
    if extra:
        m["extra"] = extra
    return m


def certifie(m, exiger=()):
    """(bool, motif) — CONJONCTION CALCULEE a la lecture, jamais un drapeau stocke.

    Un manifeste qui porterait `"certified": true` verrait ce booleen survivre a
    la raison qui l'a rendu vrai. On recalcule donc a chaque lecture, et la
    promotion peut EXIGER davantage (`exiger=("dependency_lock_hash",)`).
    """
    m = m or {}
    requis = _CHAMPS_REQUIS_PAR_SCHEMA.get(m.get("schema_version")) if m.get("schema_version") in SCHEMAS_LUS else None
    if requis is None:
        return False, ("schema %r inconnu (lus : %s) — un manifeste qu'on ne "
                       "sait pas lire n'est pas un manifeste valide"
                       % (m.get("schema_version"), ", ".join(str(s) for s in SCHEMAS_LUS)))
    if m.get("incoherences"):
        return False, ("manifeste INCOHERENT : %s" % "; ".join(m["incoherences"][:2]))
    manques = [c for c in tuple(requis) + tuple(exiger) if not m.get(c)]
    if manques:
        return False, "champ(s) absent(s) : %s" % ", ".join(sorted(set(manques)))
    if m["process_state"] != "CAPTURED":
        return False, ("process_state %s : la preuve n'a pas ete capturee%s — aucun "
                       "verdict de test ne certifie un sujet dont l'identite n'a "
                       "pas ete etablie"
                       % (m["process_state"],
                          " (%s)" % m["failure_stage"] if m.get("failure_stage") else ""))
    if m.get("contrat_illisible"):
        return False, ("contrat partiellement ILLISIBLE (%s) — on ne certifie pas "
                       "selon des regles qu'on n'a pas pu lire"
                       % ", ".join(m["contrat_illisible"][:3]))
    if not m.get("dependency_lock_hash"):
        # Liste BLANCHE (P0-C) : sans lock, l'environnement n'est prouve par rien.
        return False, ("lock absent ou illisible (dependency_lock_hash vide, "
                       "reconciliation %s) : sans verrou de dependances la "
                       "preuve n'est pas certifiante"
                       % (m.get("dependency_match") or "NON RECONCILIE"))
    if m.get("dependency_match") != "CONFORME":
        return False, ("lock declare mais environnement %s : un hash de lock sans "
                       "reconciliation n'affirme rien sur ce qui est installe"
                       % (m.get("dependency_match") or "NON RECONCILIE"))
    # PROV-ETAT-001 : `dependency_match` n'est pas cru sur parole. Une preuve qui dit CONFORME mais porte l'ecart
    # (extra.dependances : ecarts/manquants) se contredit. Ici, dans le juge UNIQUE : la promotion, la reprise et la
    # signature le voient toutes (ci_local n'ecrit `dependances` que hors CONFORME : aucune preuve legitime touchee).
    _dep = ((m.get("extra") or {}).get("dependances")) or {}
    if isinstance(_dep, dict) and (_dep.get("ecarts") or _dep.get("manquants")):
        return False, ("dependency_match CONFORME contredit par extra.dependances (ecarts/manquants) : "
                       "la preuve se contredit")
    if m["certification_state"] != "SUITE_COMPLETE":
        return False, ("certification_state %s : seule une suite COMPLETE certifie "
                       "(une execution partielle ou coupee n'a pas tout mesure)"
                       % m["certification_state"])
    return _controle_tests(m)


def _controle_tests(m):
    """Controles « test absent / arbre exact / verdict recalcule » (P0-B2), sur `extra`."""
    ex = (m or {}).get("extra") or {}
    if "tree_state" in ex and str(ex.get("tree_state") or "").strip():
        # Liste BLANCHE : propre = chaine vide ; sale ET ILLISIBLE sont non certifiants.
        return False, ("arbre %s a la capture : NON certifiant"
                       % ("ILLISIBLE" if ex["tree_state"] == "ILLISIBLE" else "SALE"))
    if "attendus" in ex:
        diff = compute_diff(ex.get("attendus") or (), ex.get("executes") or ())
        if diff:
            return False, ("%d test(s) attendu(s) sans cas JUnit (ex. %s) : un test "
                           "absent n'est jamais vert" % (len(diff), sorted(diff)[0]))
    vd, vr = ex.get("verdict_declare"), ex.get("verdict_recalcule")
    if vr is not None and vd != vr:
        return False, "verdict declare %r != recalcule depuis JUnit %r" % (vd, vr)
    return True, ""


certifie_tests = _controle_tests


def compute_diff(expected, executed):
    """Fonction pure : attendus SANS aucun cas JUnit (un skipped est un cas present)."""
    return set(expected) - set(executed)


def normalize_id(nodeid):
    """Fonction pure : nodeid pytest -> 'classname::name' (forme JUnit) ; None si pas un test.

    `tests/nr/test_x.py::TestC::test_a[p]` -> `tests.nr.test_x.TestC::test_a[p]`.
    Les parametres (entre crochets) peuvent contenir `/` ou `::` : ils sont isoles d'abord.
    """
    s = str(nodeid or "").strip()
    params = ""
    i = s.find("[")
    if i >= 0:
        s, params = s[:i], s[i:]
    parts = s.split("::")
    if len(parts) < 2 or not parts[0].endswith(".py"):
        return None
    mod = parts[0][:-3].replace("\\", "/").strip("/").replace("/", ".")
    classname = ".".join([mod] + parts[1:-1])
    return "%s::%s%s" % (classname, parts[-1], params)


def _cas_junit(fichiers_junit):
    import xml.etree.ElementTree as ET
    for f in fichiers_junit:
        try:
            racine = ET.parse(str(f)).getroot()
        except (OSError, ET.ParseError) as e:
            # Non fail-open : ses tests manquent a `tests_executes`, `compute_diff` rend INCOMPLETE. Mais DIT.
            import logging
            logging.getLogger("forge_ci_proof").warning("JUnit illisible %s (%s) : cas ignores", f, type(e).__name__)
            continue
        yield from racine.iter("testcase")


def tests_executes(fichiers_junit):
    """Ids 'classname::name' de TOUS les cas du JUnit (passes, echoues, erreurs ET skipped)."""
    return {"%s::%s" % (c.get("classname", ""), c.get("name", ""))
            for c in _cas_junit(fichiers_junit)}


def compte_skipped(fichiers_junit):
    return sum(1 for c in _cas_junit(fichiers_junit) if c.find("skipped") is not None)


def verdicts_junit(fichiers_junit):
    """PASS/FAIL par fichier, recalcule depuis le JUnit : illisible/absent/vide = FAIL."""
    import xml.etree.ElementTree as ET
    out = []
    for f in fichiers_junit:
        try:
            cas = list(ET.parse(str(f)).getroot().iter("testcase"))
        except (OSError, ET.ParseError):
            out.append("FAIL")
            continue
        mauvais = any(c.find("failure") is not None or c.find("error") is not None for c in cas)
        out.append("FAIL" if mauvais or not cas else "PASS")
    return out


def verdict_recalcule(attendus, executes, verdicts_blocs):
    """PASS seulement si rien d'attendu ne manque et tous les blocs sont PASS."""
    if compute_diff(attendus, executes):
        return "INCOMPLETE"
    return "PASS" if verdicts_blocs and all(v == "PASS" for v in verdicts_blocs) else "FAIL"


def etat_arbre(racine=None):
    """Fichiers suivis modifies (git status --porcelain -uno) ; '' si propre, 'ILLISIBLE' sinon."""
    import subprocess
    try:
        # 13/12 : sous LaForgeSbx* git refuse le depot (dubious ownership) -> ILLISIBLE a chaque CI. Exception
        # limitee a la racine EXACTE, jamais `*`. NR : tests/nr/test_etat_arbre_sous_compte_job_nr.py
        exception = "safe.directory=%s" % Path(racine or ".").resolve().as_posix()
        r = subprocess.run(["git", "-c", exception, "status", "--porcelain", "-uno"], cwd=racine,
                           capture_output=True, text=True, errors="replace", timeout=30)
        return r.stdout.strip() or "" if r.returncode == 0 else "ILLISIBLE"
    except (OSError, subprocess.SubprocessError):
        return "ILLISIBLE"


def extra_test_absent(res, tree_state):
    """`extra` de la preuve depuis le rendu de `_lancer_blocs_suite_pure` (JUnit PAR BLOC)."""
    att_b = (res or {}).get("attendus") or {}
    exe_b = (res or {}).get("executes") or {}
    att = sorted({t for v in att_b.values() for t in v})
    exe = sorted({t for v in exe_b.values() for t in v})
    chemins = (res or {}).get("chemins") or []
    verdicts = verdicts_junit(chemins)
    declare = "PASS" if (res or {}).get("verdict") else "FAIL"
    recalcule = verdict_recalcule(att, exe, verdicts)
    if (res or {}).get("collecte_incomplete"):
        recalcule = "INCOMPLETE"   # un bloc sans collecte : l'arbre exact n'est pas prouve
    return {"attendus": att, "executes": exe, "skipped": compte_skipped(chemins),
            "tree_state": tree_state,
            "verdict_declare": declare,
            "verdict_recalcule": recalcule}


def sujet_promouvable(m, exiger=()):
    """(sha, motif) — le sha que H' a le droit de promouvoir, ou None.

    Rend `observed_head`, JAMAIS `target_sha` : le premier est MESURE, le second
    n'est qu'une demande. Sur une preuve certifiante ils sont egaux par
    construction (la capture refuse sinon), mais seul l'un des deux est une
    mesure — meme discipline que `S != D` pour la promotion.
    """
    ok, motif = certifie(m, exiger=exiger)
    if not ok:
        return None, motif
    return m["observed_head"], ""


def ecrire(chemin, m):
    """(ok, motif). Ecrit puis RELIT : conclure sur l'absence d'erreur d'ecriture
    est precisement ce qui laisse passer une preuve tronquee."""
    p = Path(chemin)
    if os.environ.get("PYTEST_CURRENT_TEST"):
        reel = (Path(__file__).resolve().parent.parent / "ci_proof.json")
        try:
            vise = p.resolve()
        except OSError:
            vise = p
        if vise == reel:
            tmp = os.environ.get("CI_PROOF_TMP")
            if not tmp:
                return False, "REFUS: ecriture du vrai ci_proof.json sous pytest sans redirection"
            p = Path(tmp) / "ci_proof.json"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(m, indent=2, ensure_ascii=False, sort_keys=True)
                     + "\n", encoding="utf-8")
        relu = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, "%s: %s" % (type(e).__name__, str(e)[:160])
    if relu != m:
        return False, "relecture differente de ce qui a ete ecrit"
    return True, ""


def lire(chemin):
    """(manifeste|None, motif). ABSENT et ILLISIBLE ne se confondent pas."""
    p = Path(chemin)
    try:
        return json.loads(p.read_text(encoding="utf-8")), ""
    except FileNotFoundError:
        return None, "ABSENT(%s)" % p
    except (OSError, ValueError) as e:
        return None, "ILLISIBLE(%s: %s)" % (type(e).__name__, str(e)[:120])


# ── REPRISE D'UNE PREUVE PAR UN AUTRE OBSERVATEUR (option A, decision owner du 2026-10-14) ──────────────────────────
# Mesure : la CI de reference (compte de job) puis le runner GitHub (compte du poste) rejouaient la MEME suite pure de
# 14 255 tests sur le MEME silicium, ~20 min chacun. Le runner peut desormais REPRENDRE la preuve de la reference pour
# le meme sha -- a condition que TOUT ce qui ne depend pas du compte concorde. L'environnement complet ne peut PAS
# concorder (`empreinte_contexte` porte le compte et les fichiers residents du profil, que chaque compte voit
# differemment : c'est voulu) ; ces deux axes sont donc DECLARES non re-mesures, jamais tus.
AXES_NON_REMESURES = ("compte", "fichiers residents du profil")
_SUBSTRAT_MEME_MACHINE = ("os", "arch", "modele_cpu", "processeur")


# --- PRV-001 (13/12) : preuve SIGNEE par le plan de controle -------------------------------------------------------
# Spec : docs/ci/SPEC_PROVENANCE_BOUT_EN_BOUT_2026-12-13.md §3 bis. Le signataire (le hub, identite HUB de
# forge_signature_hub, jamais le compte de la CI) REVERIFIE avant de signer et lie la charge aux OCTETS du fichier.
# NR : tests/nr/test_ci_proof_signee_nr.py
TYP_PREUVE = "nokido-ci-proof+jwt"  # RFC 8725 §3.11 : jamais confondue avec un jeton d'acces at+jwt


def _signature_hub():
    try:
        from nokido_agent.app import forge_signature_hub as sh
    except ImportError:
        from app import forge_signature_hub as sh
    return sh


def _utc(t) -> str:
    """PROV-TEMPS-001 : instant en ISO 8601 UTC, lisible sans conversion."""
    import datetime as _dt
    return _dt.datetime.fromtimestamp(t, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def charge_signee(m, octets, arbre, maintenant=None) -> dict:
    import time
    iat = int(time.time() if maintenant is None else maintenant)
    return {"sha": m.get("target_sha"), "observed_head": m.get("observed_head"),
            "observed_tree": m.get("observed_tree"),
            # PROV-GIT-001 / PROV-FILI-001 : arbre, parents et attestations amont DANS le contenu signe.
            "git_tree": m.get("observed_tree"), "parents": m.get("observed_parents"),
            "materials": list(m.get("materials") or ()),
            "horodatage_utc": _utc(iat),  # PROV-TEMPS-001
            "verdict": m.get("certification_state"),
            "test_plan_hash": m.get("test_plan_hash"), "ci_contract_hash": m.get("ci_contract_hash"),
            "environment_fingerprint": m.get("environment_fingerprint"),
            "dependency_lock_hash": m.get("dependency_lock_hash"),
            "dependency_lock_hash_v2": m.get("dependency_lock_hash_v2"), "arbre": arbre,
            "execution_id": m.get("execution_id"), "proof_sha256": hashlib.sha256(octets).hexdigest(),
            "iat": iat}


def signer(chemin, signataire, arbre, maintenant=None, octets=None):
    """(jeton, None) ou (None, motif). Aucune signature sans : arbre INCHANGE entre T0 et T_fin, `certifie(m)` vrai.
    `octets` : ceux que l'appelant a DEJA verifies (signer_run) ; sans eux, une seule lecture ici. Jamais deux lectures
    (TOCTOU 13/12, job_47ed27c40b0b : la CI reecrivait le fichier entre la verification et la signature)."""
    try:
        octets = Path(chemin).read_bytes() if octets is None else octets
        m = json.loads(octets)
    except (OSError, ValueError) as e:
        return None, "preuve illisible (%s) : rien n'est signe" % type(e).__name__
    if not isinstance(m, dict):
        return None, "preuve inattendue (%s) : rien n'est signe" % type(m).__name__
    if arbre != "INCHANGE":
        return None, ("arbre %s entre T0 et T_fin : le sujet juge n'est pas prouve identique, rien n'est signe"
                      % arbre)
    # Regle datee par le schema (lot C2, 17/12) : une preuve schema 2 deja signee reste lue (`certifie`), mais toute
    # NOUVELLE signature exige `execution_id`, quel que soit le schema declare.
    ok, motif = certifie(m, exiger=("execution_id",))
    if not ok:
        return None, "preuve non certifiee, rien n'est signe : %s" % motif
    return _signature_hub().emettre_jws(charge_signee(m, octets, arbre, maintenant), signataire,
                                        typ=TYP_PREUVE), None


def verifier_signature(chemin, jeton, jwks):
    """(charge, None) ou (None, motif) : signature ES256 d'une cle de `jwks`, typ TYP_PREUVE, sha256 des octets."""
    charge, motif = _signature_hub().verifier_jws(jeton, jwks, typ_attendu=TYP_PREUVE)
    if motif:
        return None, motif
    try:
        octets = Path(chemin).read_bytes()
    except OSError as e:
        return None, "preuve illisible (%s)" % type(e).__name__
    if hashlib.sha256(octets).hexdigest() != charge.get("proof_sha256"):
        return None, "proof_sha256 different : ci_proof.json modifie depuis la signature"
    return charge, None


TYP_STATEMENT_TEST_RESULT = "https://in-toto.io/attestation/test-result/v0.1"


def statement_intoto(m, octets, arbre, maintenant=None) -> dict:
    """Statement in-toto v1 pour la preuve CI (PROV-SIGN-001 / PROV-SUJET-001 : sha256 + sha512)."""
    digest = {
        "sha256": hashlib.sha256(octets).hexdigest(),
        "sha512": hashlib.sha512(octets).hexdigest(),
    }
    if m.get("observed_head"):
        digest["gitCommit"] = m.get("observed_head")
    if m.get("observed_tree"):
        digest["gitTree"] = m.get("observed_tree")
    return {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": "ci_proof.json", "digest": digest}],
        "predicateType": TYP_STATEMENT_TEST_RESULT,
        "predicate": charge_signee(m, octets, arbre, maintenant),
    }


def signer_dsse(chemin, signataire, arbre, maintenant=None, octets=None, signataires_sup=()):
    """(enveloppe_dsse, None) ou (None, motif). Enveloppe DSSE (application/vnd.in-toto+json) verifiable par un tiers
    avec la seule cle publique ; memes gardes fail-closed que `signer` (TOCTOU, arbre INCHANGE, execution_id)."""
    try:
        octets = Path(chemin).read_bytes() if octets is None else octets
        m = json.loads(octets)
    except (OSError, ValueError) as e:
        return None, "preuve illisible (%s) : rien n'est signe" % type(e).__name__
    if not isinstance(m, dict):
        return None, "preuve inattendue (%s) : rien n'est signe" % type(m).__name__
    if arbre != "INCHANGE":
        return None, ("arbre %s entre T0 et T_fin : le sujet juge n'est pas prouve identique, rien n'est signe"
                      % arbre)
    ok, motif = certifie(m, exiger=("execution_id",))
    if not ok:
        return None, "preuve non certifiee, rien n'est signe : %s" % motif
    sh = _signature_hub()
    stmt = statement_intoto(m, octets, arbre, maintenant)
    return sh.emettre_dsse(stmt, [signataire, *tuple(signataires_sup or ())],
                           payload_type=sh.DSSE_PAYLOAD_TYPE_INTOTO), None


def verifier_dsse(chemin, enveloppe, jwks, *, algorithmes_autorises=("ES256",), seuil=1, verificateurs=None):
    """(statement, None) ou (None, motif) — verification DSSE par cle publique seule (HMAC jamais VERIFIED)."""
    sh = _signature_hub()
    stmt, motif = sh.verifier_dsse(
        enveloppe,
        jwks,
        payload_type_attendu=sh.DSSE_PAYLOAD_TYPE_INTOTO,
        algorithmes_autorises=algorithmes_autorises,
        seuil=seuil,
        verificateurs=verificateurs,
    )
    if motif:
        return None, motif
    if stmt.get("_type") != "https://in-toto.io/Statement/v1":
        return None, "Statement in-toto invalide (%r)" % (stmt.get("_type"),)
    sujets = stmt.get("subject")
    if not isinstance(sujets, list) or not sujets or not isinstance(sujets[0], dict):
        return None, "sujet absent du Statement in-toto"
    dig = sujets[0].get("digest") or {}
    try:
        octets = Path(chemin).read_bytes()
    except OSError as e:
        return None, "preuve illisible (%s)" % type(e).__name__
    if hashlib.sha256(octets).hexdigest() != dig.get("sha256"):
        return None, "sha256 different : ci_proof.json modifie depuis la signature DSSE"
    if dig.get("sha512") and hashlib.sha512(octets).hexdigest() != dig.get("sha512"):
        return None, "sha512 different : ci_proof.json modifie depuis la signature DSSE"
    pred = stmt.get("predicate") or {}
    if pred.get("proof_sha256") != dig.get("sha256"):
        return None, "incoherence entre subject.digest.sha256 et predicate.proof_sha256"
    return stmt, None


JWKS_VERSIONNE = Path(__file__).resolve().parents[1] / "config" / "ci" / "hub_jwks.json"


def jwks_versionne(chemin=JWKS_VERSIONNE) -> dict:
    """PRV-001-PUB : {kid: jwk} de la cle publique HUB versionnee. Une cle dont le `kid` n'est pas l'empreinte
    RFC 7638 est ECARTEE (substitution de cle sous un kid connu) ; illisible -> {} (aucune preuve acceptee)."""
    import logging
    try:
        cles = json.loads(Path(chemin).read_text(encoding="utf-8")).get("keys") or []
    except (OSError, ValueError, AttributeError) as e:
        logging.getLogger("forge_ci_proof").warning("JWKS versionne illisible %s (%s)", chemin, type(e).__name__)
        return {}
    empreinte = _signature_hub().empreinte_jwk
    out = {}
    for jwk in cles:
        if not isinstance(jwk, dict) or "d" in jwk:
            continue
        publique = {k: jwk[k] for k in ("kty", "crv", "x", "y") if k in jwk}
        try:
            if jwk.get("kid") and jwk["kid"] == empreinte(publique):
                out[jwk["kid"]] = publique
            else:
                logging.getLogger("forge_ci_proof").warning("JWKS : kid %r != empreinte de sa cle, ecartee",
                                                            jwk.get("kid"))
        except (KeyError, TypeError, ValueError):
            continue  # muet-ok : cle malformee ecartee, l'absence de cle refuse toute preuve
    return out


def reprenable(m, sha, attendu):
    """(bool, motif). `attendu` = ce que le REPRENEUR mesure chez lui : plan, contrat, lock (hash), match (sa propre
    reconciliation au lock), substrat. Liste BLANCHE : un champ absent ou different refuse."""
    ok, motif = certifie(m, exiger=("dependency_lock_hash",))
    if not ok:
        return False, motif
    if not meme_sujet(m, sha, attendu):
        return False, "sha observe %s != %s et arbre %s != %s" % (
            str(m.get("observed_head"))[:12], str(sha)[:12],
            str(m.get("observed_tree"))[:12], str((attendu or {}).get("tree"))[:12])
    for cle, champ in (("plan", "test_plan_hash"), ("contrat", "ci_contract_hash"), ("lock", "dependency_lock_hash")):
        if not attendu.get(cle) or m.get(champ) != attendu[cle]:
            return False, "%s different (preuve %s, repreneur %s)" % (
                champ, str(m.get(champ))[:12], str(attendu.get(cle))[:12])
    # PROV-LOCKH-001 : l'integrite du lock (--hash=, index) se juge par l'empreinte v2. Une preuve qui la porte l'exige
    # chez le repreneur ; une preuve schema >= 3 qui ne la porte pas face a un repreneur qui la mesure est refusee.
    # Seules les preuves schema 2 (d'avant ce lot) restent jugees par v1 seule : non retroactif, ecart DIT.
    if m.get("dependency_lock_hash_v2") or (m.get("schema_version") != 2 and attendu.get("lock_v2")):
        if not attendu.get("lock_v2") or m.get("dependency_lock_hash_v2") != attendu["lock_v2"]:
            return False, "dependency_lock_hash_v2 different (preuve %s, repreneur %s) : --hash= ou index change" % (
                str(m.get("dependency_lock_hash_v2"))[:12], str(attendu.get("lock_v2"))[:12])
    if attendu.get("match") != "CONFORME":
        return False, ("environnement du repreneur %s au lock : il ne peut rien reprendre"
                       % (attendu.get("match") or "NON RECONCILIE"))
    sub_m, sub_a = m.get("substrate") or {}, attendu.get("substrat") or {}
    for k in _SUBSTRAT_MEME_MACHINE:
        if not sub_m.get(k) or sub_m.get(k) != sub_a.get(k):
            return False, "substrat %s different (%r != %r) : pas la meme machine" % (k, sub_m.get(k), sub_a.get(k))
    # Contexte d'env HORS compte (SPEC_CI_ACCELEREE l.104) : interpreteur, env et postes du profil. Absent d'un cote
    # = NON_MESURE, refus ; jamais « pas de champ, donc pareil » (les preuves d'avant le 14/12 ne le portent pas).
    # En DERNIER : un refus plus fondamental (sujet, plan, lock, machine) garde son propre motif.
    if not m.get("contexte_reprise_hash") or not attendu.get("contexte"):
        return False, "contexte d'environnement NON_MESURE (preuve %s, repreneur %s) : reprise interdite" % (
            str(m.get("contexte_reprise_hash"))[:12], str(attendu.get("contexte"))[:12])
    if m["contexte_reprise_hash"] != attendu["contexte"]:
        return False, ("contexte d'environnement different (preuve %s, repreneur %s) : interpreteur, env ou postes "
                       "du profil" % (m["contexte_reprise_hash"][:12], str(attendu["contexte"])[:12]))
    return True, ""


def meme_sujet(m, sha, attendu):
    """La preuve juge-t-elle le MEME contenu ? Meme sha, ou meme `HEAD^{tree}` mesure des DEUX cotes. Un arbre
    absent d'un cote ne vaut pas accord (UNKNOWN n'est pas OUI) : seul le sha decide alors."""
    if sha and (m.get("observed_head") or "") == sha:
        return True
    arbre = (attendu or {}).get("tree")
    return bool(arbre) and (m.get("observed_tree") or "") == arbre


def chercher_reprise(sha, racines, attendu):
    """(chemin, manifeste, refus) -- la preuve reprenable la plus recente pour `sha` sous les racines, sinon
    (None, None, motifs). Une racine absente et une preuve illisible sont DITES dans les motifs."""
    refus, candidats = [], []
    for rac in racines:
        base = Path(rac)
        if not base.is_dir():
            refus.append("racine absente ou illisible : %s" % base)
            continue
        try:
            candidats += [(p.stat().st_mtime, p) for p in base.glob("*/artefacts/ci_proof.json")]
        except OSError as e:
            refus.append("racine ILLISIBLE %s (%s)" % (base, type(e).__name__))
    for _t, p in sorted(candidats, key=lambda x: -x[0]):
        m, motif = lire(p)
        if m is None:
            refus.append(motif)
            continue
        if not meme_sujet(m, sha, attendu):
            continue
        ok, pourquoi = reprenable(m, sha, attendu)
        if ok:
            return p, m, refus
        refus.append("%s : %s" % (p.parent.parent.name, pourquoi))
    return None, None, refus
