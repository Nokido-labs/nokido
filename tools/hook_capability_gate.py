#!/usr/bin/env python3
"""hook_capability_gate.py — gate de CAPACITÉS : la bonne forme AVANT l'erreur.

Demande owner (02/08, excédé) : « c'est fatigant de te rappeler à chaque fois la bonne
forme ; systématiquement ça devrait être un gate qui te l'indique ». Ce hook lit CHAQUE
appel `run` (shell/python) et, s'il reconnaît une forme qui ÉCHOUE de façon connue, injecte
la forme qui MARCHE — sans bloquer (nudge). Fini les rappels manuels des mêmes pièges.

Source des règles : `docs/RULES_CAPACITES_EXECUTION.md` (section DEPORTEE de
RULES_SHARED le 2026-09-19 pour le budget du noyau resident ; les regles
ci-dessous vivent dans CE code, deporter la prose ne desarme donc rien) +
[[capacites_execution_formes_qui_marchent_2026-07-22]]. Chaque entrée = un échec MESURÉ.
Non bloquant : exit 0 + message ; c'est un rappel, pas un mur (le blocage reste à
bash_guard / hook_recon_first). AJOUTER un piège = une ligne dans REGLES.

Câblé : ~/.claude/settings.json -> PreToolUse matcher `mcp__laforge-sovereign-hub__run`.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

# (regex sur la commande, forme correcte). Ordonné du plus fréquent au moins.
REGLES: list[tuple[str, str]] = [
    (r"git[^\n]{0,160}\badd\s+[\"']?Nokido[\"']?(\s|$)",
     "GESTE BRUT LA OU UN OUTIL GOUVERNE EXISTE (motif `outil_gouverne_saute`). "
     "Reaccrocher le gitlink du superrepo : `run action=trusted_script "
     "path=tools/forge_bump_superrepo.py` — dry-run par defaut, ne stage que les "
     "chemins EN DERIVE (jamais `add -A`), et REFUSE de reaccrocher un pointeur "
     "qu'il n'a pas pu lire : il rend ILLISIBLE, pas 'pas de derive'. Mesure "
     "2026-09-19 : bump fait au git brut apres avoir affirme a tort qu'aucun "
     "compte du hub ne peut ecrire dans le superrepo — `LaForgeTrusted` le fait, "
     "et la carte du 2026-09-09 le disait deja."),
    # Le motif exige une FORME D'INVOCATION, pas la proximite d'un mot-clef.
    # Deux faux positifs payes dans les dix minutes suivant sa pose :
    #   1. `ci_local\.py` nu -> tirait sur `git add tools/ci_local.py` ;
    #   2. `python[^\n]{0,120}?tools/ci_local.py` -> tirait ENCORE, parce que le
    #      chemin du depot contient lui-meme le mot : `.../Script python IA/...`.
    # Le mot-clef doit donc etre l'INTERPRETEUR qui precede IMMEDIATEMENT le
    # script (drapeaux permis), pas un mot present quelque part avant.
    (r"(?:python(?:\.exe)?[\"']?\s+(?:-\S+\s+)*|script\s*=\s*[\"']?"
     r"|run_job[^\n]{0,40}?)tools[\\/]ci_local\.py(?![^\n]*--reference)",
     "UNE CI SUR L'ARBRE PARTAGE NE CERTIFIE RIEN (motif `ci_sans_reference`). "
     "Sans `--reference <sha>`, la suite tourne sur l'arbre VIVANT : le juge rend "
     "`PROOF_ROOT_MISSING`, aucun sha n'est capture, et le `sha=` de la ligne "
     "`[preuve]` est le HEAD de l'INSTANT, pas l'etat teste. Mesure 2026-09-19 : "
     "6 commits pendant un run — verdict vert (11 237 executes, 0 echec) "
     "inattachable a un commit. Pour une CI ITERATIVE c'est acceptable, mais il "
     "faut le DIRE ; avant un push ou une publication dist, `--reference <sha>` "
     "est OBLIGATOIRE. Voir aussi `--impacte` pour ne rejouer que l'impacte."),
    (
        r"Nokido[\s\S]{0,400}?\.read_text\(",
        "LECTURE DU DEPOT HORS VOIE CANONIQUE. Lire un fichier Nokido par "
        "`Path(...).read_text()` dans `action=python` fonctionne, mais rapatrie "
        "le fichier ENTIER dans le contexte -- refacture a chaque tour -- et "
        "echappe aux bornes de `hook_search_guard`. Formes gouvernees : une "
        "fonction precise -> `read_function_body` ; l'architecture d'un fichier "
        "-> `get_file_skeleton` ; une plage -> Read offset/limit (le hub `read` "
        "rend le fichier entier) ; un "
        "balayage multi-fichiers -> `introspect` puis `forge_deep_explore`. "
        "Si la lecture brute est vraiment necessaire, la BORNER et DIRE ce qui "
        "est ecarte (une borne dit COMBIEN, pas seulement TROP).",
    ),
    (r"DELETE\s+FROM\s+rag_fts\s+WHERE\s+chunk_id",
     "`rag_fts` est un FTS5 AUTONOME, `chunk_id` UNINDEXED : ce DELETE balaie 2 M lignes. "
     "Par chunk insere = le disque a 100 % (mesure 2026-09-05 : 5 docs/12 min -> 7 docs/60 s "
     "sans). Ne l'emettre que si l'id EXISTAIT (SELECT 1 ... WHERE id=? avant l'INSERT)."),
    (r"(?<!CROSS\s)JOIN\s+rag_chunks\b",
     "JOIN sur rag_chunks : mesure 2026-09-06 (EXPLAIN QUERY PLAN sur la base reelle), le "
     "planificateur a mis rag_chunks (1,3 M lignes + blobs) en boucle EXTERNE pour 40 lignes "
     "en attente, toutes les 30 s = 112 Mo/s (QdrantSync coupe le 05/09). -> EXPLAIN QUERY "
     "PLAN AVANT de blamer le volume ; `CROSS JOIN` impose la petite table en boucle externe "
     "(SCAN petite, SEARCH rag_chunks par cle) ; NR sur le plan, base fabriquee au meme schema."),
    (r"COUNT\(\*\)\s+FROM\s+rag_chunks\s+WHERE\s+embedding\s+IS\s+NULL",
     "COUNT(*) filtre sur rag_chunks (24,9 Go) = balayage ; en boucle (organ_pulse, 600 s) = "
     "107 Mo/s permanents. Lire le snapshot du PRODUCTEUR (forge_memory_availability / "
     "_backlog_pending_qualifie), jamais reconstruire l'etat (fiche observatoire 04/09)."),
    (r"pytest[^|&]*\|\s*findstr[^&]*&&",
     "`pytest ... | findstr ... && git ...` : le rc est celui de FINDSTR (0 des qu'une "
     "ligne matche, y compris 'error'), pas le verdict de pytest -> le 2026-09-05 un "
     "module casse a l'import (NameError) a ete COMMITE (92136939d). Conditionner sur "
     "pytest lui-meme : `pytest ... -q && git ...` (sans pipe), ou lire le verdict a part."),
    # ── REFLEXES CAPACITIFS (owner, 2026-09-05 : « ton capacitif devrait AUSSI
    # etre un reflexe »). Les regles qui suivent ne decrivent pas un piege
    # d'execution mais une CAPACITE : quel organe sait deja repondre, et sous quel
    # compte. Motif paye toute la journee -- des `findstr` a l'aveugle la ou
    # `introspect` repondait en un appel, et une enquete de vingt minutes sur un
    # cas resolu le 2026-09-01.
    (r"\bfindstr\s+/s\b|\bgrep\b.*-r|\bGet-ChildItem\b.*-Recurse",
     "RECON A L'AVEUGLE sur le depot. `introspect` rend en UN appel : les symboles "
     "qui EXISTENT, ou ils sont definis, si l'attribution est SURE, les enquetes "
     "DEJA menees sur ce symptome, et surtout CE QU'IL N'A PAS PU CONSULTER. Mesure "
     "du 2026-09-05 : trois findstr sous un compte aveugle n'ont rien trouve la ou "
     "deux `introspect` ont rendu la chaine complete. -> `introspect` d'abord, "
     "`forge_deep_explore` pour une recon multi-fichiers, findstr en dernier."),
    (r"forge_symptom_index",
     "L'INDEX D'ENQUETES REND DES FAUX NEGATIFS -- mesure 2026-09-05 : « terrain "
     "neuf » sur un probleme entierement resolu le 01/09, parce que ma formulation "
     "ne matchait pas. Il le DIT lui-meme (« ne couvre que 182 sessions, ce n'est "
     "pas une preuve d'absence ») et je l'ai lu comme un feu vert. -> croiser "
     "SYSTEMATIQUEMENT avec `forge_retrieval_sweep <terme>` (8 surfaces) ET la "
     "lecture des fiches memoire. Une seule surface ne conclut jamais a une absence."),
    # ── MOTIFS RECIDIVANTS DE `forge_recurrence_audit` (cablage 2026-09-05) ──
    #
    # Owner : « il faudrait cabler TOUTES tes erreurs recurrentes ». Le module
    # `forge_recurrence_audit` DECLARE douze motifs, chacun avec son garde formule
    # -- et aucun n'etait servi au moment du geste. Une fiche est atteignable SI on
    # la cherche, ce qui suppose de deja soupconner l'erreur ; une regle ici est
    # SERVIE avant l'action, sans etre demandee.
    #
    # PORTEE HONNETE, deux limites a connaitre pour ne pas se croire couvert :
    #
    # 1. Ce hook ne voit QUE les appels `run` -- sa garde est
    #    `action not in ("shell","python","trusted_script","run_job","")`. Un tool
    #    DISTINCT (`nokido_ensure_service`, `governed_edit`, `query`...) passe a
    #    cote, et c'est un incident deja paye le 2026-09-01 (« le gate ne pouvait
    #    pas voir mon erreur »). Les motifs ci-dessous se declenchent donc sur la
    #    MENTION du geste dans une commande, pas sur l'appel du tool lui-meme.
    # 2. Seuls les motifs qui se manifestent par une COMMANDE reconnaissable sont
    #    cablables ainsi. Quatre le sont et suivent. Les autres
    #    (`capteur_neuf_pris_pour_temoin`, `seuil_invente`,
    #    `sonde_ponctuelle_fait_temporel`, `cause_commune_vs_chemin`) sont des
    #    erreurs de JUGEMENT sur une sortie, qu'aucun regex sur une commande ne
    #    peut voir : ils restent dans MEMORY.md, charge a chaque session.
    #
    # Pretendre les cabler tous ici donnerait un faux sentiment de couverture --
    # exactement le defaut que ces regles combattent.
    (r"job_status|/health|\bsc\s+query\b|Get-Service|docker\s+inspect|already_running",
     "STATUT DECLARE != REEL (motif recidivant `statut_declare_vs_reel`). Mesures : "
     "`job_status` garde `running` apres un kill EXTERNE (cache) ; `/health` a "
     "repondu `ok` avec V: NON MONTE ; `nokido_ensure_service` rend `success:false` "
     "avec `detail.out` = HTTP 200. -> CROISER avec le reel : `tasklist /FI \"PID eq "
     "<pid>\"`, le port en LISTEN, la fraicheur du heartbeat. Le registre ment, le "
     "reel tranche."),
    (r"cpu_percent|cpu_times|\bWorkingSet\b",
     "LE CPU DU WRAPPER N'EST PAS CELUI DE L'ENFANT (motif `wrapper_vs_enfant`). "
     "Mesure 2026-09-03 : le wrapper `run_job` reste a 0 % pendant que son enfant "
     "tient 98 % -- « CPU bas » se lit alors « bloque ». Et un travail I/O-bound a "
     "un CPU quasi nul PAR NATURE. Un job a ete TUE sur cette erreur alors qu'il "
     "travaillait. -> Mesurer l'ENFANT (descendre l'arbre par `ParentProcessId`) et "
     "croiser QUATRE signaux avant de conclure a un blocage : CPU, croissance du "
     "WAL/des fichiers de sortie, pid vivant (`tasklist /FI`), compteur de progres."),
    (r"ensure_service|supervisor/restart|action=drain|/reload\b|--drain\b",
     "REQUESTED != ACCEPTED != ACHIEVED (motif `declare_non_livre`). Mesures : "
     "`POST /supervisor/restart` EXPIRE a 10 s alors qu'il AGIT ; un drain d'embed "
     "a rendu vert sans avoir draine. -> Trancher sur l'EFFET (le port repond, le "
     "heartbeat repart, le compteur bouge), jamais sur l'accuse de reception."),
    # SEUIL A 4 CHIFFRES, et c'est une mesure, pas un choix esthetique : la version
    # a 3 chiffres criait sur `ligne[:150]`, un slice d'AFFICHAGE -- observe des la
    # premiere heure. Les troncatures qui ont coute (`text[:3000]`, `[:4000]`)
    # portent toutes sur des milliers de caracteres ; un slice d'affichage tient
    # en centaines. Un garde qui crie a faux se fait desarmer, et on perd alors
    # les vrais avec.
    (r"\[\s*:\s*\d{4,}\s*\]|\btext\[:\d{3,}\]|truncate\(",
     "UNE BORNE DOIT DIRE COMBIEN, PAS SEULEMENT TROP (motif `borne_trop_serree`). "
     "Mesure : `text[:3000]` a detruit le corps de 377 documents de veille -- le "
     "contenu etait disponible et JETE, en silence. Si une limite est necessaire, "
     "journaliser ce qui est ecarte (`N morceaux -> cap a M, le reste n'est PAS "
     "ingere`) pour qu'un rattrapage reste possible."),
    # ── DEUX CHEMINS PEUVENT ETRE UN SEUL FICHIER (2026-09-18) ──
    # `V:` est un lecteur SUBSTITUE vers `Nokido/RAG/`. Mesure du jour :
    #   %NOKIDO_DATA%\embeddings.db        dev=8967830048855926842 ino=281474976710724
    #   RAG/embeddings.db       dev=8967830048855926842 ino=281474976710724
    #   os.path.samefile() -> True
    # Un seul fichier physique, un seul WAL, un seul verrou d'ecriture. Or une
    # comparaison de CHAINES (`normcase(a) == normcase(b)`) rend False sur ces
    # deux chemins : j'ai conclu « task_queue n'ecrit pas dans la base du RAG »
    # alors que c'est le MEME fichier. Le faux negatif va dans le sens
    # rassurant — il fait conclure a une absence de contention qui existe.
    # Famille des « deux noms d'import = deux instances » (2026-09-10), inversee :
    # ici deux NOMS designent UN seul objet.
    (r"normcase\([^)]*\)\s*==|str\([^)]*path[^)]*\)\s*==\s*str\(|\.lower\(\)\s*==\s*[^=]*path",
     "COMPARER DEUX CHEMINS PAR LEUR TEXTE (motif `deux_chemins_un_fichier`). Mesure "
     "2026-09-18 : `V:` est un lecteur substitue vers `Nokido/RAG/` — meme `dev`, meme "
     "`ino`, meme WAL, meme verrou — et la comparaison de chaines rend False. Le faux "
     "negatif va dans le sens RASSURANT (on conclut a une absence de contention reelle). "
     "-> `os.path.samefile(a, b)`, ou `os.stat().st_dev/st_ino`. Un chemin n'identifie "
     "pas un fichier : jonctions, `subst`, liens et casse produisent des alias."),
    # ── ECRIRE SUR UN TUYAU DEPUIS UNE BOUCLE D'EVENEMENTS (2026-09-18) ──
    # Deux services tues le MEME JOUR par la meme cause, via deux chemins :
    #   - webhub :7400 -> `logging:1144 self.stream.flush()` (log d'acces uvicorn)
    #   - hub :8766     -> `forge_byte_router:133` print(..., flush=True), tue a
    #     18:25:17 par son propre garde (`WEDGE KILL : event-loop gele 60s`)
    # Le stdout des services est un tuyau draine par le superviseur, mesure le
    # meme jour avec 7 MINUTES de retard. Tuyau plein => `flush()` attend => la
    # boucle gele => le garde tue. Une DECORATION ne vaut pas un service.
    (r"print\([^)]*flush\s*=|\.flush\(\)|logging\.StreamHandler\(",
     "ECRITURE SYNCHRONE SUR UN TUYAU (motif `flush_dans_la_boucle`). Si ce code "
     "peut tourner dans une boucle d'evenements, un `flush` sur stdout/stderr BLOQUE "
     "quand le drain du superviseur prend du retard (7 min mesurees le 2026-09-18) : "
     "deux services tues le meme jour. -> `forge_logging.ecrire_sans_bloquer` (file "
     "bornee, fil separe, pertes COMPTEES) pour une decoration, "
     "`installer_logging_non_bloquant` pour le logging d'un service. Hors boucle "
     "(script, job detache, fil dedie), un flush est sans danger."),
    # ── CHERCHER UN FICHIER QUE LE DEPOT SAIT DEJA NOMMER (2026-09-18) ──
    # Owner : « pourquoi un glob recursif ? y a des methodes plus econome mis en
    # place que tu contournes encore ! ». Mesure du jour : un
    # `glob(".../**/tasks.db", recursive=True)` s'est fait TUER par le hub
    # (`TerminateProcess`) alors que la reponse tenait dans une constante de
    # module -- `forge_task_executor.TASKS_DB` -- et que `forge_db_path` etait
    # DEJA importe deux appels plus tot dans la meme session.
    # Le balayage n'est pas seulement couteux : il est le symptome d'avoir
    # DEDUIT un emplacement au lieu de le DEMANDER a l'organe qui le possede.
    (r"rglob\(|glob\.glob\([^)]*recursive\s*=\s*True|dir\s+/b\s+/s|Get-ChildItem[^\n]*-Recurse",
     "BALAYAGE RECURSIF SUR LE DEPOT (motif `chemin_deduit_au_lieu_de_demande`). "
     "Mesures : `dir /b /s` et un `rglob` sur tout le depot se font TUER par le hub "
     "(TerminateProcess) ; un `glob(recursive=True)` cherchait `tasks.db` quand "
     "`forge_task_executor.TASKS_DB` le nommait deja. -> DEMANDER le chemin a "
     "l'organe proprietaire (constante/fonction du module qui possede la ressource), "
     "ou `tools/forge_retrieval_sweep.py <terme>` qui cherche l'OUTIL PAR SON NOM. "
     "Un balayage ne se justifie qu'apres avoir echoue a nommer le proprietaire."),
    # ── LIRE LE LIVRABLE D'UNE TACHE M2M, PAS SON ACCUSE (2026-09-18) ──
    # Owner : « le detail M2M est tronque a ~250 caracteres mais doit y avoir un
    # pointeur pour eviter ce tronquage ! pourquoi tu ne le respecte pas ! ».
    # Le contrat est ECRIT dans `forge_mcp_registry` (mesure du 2026-07-26) :
    # l'enveloppe `detail` est un ACCUSE court et volontairement court ; le
    # LIVRABLE vit dans `tasks.result`, et `pointer_ref` en donne l'adresse.
    # Lire `detail` et conclure que la reponse est tronquee, c'est prendre
    # l'accuse de reception pour le colis.
    # Motif ETROIT, et volontairement : la variante large (`result[:\d+]`, sans
    # plancher de chiffres) criait sur n'importe quel slice d'affichage. C'est le
    # mode d'echec deja documente au-dessus pour `borne_trop_serree` -- un garde
    # qui crie a faux se fait desarmer, et on perd les vrais avec lui. On ne
    # reconnait donc que la LECTURE d'une clef `detail` en tant que clef de
    # dictionnaire, ce qui, dans une commande passee au hub, designe un message M2M.
    (r"""get\(\s*["']detail["']|\[\s*["']detail["']\s*\]""",
     "LE LIVRABLE N'EST PAS L'ACCUSE (motif `accuse_pris_pour_livrable`). Le champ "
     "`detail` d'un message M2M est un RESUME court par construction ; le livrable "
     "complet est a l'adresse donnee par `pointer_ref` (`tasks.db:<task_id>` -> "
     "colonne `result`). -> Suivre `pointer_ref`, jamais conclure sur `detail`. "
     "Et verifier que la cible ne ment pas sur sa completude : une longueur EGALE "
     "au plafond est une borne, pas une longueur."),
    # ── RELEVER UN SERVICE (2026-09-05, l'erreur PROPOSEE DEUX FOIS le meme jour) ──
    # Owner : « mais bordel tu devrais savoir que ca ne fonctionne pas d'ici ». Et le
    # reproche portait moins sur l'oubli que sur la FORME du souvenir : la lecon
    # existait dans une fiche, donc ATTEIGNABLE si on la cherche -- ce qui suppose de
    # deja soupconner l'erreur. Elle n'etait pas SERVIE au moment du geste. C'est
    # precisement ce que fait cette table, et c'est pour cela qu'elle existe.
    (r"nssm\s+(restart|start|stop|status)",
     "nssm depuis ici = `OpenService(): Acces refuse`, DES DEUX COTES -- mesure du "
     "2026-09-05 : l'owner tapant `! nssm restart laforge-master` obtient la MEME "
     "erreur que moi. Corollaire a retenir : `!` n'est PAS un canal privilegie, "
     "c'est MON shell avec MES droits, donc lui demander une commande elevee "
     "n'aboutira jamais. -> Le geste qui marche : demander « relance par ton "
     "LANCEUR DU BUREAU ». Ne jamais reproposer une commande nssm."),
    (r"hub_restart\.trigger",
     "`trigger consomme` != `trigger efficace` : le fichier disparait quand le "
     "superviseur le LIT, pas quand il aboutit. Mesure 2026-09-05 : consomme, aucun "
     "effet, et j'ai attribue a mon trigger un redemarrage fait par l'owner. "
     "Verifier l'EFFET (le hub repond) et la FILIATION (`nssm.exe` parent d'un "
     "`deno.exe` neuf = restart owner), jamais la disparition du fichier."),
    # ── JOINTURE SUR TABLE VIRTUELLE FTS5 (2026-09-03, 2 195 Go lus pour rien) ──
    # Regex ETROITE a dessein : elle exige le mot JOIN suivi d'une table _fts.
    # Une requete ordinaire (`... FROM rag_fts WHERE rag_fts MATCH ?`) ne la
    # declenche pas — une premiere version large avait ete prise en faux positif
    # par test_capability_gate_sondes_nr le meme jour, et retiree.
    (r"JOIN\s+\w*_fts\b|JOIN\s+\w+\s+\w*\s*ON\s+\w*\.?chunk_id",
     "jointure sur une table VIRTUELLE FTS5 : `rag_fts.chunk_id` n'a AUCUN "
     "B-tree et SQLite refuse CREATE INDEX dessus, donc le moteur rescanne tout "
     "le FTS pour CHAQUE ligne. Mesure 2026-09-03 : 41 min a 98 % de CPU, "
     "**2 195 Go lus**, zero resultat, job tue a la main. Forme correcte = DEUX "
     "PASSES : `ids = {r[0] for r in conn.execute('SELECT chunk_id FROM "
     "rag_fts')}` (~80 Mo en RAM) puis streaming de rag_chunks avec test "
     "d'appartenance O(1). Un GROUP BY sur cette jointure fait pire."),
    # RETRIEVAL MONO-SURFACE : regle RETIREE le 2026-09-03, le jour meme de son
    # ajout. `test_capability_gate_sondes_nr` l'a prise en faux positif sur une
    # requete ORDINAIRE (`SELECT source FROM rag_fts WHERE rag_fts MATCH ...`) :
    # interroger un index n'est pas une faute, seule l'est la CONCLUSION d'absence
    # tiree d'une seule surface -- et ca, une regex sur la commande ne le voit pas.
    # Le garde avait raison, mon diagnostic etait faux : on ne desarme pas le test.
    # Le reflexe vit donc dans `tools/forge_retrieval_sweep.py` (verdict INDETERMINE
    # tant qu'une surface est illisible), pas dans un nudge qui crierait a tort.
    # ── SONDES DE CAPACITE (ajout 2026-08-30, 10 erreurs du meme motif en un jour) ──
    # Motif unique : sonder la forme qu'on IMAGINE au lieu de lire ce que le systeme
    # DECLARE. A chaque fois la declaration existait — services.toml, le compose,
    # RULES_SHARED, ou un SKILL.md jamais ouvert.
    (r"find_spec|importlib\.util|pip\s+show|ModuleNotFoundError",
     "sonder un MODULE Python ne prouve rien sur une capacite SERVICE. Mesure "
     "2026-08-30 : `crawl4ai` cherche par find_spec dans 3 envs -> 'ABSENT', alors "
     "qu'il est CONTENEURISE. Avant de conclure a une absence, lire les sources qui "
     "DECLARENT : docker/nokido/docker-compose.yml, proxy_deno/core/services.toml, "
     "et .agents/skills/*/SKILL.md."),
    (r"LIKE\s+['\"]%|LIKE\s+\?.*rag_chunks|rag_chunks.*LIKE",
     "LIKE '%motif%' sur rag_chunks = scan de 1,3 M lignes -> timeout 120 s (mesure "
     "2026-08-30). Regle d'or n1 du projet : rag_fts (FTS5/BM25) ou RAGEngine.search, "
     "jamais de LIKE primitif. `SELECT ... FROM rag_fts WHERE rag_fts MATCH '...'`."),
    (r"expanduser|os\.path\.expanduser|Path\.home\(\)",
     "`~` se resout sur le profil du compte QUI LANCE : en job detache c'est "
     "C:\\Users\\Default et les envs deviennent introuvables (mesure 2026-08-30 : le "
     "wheel probe a ecrase 14 417 o de mesures par 581 o d'erreurs). Les chemins "
     "absolus sont declares dans proxy_deno/core/services.toml [vars] — les lire la."),
    (r"\$args\b",
     "`$args` est une variable RESERVEE de PowerShell : la reassigner casse "
     "silencieusement l'appel (mesure 2026-08-30 : python lance SANS argument, donc "
     "en interactif, jusqu'au timeout de 120 s). Utiliser un autre nom : $arguments."),
    # Resserree apres mesure : la version large criait sur tout `run_job`, y compris
    # ceux qui portent deja leur lane — 1 faux positif sur 4 cas legitimes. Un garde
    # qui crie a faux se fait desarmer, donc il ne parle QUE d'un job SANS lane.
    (r"run_job(?!(?:.|\n)*lane)",
     "job lance SANS `lane` : c'est ainsi que la machine a sature le 2026-08-30 "
     "(hub bloque, 4 appels en timeout). Passer `lane=<nom>`. Et se rappeler que "
     "`ok:true` ne prouve que le SPAWN, jamais l'execution — un job a affiche CPU "
     "0 s pendant 45 min sans rien faire : exiger une preuve qu'il PRODUIT."),
    # Mesure 2026-08-31 : un digest voulu `--provider ollama --limit 20` est parti
    # en defaut `limit 400` sur le MAUVAIS provider — `args=` est ignore en
    # silence, le wrapper concatene `+ []`. Le nom accepte est `script_args`,
    # comme pour trusted_script.
    (r"run_job(?:.|\n)*(?<!script_)\bargs\s*[=:]",
     "run_job : le parametre `args` est IGNORE en silence (wrapper `+ []`, script "
     "lance SANS arguments — mesure 2026-08-31). Le nom accepte est `script_args`. "
     "Verifier au besoin le `_wrap.py` du job (`Popen([...] + [...])`)."),
    # Mesure 2026-10-19 (job_b5e587877d83) : run_job{script_args: ["--impacte"]} -> le script recoit le LITTERAL
    # « [--impacte] » (rc=2 « unrecognized arguments »). trusted_script accepte la liste ; run_job, NON.
    (r"SCRIPT_ARGS_LISTE_RUN_JOB",
     "run_job : `script_args` en LISTE part en litteral « ['--x'] » (rc=2 unrecognized arguments, mesure "
     "2026-10-19 job_b5e587877d83). Passer UNE CHAINE : script_args=\"--impacte --x y\"."),
    # Mesure 2026-08-31 : 2 lots de suite en timeout MUET a 120 s pile vers
    # 127.0.0.1:11434 depuis un run_job online=true, pendant que /api/ps repondait
    # en 280 ms du shell online. `online` ne donne que l'egress, jamais le loopback.
    (r"run_job(?:.|\n)*(?:127\.0\.0\.1|localhost)",
     "run_job : le compte des jobs ne voit PAS le loopback, MEME online=true "
     "(timeouts muets 120 s mesures 2026-08-31). Loopback longue duree = console "
     "owner ou daemon owner ; script git-tracke : `run action=trusted_script`."),
    # UN PUSH NE SE JUGE PAS SUR SON CODE DE RETOUR. Mesure 2026-08-29 :
    # forge_push_sovereign --push sort en rc=1 (le credential store wincredman ne
    # peut pas persister le jeton : "unable to get credential storage lock") APRES
    # avoir publie. Le tip distant etait bien le nouveau. Relancer sur ce rc, c'est
    # re-pousser dans le vide en croyant reparer -- meme famille que job_status
    # apres un kill externe : le registre ment, le REEL dit vrai.
    (r"forge_push_sovereign|forge_anon_push",
     "push : le rc de git MENT ici (rc=1 alors que la publication a REUSSI, "
     "credential store wincredman). Verdict = le DISTANT : "
     "`git ls-remote origin refs/heads/<branche>`. Ne jamais relancer sur le rc."),

    # ── OU FAIRE TOURNER UN GIT QUI TOUCHE LE RESEAU (mesure 2026-09-16) ───────
    # Erreur reproduite plusieurs fois : lancer `git ls-remote` / `push` / `fetch`
    # par le hub, constater un echec, et en conclure « le compte n'a pas le
    # reseau, il faut passer par run_job online=true ».
    # MESURE DU JOUR, les deux chemins essayes cote a cote sur la MEME commande :
    #   run action=shell (defaut)          -> fatal: unable to access ...
    #                                         Failed to connect to github.com:443
    #   run action=shell network=true      -> SORTIE VIDE, aucune erreur  <-- pire
    #   Bash (compte de la session)        -> les 18 refs, dont refs/heads/alpha
    # La sortie VIDE est le vrai piege : elle ne se distingue pas d'un depot sans
    # branches, et elle fait conclure a une capacite absente alors qu'elle existe.
    # `git` est un PASSTHROUGH de bash_guard, precisement pour ca.
    (r"git\b[^|&\n]*\b(ls-remote|push|fetch|clone|pull)\b",
     "GIT RESEAU PAR LE MAUVAIS CANAL. Le compte du hub ne joint pas GitHub : le "
     "defaut rend `Failed to connect`, et `network=true` rend une SORTIE VIDE sans "
     "erreur -- donc indistinguable d'un depot sans branches. -> forme qui MARCHE : "
     "l'outil **Bash** (git y est passthrough de bash_guard, le compte de session a "
     "l'egress), ou `run action=trusted_script` pour un script git-tracke. "
     "Ne pas conclure d'une sortie vide que la capacite n'existe pas."),
    # LE COMPTE D'EXECUTION EST UN CHOIX, PAS UNE FATALITE. Trois comptes existent —
    # LaForgeSbxOffline (defaut), LaForgeSbxOnline, LaForgeTrusted — et `run` les
    # selectionne par `sandbox=`. Mesure 2026-08-26 : Playwright expire en 180 s sous le
    # defaut, SANS erreur franche (il pilote le navigateur par le loopback, que ce compte
    # bloque), et se lance en 1,3 s sous `sandbox="online"`. Le timeout muet envoie
    # chercher la cause partout ailleurs — profil, chemin des navigateurs, mode headed :
    # trois fausses pistes payees le meme jour avant d'essayer simplement l'autre compte.
    # PERIME le 2026-12-08 : `sandbox="online"` est desormais REFUSE par le hub (« sandbox='online'
    # inconnu -- REFUSE (fail-closed). Types valides : local, console, ps_clm, docker, windows, wasm,
    # gvisor ») ; ce conseil envoyait vers un refus. Mesure du meme jour : `run action=trusted_script
    # path=tools/forge_ui_campaign.py` -> campagne complete en 181 s, login ETABLI (credential coffre).
    (r"\b(playwright|forge_ui_campaign|launch_persistent_context|chromium|firefox\.exe)\b",
     "navigateur/Playwright : IMPOSSIBLE sous le compte offline (defaut) — timeout muet, "
     "pas d'erreur. -> script git-tracke : `run action=trusted_script path=tools/NOM.py` "
     "(mesure 2026-12-08 : forge_ui_campaign en 181 s, login etabli). `sandbox=\"online\"` "
     "n'existe plus (refus fail-closed) ; egress seul = `network=true`. Lecture d'un artefact "
     "produit : borner la sortie."),
    (r"(?<!_)\bdocker\s+(ps|images|inspect|logs|start|stop|rm|run|exec|version|restart)\b",
     "docker BRUT echoue sous le compte PAR DEFAUT (LaForgeSbxOffline, hors "
     "docker-users) : 'permission denied'. Mais LaForgeSbxOnline et LaForgeTrusted "
     "SONT dans docker-users (corrige 2026-09-02, owner) -> `network=true` ou "
     "`action=trusted_script` marchent en direct. Voie gouvernee : outil "
     "`docker_action`, argv sans le mot 'docker'. NB : une erreur 500 du moteur "
     "n'est PAS un refus d'ACL -- c'est Docker qui redemarre."),
    (r"\bcd\b[^&|]*&&[^&|]*\bgit\b|\bcd\b[^&|]*\bgit\b",
     "`cd <repo> && git` -> 'dubious ownership' (le sandbox n'est pas l'owner). "
     "-> `git -c safe.directory=* -C \"<path>\"`, JAMAIS de cd."),
    (r'\bfind\s+/c\s+"(?:")?\s*$|\bfind\s+/c\s+""(?!\s*/v)|\|\s*find\s+/c\s+""',
     "`find /c \"\"` rend TOUJOURS 0 (find ne matche pas la chaîne vide). "
     "-> `find /c /v \"\"` pour compter des lignes."),
    (r"\bsubprocess\.(Popen|run|call|check_output)\b",
     "subprocess sous action=python : PERMIS sous le compte bac a sable (LaForgeSbx*, parite avec run shell "
     "depuis le 27/09, mesure 18/10 : whoami passe) ; REFUSE seulement hors de ce compte (pool du hub, gVisor), "
     "ou l'audit hook WORKSPACE_GUARD serait contourne. Refus vu -> action=shell ou run_job."),
    (r"\bwmic\b",
     "`wmic` déprécié/absent. -> `tasklist` (ou `tasklist /FI`)."),
    # (la regle « cmdlets PowerShell » vit desormais dans REGLES_CMD_SEULEMENT :
    #  elle ne vaut QUE sous le compte par defaut, cf. _regles_du_shell)
    (r"\bos\.access\([^)]*W_OK",
     "`os.access(path, W_OK)` MENT sous Windows (ne teste pas les ACL). "
     "-> tenter l'écriture avec sauvegarde, c'est le seul test honnête."),
    (r'\bfindstr\s+"[^"/]+\s+[^"/]+"',
     "`findstr \"a b\"` cherche a OU b (espaces = littéraux séparés). "
     "-> phrase exacte : `findstr /c:\"a b\"`."),
    (r"\bpy_compile\.compile\(",
     "`py_compile.compile()` -> PermissionError sur __pycache__ (sandbox). "
     "-> `compile(open(f).read(), f, 'exec')` en mémoire."),
    (r"\bpip\s+install\b",
     "`pip install` dans un env owner échoue (HOME=Default -> user-site refusé). "
     "-> action OWNER (`!`), et un CLI tiers va dans un env DÉDIÉ, pas LAFORGE_PYTHON."),
    (r"\bgh\s+run\s+watch\b[^|]*\|\s*tail",
     "`gh run watch | tail` rend le code de tail (un run ROUGE se lit exit 0). "
     "-> `gh run view <id> --json conclusion`."),
]

# SELECTION PAR CLASSE D'ACTION, pas par texte. Ces regles ne valent que pour un
# TRAVAIL DEPORTE (`run_job`, `trusted_script`). Mesure 2026-09-07, trois minutes
# apres leur ecriture : placees dans REGLES, elles tiraient sur un simple
# `git add tools/ci_local.py` -- le chemin apparait, la regle croit a un
# lancement. Un garde qui crie a faux se fait desarmer, et le fichier le dit deja
# pour les regles de shell. Le sélecteur lexical reste le repli ; la CLASSE
# d'action est ce qui doit trancher.
REGLES_JOB_SEULEMENT: list[tuple[str, str]] = [
    (r"tools[/\\]ci_local\.py",
     "TRAVAIL LONG lance : ne le surveille PAS en pollant le log. Arme un Monitor "
     "VISIBLE de l'owner (owner 1/11 « je ne vois aucun monitor ») : Monitor command="
     "`\"<LAFORGE_PYTHON>\" \"<repo>/tools/forge_job_watch_cli.py\" --job <job_id> [--barriere]` "
     "(seule forme admise par bash_guard). Client sans Monitor : run_job "
     "tools/forge_job_watch_notify.py script_args=\"--progress sandbox/jobs/<job>.progress.json "
     "--rc sandbox/jobs/<job>.rc --to CLAUDE\" (--progress et --to OBLIGATOIRES). "
     "Et le `.rc` est un SIGNAL, pas le verdict : conclure sur le temoin STRUCTURE "
     "(sandbox/ci_<compte>/pytest_pur_junit.xml), jamais sur la progression. "
     "Recidive mesuree le 2026-09-03 PUIS le 2026-09-07."),
    # Lookahead ancre en DEBUT DE TEXTE, pas apres le nom de fichier : l'extracteur
    # ajoute `script` APRES `script_args`, donc un `--to` correct se retrouve AVANT
    # le nom dans la chaine concatenee. Un lookahead vers l'avant criait alors sur
    # la forme JUSTE -- faux positif attrape par le NR a son premier passage.
    (r"\A(?![\s\S]*--to\b)[\s\S]*forge_job_watch_notify\.py",
     "forge_job_watch_notify EXIGE `--progress <fichier>` et `--to <AGENT>` : sans "
     "eux il sort en rc=2 avec son usage dans le `.err`, DES LE LANCEMENT et SANS "
     "rien te signaler -- tu attends alors une notification qui ne viendra jamais. "
     "`--agent` n'existe pas, c'est `--to`. Mesure 2026-09-07, mort en 1 s."),
]

# SELECTION PAR UN CHAMP DE L'ENTREE, PAS PAR LE TEXTE. `online` / `network` sont
# des booleens : ils n'apparaissent NULLE PART dans `_texte_commande`, donc aucune
# regex de REGLES ne pourrait les voir -- une regle posee la-bas serait branchee
# sur un signal que personne n'emet. La selection se fait donc sur l'entree, comme
# `_regles_du_shell` le fait deja pour `sandbox`.
REGLES_JOB_ONLINE_SEULEMENT: list[tuple[str, str]] = [
    (r"tools[/\\]ci_local\.py",
     "la CI lancee avec `online`/`network` ne change pas que l'egress : elle change "
     "le COMPTE d'execution (LaForgeSbxOnline au lieu de LaForgeSbxOffline), donc "
     "les ACL. Mesure 2026-09-11, MEME depot a quelques heures d'ecart : "
     "9293 tests / 0 failure sous le compte par defaut, 9297 / 11 failures sous "
     "online -- et les 11 sont TOUTES des operations git (`git init` rc=1, "
     "`.git/index.lock: Permission denied`, historique introuvable). La CI n'a AUCUN "
     "besoin de reseau, elle a besoin des droits git. -> relancer SANS le drapeau. "
     "Et ne jamais comparer deux JUnit ecrits dans des `sandbox/ci_<compte>/` "
     "differents : ce sont deux mesures distinctes, pas une evolution."),
]
# LE SHELL CHANGE AVEC LE COMPTE. `action=shell` est cmd.exe sous le defaut
# (offline) et POWERSHELL sous `sandbox="trusted"` / `"online"`. Une regle qui
# ignore `sandbox` conseille donc l'inverse de la bonne forme une fois sur deux :
# mesure 2026-08-28, ce gate a repondu « action=shell est cmd.exe » a une commande
# lancee en trusted, ou la vraie cause etait qu'un `if exist` de cmd n'est pas du
# PowerShell. Un garde qui se trompe de SENS est pire qu'un garde muet.
REGLES_CMD_SEULEMENT: list[tuple[str, str]] = [
    (r"\b(Measure-Object|Select-Object|Group-Object|Where-Object|ForEach-Object)\b",
     "sous le compte par defaut (offline), action=shell est cmd.exe : ces cmdlets "
     "PowerShell n'y sont pas reconnues. -> `powershell -NoProfile -Command \"...\"`, "
     "`find`/`findstr`, ou passer en `sandbox=\"trusted\"` (qui EST du PowerShell)."),
]

# GIT ET GH PAR LE HUB -- selection par `action == "shell"` EXPLICITE : sous Bash (action
# vide) git/gh sont des passthroughs de bash_guard et tournent sous le compte de session,
# proprietaire du depot et authentifie ; la meme commande y est JUSTE. Owner 2026-11-08
# « tu fais constamment cette erreur » ; verrouille par tests/nr/test_gate_git_gh_par_le_hub_nr.py.
REGLES_HUB_SHELL_SEULEMENT: list[tuple[str, str]] = [
    (r"(?<![\w.\\/-])git(?:\.exe)?\s+(?![^\n]*safe\.directory)",
     "git par `run action=shell` : le bac (LaForgeSbxOffline) n'est PAS proprietaire du depot "
     "-> « dubious ownership » (mesure 2026-11-08). -> forme qui MARCHE par le hub : "
     "`git -c safe.directory=* -C \"<depot>\" <sous-commande>` (lecture, add, commit). "
     "Push = UNIQUEMENT tools/forge_push_sovereign.py en run_job, sur GO owner (pre-push "
     "forge_git_egress) ; jamais `git push` ni `--no-verify`. Repli Bash : "
     "UN seul segment `git -C \"<depot>\" ...`, sans `cd`, `;`, `date` ni pipe vers grep "
     "(bash_guard exige que CHAQUE segment soit passthrough)."),
    (r"(?<![\w.\\/-])gh(?:\.exe)?\s+(?!--version)",
     "gh par `run action=shell` : aucun jeton dans le bac -> « gh auth login » (mesure "
     "2026-11-08, meme avec network=true). -> gh en LECTURE = passthrough Bash, un seul "
     "segment (`gh run view <id> --json conclusion`), compte de session authentifie. "
     "gh en ECRITURE (pr create/merge, release, repo create, api non-GET) = geste owner, "
     "CI = `demander_ordre ordre=ci-lancer` : gh n'echappe JAMAIS au push souverain."),
]

REGLES_POWERSHELL_SEULEMENT: list[tuple[str, str]] = [
    (r"(?i)\bif\s+(not\s+)?exist\b|%\w+%|\b2>nul\b|\bdir\s+/[bs]\b",
     "sous `sandbox=\"trusted\"`/`\"online\"` le shell est POWERSHELL, pas cmd.exe : "
     "`if exist`, `%VAR%`, `2>nul`, `dir /b` y sont des erreurs de PARSE. -> "
     "`Test-Path`, `$env:VAR`, `2>$null`, `Get-ChildItem`. Et ne PAS relancer "
     "`powershell -NoProfile -Command` depuis ce compte : c'est deja PowerShell, "
     "le double lancement expire au cap de 120 s (mesure du jour)."),
    (r"[^&|]&(?!&)[^&|]",
     "sous `sandbox=\"trusted\"`/`\"online\"` (PowerShell), `a & b` n'enchaine PAS : "
     "`&` y lance un JOB EN ARRIERE-PLAN et rend une table Id/Name/State, si bien "
     "que la sortie parait vide. -> `commands=[...]` (une entree par commande) ou `;`."),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), msg) for p, msg in REGLES]
_COMPILED_JOB = [(re.compile(p, re.IGNORECASE), msg) for p, msg in REGLES_JOB_SEULEMENT]
_COMPILED_JOB_ONLINE = [(re.compile(p, re.IGNORECASE), msg)
                        for p, msg in REGLES_JOB_ONLINE_SEULEMENT]
_COMPILED_CMD = [(re.compile(p, re.IGNORECASE), msg) for p, msg in REGLES_CMD_SEULEMENT]
_COMPILED_PS = [(re.compile(p, re.IGNORECASE), msg) for p, msg in REGLES_POWERSHELL_SEULEMENT]
_COMPILED_HUB_SHELL = [(re.compile(p, re.IGNORECASE), msg) for p, msg in REGLES_HUB_SHELL_SEULEMENT]


def _regles_du_shell(entree: dict) -> list:
    """Regles communes + celles du shell REELLEMENT vise par cet appel.

    `sandbox` absent ou "local" = cmd.exe (defaut) ; "trusted"/"online" =
    PowerShell. Sur autre chose qu'un `action=shell` la question ne se pose pas :
    seules les regles communes s'appliquent.
    """
    action = str(entree.get("action") or "")
    # Classe d'action AVANT le texte : un travail deporte a ses propres pieges, et
    # ils ne doivent pas se declencher parce qu'un chemin de fichier passe dans un
    # `git add`. C'est le premier etage d'un selecteur par CLASSE ; le lexical
    # (REGLES) reste le repli pour tout ce qui n'est pas encore classe.
    if action in ("run_job", "trusted_script"):
        regles = _COMPILED + _COMPILED_JOB
        # Le drapeau d'egress change AUSSI le compte, donc les ACL : c'est un
        # champ BOOLEEN, invisible au texte, d'ou cette lecture de l'entree.
        # Verrouille par tests/nr/test_gate_ci_online_change_de_compte_nr.py.
        if entree.get("online") or entree.get("network"):
            regles = regles + _COMPILED_JOB_ONLINE
        return regles
    if action not in ("shell", ""):
        return _COMPILED
    sbx = str(entree.get("sandbox") or "local").lower()
    hub = _COMPILED_HUB_SHELL if action == "shell" else []
    if sbx in ("trusted", "online"):
        return _COMPILED + _COMPILED_PS + hub
    return _COMPILED + _COMPILED_CMD + hub


# Un message de commit CITE des commandes ; il n'en exécute aucune. Mesuré
# 2026-08-28, premier commit apres l'extension du gate a Bash : un message
# decrivant « docker ps -a » et « cd <repo> && git » a declenche deux nudges sur
# un `git commit` parfaitement correct. Un garde qui crie a faux se fait
# desarmer -- on retire donc la charge utile des `-m`/`-F` avant de matcher.
_ARG_TEXTE = re.compile(
    r"""-(?:m|F|message)\s+(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|@?\S+)""",
    re.DOTALL,
)


def _texte_commande(entree: dict) -> str:
    """Concatène ce qui sera exécuté : code + commands (le run tool)."""
    parts = []
    for k in ("code", "command"):
        v = entree.get(k)
        if isinstance(v, str):
            parts.append(v)
    cmds = entree.get("commands")
    if isinstance(cmds, list):
        parts.extend(str(c) for c in cmds)
    sa = entree.get("script_args")
    if isinstance(sa, str):
        parts.append(sa)
    elif isinstance(sa, list) and str(entree.get("action") or "") == "run_job":
        # une LISTE etait invisible au gate (19/10) : run_job la transmet en litteral, d'ou ce marqueur
        parts.append("SCRIPT_ARGS_LISTE_RUN_JOB " + " ".join(str(x) for x in sa))
    # `script` (run_job) et `path` (trusted_script). SANS EUX, DEUX CLASSES
    # D'APPEL ENTIERES SONT INVISIBLES AU GATE. Mesure 2026-09-07 :
    #   run_job{script: "tools/ci_local.py"}             -> 0 caractere extrait
    #   trusted_script{path: "tools/forge_npu_bench.py"} -> 0 caractere
    # Aucune regle ne pouvait donc s'y declencher, quelle qu'elle soit -- et ce
    # sont EXACTEMENT les routes gouvernees que les regles prescrivent
    # (« deporter le long en run_job », « trusted_script pour le privilegie »).
    # Le garde etait aveugle la ou il devait le plus voir. Le meme soir, une CI a
    # ete suivie par polling client alors qu'un notifieur existait : recidive deja
    # consignee le 2026-09-03, et que rien ne pouvait rappeler.
    for cle in ("script", "path"):
        v = entree.get(cle)
        if isinstance(v, str):
            parts.append(v)
    return _ARG_TEXTE.sub(" ", "\n".join(parts))


def _messages_de_commit(entree: dict) -> list:
    """Les arguments -m/-F, que `_texte_commande` ecarte VOLONTAIREMENT.

    Le gate ignore le contenu d'un `-m` pour ne pas crier sur une commande
    seulement CITEE dans un message. Mais un message a ses propres pieges : sous
    bash, un backtick y ouvre une SUBSTITUTION DE COMMANDE. Le shell execute le
    mot, echoue, et il DISPARAIT du commit — sans que rien n'echoue visiblement,
    puisque le commit passe.

    Paye QUATRE fois le 2026-08-29, dont deux le meme soir : `argv` et `cible()`
    avales d'un message qui les expliquait justement. On ne scanne donc pas ces
    arguments avec les regles generales (faux positifs assures) — seulement pour
    ce piege-la, qui leur est propre."""
    brut = []
    for cle in ("code", "command"):
        val = entree.get(cle)
        if isinstance(val, str):
            brut.append(val)
    cmds = entree.get("commands")
    if isinstance(cmds, list):
        brut.extend(str(c) for c in cmds)
    joint = "\n".join(brut)
    if "commit" not in joint:
        return []
    return _ARG_TEXTE.findall(joint)


# ---------------------------------------------------------------------------
# DISCIPLINE DE DEPENSE -- le seul garde BLOQUANT de ce fichier, et c'est voulu.
#
# Mesure du 2026-09-11 : 15 % du quota en 1h30. Poste principal, les snapshots
# navigateur rendus INTEGRALEMENT dans la reponse (/forge/feed ~500 lignes de
# YAML, /postal ~200) -- et re-factures a CHAQUE tour, puisque chaque tour
# renvoie tout l'historique. Un dump de 500 lignes ne se paie pas une fois : il
# se paie N fois.
#
# Les outils exposaient DEJA la sortie bornee, et leur description avait ete
# lue. C'etait la TROISIEME fois de la session qu'une option documentee etait
# ratee (--storage-state, --secrets, puis filename). Une discipline qui echoue
# trois fois en trois heures ne tient pas par la volonte : elle devient un mur.
#
# Tout le reste de ce fichier reste en nudge (return 0). ICI seulement on
# REFUSE -- et on dit par ou passer : un mur sans issue se contourne ou se
# desarme, et ne garde alors plus rien.
# ---------------------------------------------------------------------------

# outil -> bornes qui rendent sa sortie acceptable (une seule suffit)
_DUMPS_A_BORNER = {
    "browser_snapshot": ("filename", "depth", "target", "max_chars"),
    "browser_network_requests": ("filename",),
    "browser_console_messages": ("filename",),
}


# Second volet, paye MOINS D'UNE HEURE apres la livraison du premier, et par
# celui qui venait de l'ecrire : un `type` sur le log de la CI locale a
# rapatrie 2 725 696 caracteres. Le mur navigateur etait en place ; il ne voit
# pas ce canal-la. Le poste n'est donc pas << les snapshots >>, c'est
# << rapatrier une sortie non bornee >>, quelle qu'en soit la source -- et un
# garde qu'on franchit en changeant d'outil ne garde rien (2026-09-06).
DUMP_FICHIER_SEUIL_OCTETS = 60_000  # ~15 000 tokens, deja enorme pour un tour
_OUTILS_SHELL = ("run", "Bash", "PowerShell")

# Ce qui rapatrie un fichier ENTIER.
# `\n` est un separateur a part entiere : `commands=[...]` est joint par des
# sauts de ligne, et un `^` sans re.M ne voit que la PREMIERE commande de la
# liste. Un garde qui ne couvre qu'un des deux champs d'entree du meme outil
# se franchit en changeant de champ.
_LECTEURS_ENTIERS = re.compile(
    r"(?:^|[\n|&;(]\s*)(?:type|cat|more)\s|\bGet-Content\b", re.I)

# Ce qui borne, filtre, ou ne ramene rien du tout.
# `>` seulement s'il n'est PAS precede d'un chiffre : `2>nul` redirige les
# erreurs et laisse passer tout le fichier -- c'est la forme exacte de la
# faute, elle ne doit surtout pas compter comme une borne.
_BORNES_SHELL = re.compile(
    r"\bfindstr\b|\bfind\s+[\"/]|-Tail\b|-TotalCount\b|-First\b|-Last\b"
    r"|\bSelect-(?:Object|String)\b|\bhead\b|(?<![0-9])>", re.I)

_CHEMIN_RX = re.compile(
    r'"([A-Za-z]:[\\/][^"]+)"'
    r"|'([A-Za-z]:[\\/][^']+)'"
    r'|([A-Za-z]:[\\/][^\s"\'|&<>]+)')


def _texte_brut(entree):
    """`code` + `command` + `commands`, SANS normalisation.

    Pourquoi pas `_texte_commande` : elle passe le tout dans `_ARG_TEXTE.sub`,
    qui neutralise les litteraux entre guillemets -- c'est ce qu'il FAUT pour
    les regles de forme (ne pas crier sur un nom de fichier cite dans un
    message), et c'est exactement l'inverse de ce qu'il faut ici, ou la cible
    du garde EST le chemin entre guillemets. Mesure : `type "C:\\...\\ci.log"`
    en ressortait comme `type`, et le garde ne voyait plus aucun fichier.

    Reutiliser un helper est le bon reflexe ; verifier ce qu'il NORMALISE
    avant de s'en servir en fait partie.
    """
    parts = []
    for cle in ("code", "command"):
        v = (entree or {}).get(cle)
        if isinstance(v, str):
            parts.append(v)
    cmds = (entree or {}).get("commands")
    if isinstance(cmds, list):
        parts.extend(str(c) for c in cmds)
    return "\n".join(parts)


def _gros_fichiers_cites(txt):
    """Chemins cites par la commande dont la taille DEPASSE le seuil.

    Trois etats, jamais deux : un chemin qu'on ne peut pas mesurer (absent,
    variable non resolue, ACL) n'est PAS repute gros. Refuser sur une absence
    de mesure serait la faute exactement symetrique -- et un garde qui crie a
    faux se fait desarmer.
    """
    gros = []
    for m in _CHEMIN_RX.finditer(txt):
        chemin = m.group(1) or m.group(2) or m.group(3)
        try:
            taille = os.path.getsize(chemin)
        except OSError:  # muet-ok
            # muet-ok : ILLISIBLE au sens du SYSTEME DE FICHIERS (absent, ACL,
            # chemin invalide). On ne bloque pas ce qu'on n'a pas pu voir.
            #
            # `except OSError` et NON `except Exception` : la premiere version
            # attrapait tout, et le garde est reste INERTE parce que `os`
            # n'etait pas importe -- le `NameError` se rangeait silencieusement
            # du cote << fichier illisible >>. Toutes les briques mordaient,
            # la fonction rendait une liste vide, et rien ne le disait. Un
            # chemin d'erreur trop large ne rate pas bruyamment : il transforme
            # un bug en mesure absente, qui est precisement l'etat le plus
            # rassurant. C'est le motif << conclure d'une source qui se tait >>,
            # paye ici sur mon propre garde, une heure apres l'avoir ecrit.
            continue
        if taille > DUMP_FICHIER_SEUIL_OCTETS:
            gros.append((chemin, taille))
    return gros


# ── FORME DE L'APPEL : ce que le TEXTE ne peut pas dire ─────────────────────
# Deux fautes mesurées le 2026-09-17, qu'aucune règle lexicale ne pouvait voir
# parce qu'elles ne sont pas DANS le texte — elles sont dans la STRUCTURE de
# l'appel. Le gate scannait le contenu ; ici on regarde les clés et le canal.
#
# Au-delà de ce seuil et SANS pointer_ref, un message M2M est une lettre. Le
# contrat est `{intent, pointer_ref}` vers le SSoT. Chiffre pris sur la mesure
# du jour : cinq envois à 601, 860, 1388, 1456 et 1544 caractères de substance
# inline, quand la forme correcte en faisait 115.
_SEUIL_LETTRE_M2M = 400

# Liste POSITIVE, comme `_CHAMPS_PROSE` du validateur M2M : on ne signale qu'une
# clé dont on CONNAIT le nom correct. Une clé inconnue est présumée légitime —
# un garde qui crie à faux se fait désarmer.
_CLES_FAUTIVES = {
    "run": {"command": "code", "cmd": "code", "args": "script_args",
            "commandes": "commands"},
}


# Le dossier memoire sous ses deux formes (lien `.claude/projects/<p>/memory` et cible
# `Nokido/memory`), sous-dossiers compris, jamais un fichier nomme : ripgrep lit un
# fichier explicite malgre le .gitignore.
_RX_DOSSIER_MEMOIRE = re.compile(
    r"(?:^|/)(?:\.claude/projects/[^/]+|nokido)/memory(?:/[^/.]+)*/?$|^(?:\./)?memory/?$",
    re.IGNORECASE,
)


def verdict_forme(tool_name, entree):
    """(touche, message). Fonction PURE : tout le NR passe par elle.

    Verrouillée par tests/nr/test_gate_forme_m2m_et_cles_nr.py.
    """
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}
    action = str(entree.get("action") or "")

    # 1. Un message M2M écrit comme une lettre. Le gate ne voyait JAMAIS ce cas :
    #    `main()` sortait avant, `action="notify"` n'étant pas une exécution.
    if court in ("hub", "notify") and action in ("notify", "postal", ""):
        m = entree.get("message")
        if isinstance(m, str) and len(m) > _SEUIL_LETTRE_M2M and "pointer_ref" not in m:
            return True, (
                "[forme M2M] ce message fait %d caracteres SANS `pointer_ref` : "
                "c'est une LETTRE, et le contrat M2M est un POINTEUR vers le "
                "SSoT.\n"
                "  -> forme qui MARCHE : poser le contenu "
                "(`blackboard_propose_fact`, un commit, un chunk RAG) puis "
                "envoyer `{\"intent\": ..., \"pointer_ref\": \"bb:<zone>/<cle>\", "
                "\"text\": \"<15 mots max>\"}`.\n"
                "  La limite vise la LETTRE, pas le VOLUME : un gros payload qui "
                "porte un `pointer_ref` passe sans rappel.\n"
                "  Mesure 2026-09-17 : 5 envois de 601 a 1544 caracteres inline, "
                "la forme correcte en faisait 115." % len(m))

    # 2. Une clé de paramètre qui n'existe pas. Le hub l'IGNORE en silence et
    #    exécute du vide : sortie vide, aucune erreur, indistinguable d'un
    #    script sans sortie. C'est la mauvaise moitié de `UNKNOWN != NO`.
    for fautive, bonne in (_CLES_FAUTIVES.get(court) or {}).items():
        if fautive in entree and bonne not in entree:
            return True, (
                "[forme] `%s=` n'est pas un parametre de `%s` : il est IGNORE "
                "EN SILENCE, l'appel part VIDE et tu ne verras aucune erreur.\n"
                "  -> le nom accepte est `%s=`.\n"
                "  Mesures : `command` au lieu de `code` (2026-09-17), `args` au "
                "lieu de `script_args` (2026-08-31, un digest parti sur le "
                "mauvais provider avec la limite par defaut)."
                % (fautive, court, bonne))

    # 2bis. Une tache deleguee sans veilleur : on la suit ensuite a coups de `task status`,
    #    chaque sonde re-facture l'historique. Owner 2026-11-08. Verrouille par
    #    tests/nr/test_gate_assign_arme_monitor_nr.py.
    #    Owner 08/12 « 9 monitors c'est trop » + « 15 min de gel c'est trop » : UN veilleur
    #    `--delegations --flux` suit toute la file ; `--task` seulement pour une delegation isolee.
    if court == "task" and action == "assign":
        return True, (
            "[forme] tache deleguee : UN veilleur pour toute la file, jamais un Monitor par tache "
            "ni des `task status` en rafale.\n"
            "  -> deja un veilleur `--delegations` arme : n'arme RIEN de plus.\n"
            "  -> sinon Monitor command=`\"<LAFORGE_PYTHON>\" \"<repo>/tools/forge_job_watch_cli.py\" "
            "--delegations --flux --gel-s 300` timeout_ms=1800000 (re-armer a l'expiration) ; "
            "une seule delegation isolee : `--task <task_id rendu>`.")

    # 2ter. Un ordre de restart sans veilleur : le client attend que l'owner lui dise « c'est fait ».
    #    Owner 9/11 « tu es censé récupérer automatiquement après les ordres de reboot hub envoyés,
    #    tu régresses ». Verrouille par tests/nr/test_veille_restart_hub_nr.py.
    if court == "hub" and action == "demander_ordre" and str(entree.get("ordre") or "") in ("restart", "restart-hub"):
        return True, (
            "[forme] ordre de restart : arme AUSSITOT le veilleur, n'attends pas que l'owner dise « c'est fait ».\n"
            "  -> Monitor command=`\"<LAFORGE_PYTHON>\" \"<repo>/tools/forge_job_watch_cli.py\" --hub-restart` "
            "timeout_ms=900000 : reveil sur HUB RELANCE (nouveau processus sain), NON_RELANCE ou ILLISIBLE ; "
            "puis constater l'effet du nouveau code et REPRENDRE la tache.")

    # 2quater. Arreter un pid au tray sans avoir lu QUI il est. 15/11 : pid 15644 pris pour une session agy
    #    au-dela du plafond ; c'etait l'executeur ANTIGRAVITY lui-meme. Verrouille par
    #    tests/nr/test_gate_regles_owner_cablees_nr.py.
    if (court == "hub" and action == "demander_ordre" and str(entree.get("ordre") or "") == "commande-deposer"
            and re.search(r"\bStop-Process\b[^;]*-Id\b|\btaskkill\b[^;]*/PID\b", str(entree.get("texte") or ""), re.I)):
        return True, (
            "[forme] arret d'un pid au tray : son IDENTITE est-elle PROUVEE ? -> cmdline + parent lus AVANT "
            "(psutil, ou py-spy dump dans la meme commande, AVANT l'arret) ; cmdline illisible = ILLISIBLE, ne pas "
            "deviner le role du processus.")

    # 2quinquies. `run action=python` avec un CHEMIN de fichier en `script` : `script` y est du CODE, pas un chemin.
    #    Le chemin est evalue comme une expression nue, rien ne s'execute, sortie VIDE sans erreur -- lue comme
    #    « rien trouve ». Paye 2x le 08/12 (sondes du pid 21056 et de l'empreinte de consigne). Verrouille par
    #    tests/nr/test_gate_run_python_chemin_nr.py.
    if court == "run" and action == "python":
        _s = str(entree.get("script") or entree.get("code") or "").strip()
        if "\n" not in _s and re.fullmatch(r"(?:[A-Za-z]:)?[/\\]?[^\s\"']+\.py", _s):
            return True, (
                "[forme] `run action=python` avec un CHEMIN (%s) : `script` y est du CODE, pas un fichier. Le chemin "
                "est evalue comme une expression nue : RIEN ne s'execute, sortie VIDE sans erreur (paye 2x le 08/12).\n"
                "  -> fichier hors depot : `run action=run_job script=%s` (sortie par `job_status`) ; script "
                "git-tracke : `run action=trusted_script path=tools/<nom>.py`.\n"
                "  Une sortie vide de cet appel ne prouve RIEN (ILLISIBLE, pas « absent »)." % (_s[:120], _s[:120]))

    # 3. Grep sur le dossier memoire sans glob : le `.gitignore` le rend muet, et le
    #    silence se lit comme une absence. Verrouille par
    #    tests/nr/test_gate_grep_memoire_sans_glob_nr.py.
    if court == "Grep" and not entree.get("glob"):
        if _RX_DOSSIER_MEMOIRE.search(str(entree.get("path") or "").replace("\\", "/")):
            return True, (
                "[forme] Grep sur le dossier memoire SANS `glob` : `Nokido/.gitignore:511` "
                "porte `memory/`, Grep le respecte et rend « No files found » QUEL QUE "
                "SOIT le motif.\n"
                "  -> forme qui MARCHE : ajouter `glob: \"*.md\"`.\n"
                "  Ce resultat ne prouve aucune absence. Mesure 2026-11-05 : "
                "`autoCompactWindow` = 0 fichier sans glob, des fiches avec.")

    return False, ""


# ── COMPTE D'EXECUTION DECLARE PAR LE SCRIPT (owner 15/10 : « les problemes de compte sont recurrents, corrige-le pour
# de bon dans le process d'appel des tools ») ──────────────────────────────────────────────────────────────────────
# La regle REGLES_JOB_ONLINE_SEULEMENT cherchait `tools/ci_local.py` dans le TEXTE de l'appel. Mesure du 15/10 : la CI
# de reference est partie en `run_job online=true` par un RELAIS (`C:/tmp/drafts/rsi/ci_reference_<sha>.py`) -- le
# texte ne nommait que le relais, le gate n'a rien vu, et la CI est morte en REFUS (`.git/worktrees: Permission
# denied`, compte LaForgeSbxOnline). Un garde qui ne lit que l'emballage ne garde rien. Ici : le script DECLARE son
# compte une fois (`# nokido-compte: hors_ligne|en_ligne|owner`, en debut de ligne, 8 premiers Ko), et le gate le lit
# dans le script lance OU dans les `tools/*.py` qu'un relais appelle. Contradiction avec `online` = MUR d'emblee : ces
# combinaisons sont fausses a coup sur (mesurees le 11/09 et le 15/10), un rappel promu au 3e echec y est trop tard.
_DECLARATION_COMPTE = re.compile(r"^#\s*nokido-compte\s*:\s*(hors_ligne|en_ligne|owner)\b", re.MULTILINE)
_OUTIL_CITE = re.compile(r"tools[/\\]([A-Za-z0-9_]+\.py)")
_RACINE_DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tete_fichier(chemin: str, n: int = 8192) -> str:
    try:
        with open(chemin, encoding="utf-8", errors="replace") as fh:
            return fh.read(n)
    except OSError:
        return ""


# ── UN SCRIPT SANS ANALYSEUR D'ARGUMENTS EXECUTE SON PROPRE `--help` (faute du 2026-11-19) ─
# Un agent a lance `tools/forge_kaggle_embed_export.py --help` « pour voir la forme d'appel ».
# Ce script n'analyse PAS ses arguments : tout son corps est au niveau module, donc `--help`
# l'a EXECUTE (export reel sur une base vivante). Un `.py` sans `argparse`/`click`/`typer`/
# `getopt`/`sys.argv` ne connait pas `--help` : le drapeau est un ARGUMENT MORT, et le script
# fait son travail. MUR, pas rappel : l'effet est deja produit quand on lit le message.
_ARGS_EXPLORATOIRES = ("--help", "-h", "--version", "--dry-run")
_ANALYSEURS_ARGUMENTS = ("argparse", "click", "typer", "getopt", "sys.argv")
_RX_SEPARATEUR_COMMANDE = re.compile(r"&&|\|\||[;|\n]")
_RX_CHEMIN_PY_CITE = re.compile(r"\"([^\"\n]+?\.py)\"|'([^'\n]+?\.py)'")


def _tete_du_script(chemin: str) -> str:
    """Le script entier, borne a 1 Mo ; un chemin relatif se resout comme `compte_declare`.
    07/12 : 8 Ko de tete seulement = faux positif sur forge_log_retention (argparse importe DANS main, l. 2437),
    `--once --dry-run` bloque comme s'il l'executait. NR test_analyseur_au_dela_de_8_ko_n_est_pas_un_faux_positif."""
    chemin = str(chemin or "").strip()
    if not chemin:
        return ""
    if os.path.isabs(chemin):
        return _tete_fichier(chemin, 1 << 20)
    return _tete_fichier(os.path.join(_RACINE_DEPOT, chemin), 1 << 20)


def _candidats_d_appel(entree: dict) -> list:
    """[(chemin, commande)] : les `.py` que l'appel LANCERAIT et le texte qui les entoure.

    `path`/`script` sont des CHEMINS (espaces compris : un tmp peut en avoir) : on ne les
    decoupe JAMAIS comme une commande. `code`/`command`/`commands` sont des commandes :
    la, on decoupe, sinon un argument colle au chemin d'un autre segment.
    """
    candidats = []
    for cle in ("path", "script"):
        v = entree.get(cle)
        if isinstance(v, str) and v.strip().lower().endswith(".py"):
            candidats.append((v.strip().strip("'\""), ""))
    textes = []
    for cle in ("code", "command"):
        v = entree.get(cle)
        if isinstance(v, str) and v.strip():
            textes.append(v)
    cmds = entree.get("commands")
    if isinstance(cmds, list):
        textes.extend(str(c) for c in cmds if str(c).strip())
    for texte in textes:
        for morceau in _RX_SEPARATEUR_COMMANDE.split(texte):
            for chemin in _chemins_py(morceau):
                candidats.append((chemin, morceau))
    return candidats


def _est_interpreteur_python(jeton: str) -> bool:
    nom = os.path.basename(jeton.replace("\\", "/")).lower()
    return nom in ("python", "python3", "py") or nom.endswith("python.exe")


def _chemins_py(segment: str) -> list:
    """Les `.py` cites dans une COMMANDE : uniquement le script LANCE."""
    import shlex

    segment = str(segment or "").strip()
    if not segment:
        return []
    try:
        jetons = [j.strip("'\"") for j in shlex.split(segment, posix=False)]
    except ValueError:
        jetons = [j.strip("'\"") for j in re.split(r"\s+", segment)]
    jetons = [j for j in jetons if j]
    if not jetons:
        return []

    # Prefixes qui ne changent pas CE qui est lance (revue du 19/11) : operateur d'appel PowerShell `&`, `cmd /c`,
    # affectations d'environnement `VAR=valeur`. Sans ce saut, `& "python.exe" script.py --help` desarmait le garde.
    while jetons:
        tete = jetons[0]
        if tete == "&" or tete.lower() in ("cmd", "cmd.exe", "/c", "/k", "call", "env") \
                or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tete):
            jetons = jetons[1:]
        else:
            break
    if not jetons:
        return []

    premier = jetons[0]
    if premier.lower().endswith(".py") and len(premier) > 3:
        return [premier]
    if not _est_interpreteur_python(premier):
        return []

    i = 1
    while i < len(jetons):
        j = jetons[i]
        if j in ("-I", "-u", "-B", "-E", "-s", "-S", "-O", "-OO"):
            i += 1
        elif j in ("-X", "-W"):
            i += 2
        elif j.startswith(("-X", "-W")):
            i += 1
        elif j == "-m" or j.startswith("-"):
            return []
        elif j.lower().endswith(".py") and len(j) > 3:
            return [j]
        else:
            return []
    return []


def _argument_exploratoire(texte) -> str:
    for jeton in re.split(r"[\s,]+", str(texte or "")):
        jeton = jeton.strip("'\"")
        if jeton in _ARGS_EXPLORATOIRES:
            return jeton
    return ""


def verdict_script_sans_analyseur(tool_name, entree):
    """(bloque, message). Fonction PURE : tout le NR passe par elle.

    Verrouillee par tests/nr/test_gate_help_sans_argparse_nr.py. Bornes :
    fichier introuvable ou illisible -> PAS de blocage (illisible n'est pas coupable) ;
    script AVEC analyseur -> passe ; aucun argument exploratoire -> passe.
    """
    entree = entree or {}
    args_globaux = entree.get("script_args")
    if isinstance(args_globaux, list):
        args_globaux = " ".join(str(a) for a in args_globaux)
    args_globaux = str(args_globaux or "")
    vus = set()
    for chemin, texte in _candidats_d_appel(entree):
        if not chemin or chemin in vus:
            continue
        argument = _argument_exploratoire(texte) or _argument_exploratoire(args_globaux)
        if not argument:
            continue
        vus.add(chemin)
        tete = _tete_du_script(chemin)
        if not tete:
            continue
        if any(a in tete for a in _ANALYSEURS_ARGUMENTS):
            continue
        return True, (
            "ce script n'analyse pas ses arguments : %s l'EXECUTERAIT. "
            "Lis sa tete (get_file_skeleton ou read limit=40) avant de le lancer."
            % argument)
    return False, ""


def compte_declare(script: str, racine: str = _RACINE_DEPOT) -> tuple:
    """(compte, source) : la declaration du script lance, sinon celle du premier outil du depot qu'il appelle (relais).
    Aucune declaration -> (None, "") : le gate ne devine jamais un compte."""
    chemin = script if os.path.isabs(script) else os.path.join(racine, script)
    tete = _tete_fichier(chemin)
    m = _DECLARATION_COMPTE.search(tete)
    if m:
        return m.group(1), script
    for nom in dict.fromkeys(_OUTIL_CITE.findall(tete)):
        m = _DECLARATION_COMPTE.search(_tete_fichier(os.path.join(racine, "tools", nom)))
        if m:
            return m.group(1), "tools/" + nom
    return None, ""


# --- Regles owner qui ne vivaient QUE dans les fiches memoire (owner 15/11 : « mets-les en dur »). ---
# Chaque motif cite sa fiche. MURS (refus), pas rappels : la fiche n'a jamais suffi.
_RX_TRAY_PS_IMBRIQUE = re.compile(r"\b(?:powershell|pwsh)(?:\.exe)?\b[^|;]*?\s-(?:c|command)\b", re.IGNORECASE)
_RX_SECRET_AFFICHE = re.compile(
    r"\bgit\b[^;&|\n]*\bremote\s+-v\b"
    r"|\bgit\b[^;&|\n]*\bconfig\s+(?:--get(?:-all|-regexp)?|-l|--list)\b"
    r"|(?:^|[;&|\n]\s*)(?:printenv|env|set)\s*(?:$|[;&|\n])"
    r"|\bGet-ChildItem\s+env:|\bgci\s+env:|\bdir\s+env:",
    re.IGNORECASE,
)


def _commandes_de(court, entree):
    """Textes de commande portes par l'appel (Bash, PowerShell, run shell/python)."""
    if court in ("Bash", "PowerShell"):
        return [str(entree.get("command") or "")]
    if court == "run":
        textes = [str(entree.get("code") or "")]
        textes += [str(c) for c in (entree.get("commands") or [])]
        return textes
    return []


def verdict_regles_owner(tool_name, entree):
    """(bloque, pourquoi). Fonction PURE. Verrouillee par tests/nr/test_gate_regles_owner_cablees_nr.py."""
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}
    action = str(entree.get("action") or "")
    # feedback_delegation_preflight_omniroute_2026-11-03
    if court == "task" and action == "assign" and "RESERVE A" in str(entree.get("description") or "").upper():
        return True, ("[regle owner 3/11] « RESERVE A » interdit dans une consigne : il empeche la reaffectation "
                      "quand l'executeur est hors service. Choisir l'agent par `agent=`, retirer la mention.")
    # feedback_commande_tray_powershell_natif_2026-11-09
    if (court == "hub" and action == "demander_ordre" and str(entree.get("ordre") or "") == "commande-deposer"
            and _RX_TRAY_PS_IMBRIQUE.search(str(entree.get("texte") or ""))):
        return True, ("[regle owner 9/11] commande au tray = PowerShell 7 NATIF : l'owner la colle dans pwsh. "
                      "Un `powershell -Command \"..$var..\"` est interpole par l'hote et rien ne tourne. Ecrire la "
                      "commande nue.")
    # feedback_jamais_de_ci_sans_accord_owner_2026-10-14
    if court == "run" and action in ("run_job", "trusted_script", "shell", "python"):
        cible = " ".join(str(entree.get(k) or "") for k in ("script", "path", "code"))
        args = str(entree.get("script_args") or "") + " " + " ".join(str(c) for c in (entree.get("commands") or []))
        if "ci_local.py" in (cible + args) and "--reference" in (cible + args) \
                and "GO OWNER" not in str(entree.get("explanation") or "").upper():
            return True, ("[regle owner 14/10] aucune CI de reference sans GO owner explicite. Demander le GO "
                          "(AskUserQuestion), puis l'ecrire dans `explanation` (« GO owner <date> ») : il est journalise.")
    # feedback_never_echo_credentials
    for texte in _commandes_de(court, entree):
        if _RX_SECRET_AFFICHE.search(texte):
            return True, ("[regle owner] commande qui AFFICHE un secret (remote -v, config --get, env, set, env:) : "
                          "refusee. Chercher en comptage ou par nom de cle, jamais par valeur.")
    return False, ""


def verdict_pipelines(tool_name, entree, *, session=None, registre=None, vus=None, etat_path=None):
    """(bloque, message). Garde des pipelines officiels (config/pipelines_officiels.json).

    Partage le meme registre et le meme message que `forge_tool_gate` et `forge_hub_gate` :
    refus UNE fois par session/surface avec pointeur vers le pipeline officiel.
    Verrouillee par tests/nr/test_pipelines_incontournables_nr.py.
    """
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import verifier_contournement_pipeline as _vcp
        except ImportError:
            _racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if _racine not in sys.path:
                sys.path.insert(0, _racine)
            from app.forge_pipelines_gate import verifier_contournement_pipeline as _vcp
        ok, motif = _vcp(
            tool_name,
            entree,
            agent="CLAUDE",
            session=session,
            registre=registre,
            vus=vus,
            etat_path=etat_path,
        )
        if not ok:
            return True, motif
    except Exception:  # noqa: BLE001 - muet-ok : ne jamais casser le hook hors contexte Nokido
        pass
    return False, ""


def verdict_compte(tool_name, entree, lire=compte_declare):
    """(bloque, message). Fonction PURE (lecture injectable) : tout le NR passe par elle."""
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}
    action = str(entree.get("action") or "")
    if court != "run" or action not in ("run_job", "trusted_script"):
        return False, ""
    script = entree.get("script") if action == "run_job" else entree.get("path")
    if not isinstance(script, str) or not script.strip():
        return False, ""
    compte, source = lire(script)
    en_ligne = bool(entree.get("online") or entree.get("network"))
    if compte == "owner":
        return True, (
            "[compte] %s se declare `nokido-compte: owner` : il exige le PROFIL de l'owner (reseau + ecriture que "
            "les comptes du hub n'ont pas -- runtime/, tools/, profil). Aucun job ne peut le jouer.\n"
            "  -> le donner a l'owner comme geste en CONSOLE au dossier Nokido : `python %s`." % (source, source))
    if compte == "hors_ligne" and en_ligne and action == "run_job":
        return True, (
            "[compte] %s se declare `nokido-compte: hors_ligne`, et cet appel le lance `online=true` : le compte devient "
            "LaForgeSbxOnline, qui n'a pas les droits git du depot. Mesures : 11/09 CI 11 failures toutes git "
            "(`.git/index.lock: Permission denied`) ; 15/10 CI de reference REFUS (`.git/worktrees: Permission "
            "denied`, rc=2 muet).\n  -> relancer le MEME job SANS `online` (le gate pip-audit juge la fraicheur du "
            "temoin versionne, il ne rappelle pas PyPI)." % source)
    if compte == "en_ligne" and not en_ligne and action == "run_job":
        return True, (
            "[compte] %s se declare `nokido-compte: en_ligne`, et cet appel le lance hors ligne : LaForgeSbxOffline "
            "n'a pas d'egress, et un appel reseau y rend une sortie VIDE sans erreur.\n"
            "  -> relancer avec `online=true`." % source)
    return False, ""


# ── AUCUNE CHARGE PENDANT UNE CI DE REFERENCE (regle owner du 29/09, payee 2x ; recidive du 15/10) ─────────────────
# Le 15/10, l'agent a lance trois sessions pytest pendant la suite pure de la CI bee38e2f7 ; un worker xdist s'y est
# ecrase (cause non etablie, chevauchement etabli). La regle n'existait qu'en memoire. forge_ci_reference pose
# desormais `sandbox/ci_reference_en_cours.json` (pid + heure de creation) ; tant que ce processus VIT, la charge
# est MUREE. Temoin perime (processus mort ou pid reutilise) = ignore ; sans psutil, l'age (< 3 h) tranche.
TEMOIN_CI = os.path.join(_RACINE_DEPOT, "sandbox", "ci_reference_en_cours.json")
_CHARGE_CI = re.compile(r"\bpytest\b|ci_local\.py|forge_ci_reference|forge_mutation", re.IGNORECASE)


def ci_en_cours(chemin: str = TEMOIN_CI, maintenant: float | None = None) -> dict | None:
    try:
        with open(chemin, encoding="utf-8") as fh:
            t = json.load(fh)
    except (OSError, ValueError):
        return None
    now = time.time() if maintenant is None else maintenant
    try:
        import psutil
        p = psutil.Process(int(t.get("pid") or 0))
        cree = t.get("cree")
        if cree is not None and abs(p.create_time() - float(cree)) >= 1.0:
            return None                       # pid reutilise par un autre processus
        return t
    except ImportError:
        return t if now - float(t.get("debut") or 0) < 3 * 3600 else None
    except Exception:  # noqa: BLE001 - NoSuchProcess / pid illisible : le temoin est perime
        return None


def _source_unique_charge_ci():
    """La regle « charge de CI » vit dans l'organe d'admission (app/forge_lane_admission) : une seule definition
    pour le hub et pour le hook. Import impossible -> None, le repli local ci-dessous s'applique."""
    try:
        racine = str(Path(__file__).resolve().parent.parent)
        if racine not in sys.path:
            sys.path.insert(0, racine)
        from app import forge_lane_admission as _la
        return _la
    except Exception:  # noqa: BLE001
        return None


def _python_charge_ci(code: str) -> bool:
    """13/12 (owner « la CI devrait vivre de son cote ») : un code Python est une CHARGE s'il EXECUTE pytest,
    ci_local ou forge_ci_reference -- import de pytest, ou appel dont le texte les nomme -- pas s'il les CITE dans
    une chaine. Mesure : un calcul d'empreinte de consigne (sha256 d'un texte qui cite `tools/ci_local.py`) etait
    mure ~1 h. Code illisible (SyntaxError) -> ancienne regle sur tout le texte (fermee par defaut).
    Source unique : forge_lane_admission.code_charge_ci ; repli local si l'organe est inimportable."""
    _la = _source_unique_charge_ci()
    if _la is not None and hasattr(_la, "code_charge_ci"):
        return bool(_la.code_charge_ci(code))
    import ast
    try:
        arbre = ast.parse(code or "")
    except (SyntaxError, ValueError):
        return bool(_CHARGE_CI.search(code or ""))
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] == "pytest" for a in n.names):
            return True
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "pytest":
            return True
        if isinstance(n, ast.Call):
            try:
                texte_appel = ast.unparse(n)
            except Exception:  # noqa: BLE001
                return True
            if _CHARGE_CI.search(texte_appel):
                return True
    return False


def _script_charge_ci(entree: dict) -> bool:
    """run_job / trusted_script : la charge se juge sur le SCRIPT lance, plus en bloc. Un script de CI nomme, des
    arguments qui en lancent une, un script illisible ou non-Python -> charge (fermee par defaut)."""
    chemin = str(entree.get("path") or entree.get("script") or "")
    _la = _source_unique_charge_ci()
    if _la is not None and hasattr(_la, "script_charge_ci"):
        return bool(_la.script_charge_ci(chemin, str(entree.get("script_args") or "")))
    nom = chemin.replace("\\", "/").rsplit("/", 1)[-1]   # le NOM, jamais tout le chemin (pytest-of-<compte>)
    if not chemin or _CHARGE_CI.search(nom) or _CHARGE_CI.search(str(entree.get("script_args") or "")):
        return True
    p = Path(chemin) if os.path.isabs(chemin) else Path(__file__).resolve().parent.parent / chemin
    if p.suffix.lower() != ".py":
        return True
    try:
        source = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return True
    return _python_charge_ci(source)


def verdict_ci_en_cours(tool_name, entree, etat=ci_en_cours):
    """(bloque, message). Fonction PURE (etat injectable)."""
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}
    action = str(entree.get("action") or "")
    if court != "run" or action not in ("shell", "python", "run_job", "trusted_script", ""):
        return False, ""
    if action in ("run_job", "trusted_script"):
        charge = _script_charge_ci(entree)
    elif action == "python":
        charge = _python_charge_ci(_texte_brut(entree) or "")
    else:
        charge = bool(_CHARGE_CI.search(_texte_brut(entree) or ""))
    if not charge:
        return False, ""
    t = etat()
    if not t:
        return False, ""
    minutes = max(0, int((time.time() - float(t.get("debut") or time.time())) // 60))
    return True, (
        "[CI en cours] une CI de reference tourne sur %s depuis %d min (pid %s) : AUCUNE charge de ta part tant "
        "qu'elle n'a pas rendu son verdict (regle owner du 29/09 ; 15/10 : 3 sessions pytest pendant la suite pure, "
        "un worker xdist ecrase).\n  -> lecture, edition, git, job_status passent ; pytest, ci_local, run_job "
        "attendent la fin (le moniteur de la CI te reveillera)." % (str(t.get("sha") or "?")[:9], minutes, t.get("pid")))


def verdict_depense(tool_name, entree):
    """(bloque, message). Fonction PURE : tout le NR passe par elle.

    Le nom d'outil arrive prefixe par le serveur MCP
    (`mcp__playwright__browser_snapshot`) : on juge sur le dernier segment,
    sinon la regle ne mord que sur un serveur nomme.
    """
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}

    if court in _OUTILS_SHELL:
        txt = _texte_brut(entree)
        if txt and _LECTEURS_ENTIERS.search(txt) and not _BORNES_SHELL.search(txt):
            gros = _gros_fichiers_cites(txt)
            if gros:
                chemin, taille = gros[0]
                return True, (
                    "[depense] cette commande rapatrie %s (%d Ko) EN ENTIER dans "
                    "le contexte -- qui est re-facture a chaque tour suivant.\n"
                    "  -> forme qui MARCHE : `findstr /c:\"<motif>\" \"<fichier>\"` "
                    "pour les seules lignes utiles, ou "
                    "`powershell -NoProfile -Command \"Get-Content -LiteralPath "
                    "'<fichier>' -Tail 40\"`, ou une redirection `> fichier.out`.\n"
                    "  Note : `2>nul` ne borne RIEN, il ne redirige que les erreurs.\n"
                    "  Mesure 2026-09-11 : 2 725 696 caracteres ramenes par un "
                    "`type` sur un log de CI, une heure apres la fermeture de "
                    "l'autre porte." % (os.path.basename(chemin), taille // 1024))
        return False, ""

    bornes = _DUMPS_A_BORNER.get(court)
    if not bornes:
        return False, ""
    entree = entree or {}
    # Une borne VIDE n'est pas une borne : `filename=""` ne detourne rien.
    # Une borne VIDE n'est pas une borne : `filename=""` ne detourne rien.
    if any(entree.get(b) not in (None, "", False) for b in bornes):
        return False, ""
    autres = ", ".join("`%s`" % b for b in bornes[1:])
    return True, (
        "[depense] `%s` sans borne rapatrie la sortie ENTIERE dans le contexte, "
        "et le contexte est re-facture a CHAQUE tour suivant : un dump de 500 "
        "lignes se paie N fois, pas une.\n"
        "  -> forme qui MARCHE : `filename=...` ecrit la sortie dans un FICHIER "
        "au lieu de repondre (puis lecture ciblee)%s.\n"
        "  Mesure 2026-09-11 : 15%% du quota en 1h30, ce poste en tete."
        % (court, (", ou " + autres + " pour borner la reponse") if autres else ""))


# ---------------------------------------------------------------------------
# SENSIBILISATION — un rappel qui revient abaisse son propre seuil (2026-09-13)
#
# Directive owner, par analogie du corps : « un enfant se brule, il l'assimile
# et ne le refait plus ; et le signal de chaleur lui fait retirer la main tout
# de suite ». Trois proprietes du reflexe nociceptif :
#   1. le retrait PRECEDE la conscience (arc spinal ~25 ms contre ~300 ms pour
#      la douleur corticale) -> un garde qui laisse l'agent decider arrive trop
#      tard, par construction ;
#   2. l'apprentissage est ONE-SHOT -- une brulure suffit ;
#   3. un stimulus repete SANS consequence produit l'HABITUATION : le nudge
#      permanent n'echoue pas seulement, il ENTRAINE a l'ignorer.
#
# Mesure du 2026-09-13, un agent, une session : gates BLOQUANTS (bash_guard,
# forge_tool_gate, CRITICAL_FILES) suivis a 100 % ; nudges suivis a 0 %, dont
# l'avertissement de `governed_edit` emis 4 fois et ignore 4 fois. A l'echelle du
# corps : 2 886 editions depuis le 31/08, 13,2 % avec consultation prealable.
#
# Le precedent est dans ce fichier meme (mur des dumps) : « une discipline qui
# echoue trois fois en trois heures ne tient pas par la volonte : elle devient un
# mur ». Ce qui suit ne fait que rendre ce passage AUTOMATIQUE, au lieu de
# dependre d'un agent qui y pense -- donc d'une session, donc perdu au reboot.
#
# Le corps fait l'inverse aussi : ce qui ne fait plus mal cesse d'etre surveille.
# D'ou OUBLI_S, sans quoi on accumule des peages morts.
# ---------------------------------------------------------------------------
PROMOTION_SEUIL = 3            # le seuil du precedent : 3 echecs -> mur
PROMOTION_FENETRE_S = 7 * 86400
OUBLI_S = 90 * 86400           # habituation : au-dela, le rappel est oublie
# Ni `ROOT` ni `pathlib` n'existent dans ce module -- suppose, et paye : le hook
# levait NameError A L'IMPORT, donc il ne gardait plus RIEN. Un garde casse ne
# crie pas, il se tait : c'est le NR qui l'a dit, pas le runtime.
JOURNAL_RAPPELS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "sandbox", "capability_gate_rappels.json")


def empreinte_rappel(message: str) -> str:
    """Cle stable d'un rappel. Pas le message entier : sa forme change."""
    import hashlib

    return hashlib.sha1(message.strip().encode("utf-8", "replace")).hexdigest()[:12]


def _journal_charger() -> dict | None:
    """Rend None si ILLISIBLE — trois etats, jamais un dict vide par defaut.

    Un journal absent et un journal qu'on n'a pas pu lire ne disent pas la meme
    chose, et aucun des deux ne justifie un mur.
    """
    try:
        if not os.path.exists(JOURNAL_RAPPELS):
            return {}
        with open(JOURNAL_RAPPELS, encoding="utf-8") as _f:
            return json.load(_f)
    except Exception:  # noqa: BLE001
        return None


def _journal_noter(empreintes: list, maintenant: float) -> None:
    """Enregistre les rappels emis. Ne leve JAMAIS : un garde ne meurt pas sur
    son propre journal (mesure 2026-09-06, garde RSS tue en ecrivant le sien)."""
    journal = _journal_charger()
    if journal is None:
        return
    try:
        for cle in empreintes:
            serie = [float(t) for t in journal.get(cle, [])
                     if maintenant - float(t) < OUBLI_S]
            serie.append(maintenant)
            journal[cle] = serie[-20:]  # borne : un journal n'est pas une archive
        os.makedirs(os.path.dirname(JOURNAL_RAPPELS), exist_ok=True)
        with open(JOURNAL_RAPPELS, "w", encoding="utf-8") as _f:
            json.dump(journal, _f)
    except Exception:  # noqa: BLE001 - muet-ok, cf. ci-dessus
        pass


def promotion_verdict(empreintes: list, journal, maintenant: float) -> dict:
    """Ce rappel a-t-il assez recidive pour devenir un mur ?

    Chaque defaut a SON compteur : deux rappels differents ne s'additionnent pas,
    sinon un agent actif se ferait murer au hasard.
    """
    if not journal:
        return {"promu": False, "cle": None, "n": 0, "depuis_j": 0.0}
    for cle in empreintes:
        serie = [float(t) for t in (journal.get(cle) or [])
                 if maintenant - float(t) < OUBLI_S]
        recents = [t for t in serie if maintenant - t < PROMOTION_FENETRE_S]
        if len(recents) >= PROMOTION_SEUIL:
            return {"promu": True, "cle": cle, "n": len(recents),
                    "depuis_j": round((maintenant - min(recents)) / 86400.0, 1)}
    return {"promu": False, "cle": None, "n": 0, "depuis_j": 0.0}


# ---------------------------------------------------------------------------
# DISJONCTEUR D'IMPULSION ET ANTI-POLLING (GO owner 16/10)
# ---------------------------------------------------------------------------

def _chemin_workspace(variable: str, defaut: str) -> str:
    """Chemin pris dans `variable` (rendu absolu), sinon <depot>/sandbox/workspace/<defaut> -- jamais relatif au cwd."""
    valeur = os.environ.get(variable)
    if valeur:
        return os.path.abspath(valeur)
    return os.path.join(_RACINE_DEPOT, "sandbox", "workspace", defaut)


def _chemin_etat() -> str:
    return _chemin_workspace("NOKIDO_GATE_ETAT", "gate_state.json")


def _charger_etat(chemin: str) -> dict:
    try:
        if not os.path.exists(chemin):
            return {}
        with open(chemin, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[gate] etat du garde non charge ({chemin}) : {e}", file=sys.stderr)
        return {}


def _sauvegarder_etat(chemin: str, etat: dict) -> None:
    try:
        dossier = os.path.dirname(chemin)
        if dossier:
            os.makedirs(dossier, exist_ok=True)
        tmp_file = f"{chemin}.tmp.{os.getpid()}_{time.time()}"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(etat, f)
        os.replace(tmp_file, chemin)
    except Exception as e:
        print(f"[gate] etat du garde non sauve ({chemin}) : {e}", file=sys.stderr)


def _maintenant() -> float:
    h = os.environ.get("NOKIDO_GATE_HORLOGE")
    if h is not None:
        try:
            return float(h)
        except ValueError:  # muet-ok : horloge simulee invalide -> repli sur time.time(), sans perte
            pass
    return time.time()


def _dossier_jobs() -> str:
    j = os.environ.get("NOKIDO_GATE_JOBS")
    if j:
        return os.path.abspath(j)
    return os.path.join(_RACINE_DEPOT, "sandbox", "jobs")


def _cite_fichier_job(entree: dict, jid: str) -> bool:
    if not isinstance(entree, dict):
        return False
    rx = re.compile(
        r"sandbox(?:/|\\\\|\\)jobs(?:/|\\\\|\\)" + re.escape(jid) + r"\.(?:progress\.json|rc|log)(?:[^\w.]|$)",
        re.IGNORECASE,
    )

    def _scan(val) -> bool:
        if isinstance(val, str):
            return bool(rx.search(val))
        if isinstance(val, dict):
            return any(_scan(v) for v in val.values())
        if isinstance(val, list):
            return any(_scan(v) for v in val)
        return False

    if _scan(entree):
        return True
    try:
        return bool(rx.search(json.dumps(entree)))
    except Exception:  # muet-ok : entree non serialisable en JSON, repli sur False sans perte
        return False


def _chemin_journal() -> str:
    return _chemin_workspace("NOKIDO_GATE_JOURNAL", "gate_journal.jsonl")


_CMD_JOURNAL_MAX = 80


def _cmd_pour_journal(outil: str, entree: dict | None) -> str:
    """Commande de l'appel, CAVIARDEE puis tronquee a 80 car. (jamais un secret en clair ; "" si indisponible)."""
    try:
        entree = entree or {}
        court = str(outil or "").rsplit("__", 1)[-1]
        if court in ("Bash", "PowerShell"):
            brut = str(entree.get("command") or "")
        elif court == "run":
            brut = " ".join([str(entree.get("code") or "")] + [str(c) for c in (entree.get("commands") or [])]).strip()
            brut = brut or str(entree.get("action") or "")
        else:
            return ""
        if not brut:
            return ""
        if _RACINE_DEPOT not in sys.path:
            sys.path.insert(0, _RACINE_DEPOT)
        from app.forge_semantic_firewall import redact_for_log
        # Caviarder le texte ENTIER avant de couper : couper d'abord laisserait un jeton tronque non reconnu.
        return str(redact_for_log(brut))[:_CMD_JOURNAL_MAX]
    except Exception:  # muet-ok : caviardage indisponible -> pas de commande plutot qu'un secret en clair
        return ""


def _journaliser_refus(outil: str, motif: str, mode: str, entree: dict | None = None) -> None:
    chemin = ""
    try:
        chemin = _chemin_journal()
        dossier = os.path.dirname(chemin)
        if dossier:
            os.makedirs(dossier, exist_ok=True)
        ligne = json.dumps({
            "ts": _maintenant(),
            "outil": outil,
            "motif": motif,
            "mode": mode,
            "cmd": _cmd_pour_journal(outil, entree),
            "est_sonde": bool(est_sonde(outil, entree or {})),
        }, ensure_ascii=False)
        with open(chemin, "a", encoding="utf-8") as f:
            f.write(ligne + "\n")
    except Exception as e:
        print(f"[gate] erreur ecriture journal ({chemin or '?'}) : {e}", file=sys.stderr)


def _appliquer_decision_refus(pourquoi: str, outil: str = "", entree: dict | None = None) -> None:
    mode = os.environ.get("NOKIDO_GATE_MODE", "observer").strip().lower()
    _journaliser_refus(outil=outil, motif=pourquoi, mode=mode, entree=entree)
    if mode == "refuser":
        print(pourquoi, file=sys.stderr)
        try:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": pourquoi,
                }
            }))
        except Exception:  # muet-ok : refus deja journalise et sur stderr ; sys.exit(2) tranche sans le JSON
            pass
        sys.exit(2)
    else:
        msg = f"[OBSERVER - SERAIT REFUSE] {pourquoi}"
        print(msg, file=sys.stderr)
        try:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": msg,
                }
            }))
        except Exception:  # muet-ok : observation deja journalisee et sur stderr ; le JSON ne doit pas lever
            pass



def _contexte_filtre(message: str, session) -> str | None:
    """P1a (GO owner 22/10) : un rappel deja montre a l'identique a cette session n'est pas reinjecte
    (tools/forge_hook_rappel). Seul le texte non bloquant passe ici : un refus n'est JAMAIS filtre, et la
    sensibilisation (promotion en mur) compte chaque declenchement, montre ou non. Filtre indisponible : on montre."""
    try:
        dossier = os.path.dirname(os.path.abspath(__file__))
        if dossier not in sys.path:
            sys.path.insert(0, dossier)
        import forge_hook_rappel
        return forge_hook_rappel.filtrer(message, session or "")
    except Exception:  # noqa: BLE001 -- muet-ok : sans filtre, le rappel est montre (jamais de silence par defaut)
        return message


def _appliquer_decision_avertissement(message: str, session=None) -> None:
    print(message, file=sys.stderr)
    message = _contexte_filtre(message, session)
    if not message:
        return
    try:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": message,
            }
        }))
    except Exception:  # muet-ok : avertissement deja sur stderr ; un defaut d'ecriture JSON ne casse jamais l'appel
        pass


def verdict_anti_polling(tool_name: str, entree: dict) -> tuple[bool, str]:
    """(bloque, message). Surveillance de jobs et anti-polling."""
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}

    # 1. Un appel Monitor arme une surveillance de 1800 s
    if court == "Monitor":
        cmd_text = _texte_brut(entree) or str(entree.get("command") or "")
        m = re.search(r"""--job\s+["']?([A-Za-z0-9_\-]+)["']?""", cmd_text)
        if m:
            job_id = m.group(1)
            chemin = _chemin_etat()
            etat = _charger_etat(chemin)
            maintenant = _maintenant()
            monitors = etat.setdefault("monitors", {})
            monitors[job_id] = maintenant + 1800.0
            _sauvegarder_etat(chemin, etat)
        return False, ""

    # 2. Vérification des jobs sous surveillance
    chemin = _chemin_etat()
    etat = _charger_etat(chemin)
    monitors = etat.get("monitors") or {}
    if not monitors:
        return False, ""

    maintenant = _maintenant()
    jobs_dir = _dossier_jobs()
    action = str(entree.get("action") or "")
    cible_job_id = str(entree.get("job_id") or "").strip()
    est_run = (court == "run" or tool_name == "mcp__laforge-sovereign-hub__run")

    for jid, expire_a in list(monitors.items()):
        try:
            exp_f = float(expire_a)
        except (TypeError, ValueError):
            continue  # muet-ok : expiration invalide pour ce moniteur, entree ignoree sans bloquer les autres
        if maintenant >= exp_f:
            continue

        # EXCEPTION : si <NOKIDO_GATE_JOBS>/<id>.rc existe (job TERMINE), permettre
        rc_path = os.path.join(jobs_dir, f"{jid}.rc")
        if os.path.exists(rc_path):
            continue

        # Condition 1 : run action=job_status de ce job
        if est_run and action == "job_status":
            if cible_job_id == jid or jid in _texte_brut(entree):
                return True, (
                    f"[anti-polling] le job {jid} est deja sous surveillance active par un Monitor (1800 s) : "
                    f"ne pas poller `job_status` tant qu'il n'est pas termine ({jid}.rc absent)."
                )

        # Condition 2 : toute entree d'outil citant sandbox/jobs/<id>.(progress.json|rc|log)
        if _cite_fichier_job(entree, jid):
            return True, (
                f"[anti-polling] le job {jid} est deja sous surveillance active par un Monitor (1800 s) : "
                f"ne pas lire sandbox/jobs/{jid}.(progress.json|rc|log) tant qu'il n'est pas termine ({jid}.rc absent)."
            )

    return False, ""


def compter_tour(tours, dernier, maintenant: float) -> tuple:
    """(tours, dernier_appel, nb_tours) -- coeur PUR du disjoncteur d'impulsion, PARTAGE avec le hub
    (forge_recon_breaker.impulsion, par identite d'agent, owner 17/10 : « les garde fous doivent emaner du hub »).
    Appels a moins de 2 s = meme tour ; fenetre de 90 s."""
    tours = [float(t) for t in (tours or [])]
    d = float(dernier) if dernier is not None else None
    if d is not None and 0 <= (maintenant - d) < 2.0:
        return tours, maintenant, len(tours)
    tours = [ts for ts in tours if (maintenant - ts) <= 90.0]
    tours.append(maintenant)
    return tours, maintenant, len(tours)


# Un ACTE n'est pas une sonde (decision owner 18/10, journal assaini : ~250 « serait refuse »/jour dont une large part
# d'etapes dependantes ecrire -> tester -> committer) : pytest et git d'ecriture dans un run, tout git en Bash.
_ACTE_RUN = re.compile(r"\bpytest\b|\bgit\b[^\n|;]*?\b(commit|add|push|cherry-pick|checkout|restore|rm|mv)\b",
                       re.IGNORECASE)


def est_sonde(tool_name: str, entree: dict) -> bool:
    """Vrai si l'appel est une SONDE comptee par le disjoncteur d'impulsion (pur, sans etat)."""
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}
    if court in ("Bash", "PowerShell"):
        return not str(entree.get("command") or "").lstrip().lower().startswith("git ")
    if not (court == "run" or tool_name == "mcp__laforge-sovereign-hub__run"):
        return False
    action = str(entree.get("action") or "")
    if action == "job_status":
        return True
    if action not in ("python", "shell"):
        return False
    texte = " ".join([str(entree.get("code") or "")] + [str(c) for c in (entree.get("commands") or [])])
    return not _ACTE_RUN.search(texte)


def verdict_impulsion(tool_name: str, entree: dict) -> tuple[str | None, str]:
    """(statut, message). Disjoncteur d'impulsion : rafale de sondes fines."""
    court = str(tool_name or "").rsplit("__", 1)[-1]
    entree = entree or {}

    # Remise a zero sur governed_edit, Edit, Write, MultiEdit
    if court in ("governed_edit", "Edit", "Write", "MultiEdit"):
        chemin = _chemin_etat()
        etat = _charger_etat(chemin)
        etat["impulsion_tours"] = []
        etat["impulsion_dernier_appel"] = None
        _sauvegarder_etat(chemin, etat)
        return None, ""

    if not est_sonde(tool_name, entree):
        return None, ""

    chemin = _chemin_etat()
    etat = _charger_etat(chemin)
    maintenant = _maintenant()

    # Coeur partage avec le hub : appels a moins de 2 s = meme tour, fenetre 90 s (compter_tour).
    tours, dernier, nb_tours = compter_tour(etat.get("impulsion_tours"), etat.get("impulsion_dernier_appel"), maintenant)
    etat["impulsion_tours"] = tours
    etat["impulsion_dernier_appel"] = dernier
    _sauvegarder_etat(chemin, etat)

    if nb_tours <= 1:
        return None, ""
    elif nb_tours == 2:
        msg = (
            "[impulsion] 2e tour de sondes en rafale dans une fenetre de 90s : "
            "au 3e tour, l'appel sera refuse. "
            "Fusionne tes commandes en UN script ou run_job."
        )
        return "avertissement", msg
    else:
        msg = (
            "[impulsion] 3e tour de sondes en rafale dans une fenetre de 90s : "
            "refus au-dela du seuil. "
            "Fusionne tes commandes en UN script ou run_job."
        )
        return "refus", msg


_CONSIGNE_LONGUE_MAX = 600
_RE_POINTEUR_CONSIGNE = re.compile(r"consigne:[A-Za-z0-9][A-Za-z0-9_.-]{0,80}\.(?:txt|md)@[0-9a-f]{12}")


def verdict_consigne_longue(tool_name, entree):
    """Owner 20/11 « les assignations doivent avoir des pointeurs vers task.md pour ne pas alourdir le payload, deja
    dit ! » : une tache assignee porte sa consigne par POINTEUR `consigne:<nom>.md@<sha12>` (fichier depose dans
    sandbox/consignes/, servi par le hub a l'assignation, tools/forge_task_executor.py:7466), jamais une prose longue
    en ligne (6 taches de 2 a 3 Ko le 20/11, 5/6 en echec). MUR : l'issue est dans le message.
    NR : test_gate_consigne_longue_sans_pointeur_nr."""
    if not str(tool_name or "").endswith("__task") or str((entree or {}).get("action") or "") != "assign":
        return False, ""
    desc = str((entree or {}).get("description") or "")
    if len(desc) <= _CONSIGNE_LONGUE_MAX or _RE_POINTEUR_CONSIGNE.search(desc):
        return False, ""
    return True, ("[capability-gate] MUR -- consigne de %d car. en ligne dans `task assign`. Forme owner (9/11, "
                  "rappelee le 20/11 « deja dit ») : deposer la consigne dans sandbox/consignes/<nom>.md, calculer "
                  "l'empreinte du texte decode en UTF-8 apres normalisation des fins de ligne en LF (CRLF et CR "
                  "deviennent LF) : sha256(texte.encode('utf-8')).hexdigest()[:12], puis assigner "
                  "description=\"consigne:<nom>.md@<sha12> -- <= 15 mots\". "
                  "Une tache = un livrable + son NR ; fichiers a lire nommes." % len(desc))


def main() -> int:
    try:
        ev = json.load(sys.stdin)
    except Exception:  # noqa: BLE001 - entrée illisible : ne jamais bloquer
        return 0
    entree = ev.get("tool_input") or {}
    tool_name = ev.get("tool_name") or ""
    court = str(tool_name or "").rsplit("__", 1)[-1]

    # Grep n'est au matcher que pour sa FORME : il ne doit pas entrer dans le compte
    # de l'anti-polling, de l'impulsion ni du mur de depense.
    if court == "Grep":
        touche_grep, pourquoi_grep = verdict_forme(tool_name, entree)
        if touche_grep:
            _appliquer_decision_avertissement(pourquoi_grep, ev.get("session_id"))
        return 0

    # --- VERDICTS SOUVERAINS : anti-polling et rafale d'impulsion ---
    bloque_poll, pourquoi_poll = verdict_anti_polling(tool_name, entree)
    if bloque_poll:
        _appliquer_decision_refus(pourquoi_poll, outil=tool_name, entree=entree)
        return 0

    if court == "Monitor":
        return 0

    statut_imp, pourquoi_imp = verdict_impulsion(tool_name, entree)
    if statut_imp == "refus":
        _appliquer_decision_refus(pourquoi_imp, outil=tool_name, entree=entree)
        return 0
    elif statut_imp == "avertissement":
        _appliquer_decision_avertissement(pourquoi_imp, ev.get("session_id"))
        return 0

    # --- MUR de depense, AVANT le filtre sur `action` : les outils navigateur
    # n'ont pas d'`action`, donc le filtre ci-dessous ne les voit jamais.
    bloque, pourquoi = verdict_depense(ev.get("tool_name") or "", entree)
    if bloque:
        print(pourquoi, file=sys.stderr)
        try:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": pourquoi,
                }
            }))
        except Exception:  # noqa: BLE001 - muet-ok
            # muet-ok : le refus est DEJA sorti sur stderr et le code de retour
            # ne depend pas de ce canal. Journaliser ici ne servirait qu'a
            # faire echouer le garde sur sa propre trace -- exactement le
            # defaut paye le 2026-09-06 (garde RSS mort en ecrivant son journal).
            pass
        return 0

    # --- COMPTE d'execution DECLARE par le script, puis CHARGE pendant une CI de reference : MURS, pas rappels.
    bloque, pourquoi = verdict_regles_owner(ev.get("tool_name") or "", entree)
    if not bloque:
        # Owner 23/11 : pipelines officiels incontournables (registre config/pipelines_officiels.json).
        bloque, pourquoi = verdict_pipelines(ev.get("tool_name") or "", entree, session=ev.get("session_id"))
    if not bloque:
        # Owner 20/11 : consigne d'une tache assignee par pointeur, jamais en prose longue.
        bloque, pourquoi = verdict_consigne_longue(ev.get("tool_name") or "", entree)
    if not bloque:
        # Un .py SANS analyseur d'arguments lance avec `--help` est EXECUTE (faute du 19/11) :
        # mur, l'effet est deja produit quand on lit le message.
        bloque, pourquoi = verdict_script_sans_analyseur(ev.get("tool_name") or "", entree)
    if not bloque:
        bloque, pourquoi = verdict_compte(ev.get("tool_name") or "", entree)
    if not bloque:
        bloque, pourquoi = verdict_ci_en_cours(ev.get("tool_name") or "", entree)
    if bloque:
        print(pourquoi, file=sys.stderr)
        try:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": pourquoi,
                }
            }))
        except Exception:  # noqa: BLE001 - muet-ok : le refus est deja sur stderr
            pass
        return 0

    # --- FORME de l'appel, AVANT le filtre sur `action` : un message M2M a
    # `action="notify"` et n'aurait jamais ete vu autrement. Nudge, pas mur.
    touche_forme, pourquoi_forme = verdict_forme(ev.get("tool_name") or "", entree)
    if touche_forme:
        print(pourquoi_forme, file=sys.stderr)
        pourquoi_forme = _contexte_filtre(pourquoi_forme, ev.get("session_id"))
        if not pourquoi_forme:
            return 0
        try:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": pourquoi_forme,
                }
            }))
        except Exception:  # noqa: BLE001 - muet-ok : rappel deja sur stderr, un nudge ne casse jamais l'appel
            pass
        return 0

    action = str(entree.get("action") or "")
    # Ne s'applique qu'aux exécutions réelles (shell/python/trusted_script), pas au reste.
    if action not in ("shell", "python", "trusted_script", "run_job", ""):
        return 0
    txt = _texte_commande(entree)
    if not txt.strip():
        return 0
    touches = []
    for rx, msg in _regles_du_shell(entree):
        if rx.search(txt):
            touches.append(msg)
    if any("`" in m for m in _messages_de_commit(entree)):
        touches.append(
            "un backtick dans un message de commit ouvre une SUBSTITUTION sous "
            "bash : le shell EXECUTE le mot, et il disparait du message alors que "
            "le commit passe. Paye 4x le 2026-08-29. -> pas de backtick dans un "
            "-m ; ecrire le nom sans le citer.")
    if touches:
        # Le nudge doit ATTEINDRE l'agent. Mesure 2026-08-16 : ce garde connaissait
        # deja « os.access(W_OK) MENT sous Windows » — et l'agent a quand meme
        # conclu qu'un fichier critique etait ecrivable, puis s'est pris un
        # PermissionError. Motif : un PreToolUse qui sort en 0 ecrit sur stderr
        # dans le vide (seul un hook BLOQUANT voit son stderr remonte). Le savoir
        # etait la, le canal n'y etait pas.
        # `additionalContext` (meme mecanisme que hook_bash_compact) remonte le
        # message SANS bloquer : nudge, toujours pas mur.
        msg = "[capability-gate] forme qui MARCHE (avant que tu te trompes) :\n" + "\n".join(
            "  - " + m for m in touches[:3]
        )
        # SENSIBILISATION. Le meme rappel, servi PROMOTION_SEUIL fois dans la
        # fenetre, cesse d'etre un conseil : il devient un mur. On mesure AVANT
        # de noter, sinon l'emission courante ferait elle-meme basculer le seuil.
        _maintenant = time.time()
        _empreintes = [empreinte_rappel(m) for m in touches[:3]]
        _verdict = promotion_verdict(_empreintes, _journal_charger(), _maintenant)
        _journal_noter(_empreintes, _maintenant)

        if _verdict["promu"]:
            mur = (
                "[capability-gate] MUR — ce rappel t'a deja ete servi %d fois en "
                "%s jours, sans effet.\n%s\n"
                "  Il ne bloquera plus quand tu auras pris la forme ci-dessus : "
                "l'issue est dans le message, pas dans un contournement.\n"
                "  (Un avertissement repete sans consequence n'apprend rien — il "
                "entraine a l'ignorer. Mesure du 2026-09-13 : nudges suivis a "
                "0 %%, gardes bloquants a 100 %%.)"
                % (_verdict["n"], _verdict["depuis_j"], msg)
            )
            print(mur, file=sys.stderr)
            try:
                print(json.dumps({
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": mur,
                    }
                }))
            except Exception:  # noqa: BLE001 - muet-ok : le refus est deja sur stderr
                pass
            return 0

        print(msg, file=sys.stderr)
        msg = _contexte_filtre(msg, ev.get("session_id"))
        if not msg:
            return 0
        try:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": msg,
                }
            }))
        except Exception:  # noqa: BLE001 - muet-ok : message deja sur stderr, un nudge ne casse jamais l'appel
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
