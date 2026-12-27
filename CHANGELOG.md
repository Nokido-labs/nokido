# Changelog

Provenance : les SHA cités sont ceux du dépôt privé de développement (MIRROR.md).

<!-- changelog: 9aa578552..132958339 -->
## 2026-12-24 — alpha `9aa578552..132958339` (23 commits)

### Nouveautés
- **ci** : ecarts publics nommes par test, avec raison, sans effet en prive (`b2de41b31`)
- **ci** : liste publiee des 185 tests ecartes de la copie publique, une raison chacun (`2c37cfce3`)

### Corrections
- **diag** : une seule sonde par port et par passage de /diag (`87af44b29`)
- **ci** : suite portable par lots, un test bloque ne cache plus les suivants (`ba70f40ed`)
- **ci** : une PR vers main est jugee sur le resultat reel de la suite pure (`48ca54fa7`)
- **dist** : refuser un marqueur d'anonymisation qui casse un format Python (`5c48e619d`)
- **installeurs** : plus d'adresse privee par defaut, empreintes publiees justes (`0a3cf6904`)
- **searxng** : settings.yml ecrit aussi quand le depot est hors de C:/Users (`0edfff35e`)
- **dist** : llms-full.txt regenere apres la reecriture du README public (`8d5ddf0ed`)
- **dist** : docs/INDEX.md public ne liste que les documents publies (`67bcc860b`)
- **wheel-probe** : variables %NOM% de services.toml developpees (`03857a011`)
- **dist** : derives fideles a la politique publique, liens vers documents non publies delies (`1802bc617`)
- **hub** : un argument ecrit ou execute trop long est refuse, plus jamais coupe (`34ce40a99`)
- **suite** : 18 echecs vus seulement sur le runner GitHub, un accueil hub trop strict (`a49803b0a`)
- **hub** : le git grep des consignes quitte la boucle asyncio de handle_task_assign (`646911e7b`)
- **dist** : CODEOWNERS n'est plus publie, l'anonymisation y designait le compte d'un tiers (`08a7cb33b`)
- **install** : un telechargement coupe reprend ou il s'est arrete, essais bornes (`ed0f4af07`)
- **pack** : le banc d'acceptation sort du pack, il repondait a sa propre question (`6fca7fa28`)
- **ci** : plafond de suite-pure a 180 min, journaux root lisibles avant l'artefact, services en echec nommes (`81d1f6b11`)
- **ci** : la suite par lots nomme pytest_timeout quand le chargement auto est coupe (3 rouges de la CI de reference) (`0f5797d3c`)

### Documentation
- **specs** : specs regenerees (02_TRD et 03_APPFLOW perimees, 1 rouge de la CI de reference) (`132958339`)

### Maintenance
- **release** : 0.23.3 (`396d4d555`)
- **rsi** : heure fixee, cinq tests tombaient a la cloture de l'essai le 24/12 a 00 h (`bcecc49ad`)


<!-- changelog: 9751c3aa6..6c1ab1cb6 -->
## 2026-12-23 — alpha `9751c3aa6..6c1ab1cb6` (1 commit)

### Corrections
- **deps** : pypdf 7.2.0 (CVE-2026-150312), lock py314 re-fige (`6c1ab1cb6`)


<!-- changelog: bdf3c89cd..7500a365d -->
## 2026-12-22 — alpha `bdf3c89cd..7500a365d` (4 commits)

### Corrections
- **release** : le jeton de la voie PR demande pull_requests:write (`cea2a388b`)
- **securite** : signalements gitleaks et CodeQL de la PR publique 0.23.2 (`7efecc765`)
- **release** : la promotion lancee en script verifie la signature et accepte un sha complet (`ee9610f8b`)
- **release** : une piece non envoyee est nommee dans le resultat de l'ordre (`7500a365d`)


<!-- changelog: 173512a76..682124870 -->
## 2026-12-22 — alpha `173512a76..682124870` (10 commits)

### Nouveautés
- **release** : release par PR activee pour la 0.23.2 (REL-PR-001) (`247b5eb3c`)

### Corrections
- **deps** : litellm 1.101.3 et transformers 5.25.0 (CVE-2026-89032, CVE-2026-145808), lock py314 re-fige (`cc9368411`)
- **ci-reference** : exiger un audit des manifestes du jour, plus de 7 jours (`cd1f344a6`)
- **executeur** : caviarder le motif journalise au refus d'ecriture du registre des surfaces (`2e002d05e`)
- **dist-promotion** : la repetition lancee en script finit son menage (`4c0a72126`)
- **ci** : 28 tests lents ne font plus tomber leur bloc entier (`5c7a844c1`)
- **ci-reference** : refuser la CI si l'env isole du lock n'est pas construit et conforme (`fbea80559`)
- **ci** : le NR de sortie litellm charge le cache tiktoken verifie du produit (`682124870`)

### Documentation
- **matrice** : REL-PR-001 et 002, politique active le 22/12, effet non observe (`9ac941f50`)

### Maintenance
- **release** : 0.23.2 (`cddc563af`)


<!-- changelog: 0f4e023db..ef1202bb7 -->
## 2026-12-22 — alpha `0f4e023db..ef1202bb7` (5 commits)

### Nouveautés
- **release** : inventaire SPDX 2.3 de la wheel et de la sdist joint a la Release (SBOM-INV-001) (`9dd25bc0b`)

### Corrections
- **ci-proof** : la reprise compare le fait juge de MEMORY.md, pas ses octets (PROV-CTX-FAIT-001) (`a15e9e121`)

### Documentation
- **matrice** : SBOM-INV-001 livre, FAIL maintenu jusqu'a une release qui le porte ; errors= au NR (`ef1202bb7`)

### Maintenance
- **codeql** : saute sur un depot prive (decision owner 22/12) (`ab36b9cc8`)
- **identites** : consentement owner au tray du 22/12 00:36 (Claude Code nokido-oauth, ring 1) (`c8fb79d39`)


<!-- changelog: 92f46daa1..ea718ef58 -->
## 2026-12-21 — alpha `92f46daa1..ea718ef58` (4 commits)

### Nouveautés
- **ci** : cancel/rerun/rerun-failed d'un run par l'ordre ci-lancer (CI-RUN-001..003) (`29d7e24a8`)

### Corrections
- **tests** : bancs census juge_code sautes hors compte du bac (exige_bac) (`855f4e08e`)

### Documentation
- **index** : CONTRAT_ORDRE_CI_RUN_2026-12-21 (etage0 test_a4) (`ea718ef58`)

### Maintenance
- **n8n** : image sur Docker Hub (n8nio/n8n:3.4.3) (`27833109d`)


<!-- changelog: 449d948ac..b63c20323 -->
## 2026-12-21 — alpha `449d948ac..b63c20323` (831 commits)

### Nouveautés
- **chantier** : ouvrir un chantier owner par decision au tray (`32854f0c1`)
- **agy** : ouvrir l'Orchestrator (Carbon) aux consignes AGY, Argon exclu (`b291ae7a1`)
- **executeur** : lecteur du flux stream-json d'agy (statebus SB-2 a SB-8), depuis_agy lit enfin le champ event (`08f54fd47`)
- **executeur** : agy lance en stream-json et lu ligne a ligne, etat publie pendant la session (statebus SB-1, SB-3, SB-7) (`c3437f19d`)
- **ressources** : nokido://taches sert l'etat statebus AGY (SB-3) (`6e389ead8`)
- **conseiller** : l'outil MCP conseiller accepte roles (EX-ADV-04) (`e99dd354b`)
- **release** : le dist public part par nokido-agent[bot] (REL-SIGN-001) (`44d2358fb`)
- **release** : le tag public attend la Suite pure verte (REL-ORDER-001) (`92460bf49`)
- **rbac** : IDN-RBAC-002 plafonds des outils routes en observation (`3f9ca3906`)
- **rbac** : le gate du hub juge apres resolution d'alias (IDN-RBAC-004, observation) (`b71e46ec9`)
- **rbac** : observation puis armement IDN-RBAC-003 sur nokido_mcp_server et mcp_bridge\n\nChangelog: securite -- dispatchers sans identite : plafond ring 4 en observation (`53b45a805`)
- **rbac** : IDN-RBAC-006, ring unique gele par outil (observation) (`748bd6bbb`)
- **gouvernance** : intention a la creation, observation (B90-7) (`6499778c7`)
- **zmq** : enveloppe v1 et bornes sur le nudge (ecart ZMQ 6) (`479a8fe2f`)
- **introspect** : arete chemin -> fiche, la memoire se cherche aussi par ce qu'on touche (`ada3aa069`)
- **provenance** : commit -> session dans la note locale laforge-agent (GRC-004) (`5b876d962`)
- **introspect** : GRC-003 fichier -> commits recents par git, borne, delai = ILLISIBLE (`839f4035a`)
- **introspect** : GRC-003 cable, les fichiers vus portent leurs commits recents (`0712edfbd`)
- **router** : garde anti-Goodhart dans forge_llm_router (B90-1 lot 2, commit 0) (`b6cf55931`)
- **symptom-index** : GRC-005 cable, chaque session expose les fiches memoire qu'elle a produites (`ef2b642e7`)
- **introspect** : GRC-006, une fiche memoire est servie par les chemins qu'elle cite (`37102f10b`)
- **graph_ppr** : relier rag_graph_edges aux modules forge_* (GRC-007) (`1257414a9`)
- **graph-ppr** : GRC-007 cable, voisinage_module lit la base RAG par defaut (`33da96105`)
- **router-dt** : garde anti-Goodhart dans route_with_dt (B90-1 lot 2, etape 1) (`276f78822`)
- **task-router** : la cascade d'une tache critique reste dans l'allowlist (B90-1 lot 2, etape 2) (`8a63d3ee8`)
- **router** : garde anti-Goodhart dans call_cascade (B90-1 lot 2, P0) (`27360d9d5`)
- **router** : forced_provider dans call_cascade, apres le filtrage critique (B90-1 etape 2) (`d8d293e77`)
- **router** : deleguer route_taches vers LLMRouter.call_cascade (B90-1 etape 3) (`b8dd2d141`)
- **agy** : supporter le mode orchestrator dans resoudre et l'executeur (`0f5e9d461`)
- **router** : ajouter l'instrument taux_autonomie_locale et son NR (`1a98802e3`)
- **docker** : admettre options reductrices de privileges dans decide (`f7ca092a4`)
- **bus** : journal_corps -- journal d'evenements du corps (E-004) (`97ab63fc3`)
- **bus** : le ledger emet LEDGER_SHA_CHANGED au journal du corps (E-005) (`062df9cb4`)
- **bus** : transitions de taches au journal du corps, emises a la source (E-006) (`a66cbc2d9`)
- **bus** : admission unique au bus central -- admettre (BUS-C01) (`fa41d5748`)
- **regulation** : garde vitale globale au point unique d'endormissement (E-007/BUS-C02) (`fbe632a94`)
- **bus** : admission et relecture du bus central cote organe, rings recales (BUS-C01) (`09a61a097`)
- **coeur** : coeur muet detecte (E-008) et lecteur unique des pouls (E-003) (`db93797f4`)
- **hub** : outil event branche sur le bus central (BUS-C01), verrou BUS-C04 (`573c00e2c`)
- **bus** : canal STATE raccorde -- magasin etat_corps a derniere valeur (BUS-T10) (`40cd2470d`)
- **bus** : porte thalamique journal du corps -> percept parietal (BUS-C03) (`19694d938`)
- **m2m** : enveloppe signee par agent, verifiee avant persistance (IDN-M2M lot 2) (`c2d959194`)
- **m2m** : point d'ecriture unique de agent_messages, mode observation puis refus (IDN-M2M-009/011) (`ccbcea890`)
- **m2m** : ecrire_message doublon=ignorer pour les sites INSERT OR IGNORE (`bfb051cd7`)
- **m2m** : mode error PAR EMETTEUR (IDN-M2M-011), lu a chaque appel (`4c48f0260`)
- **tools** : portail-cle enregistre JWK EC P-256 pour agent nommee (lot A) (`97b8d447e`)
- **a2ui** : validateur A2UI v1.0 + TCK officiel vendu (livraison AGY job_3fbc7efd) (`265f9b29d`)
- **a2ui** : compose basic catalog in validator and vendor catalog.json (`7e407e27e`)
- **rsi** : sortie d'essai motivee (hors_essai: <motif>), journalisee (`3a82f88d9`)
- **hub-authz** : temps 2 -- identite exigee par defaut, en observation (`a84417a75`)
- **bus** : BUS-T03 un fait ne voyage jamais en datagramme (`b0d24186b`)
- **bus** : BUS-T02 une trame NDJSON unique, octet-identique sur STDIO et HTTP (`6b41aa586`)
- **bus** : BUS-C03 la porte thalamique sait attenuer en sommeil et semer le PPR (`e6ca667f1`)
- **bus** : BUS-C03 le circadien publie l'etat de sommeil, la porte l'ecoute (`6df3c6a2e`)
- **gate** : un commit qui cite une exigence met a jour sa matrice (observation) (`116bc73e8`)
- **bus** : BUS-E01/E02/E04 admission edge par jeton de noeud, cloture refusee, budget (`700952d6a`)
- **release** : generateur OpenVEX 0.2 (livraison AGY revue) -- aucun VEX publie sans scan (`91c45b191`)
- **delegation** : destination owner jamais remplacee par le tirage RSI, previol au tirage, journal des identites (lot 1 Claude API, revu) (`5b0be04c8`)
- **delegation** : fiche de decision nokido://body/delegation-context rendue a chaque task assign (lot 2 Claude API, revu) (`e230b7f05`)
- **vex** : empreinte sha-256 du produit obligatoire et calculee depuis l'artefact (VEX-SUJET-001) (`7d1bc6caf`)
- **identite** : CLAUDE_HEADLESS_API canonique, CLAUDE_HEADLESS alias herite, OAUTH jamais confondu (lot 3 Claude API, revu) (`74f3a04c0`)
- **delegation** : verdict de mission distinct de la sante de l'executant, refile interdit en OWNER_DIRECTED (lot 4 Claude API, revu) (`12b5dd28c`)
- **conformite** : chaine de preuve nommee par artefact, runner heberge sans cache garde (lot C1-suite, revu) (`24424dfec`)
- **delegation** : verdicts et disjoncteur communs aux six voies, refile respecte OWNER_DIRECTED (lot C6 + correctif, revu) (`f074eec98`)
- **ci** : preuve schema 3, execution_id local, parents git et lock v2 (lot C2-correctif, revu) (`e69f7b9e9`)
- **ci** : OpenVEX pip-audit signe DSSE, fraicheur des locks et tri SAST (lot C4, revu) (`d03bdbdb4`)
- **membrane** : entropie DPAPI et jetons opaques 128 bits (lot C5a, revu : portee machine) (`67d31a695`)
- **ci** : lot C3 -- signature et attestation de livraison (in-toto, DSSE, miroir verifie, naissance gouvernee) (`6ae3947d4`)
- **executor** : executeur Copilot CLI OAuth (famille copilot, outils brides) (`c12f6d930`)
- **services** : service NokidoTaskExecutorCopilot (executeur COPILOT_HEADLESS_OAUTH, session owner) (`36238e2b9`)
- **ci** : lot C7 -- verificateur client in-toto (layout, links, regles, inspections) (`fdaea3f2b`)
- **ci** : lot C10 (partiel) -- hygiene CI, decision RAM de la suite pure isolee et testee (`3991c52d5`)
- **ci** : build de release hermetique ; lock CI mesure sous empreinte ; env du lock au rejeu (C10) (`3bae58782`)
- **bac** : option --refuser-secrets, geste owner cible pour le DENY du coffre (SEC-COF-019) (`e68453661`)
- **runas** : mode de lancement trusted, principal de confiance distinct des comptes de bac (SEC-COF-016) (`52e3331d6`)
- **veilleur** : --ordre cmd-<hex> suit une commande deposee au tray jusqu'a faite ou annulee (`0a0bfc3ba`)
- **coffre** : SEC-COF-022 lanceur de pont mediateur (code + NR, inactif avant bascule owner) (`033ad3443`)
- **coffre** : SEC-COF-022 SYSTEM principal mediateur, reconnu par le SID (choix owner) (`78707c8df`)
- **coffre** : SEC-COF-022 bascule -- runAs retire des deux ponts exposes (choix owner) (`001ab017c`)
- **coffre** : recensement des principaux etendu aux services NSSM et aux entrees exposees sans runAs (`12d157aee`)
- **gate** : garde des jetons de caviardage BLOQUANT sur le code et les donnees, apres mesure du bruit (`5938112b9`)
- **sec-cof-012** : audit des ACL du coffre au demarrage du hub, reference locale (`5d70daea0`)
- **sec-cof-003** : --refuser-secrets-bac, DENY des secrets pour les trois comptes du bac (`c62522791`)
- **rsp** : IDN-RSP-002 decision RSP par action au controle de ring (observe) (`668071b3c`)
- **executeur** : le pouls porte parallele et creneaux_libres (`e3f273290`)
- **tri-branches** : integration des 13 livraisons de code vertes du tri du 17/12 (`71b603ae4`)
- **conformite** : compteur unique des 5 matrices, ligne sans statut = ILLISIBLE (`865afdc6e`)
- **conformite** : total global INCONNU si une matrice manque, SHA mesure, gabarit de lot de cloture (`6a78b2e3f`)
- **state_encoder** : compteurs passifs du repli 1024d (bridge, zero_pad) (`7c19c589b`)
- **superviseur** : rejeu du cycle de vie et isolation du banc (fonctions pures) (`0daf3073a`)
- **supervisor** : blocage persistant -- rejeu au boot, rearmement persiste, port et mode banc (`4d4903612`)
- **github_app** : socle de la release par PR -- politique, client hub, point unique publier_release_main (REL-PR-001..004) (`fab31e24a`)
- **dist_publish** : publication par le point unique publier_release_main (REL-PR-001/003/004) (`1689a0a8a`)
- **release_chaine** : pousser_dist -- REL-SIGN-001 en liste blanche en processus, release par PR (REL-PR-001/003/004) (`5f7f3da2d`)
- **hub** : action bot_publier_par_pr + portee publieur bot/pr-main-* (REL-PR-001, derogation owner 18/12) (`1d994b9b9`)
- **release** : etat pendant relu au redemarrage, toute autre publication bloquee (REL-PR-004) (`42682fb9e`)
- **effort** : journaliser l'effort reellement transmis par delegation (EFF-CLI-007) (`465393380`)
- **eventbus** : exposer trusted et signature_ok sur les evenements publies (`ac8e030a9`)
- **securite** : garde des fichiers d'identifiants du profil, cable au demarrage de session (`01c3d2594`)
- **soif** : seuil take-home 855 (record du classement) + spec BRU (`49e892b20`)
- **membrane** : cle de mission destructible derriere drapeau OFF (CLM-001..007) (`10642e318`)
- **membrane** : cloture purge checkpoint et sauvegardes par mission (CLM-005) (`314cc1772`)
- **coffre** : mise au coffre hors Windows par cle d'enveloppe au trousseau (crypto_floss) (`f30c66b22`)
- **doc** : generateur de la reference d'interface MCP (documentation_interface) (`62c389a9d`)
- **conformite** : compteur unique etendu -- matrice bus, vocabulaire normalise, statut original, niveau normatif (`3937d4fb6`)
- **dist** : PUB-INTERIM-004 -- journal assaini des commits couverts dans le commit interim (`14771c2e2`)
- **tray** : promotion next par double confirmation au tray (PUB-INTERIM-003) (`6fb3acd5b`)
- **executor** : Codex = modele par taille sans effort, plafond interne 20/jour (`980554e8d`)

### Corrections
- **veille,conseil** : veilleur ligne a ligne + conseil multi-roles (EX-ADV) (`b941f21f1`)
- **ci-proof** : reprise exige le contexte d'env hors compte (`a1eed44fc`)
- **garde-pipelines** : mot-cle veille colle a une lettre n'est pas une veille (`a2bee066b`)
- **oauth** : portee mcp:hub seule annoncee a la ressource et au defi 401 (`b4437dc0c`)
- **intent-risk** : le repli lexical ne scanne plus les donnees stockees (`743f8d24c`)
- **post-commit** : un git diff-tree en echec est dit ILLISIBLE, pas 0 fichier (`2fde4a649`)
- **tray** : fenetre de validation a delai, expiration = NON notifie (`8cf807af4`)
- **intent-risk** : le contenu d'un script run_job est soumis aux motifs (`4138efcfc`)
- **ordres** : une fenetre de validation expiree n'est pas un refus de l'owner (`f7aca191f`)
- **tray** : Non par defaut sur toute fenetre Oui/Non (Entree tapee ailleurs valait Oui) (`110649f02`)
- **tray** : une expiration = un seul toast EXPIRE ; demandeur notifie ERR_TIMEOUT (`a06e25829`)
- **flaps** : un reveil a echeance ou un rendormissement du superviseur n'est pas un flap (`b77344143`)
- **flaps** : ligne de boot illisible journalisee au lieu d'etre avalee (`6e1936d29`)
- **github_app** : prefixer_notes_release juge role, depot et tag avant tout appel (`ece613602`)
- **release** : le manifeste public ne porte plus le chemin local de la preuve (`3c9b08c3b`)
- **release** : le lot final, manifeste compris, est controle avant tout push (`be3ec2648`)
- **dist** : la generisation des chemins ne change plus le sens du code publie (`092e75a49`)
- **dist** : un lecteur V: nu devant un echappement est generise comme sa valeur (`84ecd91fa`)
- **executor** : un NR rouge n'est pas une panne de surface ; la reaffectation reprend les commits du predecesseur (`c6d7fcdfd`)
- **test** : regle 7 README -- creer le depot de test avant d'y ecrire (`ffc053d91`)
- **ci** : l'ordre tray ci-lancer peut viser le depot public (liste blanche) (`0d24b2a19`)
- **readme** : regle 8 inactive annoncee en observation, jamais un CONFORME nu (`8360bae2a`)
- **install** : le juge de la premiere requete verifie la commande, plus le mot Installation (`7c509dda0`)
- **nr** : lecture git ls-files tolerante aux octets non UTF-8 (gate firehose) (`52c817aa0`)
- **executeur** : statebus AGY aligne sur la session reelle (usage complet, user_input, cumul seul) (`93878e9cd`)
- **dist** : retirer du dist public les tests d'un module prive (REL-DIST-IMPORT-001) (`3948e1e91`)
- **dist** : un test illisible est dit, plus avale sans trace (`d91cc2692`)
- **identite** : borne du porteur du maitre armee par defaut (IDN-RBAC-005) (`58d454cec`)
- **rbac** : outil absent de la matrice refuse par defaut (IDN-RBAC-001) (`af0334247`)
- **securite** : R10 SQL lie dans list_entities, R3 refus du bac hors Windows (`1d5d10d2e`)
- **portabilite** : supprimer les chemins personnels en dur dans Deno et githooks\n\nChangelog: portabilite -- resolution dynamique de Python et app/ dans proxy_deno/main.ts et .githooks (`fe6ca1983`)
- **securite** : durcir branche dict ClawHub R4 et ajouter NR R8 spatial (`6eff16884`)
- **securite** : R4 branche dict ClawHub confinee, dossier app/ Deno decode (`143d2a2db`)
- **securite** : supprimer les shell=True residuels (A30-6)\n\nChangelog: securite -- suppression shell=True dans forge_resource_manager et forge_handlers (`13f255536`)
- **securite** : A30-6 enfants par psutil, B90-5 audit AST et shell des skills (`5ff9ffe19`)
- **securite** : supprime shell=True et pickle.load residuels, etend NR et annote faux positifs gitleaks (`e0d515431`)
- **snn** : selftest sans epoque ne leve plus UnboundLocalError (B90-3) (`6cccf057d`)
- **securite** : audit provenance SQL R9 et requetes liees\n\nChangelog: securite -- requetes SQL a valeurs liees (audit z.ai R9) (`8fbf8a1d4`)
- **startup** : la TUI ne relance plus brain_worker :5557 desactive (`ce202e18e`)
- **zmq** : brain_worker refuse de demarrer si desactive ; notify Qdrant par nudge (`308041e6d`)
- **repartiteur** : exclure executeur defaillant ou en flap\n\nChangelog: correctif -- le repartiteur n'envoie plus de taches a un executeur qui echoue sans livrer (`4cfdf97df`)
- **services** : restrict _check_zmq to loopback hosts and valid ports\n\nChangelog: securite -- la sonde ZMQ des services ne vise plus que la machine locale (`d44c970c0`)
- **services** : get_llm_endpoint en liste blanche de statuts (`531577fbb`)
- **ui** : la sonde d'interface ne prefixe plus une URL absolue (`92d307f07`)
- **securite** : frugal_cascade fail-closed quand le routeur echoue (`299b99868`)
- **introspect** : la memoire passee se compresse en pointeurs, servie avant les symboles (`73362ecb2`)
- **ram** : exclure les pouls perimes de soi et les lister a part\n\nChangelog: correctif -- le garde RAM ne compte plus un organe endormi (`725dc2e0a`)
- **ram** : pid recycle detecte sans create_time, orphelins retablis (`6bd9d374c`)
- **gate** : deplacer _intention_creation_warn de _precommit vers prepare-msg (`27fc0fc80`)
- **gate** : regle d'intention au stade prepare-commit-msg (B90-7) (`dced804eb`)
- **introspect** : chemin cite avant les graines, pointeur jamais vide (`c649b597c`)
- **provenance** : depot de session illisible journalise, jamais muet (garde recidive) (`fe0d9bf9b`)
- **introspect** : une recherche de fiches interrompue est ILLISIBLE, jamais servie comme fiche (`bb236040b`)
- **executeur** : le rejeu de la preuve RED porte un basetemp propre (cause des livraisons NR sans code) (`a17d3514b`)
- **executeur** : le rejeu du contrat tests_verts porte aussi un basetemp propre (`21efd5925`)
- **symptom-index** : une fiche memoire illisible se dit sur stderr (`5c50ec328`)
- **introspect** : une fiche memoire n'est servie qu'une fois (`d45b4d601`)
- **symptom-index** : GRC-006, les fiches d'un chemin vont de la plus recente a la plus ancienne (`4312fc5c4`)
- **rbac** : IDN-RBAC-004, forge_deep_explore declare au plafond effectif 4 (`e5d8381c9`)
- **alignment** : ancres du plancher critique vers forge_llm_router, sonde async def (`34b8cf892`)
- **merge-gate** : le commit d'integration reporte les trailers Intent: (`c1dd32705`)
- **rag-index** : CREATE rag_chunks aligne sur ce que le module ecrit (B90-2) (`62b2393aa`)
- **rag-index** : plus de balayage de rag_chunks par fichier indexe (`3731563da`)
- **agent-proxy** : envoi cloud sans pre_flight rendu visible (FIREWALL_FAIL_OPEN) (`a8c228793`)
- **agent-proxy** : SecretGuard.scan_outbound dans l'enveloppe de Provider.ask (`efa94386f`)
- **secret-guard** : scan_outbound couvre tout le prompt, plus seulement 256 Ko (`5d6b66dad`)
- **quality-gate** : un message fatal de pylint est ILLISIBLE, pas une note 0.0/10 (`ecd48b2de`)
- **router** : tache critique jamais forcee vers une famille non capable (B90-1 etape 3) (`fb029f34b`)
- **task-status** : reaffectation illisible dite INCONNU, jamais {} (derogation owner) (`f1042aeed`)
- **dist** : exclure les tests important un module bloque par le juge unique (`75f3a4e4b`)
- **acceptance** : paquet_premiere_requete_cli nomme la cause de son FAIL (`7083e2053`)
- **deps** : borner le SDK MCP sous 2 (code en API v1) (`1cff35262`)
- **securite** : SQL lie dans deux chemins joignables par MCP (`35ad1b1c8`)
- **securite** : la rotation ne dit plus ROTATED sur une ecriture refusee (`d4bf1f2ec`)
- **ci** : gate workflows critique (ILLISIBLE bloquant, cible .github, diagnostics) + NR (`82668c25a`)
- **secrets** : A30-1 2b FORGE_MCP_TOKEN rote sous SYSTEM, conseil HKCU a jour (`3cee606c9`)
- **048** : capteur d'autonomie locale borne au perimetre forge_llm_router (`e4040b14f`)
- **executeur** : reaffectation de surface par capacite (`261a43704`)
- **sql** : securiser les 13 cas SQL A_CORRIGER restants (audit 2.1) (`13889d55c`)
- **sqlcipher** : valider la cle passphrase sans changer sa semantique (`29ef133a6`)
- **bus** : retention d'etat_corps -- cles froides retirees et dites (BUS-T10) (`72221d4a6`)
- **bus** : porte thalamique -- le percept ne consomme plus les evenements montes (BUS-C03) (`0b1fddbf3`)
- **mcp** : resources/read inconnue -> -32602 pour les clients 2026-07-28 (`4dc09e2a5`)
- **acp** : set_mode sans mode annonce refuse, initialize a version illisible = -32602 (`d8e7b8c71`)
- **pouls** : lire_pouls lit le ts ISO de beat_daemon ; biblio_worker passe par l'ecrivain unique (E-002) (`8278b09f3`)
- **acp** : stopReason juste apres annulation, delai et panne ; A2UI v1.0 figee (`b1f99c826`)
- **bus** : l'outil hub event ignore les champs de transport (essai reel post-restart) (`297242943`)
- **bus** : l'outil hub event decode un payload envoye en chaine JSON objet (`347d46bc6`)
- **acp** : identite WebSocket issue du credential, X-Agent-Name seulement declare (P1 securite) (`1d0878f96`)
- **m2m** : ecrire_message n'ecrit que les colonnes presentes ; cliquet 19 -> 12 ; NR rouge lot 2 (`815428112`)
- **acp** : un seul tour actif par session ; la fermeture WebSocket annule et attend les tours (`494793822`)
- **m2m** : ecrire_message(valider=False) garde la transaction de l'appelant ; cliquet 12 -> 2 (`d8d0df965`)
- **m2m** : registre et hub ecrivent agent_messages par le point unique ; cliquet a 0 (`645a6c1e2`)
- **hub** : garde navigateur globale + CORS sans joker (temps 1) (`0505e3591`)
- **executeur** : repli OpenCode absent de la session = reaffectation sans prompt (`374467872`)
- **executeur** : limite gratuite hors pool opencode/ = reaffectation, plus de boucle (`1b588883e`)
- **agy** : rotation Neon/Carbon/Argon et replis Gemini avant Claude (`f5890ac59`)
- **executeur** : NEED_CLARIFY/NEED_HUMAN_APPROVAL jamais reaffecte (`1a9d12d5f`)
- **executeur** : couper en vol une delegation dont la tache est remplacee (`6e5a9db26`)
- **executeur** : un livrable PARTIEL ne compte pas au coupe-circuit (`5a4f9e28e`)
- **authz** : matrice() distingue journal ABSENT / ILLISIBLE / LU (`dd82b4654`)
- **executeur** : la sortie volontaire sur code change s'excuse au journal des flaps (`33c4f400b`)
- **agent-proxy** : firewall en panne = envoi cloud refuse (B90-1 fail-closed) (`7df175a68`)
- **startup** : brain_worker :5557 jamais reactive sans authentification ZMQ (z.ai) (`0bba6914e`)
- **gate** : regle d'intention armee par defaut ; elle etait sans effet (B90-7) (`43be5ea31`)
- **executeur** : chemin cite entre parentheses servi, plus de faux CONTEXTE_NON_SERVI (`81eea922f`)
- **membrane** : MEM-KEY-001 -- une cle maitresse neuve nait au coffre DPAPI, jamais a cote de membrane.db (`1cc20257f`)
- **quality-gate** : note pylint affichee sans arrondi trompeur (6.96 n'est plus « 7.0 < 7.0 ») (`092c59860`)
- **executeur** : recompense RSI non consignee journalisee au lieu d'etre avalee (`2f0e7a510`)
- **securite** : secrets a la racine bloques a la publication, bac read-only confine, fraicheur du coffre Obsidian (lot C11, revu) (`0c7858216`)
- **nr** : trois rouges preexistants -- provenance CHANGELOG posee par le generateur, gabarit publie, seuil liens commercial (`b974f6510`)
- **secrets** : saisie masquee du depot de secret, garde d'egress etendu a la saisie en echo (`dba408df5`)
- **governed_edit** : ligne corrompue du journal de naissance journalisee, jamais tue (`e60b0bcfc`)
- **arbitre** : la porte metacognitive devient un signal additif, jamais un court-circuit (`a67b26f74`)
- **collab_modes** : verification AST du code produit en mode Chef restauree (`7b960f2eb`)
- **pair_mcp** : recherche RAG des pairs classee par bm25, pointeur chunk_id rendu (`aef88e8ef`)
- **harness** : pipe stdin rompu par le CLI dit avec son rc, sortie du CLI conservee (`907341983`)
- **coffre** : sous pytest, aucune lecture ni ecriture du vrai coffre (SEC-COF-021) (`bd48fa534`)
- **membrane** : exceptions d'outil caviardees avant modele et journaux ; restore [LABEL:hash] (C5b) (`59434db49`)
- **executeur** : rien produit sous contrat de livrable ; consigne Copilot par fichier (`82337523b`)
- **executeur** : consigne Copilot hors de tout depot (`dd5e47f4d`)
- **bac** : plus de repli du code non fiable vers le compte qui lit le coffre (SEC-COF-017) (`77bb7269a`)
- **rbac** : gel IDN-RBAC-006 reconcilie (forge_deep_explore 4, event 2), 002 aligne sur 004 (`731ee3790`)
- **mcp-stdio** : journal illisible ne fait plus planter l'import du serveur (IDN-RBAC-003 rouge) (`704673932`)
- **caviardage** : jetons [IP_INTERNAL_1] livres comme donnees, restaures (famille recensee) (`2488e2eed`)
- **pipelines** : le motif de veille maison ne refuse plus l'outillage de surveillance de jobs (`1558820d5`)
- **sec-cof-020** : aucun credential statique pour un principal non fiable (jeton_pour + RSS watcher) (`0f381ba65`)
- **sec-cof-012** : reference ACL illisible distincte d'absente (`e453b688e`)
- **membrane** : MEM-COVERAGE-001 -- contenu non analysable = scan incomplet, egress cloud refuse (`00451189f`)
- **sandbox** : masquer tout compte de service a l'ecran de connexion (`7036aabdf`)
- **sec-cof-003** : un principal de bac ne tente plus de lire le coffre (`135e477c7`)
- **sec-cof-010** : spawn_as_sandbox_jobbed n'herite plus os.environ implicitement (`d32591beb`)
- **rescue** : le diagnostic NSSM ne vise plus NokidoRSSWatcher desinstalle (`1184aa1be`)
- **copilot** : triplet non interactif impose et argv valide avant lancement (IDN-COP-003) (`afe8ef534`)
- **immunite** : learn_from_audit lit enfin le journal reel (IDN-IMM-001) (`1eb264cd9`)
- **retention** : immune_antibodies bornee dans le temps (firehose) (`e90bc49c3`)
- **docker** : relache par un autre processus n'est plus journalisee 'arret_externe' (`90de498f1`)
- **executeur** : document cite non suivi servi depuis ROOT au delegue (`c305bf3c2`)
- **sec-cof-010** : env du delegue AGY en liste blanche, mode observation (`25b482a44`)
- **sec-cof-010** : ACPClient en liste blanche, primitive unique avec l'executeur (`19720616b`)
- **sec-cof-010** : harness CLI en liste blanche (Copilot, Claude, Codex, Vibe) (`1a28a1f04`)
- **muet** : journaliser 3 chemins d'erreur avales signales au commit 71b603ae4 (`8ff4cb4a0`)
- **conformite** : subprocess texte du compteur avec errors=replace (garde firehose au commit 6a78b2e3f) (`7494ef130`)
- **conformite** : compter les referentiels externes (OpenSSF, OSPS) (`1fcd8c64a`)
- **nr** : errors=replace sur le subprocess texte de test_bilan_rendu (`50d59b429`)
- **pipelines** : point d'entree reconciliation sur les options reelles du merge gate (`b7fb555a2`)
- **git_gate** : verrou QA-05 ne retire plus le point des dossiers caches (`654fd7996`)
- **resource_manager** : ws_trim sans action ni audit si gain nul, negatif ou non fini (`6a8ff4cb2`)
- **resource_manager** : mesure de gain ws_trim illisible tracee, plus avalee (`e196266e5`)
- **superviseur** : ressource absente = erreur permanente, bloque sans relance (`13ec3ef7d`)
- **organisme_vivant** : blocked porte une alerte, essentiel blocked = KO (`3b2cd5c76`)
- **supervisor** : seuil de pouls = max(tier, heartbeat_max_s declare) (`4546ce6a5`)
- **supervisor** : sortie apres sommeil ordonne = SOMMEIL, par lien causal pid + generation (`579abff31`)
- **github_app** : publier_par_pr -- 4 bloquants de la revue du 18/12 (`19415f377`)
- **github_app** : publier_par_pr lot 2 -- verdict d'arbre exige, reprises, controles pagines et statuts legacy (`0f6bf0779`)
- **github_app** : REL-SIGN-001 en liste blanche sur la primitive commune des releases ; statuts legacy pagines (`17356d73d`)
- **sec-cmp-001** : environnement des delegues en liste blanche par defaut, plus de repli du harness (`e4e5d3876`)
- **sec-cmp-004** : CI et politique de release non integrables par un delegue (banc B5) (`e98354eae`)
- **sec-cmp-003** : garde d'intention fail-closed en mode error au dispatch (`41123a647`)
- **proxy** : refus du pare-feu en 400, jamais 403 (lu comme auth du modele) (`a59ad7499`)
- **palier-effort** : drapeaux d'effort alignes sur l'aide reelle des 9 CLI (`ee910f192`)
- **packaging** : planchers d'extras coherents, contrat all/full verrouille (`84241294c`)
- **deserialisation** : forge_snn_router et forge_gnn chargent en weights_only=True (`d3f9d604e`)
- **gemini-poll** : Nokido.env illisible ne casse plus l'import du demon (`bd4e28e86`)
- **mypy** : cible la version minimale du paquet (3.12) dans les deux configurations (`5a6feb1d3`)
- **pytest** : plugin warnings reactive (retrait de -p no:warnings) (`ec2f69a6a`)
- **packaging** : declarer nokido_agent.tools.tasks (XML de taches planifiees) (`c460698de`)
- **merge-gate** : un motif de negation .gitignore n'est pas une exclusion (`d4c2f7187`)
- **merge-gate** : un rouge est toujours nomme, seul son message est masque (`2799c409f`)
- **retention** : drafts (matiere des veilles) non purgeable avant preuve de digestion (`d7248e1eb`)
- **retention** : tmp_familles -- erreurs journalisees, compte apres retrait (`93a08ff8a`)
- **secrets** : proxy netcfg lit NETCFG_MCP_TOKEN au coffre, plus Nokido.env (`17431e440`)
- **deps** : forge_brain_worker -- 5 crates montees au-dela des avis RUSTSEC (`2bf5dbd45`)
- **dist** : fichiers epingles -- controle residuel sur motifs owner seuls (etape 2 sur 2) (`03114de9f`)
- **stats** : retirer les alias robots/visiteurs, NR historique realigne sur STAT-002..004 (etape 2 sur 2) (`57db28e6c`)
- **merge_gate** : la remise en etat constate son effet au lieu de l'annoncer (`1f308563d`)
- **integrity** : verifier revocation et scope master dans is_master/require_master (`f608b18ad`)
- **homeostasis** : pas de phase en double apres timeout, etat illisible distinct d'un premier demarrage (`839984fd3`)
- **etat** : un etat persistant illisible n'est plus pris pour un premier demarrage (famille) (`d131d6afc`)
- **resource_manager** : single-flight des regulateurs periodiques du sampler (`298ecbce1`)
- **etat** : fiche de job illisible = job en vol ; drain arrete si son curseur n'est pas persiste (`55e13e749`)
- **securite** : alias M2M durci par acteur ; revocation coffre reserve rendue ; nom reserve hors coffre machine POSIX (`5256a873a`)
- **securite** : le bac PowerShell ne transmet plus l'environnement du hub (`326104ef0`)
- **securite** : jeton BASE64_SUSPECT non restitue dans les arguments d'outils du fournisseur (`248219681`)
- **securite** : unwrap_objet garde aussi l'alias BASE64_SUSPECT dans les arguments d'outils (`5dc7526bd`)
- **securite** : dossier du coffre reserve exige SYSTEM ou Administrateurs, sans lien ni jonction (`fae56dd0c`)
- **securite** : code genere par @code execute sous le compte du code non fiable, hors ligne (`7ff1cb1fe`)
- **securite** : worker ACP borne la lecture des jobs et ecrit ses resultats par temporaire exclusif (`5e041a9b6`)
- **securite** : flux SSE swarm plafonne en connexions et en octets lus (`45fd5317e`)
- **securite** : membrane ne saute plus une valeur au seul prefixe SRV_ ; journal PS echappe (`277c49772`)
- **securite** : pied de page /ui/generate echappe les valeurs issues du modele (`a0d70b6ea`)
- **securite** : pare-feu ne restitue plus BASE64_SUSPECT dans une sortie qui alimente une action (`791398dbf`)
- **securite** : bac PowerShell borne en memoire la sortie de l'enfant (`9e8a9e4bc`)
- **securite** : payload M2M a cles dupliquees sous enveloppe n'est plus tenu pour valide (`f6c428a41`)
- **securite** : membrane masque les jetons prefixes meme si la liste des sujets est illisible (`a11188a01`)
- **securite** : verifier_enveloppe respecte la transaction de l'appelant (valider=False) (`c60b483e0`)
- **securite** : fichiers du worker ACP ecrits sous DACL protegee (`9b8b1877e`)
- **securite** : garde identifiants tient compte des DENY ; requalification MEM-EGRESS-004 et SEC-COF-019 (`fe8229603`)
- **hook** : heure locale injectee a chaque message de l'owner ; dates devinees corrigees (`4e3020460`)
- **mesure** : rapport par source lit un contenu rendu en liste de blocs (`8fd61873b`)
- **banc** : crochet() sans repli python brut, interpreteur rendu (`1a8f5bcc8`)
- **banc** : _run_defaut subprocess errors=replace (`9e68a94b9`)
- **delegation** : DLG-034 rendu preserve des la fin de voie (`c1fcf7cca`)
- **firewall** : MEM-COVERAGE-001 contenu opaque en octets detecte (`c548285ab`)
- **membrane** : leurres par alea systeme ; criteres OpenSSF crypto requalifies (`e13a02c1d`)
- ruff a zero (warnings_fixed) ; audit RBAC horodate en epoch vrai (`7556dd88f`)
- **hub_handlers** : ci run appelait do_ci() sans la definir ; warnings_strict Unmet mesure (`45c9e6528`)
- **startup** : retrait de deux copies mortes (_after_wizard, _ping_brain), cliquet F821 (`634ca073f`)
- **orchestrateur** : process_user_input levait TypeError a chaque appel ; @loop NameError (`759f3b3ec`)
- **handlers** : retrait des copies mortes do_scan / do_scan_basic ; forge_handlers a 0 F821 (`70dc93e8c`)
- **ressources** : reveil des evinces / reclames sur la RAM de decision (B023) (`3f70c6783`)
- fermetures liees a leur iteration (B023) ; cliquet test_b023_fichiers_assainis_nr (`e790c94e1`)
- **tls** : serveurs TLS restreints aux suites a confidentialite persistante (crypto_pfs) (`f4367d488`)
- **dist** : journal interim -- identifiant de client OAuth caviarde dans les sujets (`408b60e9b`)
- **securite** : aucun np.load n'ouvre le pickle (famille, 3 sites) (`d8670c8d9`)
- **dist** : message de commit du dist par fichier (-F), jamais en argument (`ca265b44a`)
- **ci** : OSPS-BR-01.01 -- entrees libres du dispatch validees par liste blanche avant usage (`e59a9fe7d`)
- **ci** : suite pure publique -- retraits de publication dits, absents sans raison seuls bloquants (`ccf0b47fc`)
- **dist** : orphelins retires par tout appel de la construction declares a la suite pure (`0436508af`)
- **ordres** : ci-lancer accepte la cible <owner>/<depot>:<workflow>.yml@<ref> (`b8f881943`)
- **web_hub** : relais portail -> hub en liste blanche de segments (CodeQL py/partial-ssrf) (`ca5d4d267`)
- **securite** : famille tarslip -- toute extraction tar filtree (filter=data) + cliquet (`18ad9bab8`)
- **securite** : 2 ReDoS + plancher TLS 1.2 (CodeQL py/redos, py/insecure-protocol) (`349acb84e`)
- **securite** : journal de demarrage logboot cree en 0o600 (CodeQL py/overly-permissive-file) (`969cb0930`)
- **secrets** : add_key du routeur LLM persiste au coffre DPAPI, plus en clair dans Nokido.env (`46420fc4a`)
- **secrets** : provision_clients n'ecrit plus les jetons en clair par defaut (--emettre explicite) (`e80880c15`)
- **secrets** : famille « fragment de secret affiche » fermee + cliquet (`95489f6e5`)
- **securite** : famille stack-trace des serveurs Deno -- plus de message d'exception renvoye (`c386ffc26`)
- **securite** : reponses en statut 200 sans message d'exception (9 sites) (`a4214adc3`)
- **securite** : famille log-injection -- valeurs client neutralisees avant journal (13 sites) (`2f1f7abd6`)
- **securite** : famille pickle non verifie -- CerberusGuard retire, chargeur de modele epingle par sha256 (`7ee7c03c2`)
- **securite** : dispatcher run_shell execute dans le bac (jumeau oublie d'EXG-C15) (`b390bafaa`)
- **securite** : tempfile.mktemp remplace par mkstemp (famille CodeQL insecure-temporary-file) (`4a4f139e7`)
- **securite** : cles d'hote SSH epinglees (TOFU) au lieu de known_hosts=None / AutoAddPolicy (`7031c8848`)
- **securite** : XSS DOM web_hub (saisie rag_stream hors innerHTML, cible service_demand en http(s) seulement) (`740e6b055`)
- **securite** : relais portail->hub reconstruit le chemin segment par segment (partial-ssrf, 2e barriere) (`56b6769ce`)
- **securite** : XSS stockee rbac_views + erreurs rag_stream/graph_viz ; cliquet famille innerHTML du web_hub (`e4f466351`)
- **securite** : path-injection netcfg /preview (dossier Visio autorise, parseur XML sans entites, page plafonnee), nom OTA edge_node par liste blanche, pid acp_router en fullmatch ; NR 27 tests (rouge 25/27 job_faee6361d919, vert 33/33 job_7973fc1e2565) (`a5f9c5a30`)
- **acp_router** : KeyError de fermeture concurrente journalise en debug au lieu d'etre avale (gate recidive muet l.493/542) ; NR acp_router 64 verts job_6b550f36ee71 (`b305484c5`)
- **securite** : domaine d'URL compare sur l'hote, plus en sous-chaine (CodeQL incomplete-url-substring, 13 sites prod) : poids de confiance epistemique (evil.com/doi.org valait 0.95), classify_url, _classify_source, _modele_nu, _get_json ; NR + cliquet (rouge 14/25 job_4c6ef08da4f4, vert 72 job_c1868c904395, existants 25 job_8c99bb03d18d) (`92d25d1e2`)
- **securite** : cle API Gemini en en-tete x-goog-api-key, plus dans l'URL (journal AIR-GAP et exceptions l'exposaient) : llm_transport, key_validator, hybrid_bridge, evolutionary_engine, broker_gemini x2, collab_broker, ping_monitor, gemini_poll_daemon, secret_rotation_check ; Mammouth ?key= garde (cle-url-ok, mesure impossible bac sans egress job_f0bc6009fb9e) ; bench_groq sans fragment de cle ; NR + cliquet app/tools (rouge HEAD 11 sites/10 fichiers par git grep, vert 30 job_3a29188dc047) (`78906ab92`)
- **gate** : provider_scores declaree bornee par construction (PK provider + upsert, forge_ping_monitor) ; llm_transport declare_ollama_intent n'avale plus en silence (debug exc_info) -- verts job_86454bd54295 (`56dcf80da`)
- **securite** : bash_guard ne reaffiche plus la commande quand il bloque une FUITE de secret (stderr remontait le secret au transcript, CodeQL clear-text-logging) ; cli_route sans longueur de secret ; env_crypt journalise le type d'exception seul -- NR rouge sur le hook d'avant 2/3, vert 27 avec substitution + source_nommee (job_c7061f5a6647) (`4a397cd9b`)
- **gate** : tenants et users (forge_user_layer) declarees bornees par construction : registre d'identite, PK, creation explicite, une purge supprimerait des comptes -- firehose 5 verts job_a3296ee8a313 (`fbe4fc35b`)
- **securite** : cle Mammouth hors URL (/key/info en Bearer seul, mesure reelle 200 + info.spend job_7036d64b6e4c) ; exception cle-url-ok retiree, lot2a aligne -- verts 30 job_ff7826d09773 (`db8d029aa`)
- **release** : licence et preuve par artefact au manifeste (OSPS-LE-02.02) (`2c8a64b02`)
- **securite** : stack-trace exposee -- erreur_publique sur les sites restants, NR resserre (`f9ae832c8`)
- **ui_generate** : lire la forme reelle du routeur (model, elapsed_ms, attempts) (`1aa3c6270`)
- **security** : deduplicate and reorder ecrire_fichier_prive ACL before write (`8ec2df86b`)
- **statusline** : lancer caveman-statusline sans console (CREATE_NO_WINDOW) (`bb7fde576`)
- **sandbox_setup** : relecture ACL independante de la langue, compte ecrivain par defaut (`b668fd388`)
- **secrets** : famille ecriture privee -- freebox et kaggle par l'helper, cliquet retabli (`45907d8d0`)
- **tool_gate** : une panne du garde se dit toujours, meme quand l'action est admise (`e94444725`)
- **dev_mode** : jeton ecrit par ecrire_fichier_prive (ACL avant octets) (`6b9c2bba5`)
- **trajectory** : initialiser capacite a None dans dispatch_intent (`9671eef7e`)
- **trajectory** : EXG-C20 -- ring lu dans ALLOWED_METHODS, refus hors liste sous drapeau observer (`03027629e`)
- **mtls_ca** : cles privees par ecrire_fichier_prive, dette du cliquet soldee (`3df384feb`)
- **trajectory** : journal EXG-C20 au libelle de la SPEC (dispatch_capacite_refus_observe) (`c26382312`)
- **task_executor** : couper le connecteur apps de Codex en tache deleguee (`af71de924`)
- **trajectory** : set_opsec_level reserve a la capacite owner (ring 4) (`ec1b8e241`)
- **security** : triage CodeQL et correctifs bad-tag-filter / linkgopher (`0205d289f`)
- **security** : triage CodeQL et correctifs bad-tag-filter / linkgopher (`d32857e83`)
- **task_executor** : refuser un slot Codex non connecte au MCP (faux vert des magasins) (`7e53cec12`)
- **backup** : sequestre de cle ecrit avec ACL restreinte (CodeQL 208) (`7c4c75ae4`)
- **ordres** : decider transmet les parametres scelles a promo-next (`ac7acc51e`)
- **task_executor** : Codex delegue active le bac Windows (workspace-write rabattu en lecture seule) (`ce710024c`)
- **backup** : manifeste de generation illisible journalise (chemin muet) (`1aec19122`)
- **searxng** : settings.yml ecrit par l'ecrivain prive, SID owner lecteur (CodeQL 217) (`56cef2fc7`)
- **task_executor** : voie Codex sonde le harness worker avant depot (ABSENT != OCCUPE) (`948841519`)
- **acp_router** : annoter muet-ok sur les except KeyError et ajouter NR (`1d2e13414`)
- **pipelines** : veille_url_create_job ne prend plus « veilleur » pour une veille (`4f3ae208f`)
- **web** : le texte d'une exception n'atteint plus la reponse HTTP (CodeQL 255 259 264 271) (`9e140a31b`)
- **task_executor** : le veilleur de pannes lit le journal du slot Mammouth (`67ec6bedf`)
- **tests** : echappement \w invalide dans le gabarit de test_import_all_nr (`e9a824532`)
- **securite** : echappements Web Hub de l'audit CF19C (F-9fe6, F-8e36, F-bdf1) (`29d2840bb`)
- **securite** : comptage incremental des journaux ACP (audit CF19C F-48de) (`623e9abb6`)
- **executor** : refus de consentement = DISABLED_BY_POLICY partage, ecrivain du registre verrouille (`b6b16702b`)
- **executor** : politique owner jamais ecrasee par quota/ok, echec de propagation dit (`31d0e81a2`)
- **executor** : politique a echeance passee n'est plus « en vigueur » (`b0134c11a`)
- **executor** : refus du pare-feu semantique != panne fournisseur (aucune reaffectation) (`f241ba952`)
- **executor** : decisions du registre des surfaces prises sous le verrou (`587dc1ec2`)
- **ci** : trois gates bloquants de la CI de reference b2c7efa81 (`733185687`)
- **ci** : 17 rouges de la suite pure de la CI de reference 6562cce31 (`bc7df1d23`)
- **ci** : 45 rouges de la suite complete 681179b23 (derives du gel 15-20/12) (`b066d8fb2`)
- **ci** : timeout 300 s pour le NR Lean (lake build reel tuait le bloc 17/18) (`49720a0e1`)
- **ci** : timeout 180 s pour 10 NR lents (famille qui tue un bloc sous charge) (`e9dcdab63`)
- **test** : NR Mammouth choix modele hermetiques (depense serveur vivante neutralisee) (`6bf8d2797`)
- **audit** : rapport pip-audit versionné sans chemin de profil (`bcddf5fc7`)
- **ci** : le pré-vol juge la mesure pip-audit vue AU SHA (`1b37fce69`)
- **etage0** : cliquets avec --basetemp sous la preuve du run (`5135df79e`)
- **release** : sdist reproductible (L4R-REPRO-001) (`b63c20323`)

### Performance
- **hooks** : gate et dialogue_score muets quand ils n'ont rien a dire (`95540def8`)

### Sécurité
- **clawhub** : audit AST et prompt guard sur _sanity_check_skill\n\nChangelog: securite -- audit AST des blocs Python et prompt guard sur les skills ClawHub (B90-5) (`c2fb76821`)
- **compose** : durcissement A30-5 avec cap_add searxng et NR (`0807dc9fb`)

### Documentation
- **maturite** : exigences EX-CARD-01..05 au contrat (spec, sans code) (`0a4c1905b`)
- **gouvernance** : spec conseil multi-roles (EX-ADV-01..06) (`dfd4911c5`)
- **index** : INDEX.md regenere (CONTRACTS, SPEC_CONSEIL_MULTI_ROLES) (`8792e5f43`)
- **specs** : retro-specification regeneree (forge_spec_extractor --ecrire) (`76f87d8c9`)
- **backup** : marquer forge_backup_hotswap PERIME (F: plus hot-swap, disque 2, fin de vie) (`912798721`)
- **contrat** : exigences normatives du pare-feu d'intention et de la negociation au tray (`0c62e3c73`)
- **specs** : regeneration (05_UX_AX perimee au --verifier) (`df6b395c0`)
- **index** : INDEX.md regenere (CHANTIER_CERTIF_INCREMENTALE) (`09b40fe23`)
- **specs** : specs regenerees (05_UX_AX perimee, numeros de ligne) (`58bf807ea`)
- **ci** : completer matrice, versions et section resultats dans COUVERTURE_INSTALLATION_3OS.md (`d8d164637`)
- **ci** : documenter l'ordre de la chaine de release v0.23.1 (`6e02b4f87`)
- **ci** : add README affirmations verification report (`55ae9baf1`)
- **ci** : erratum de relecture de l'audit des preuves README v0.23.2 (`3ccafea32`)
- **ci** : exigences REL-* de la chaine de release publique (`f185da589`)
- **audit** : audit P0 du perimetre de confiance (`99891d9f9`)
- **identite** : spec du lot 1 noyau de confiance, RBAC en refus par defaut (`4d0c67509`)
- **audit** : audit externe boucle clinique, contre-verifie et range (`96ce66fad`)
- **audits** : corrige les preuves et actions du bilan z.ai v0.22.0 (`4e549f772`)
- **audit** : recensement schema rag_chunks B90-2 (`97a07cc49`)
- **audits** : registre de l'audit z.ai v2 et regles semgrep bloquantes (`72906fb10`)
- **audits** : registre z.ai v2, decisions owner A30-1/B90-6/B90-7 et avancement (`b0f22f964`)
- **audits** : preciser provenance INCONNU, services.toml et conformite EXG-C14 (B90-7) (`ac1007e4e`)
- **audits** : registre z.ai v2, A30-2 clos, B90-3 mesure, B90-7 choix owner (`5ef744b2a`)
- **audit** : recensement IDN-RBAC-003 et IDN-RBAC-006 (`90db1ff4b`)
- **audits** : completer recensement B90-1 a 24 routeurs et synchroniser registre (`5bbb571ff`)
- **audits** : registre z.ai v0.23.1 -- B90-1 arbitre (lot 1), B90-3 et R9 global faits, IDN-RBAC-004, P0 ZMQ (`637a26503`)
- **audit** : verifier EXG-C14 §5.4.6 capabilities stubs vs personas (B90-7) (`2f7313c65`)
- **audit** : preparer fusion forge_task_router vers forge_llm_router (etape 2) (`eebb1ec02`)
- **audit** : preparer migration frugal_cascade -> forge_llm_router (lot 3 B90-1) (`b80ac01c1`)
- **audit** : revue securite adverse IDN-RBAC-004 P0ZMQ (gate + lancement brain_worker) (`6a5f01a83`)
- **audits** : cartographie ZMQ P1 lecture seule (`db20b6736`)
- **gouvernance** : IDN-RBAC-003 en observation, armement interdit sans identite authentifiee (`8e827702b`)
- **wiki** : retirer mentions des 4 routeurs supprimes (B90-1 lot 1) (`8e22ea431`)
- **matrice** : IDN-RBAC-006 PARTIEL-OBSERVATION (748bd6bbb) (`7c6d481dd`)
- **audits** : registre z.ai -- B90-1 lot 1, B90-7 etape 1 et intention, ZMQ 1/3/4/5/6 faits (`2ceb4e976`)
- **specs_grille** : etat des lieux grille cognitive (`ac8bc4c66`)
- **grille** : specification normative de la grille cognitive (`4480b99a6`)
- **grille** : GRC-003, GRC-004, GRC-005 passent LIVRE (commits et NR cites) (`cf94a0d1a`)
- **grille** : GRC-006 et GRC-007 LIVRE, grille complete (GRC-001 a 007) (`790a7cbea`)
- **b90-1** : statut du lot 2, invariant anti-Goodhart tenu partout, migration restante (`08ad84903`)
- **audit** : B90-1 lot 2, etapes 1-3 livrees (`933c6c2ea`)
- **audit** : registre z.ai, B90-1 lots 2-3 livres, B90-4 fait (`0c37e0c95`)
- **audit** : B90-1 convergence, tete refutee (garde pre_flight dans Provider.ask) (`d012eb75a`)
- **rapports** : verification roadmaps lot 1/9 (`b7716cdc8`)
- **rapports** : verification roadmap lot 2/9 (16/12/2026) (`822098c80`)
- **rapports** : ajoute roadmap_verif_lot3_20261216.json (`458fa968f`)
- **rapports** : verification roadmaps lot 4/9 (`1b4c4ebee`)
- **roadmap** : verification lot 5/9 (14 items) (`29f9d13c3`)
- **roadmap** : verification lot 6/9 (14 items) (`1cd1ca091`)
- **rapports** : verification roadmaps lot 7/9 (16/12/2026) (`3bebd2826`)
- **rapports** : verification roadmaps lot 8/9 (16/12/2026) (`680b5af57`)
- **rapports** : verification roadmaps lot 9/9 (`92144ffcd`)
- **audit-zai** : registre B90-1/B90-2 au 16/12 nuit (`468a0e24c`)
- **audit-zai** : B90-1 etapes 3-4 et convergence faites, B90-2 fait (`787211209`)
- **audit** : completer audit SQL dynamique, expositions MCP et revue ciblee SURE (`a958ad41b`)
- **audit-zai** : A30-1 fait, preuve d'inventaire (empreintes seules) (`43ad4eefb`)
- **audit-zai** : A30-5 fait, demarrage reel des 4 images durcies mesure (`1ef18a2ab`)
- **community** : modeles d'issue et de PR du profil communautaire public (`732872c8b`)
- **community** : declaration d'accessibilite (`41e51617c`)
- **audit** : etude 048 voies LLM locales hors forge_llm_router (`02ae238cb`)
- **gouvernance** : matrice bus corps etats+evenements+organes v3 (`6844743a3`)
- **bus** : revue matrice bus -- 2 references corrigees, section transports QUIC-ready (`0943c93b3`)
- **bus** : E-005 requalifie -- le ledger est un ETAT, emettre LEDGER_SHA_CHANGED (`e389c13bb`)
- **bus** : E-004 requalifie -- event_stream sans importeur, forge_critical_events porte le journal (`a4f002ea0`)
- **bus** : E-004 tranche -- table journal_corps dans forge_critical_events (`dac38d0ce`)
- **gouvernance** : inventaire transports du bus BUS-T01 (`a04cbef08`)
- **bus** : avancement matrice -- E-004, E-005, BUS-T01 faits (`896df32aa`)
- **bus** : reconcilier la matrice -- BUS-T01 satisfait, repli TCP valide, conclusion journal_corps (`50b3c2124`)
- **bus** : BUS-E05 -- MTU mesure (1500 partout, Tailscale 1280, aucun 4096) (`3d162b3ad`)
- **bus** : canal STATE (BUS-T10) -- oublie dans BUS-T07, ajoute sur remarque owner (`9294bbf32`)
- **bus** : bus central bio-inspire -- axe neuro-humoral (section 8quater) (`3e5663359`)
- **gouvernance** : conception admission unique au bus central BUS-C01 (`63fce70bb`)
- **gouvernance** : etude E-003 lecteur unique des pouls, 13 lecteurs identifies, divergences semantes et recommandation (`1d96789d9`)
- **gouvernance** : conception BUS-C03 porte thalamique bus->cognition (`4dea8f69b`)
- **gouvernance** : conception BUS-T10 magasin STATE du bus (`ddc3ebe8c`)
- **gouvernance** : spec IDN-M2M origine signee JWS ES256 (`7496e4597`)
- **gouvernance** : spec IDN-M2M, les 3 INSERT OR REPLACE n'ecrasent rien (uuid neuf) (`01a53a3e6`)
- **gouvernance** : inventaire ACP et preuves (partiel, NR non listés) (`d2d76d610`)
- **gouvernance** : conception prototype A2UI Dialogue (version proposee, INCONNU explicites) (`c7a65f02c`)
- **gouvernance** : etude installeur Bordet vs Nokido (`07be9e6ab`)
- **gouvernance** : etude installeur Bordet -- ecart 6, partage de salle par lien (`459deac52`)
- **gouvernance** : spec M2M -- etat prouve 16/12 soir et lot A (le HUB signe le premier) (`21fe11f37`)
- **securite** : inventaire statique des routes HTTP du hub (:8766) et de leur authentification (`280d1e176`)
- **m2m** : constat '24 sites sans poseur commun' marque PERIME (`a950ea067`)
- **gouvernance** : etat prouve des exigences bus restantes + lots (`60488ba76`)
- **bus** : etat restant -- BUS-C03 a du code, BUS-T02 reutilise canonique_rfc8785 (`35e5f5784`)
- **gouvernance** : audit des prompts CLI 2.1.349 -- rapport et diff propose (`3fed690b6`)
- **audit-zai** : B90-7 etape 2 et regle d'intention faites (c95a460a0, dced804eb) (`9310994b0`)
- **bus** : matrice synchronisee -- T02, T03, T08, C01, C03 satisfaites ; E01, E02, E04 partielles (`bd1f1e2ed`)
- **ci** : exigences VEX (7) dans la matrice CI/CD, spec avant code (`d4c742a65`)
- **ci** : SAST par flux de donnees (CodeQL) absent -- exigences SAST-FLUX-001/002 (`c8bcf33f2`)
- **ci** : dossier de preuves pour requalifier la matrice CI/CD (`7056f0e68`)
- **gouvernance** : voie vers un second mainteneur (B90-6, proposition) (`1414e271e`)
- **zai** : registre synchronise -- B90-1 fail-closed, B90-6 voie proposee, B90-7 armee, :5557 auth exigee (`da8a02d58`)
- **ci** : requalification SLSA/L4R par Copilot, verifiee -- 7 lignes UNKNOWN/FAIL -> PARTIEL (`e2022978d`)
- **ci** : INTOTO-SEP-001 PARTIEL -- separation executant/signataire prouvee pour ci_proof, pas pour des links in-toto (`8ab41fd55`)
- **membrane** : MEM-EGRESS-001, MEM-EGRESS-002, MEM-CRYPTO-001 satisfaites (statuts perimes) (`8e8b47a5f`)
- **audits** : revue de l'etude CISO -- CISO-001 et CISO-005 (_enc_original) refutes dans le code (`6a4b97104`)
- **gouvernance** : analyse owner -- le corps sert le contexte de decision a la delegation (`6f33a7d75`)
- **gouvernance** : B90-6 -- seuils acceptes par l'owner, conformes a l'AGPLv3 (`d07fa50c6`)
- **gouvernance** : rectifier le cas vivant job_2cdf7cb7 (reaffectation par le mandant, motif journalise) (`e415b6fb0`)
- **ci** : integrer le jugement OPENCODE sur le dossier de preuves (pointeurs), refuser un PASS non prouve (`1927d035a`)
- **gouvernance** : MEM-KEY-001 satisfait -- cle maitresse de la membrane migree au coffre DPAPI (`0e3c0098a`)
- **matrice** : VEX-SUJET-001 requalifie sur preuve (7d1bc6caf), reste PARTIEL (`62f35ab82`)
- **conformite** : plan vers 100 % -- tri des 135 exigences non PASS et 12 lots CODE (C0 Claude API, revu) (`3dd31caa8`)
- **conformite** : releve des reglages GitHub 17/12, exclu de la distribution publique (lot C12, partiel) (`5eb7dd8e6`)
- **conformite** : controles source SLSA dates et requalification de 12 lignes (lot C12-suite) (`ca8df507a`)
- **conformite** : trois NON_APPLICABLE requalifies apres debat multi-roles (`aa6593113`)
- **matrice** : SEC-MULTI-001 et L4R-CORROB-001 alignes sur le debat 17/12 (`fc9fddceb`)
- **conformite** : gestes GitHub appliques 17/12 consignes, epinglage SHA impose par la plateforme (`f7de556ae`)
- **matrice** : DLG-001, 030, 031, 032 PASS apres lot C6 ; DLG-013 PARTIEL (non vivant) (`e3c42b489`)
- **matrice** : REL-SIGN-001, REL-ORDER-001, REL-DIST-IMPORT-001 au vocabulaire PARTIEL ; Two-party review RESSOURCE_INDISPONIBLE (`cea3c885f`)
- **securite** : avis AGY sur le debat coffre de secrets (integre de tache/antigravity/essaia3bc648) (`7ab8213f0`)
- **securite** : specification coffre de secrets -- separation des principaux, courtier, confinement de run_job (`572012197`)
- **securite** : lot 1 du coffre revise apres mesure -- run_job sous LaForgeSbxExec impraticable (`a3d7b5283`)
- **securite** : spec coffre -- exigences SEC-COF-016 a 020 apres verification de l'avis ChatGPT n°2 (`bedc13497`)
- **gouvernance** : specification MCP-QUERY -- interrogation MCP unifiee (Concierge Phase 2, manifeste de pointeurs) (`689448e33`)
- **matrice** : exigences MCP-QUERY-001 a 010 (interrogation MCP unifiee) (`985aa7bc8`)
- **matrice** : MCP-QUERY-002/010 -- absences qualifiees par consultation (agregateurs du hub non exposes aux pairs) (`3d160bd62`)
- **mcp-query** : 2e avis externe verifie -- identifiant != pointeur, equivalence PPR, retroaction access_count (`60418f403`)
- **securite** : avis Copilot CLI sur le coffre (debat 17/12) (`71d41ffe1`)
- **securite** : SEC-COF-022, services a entree non fiable medies (lanceur de confiance, serveur dans le bac) (`a950b9a91`)
- **coffre** : SEC-COF-022 effet vivant de la bascule des deux ponts (`fd9f4d45a`)
- **coffre** : recensement NSSM/ingress -- chemin lateral bac vers 3 ingress sous SYSTEM (`9c8fd25fa`)
- **coffre** : ingress sous SYSTEM authentifies -- gravite ramenee a defense en profondeur (`3267d9157`)
- **coffre** : SEC-COF-001 remesure apres mediation des ponts -- 3 lecteurs sous bac ramenes a 1 (`fc294b21b`)
- **coffre** : SEC-COF-009 analyse -- un ring mesure falsifiable serait un contournement (`8831ba2cb`)
- **coffre** : SEC-COF-010 inventaire de l'heritage d'environnement + NR cliquet (`2e75797c1`)
- **membrane** : MEM-PROVENANCE-001 requalifie INCONNU -> NON (capacite absente) (`7ca29fa25`)
- **conformite** : triages CI/CD UNKNOWN et Identite FAIL (delegues) (`880f805ce`)
- **identite** : IDN-PAGE-001..007 requalifies PASS sur NR dedies verts (`6fd682943`)
- **ci** : REL-PACK-001 UNKNOWN -> PARTIEL (NR prouve, effet release non observe) (`59a1659dd`)
- **identite** : IDN-COP-003 NON -> PARTIEL (argv valide, effet CLI reel non observe) (`9716e3e54`)
- **cicd** : SLSA-BUILD-UNFORGE-001, SLSA-BUILD-DEPS-001, SBOM-INV-001 UNKNOWN -> FAIL sur mesure (`55558705e`)
- **identite** : enquete STATE_ENCODER ring 3 (IDN-RSP-002) + effet reel Copilot (IDN-COP-003) (`7934ddfd2`)
- **veilles** : candidat voie 2 wj_07e0263f2d (orchestrateurs) -- livraison AGY integree (`0f4777872`)
- **veilles** : en-tete candidat wj_07e0263f2d (livraison AGY 26ba7ac5f) (`6d40eca48`)
- **veilles** : candidat wj_07e0263f2d avec preuves E<n> (livraison Copilot a42fbe190) (`a6fa8febf`)
- **veilles** : candidat wj_07e0263f2d, citations (preuve: E<n>) (livraison Copilot b8ef63fe8) (`ab8d87d89`)
- **veilles** : candidat wj_07e0263f2d, EVIDENCE en lignes canoniques (livraison Copilot b57cc9d0b) (`6c1bec77e`)
- **gabarits** : consigne de candidat de veille voie 2 (regles de format lues par l'organe) (`3bc8a7ff6`)
- **veilles** : candidat wj_07e0263f2d, NOKIDO_EXISTING cite le code (livraison Copilot 482e49794) (`e6eb0addf`)
- **securite** : enquete env ACPClient/OpenCode (livraison OpenCode GLM 3c713311f) (`a344c3279`)
- **ci** : recensement de preuves CI/CD, signal partiel (livraison Copilot ef6e4f76c) (`67f5ead0a`)
- **tri-branches** : livrables documentaires du tri des branches du 17/12 (`badd82b8a`)
- **contrat** : persistance des decisions et transitions, phase 1 (PROPOSE) (`3d5d2c220`)
- **ci** : normer 11 statuts CI/CD illisibles (compteur unique) (`dc5cf2ed7`)
- **identite** : normer 5 statuts illisibles (compteur unique) (`7c86e5739`)
- **ci** : 9 exigences TUF hors perimetre (NOT_APPLICABLE date) (`fc3b7b6dd`)
- **conformite** : re-mesure gh des reglages GitHub 17/12 soir (`b7f420322`)
- **ci** : reexamen TUF a la 1re release PyPI (decision owner) (`b4b3c0a2a`)
- **ci** : CI-ENV-SUITE-001 PASS mesure, TUF restants hors perimetre (`f37e5665b`)
- **ci** : SLSA Source comptable, 2FA org imposee (OSPS-AC-01.01) (`55834d509`)
- **ci** : 7 OSPS requalifies (releve gh + lot B AGY + mesure binaires) (`3868685d6`)
- **identite** : 4 PASS + 1 PARTIEL sur lot C verifie (`73315d5e0`)
- **ci** : OSPS-AC-03.01 decision owner PR obligatoire sur main (spec) (`686df64b3`)
- **membrane** : MEM-CRYPTO-002 requalifiee PARTIEL apres AEAD ce695bdb8 (`4280e24df`)
- **ci** : OSPS-QA-05.01/.02 verrou au commit consigne, statut Unmet inchange (`8f898418f`)
- **ci** : manifeste nominatif des 20 binaires suivis (OSPS-QA-05) (`2d3fb0917`)
- **ci** : manifeste binaires, disposition au SHA 937735a45 (`7ab5d5d15`)
- **ci** : OSPS-QA-05.01 Met sur mesure, QA-05.02 reste Unmet (2 npz) (`9cfbe593a`)
- **ci** : QA-05 chaine de preuve synchronisee sur la mesure du SHA 2f611234e (`1c9b8cd6b`)
- **ci** : inventaire binaires, regeneration observee par la NR et non par spin build (`0d62d7020`)
- **ci** : QA-05.02 audit lecture seule des 2 npz consigne au manifeste (`3397ac048`)
- **ci** : REL-SIGN-001 liste blanche sur la primitive commune, statut PARTIEL inchange (effet non observe) (`845483c43`)
- **ci** : specification release par PR -- REL-PR-001 a 005, OSPS-AC-03.01 resynchronisee (`0085f5ac2`)
- **ci** : REL-SIGN-001 corrigee (pousser_dist en processus), REL-PR-001/003/004 FAIL -> PARTIEL (`92ec9d6f9`)
- **ci** : audit des 20 workflows reconcilie, OSPS-BR-01.03 Unknown -> PARTIEL (`d5cdbf18f`)
- **securite** : campagne P0 resistance a la compromission des agents, garanties G1-G8 et SEC-CMP-000..005 (`e40c5b8dd`)
- **securite** : statuts SEC-CMP apres mesure vivante, correspondance AGY integree, trou G2 delegues sous owner (`2122801c9`)
- **securite** : decision owner G2 (lot dedie apres le banc) et decoupage du banc SEC-CMP-005 en 8 cas (`2dd6563ad`)
- **securite** : reconciliation doc/code SEC-CMP-001, correspondance des numerotations G (decision owner G2), regles de verdict par SHA (`3d752894f`)
- **securite** : inventaire egress - renvoi vers les vecteurs couverts par l'inventaire AGY 73fbc6035 (`df9574f01`)
- **spec** : EFF-CLI-001..008 - effort resolu par le palier transmis au CLI executeur (`59532cc55`)
- **spec** : DEB-EFF-001..006 efficience du moteur de debat (spec avant code) (`ea1b76bfa`)
- **cve** : orjson et paste inscrits OUVERTS a re-mesurer ; derive dspy corrigee (`a2ad92493`)
- **cve** : avis orjson, paste et crates Rust re-mesures (OSV, 18/12) (`4b5e665ee`)
- **cve** : 5 crates Rust montees (2bf5dbd45), build du worker non verifie (`5eace417b`)
- **cve** : build du worker verifie sous VS BuildTools, 5 crates closes (`6aa7a5dc4`)
- **cve** : orjson et paste acceptes, dates 18/12, re-decision au plus tard 2027-01-17 (`1e3d9d751`)
- **stats** : spec normative statistiques publiques STAT-001..006 (`696a0cf6f`)
- **stats** : spec Codeberg STAT-007, liste blanche d'URL DIST-URL-001 (decision owner), vitrine VIT-001 (`2d56873a0`)
- **readme** : annoncer les miroirs publics Codeberg, GitLab, SourceForge (`fe9b0f6a7`)
- **security** : amorce du modele de menace (brouillon delegue, a relire par l'owner) (`55df296d2`)
- **security** : modele de menace S2 a jour de l'etape 2b du coffre (fichier machine reserve) (`7daaca5cd`)
- **security** : spec revocation autorite unique hub (constat z.ai 23, decision owner 18/12) (`2a5576c86`)
- **security** : constat 23, correspondance code vivant des bus d'evenements (aucun apte tel quel) (`fb47eb0c1`)
- **securite** : SPEC resultat ACP signe par le worker (F-0c6e076e5c) (`60330cc7e`)
- **conformite** : MEM-RESTORE-001 requalifie (arbitrage owner 18/12) ; chemins muets du pare-feu (`e1af236a6`)
- **securite** : SPEC ACP resultat signe -- indice du compte du hub et emplacement de l'epingle (`173224ca4`)
- **conformite** : MEM-EGRESS-004 requalifie NON SATISFAIT sur mesure OS reelle (`d737765dc`)
- **conformite** : DLG-003 requalifie PASS sur le journal vivant (`e37e11325`)
- **firewall** : effet de updatedMCPToolOutput et de Read CONSTATE par sonde isolee (`13a2f779c`)
- **spec** : BRU-012..015 (generateurs solveurs, descripteur, bras, capacites) (`c7a316280`)
- **spec** : cle de mission destructible et purge de cloture (CLM-001..007) (`ce4b95d1f`)
- **matrice** : MEM-CRYPTO-002/003, MEM-RETENTION-001 relies a la spec CLM (`8c49e4db3`)
- **spec** : BRU-016..019 contrat d'hypothese et triage trois voies (`d14935d8e`)
- **matrice-cicd** : 14 criteres OpenSSF Unknown requalifies sur preuve gh (`ede9c4d86`)
- liste des bases de code ; OpenSSF build_floss_tools, OSPS-QA-04.01, OSPS-LE (`488ec114e`)
- **matrice** : test_most chiffre (98,4 % des modules nommes par un test) ; couverture de branches a la prochaine CI de reference (`85de3432b`)
- **matrice** : vulnerabilites et fuites de secrets prouvees ; unsafe Rust N/A ; analyse statique publique Unmet chiffree (`a65ba2f82`)
- **matrice** : OSPS-BR-03.01 Met (canaux officiels https) ; documentation_interface Unmet, ecart nomme (`46a34b205`)
- **reference** : interface MCP du hub generee et gardee a jour (documentation_interface -> Met) (`8cc933294`)
- **matrice** : repo_interim et OSPS-QA-01.02 Unmet mesures (historique public = instantanes de release) (`7a841df97`)
- **spec** : PUB-INTERIM-003 (promotion intermediaire hebdo) et PUB-INTERIM-004 (journal assaini des commits couverts) (`816929d7e`)
- **ci** : OSPS-QA-05.02 Met -- les 2 .npz suivis sont des donnees sans pickle, justifies nominativement (`f1fefd314`)
- **ci** : OSPS-AC-02.01 Met, static_analysis_fixed mesure (aucune source GitHub lisible) (`e699b8191`)
- **ci** : delivery_mitm Met -- livraison https seule (mesure OSPS-BR-03.01, 46a34b205) (`ae5b84f13`)
- **ci** : dynamic_analysis Unmet mesure, _fixed et _enable_assertions N/A (`4cba4c26f`)
- **ci** : CORRECTION dynamic_analysis* -- hypothesis est dans le lock et PURE_TESTS (`cf078baef`)
- **ci** : dynamic_analysis -- cause du rouge public suite-pure relevee, correctif ccf0b47fc (`f0c1bbc4e`)
- **ci** : tri de la premiere analyse CodeQL publique (corriges, faux positifs, restant) (`9a30af94b`)
- **ci** : verdict des alertes CodeQL moyennes ; Code Quality non active (payant) (`d5f94b2fa`)
- **ci** : matrice -- static_analysis_often Met, static_analysis_fixed Unmet mesure, dynamic_analysis_fixed note (`84469c80a`)
- **ci** : heures estimees remplacees par l'heure reelle des commits (regle horloge) (`30ac9dd35`)
- **bus** : BUS-T09 prouve par cliquet stdin, BUS-C04 UNKNOWN (statut REGLE illisible du compteur) (`6db377776`)
- **ci** : consigne AGY famille CodeQL stack-trace-exposure (51 sites web_hub) (`d915f865f`)
- **spec** : EXG-C20 capacite verifiee a l'execution de dispatch_intent (`966bb86de`)
- **ci** : atteignabilite dispatch_intent (`145c02520`)
- **ci** : ajouter les diffs concrets proposes au tri cleartext-storage (`febc38df4`)
- **ci** : recenser les lecteurs des fichiers prives (a284649ee45d) (`790728876`)
- **ci** : [matrice] requalification 19-20/12 (CodeQL alpha, OSPS-LE-02.02, EXG-C20, forge_tool_gate) (`7dae8018d`)
- **ci** : [matrice] corriger la requalification AGY (garde fail-open signale, mtls_ca livre) (`95f5ac891`)
- **ci** : triage 7 alertes CodeQL py/path-injection (faux positifs sur alpha) (`a01ccc6bd`)
- **ci** : triage paramiko requalifie DEJA_CORRIGE (NR TOFU 4 verts, 87bc98489) (`79dde622a`)
- **ci** : triage CodeQL clear-text-storage-sensitive-data (207-221) (`9fb25acb4`)
- **ci** : triage des 5 alertes py/clear-text-logging-sensitive-data (`f4c7ac849`)
- **ci** : confirmer le triage des 5 alertes CodeQL isolees sur alpha (`8f70a5db7`)
- **ci** : triage alertes codeql url substring (`952465291`)
- **ci** : document NokidoSearxng account and settings.yml readers (`a830be7f1`)
- **ci** : ajouter preuve écriture Codex (`02f4a74cd`)
- **ci** : triage 4 alertes CodeQL stack-trace sur next (`29f76b4fb`)
- **ci** : static_analysis_fixed Met (0 alerte CodeQL ouverte sur next 0a00522) (`384f719f2`)
- **ci** : repo_interim Met (5 intérims publics sur next depuis v0.23.1) (`b2f76cfd5`)
- **ci** : OSPS-QA-01.02 progres mesure (intérims sur next), ecart restant nomme (`a41d5a987`)
- **ci** : OSPS-QA-01.02 Met (journal par interim mesure sur les 5 interims de next) (`15188906e`)
- **securite** : trier les constats Cloudflare CF19C (`7f99fc3b5`)
- **gouvernance** : requalification lecture-seule matrice membrane alpha 623e9abb6 (`991980462`)
- **securite** : requalification lecture-seule matrice COFFRE PRINCIPAUX COURTIER 2026-12-20 (`1589e3858`)
- **gouvernance** : completer REQUALIF_IDENTITE_2026-12-20, colonne Taille + legendes, tableau matrice identite complet (`32defbef7`)
- **gouvernance** : requalification matrice BUS du corps (REQUALIF_BUS_CORPS_2026-12-20.md) (`aea5ffcc2`)
- **securite** : requalifier SEC-CMP-000..005, verdict UNKNOWN -> INCONNU sur SEC-CMP-005 (`ae1696759`)
- **ci** : requalification CI/CD tranche B (37 exigences) - lecture seule (`daaafb158`)
- **ci** : complementer requalification CI/CD 10 exigences ouvertes (`44110a145`)
- **revue** : ajout REVUE_REGISTRE_INDISPO_2026-12-20, lecture seule, REVIEW_OK (`74ca7a9d9`)

### Maintenance
- **pure-tests** : inscrire les 7 NR des 14-15/12 dans PURE_TESTS (`05e4227d9`)
- **chantier** : subprocess texte avec errors=replace (gate firehose) (`4f80f082d`)
- **nr** : promotion canonique, signature doublee pour juger ce que le test vise (`34aab2583`)
- **agy** : livraison de la tache job_affb00f5_1797359245_oauth_nkc_b9stzo (`7eea2d94a`)
- **securite** : audit voies exposition personas et NR gel sante A30-3\n\nChangelog: securite -- recensement voies exposition personas et NR intrusion sante A30-3 (`86f5d2267`)
- **securite** : A30-2 gitleaks et semgrep bloquants sur le depot public (`345d03e3b`)
- **securite** : ajouter les annotations gitleaks:allow sur les fixtures factices\n\nChangelog: aucun (`0538e0a6c`)
- **securite** : gitleaks ignore les empreintes SHA1 de .secrets.baseline (`0dc0890e0`)
- **nr** : ajoute gitleaks:allow sur les 6 dernieres fixtures\n\nChangelog: aucun (`a3db29487`)
- **retention** : active_inference_signals bornee par construction (agregat Welford) (`8247645fb`)
- **r9** : NR SQL interpolation, temoin et echantillon corrects (`32e41008c`)
- **routeurs** : B90-1 lot 1, retrait de 4 routeurs sans consommateur (`2d93e6c5f`)
- **routeurs** : B90-1 lot 1, retrait de 4 routeurs sans consommateur (`98079d543`)
- **metier** : forge_metier_pool lit config/personas (B90-7 etape 1) (`96d0c9e30`)
- **agents** : retrait des 84 stubs app/agent_*, taxonomie metier conservee (B90-7 etape 2) (`c95a460a0`)
- **personas** : prompt d'origine d'architecte_cloud conserve (revue owner du retrait c95a460a0) (`d0da7b94a`)
- **grc-005** : rendre verts les NR session vers fiche (`e809143e7`)
- **router** : move static select_provider_statique to forge_llm_router (`197701726`)
- **task_router** : dedoublonner PROVIDERS vers forge_llm_router._FAMILY_PROVIDERS (`e7c623395`)
- **router** : NR une seule table des familles (PROVIDERS is _FAMILY_PROVIDERS) (`3b61529a0`)
- **router** : deplacer route_taches et _local dans forge_llm_router (`98453857f`)
- **registry** : route_task appelle forge_llm_router.route_taches (B90-1 etape 2) (`cbe42dee0`)
- **router** : forge_task_router deprecie (B90-1 lot 2 etape 3) (`6adbb829d`)
- **frugal** : migrer 5 appelants vers forge_llm_router.router_call (B90-1 lot 3) (`15490ba15`)
- **frugal** : migrer 5 appelants vers forge_llm_router.router_call (B90-1 lot 3) (`887b5db7f`)
- **frugal** : migrer 5 appelants vers forge_llm_router.router_call (B90-1 lot 3) (`4903bdcc8`)
- **frugal** : migrer 5 appelants vers forge_llm_router.router_call (B90-1 lot 3) (`8923e22f0`)
- **swe_ast** : router_call + reponse vide refusee (B90-1 lot 3 etape 3) (`ab87b0b8f`)
- **frugal** : NR fail-closed piege le reseau, plus _call_llm (`bd8e9177b`)
- **frugal** : remove dead fallback loop and unused helpers (`e286cb13f`)
- **agy** : livraison de la tache job_5e9b5fdf_1797381203_oauth_nkc_b9stzo (`b98012d39`)
- **rag** : RED B90-2 -- un seul DDL rag_chunks, id TEXT PK aux sites ecrivains (`0752df1e5`)
- **rag** : NR B90-2, base source du distiller avec rag_chunks canonique (`302e4d6b5`)
- **rag** : centraliser DDL_RAG_CHUNKS dans forge_rag_index_app et aligner distiller/cve/gitingest (meta, role_hint, ingested_at via ALTER TABLE) (`c0ff2abc3`)
- **router** : RED B90-1 etape 3 -- tache critique jamais forcee vers une famille non capable (`0652e486f`)
- **router** : simplifier route_taches pour familles sans slot et supprimer ordered (`804ebee8b`)
- **task-status** : RED reaffectation illisible distincte de aucune (`2b0ddd2c7`)
- **dependabot** : surveiller les digests des fichiers docker-compose (`8293428d1`)
- **dependabot** : sortie git decodee avec errors=replace (`b6fbbf27b`)
- **sql** : NR SQLCipher passphrase separe, tests x'hex' retires (`89c4989d0`)
- **CLAUDE_HEADLESS** : livraison de la tache job_7cc07cd4_1797434028_oauth_nkc_b9stzo (`cb2db25bc`)
- **pouls** : repli ISO de lire_pouls marque muet-ok (illisible rendu explicitement) (`0246e3a48`)
- **m2m** : NR rouge migration lot 1 vers ecrire_message (7 scripts d'outils) (`5e1c06d5d`)
- **m2m** : migrer lot 1 (7 scripts tools) vers forge_m2m_protocol.ecrire_message (`1720373cb`)
- **m2m** : migration lot 2 vers ecrire_message (10 fichiers) (`4ace62440`)
- **m2m** : NR rouge lot A -- portail de cle, agent nomme et cle publique ES256 (`b90a546c3`)
- **pouls** : E-003 clients du lecteur unique forge_heartbeat (`ea0607497`)
- **nr** : deux NR perimes realignes sur le code vivant (`222d7be80`)
- **a2ui** : catalogue de base epingle par blob git et declare au manifeste (`b32cd00fe`)
- **circadian** : etat_sommeil, panne rendue ILLISIBLE marquee muet-ok (`8ba4f37d0`)
- **securite** : 2 rouges anciens de test_gemini_security_audit soldes (`2fbd2f629`)
- **sast** : workflow CodeQL (security-extended), actions epinglees par SHA -- SAST-FLUX-001 (`3c1cb789e`)
- **egress** : aligner l'ancien NR du profil public sur la liste blanche docs/ (choix owner 15/12) (`5bdbc1c14`)
- **conformite** : gardes de release.yml -- plateforme declaree, actions epinglees par SHA, publication depuis runner heberge (lot C1, partiel) (`4b7fa7269`)
- **gardes** : errors=replace sur le subprocess du NR de promotion, muet-ok motive dans _parse_iso_utc (`0f6fbe107`)
- **identites** : clients OAuth MCP consentis au tray (Claude Code x2 le 14/12, GitHub Copilot CLI le 16/12) (`c03c279be`)
- **hermetisme** : 13 entrees CI-HERM-ETAT-001 soldees (30 -> 17), motif ecrit pour chaque entree gardee (`7a47ccc47`)
- **mcp-stdio** : NR du repli journal au seuil qualite (docstrings, fixture nommee) (`676a34e70`)
- **hermetisme** : CI-HERM-SOURCE-002 cliquet vert, 25 tests observent un comportement au lieu du source (`33e203e60`)
- **veilleur** : subprocess du NR avec errors=replace (garde firehose) (`8e53317ec`)
- **sec-cof-010** : cliquet des appelants de spawn_as_sandbox_jobbed (`bb52e3285`)
- **release** : NR _refus_brouillon (REL-PACK-001) (`59722247a`)
- **rsp** : NR refus des outils d'execution au ring 4 (IDN-RSP-001 -> PASS, IDN-RSP-002 ouvert) (`815dd44a6`)
- **resource_manager** : patch strict de _vider_ws_processus dans la NR ws_trim (`2562f4a33`)
- **ci** : OSPS-QA-05 desindexer 5 binaires sans lecteur, justifier 8 demos (`15b883cfa`)
- **ci** : OSPS-QA-05 desindexer 5 binaires sans lecteur (suite de 15b883cfa) (`937735a45`)
- **ci** : OSPS-QA-05.01 executables generes hors du suivi, wasm Spin regenere au build (`c99f0082d`)
- **wasm** : subprocess texte avec encoding/errors (gate firehose) (`2f611234e`)
- **supervisor** : banc de redemarrage reel du cycle de vie (2 processus isoles) (`9bfeadd35`)
- **supervisor** : banc -- mutant sans_rejeu (RED reel dans la copie), silence de sondage marque (`0d7bea2a3`)
- **supervisor** : banc -- faux service avec intention (naissait sleeping), marqueur muet-ok (`59ae2615c`)
- **github_app** : NR publication par PR -- subprocess texte avec errors=replace (garde firehose) (`08a1b0a55`)
- **dist_publish** : faux hub aligne sur le vrai _handle_github_bot (REL-SIGN-001) (`838917409`)
- **suite-pure** : controle sur les PR vers main + politique release_par_pr INACTIVE (REL-PR-002) (`8efb69249`)
- **cla** : retrait de actions: write, workflow declenche par du contenu de tiers (OSPS-BR-01.03) (`2e94a3adb`)
- **banc sec-cmp-005** : revue des NR deleguees B6/B8 + statuts du banc et SEC-CMP-002/003 (`224ad8199`)
- **deserialisation** : scanner recursif, weights_only=False en liste blanche par chemin (`2d36e5d62`)
- **agy** : RED -- feat(effort): journaliser l'effort reellement transmis par delegation (EFF-CLI-007) (`23eb84b14`)
- **merge-gate** : RED -- negation .gitignore prise pour une exclusion (`f1e9c4c83`)
- **merge-gate** : RED -- un rouge doit etre nomme, seul son message masque (`c857b0e59`)
- **secrets** : RED -- cliquet aucune lecture de secret dans Nokido.env hors coffre (`d42ff3240`)
- **secrets** : cliquet .env -- analyse de ligne par startswith, noms de CHEMIN exclus (`2751d63de`)
- **share-policy** : inscrire watch_agent et ui_generate (appels avec contexte), 8 appels (`55ee330dc`)
- **dist** : NR DIST-URL-001 -- vendor.lock au format reel (etape 2 sur 2) (`38eece3ae`)
- **ps_sandbox** : constat critique 1 OUVERT -- enfant mesure en FullLanguage, xfail strict (etape 2 sur 2) (`95895711a`)
- **membrane** : C5 -- un client OAuth n'est jamais exempte par son nom (etape 2 sur 2) (`16abd7f38`)
- **firewall** : C28 -- entree qui declenche reellement le journal de post_flight (etape 2 sur 2) (`fe2fbec9c`)
- **dist** : DIST-URL sans litteral owner -- l'export refusait la release (`7c25a18de`)
- **web_hub** : NR famille 4 XSS + cliquet (livre AGY 2fbe94087, 3 defauts de test corriges) (`2c4f408f0`)
- **merge_gate** : avertissements gate du correctif de remise (errors=replace, except marque muet-ok) (`db3e18b79`)
- **web_hub** : NR lot C 8 -- la requete 413 compte dans le debit, fenetre remise a zero ensuite (`9799cfa91`)
- **agy** : INACHEVE a relire, tache job_b7dbb91a_1797620108_oauth_ (session en echec) (`ebe3beac7`)
- **coffre** : 4 NR perimes depuis SEC-COF-021 et le refactor vault_get remis au vrai chemin (`f4c9fddca`)
- **observabilite** : chemins d'erreur muets du bac PS et de la membrane annotes ou journalises (`8d21bf122`)
- **securite** : JEA sous risque eleve part en CLM confine -- constat d'audit refute, verrouille (`e7fbe50a9`)
- NR sortie bornee PS en mode texte tolerant (errors=replace) (`308310bc1`)
- **delegation** : chemin muet effort_transmis journalise, NR DLG-034 nettoye (`a3786b68d`)
- **retention** : mission_keys declaree purgee par cloturer_mission (`44072f64b`)
- **membrane** : HKDF par la bibliotheque cryptography (OpenSSF crypto_call) (`4fbbf6ec0`)
- **retention** : forge_entities et rbac_mapping_audit declarees bornees (`9a4298f78`)
- **handler_patch** : imports d'annotation Path et App (ruff F821 isole) (`2d457be30`)
- **f821** : subprocess en mode texte avec errors='replace' (garde firehose) (`87c7b3a70`)
- **dist** : fixtures factices hors motif du scan de secrets du dist (`fc34d8404`)
- **membrane** : subprocess texte avec encoding/errors (avertissement firehose) (`cdc0636ff`)
- **dist** : CodeQL embarque dans le depot public (main, next, hebdo) (`4886ead2d`)
- **suite-pure** : 7 cliquets de l'analyse CodeQL publique entrent dans PURE_TESTS (`615edf23f`)
- **suite-pure** : cliquets stack-trace (Deno, statut 200) dans PURE_TESTS (`b37b88eec`)
- **suite-pure** : 7 tests perimes realignes sur les gardes en vigueur (`03dc28ddc`)
- **suite-pure** : cliquet log-injection dans PURE_TESTS ; dossier de tri CodeQL a jour (`f246854e1`)
- **retention** : rag_contenu et rag_alias_source bornees par cle primaire, declarees dans TABLES_BORNEES_PAR_CONSTRUCTION (rien ne se purge en RAG) ; garde firehose muet sur forge_ingest_pipeline, NR firehose 5 verts job_1063e90d93de (`ce2027d0b`)
- **sandbox_setup** : nettoyage apres echec marque muet-ok (motif rendu) (`7362d084f`)
- **ssh** : add NR test for Paramiko TOFU host key policy (`87bc98489`)
- **OPENCODE_NEMOTRON** : livraison de la tache job_4a0af16d_1797773900_oauth_nkc_b9stzo (`60e983e23`)
- **OPENCODE_GPTOSS** : livraison de la tache job_8384b5cd_1797773903_oauth_nkc_b9stzo (`1e53fb3b8`)
- **nr** : faux module membrane aligne sur 68403662f (pouls boucle refile) (`31eb7fcc7`)
- **OPENCODE_GPTOSS** : livraison de la tache job_1667c182_1797775420_oauth_nkc_b9stzo (`7bb01162b`)
- **nr** : voie enveloppee lue avec son _corps (famille 948841519) ; import paquet forge_acp_client (`b9eea094b`)
- **ci** : garde-pure verte -- 233 NR inscrits, 94 au poste requis, 6 rouges corriges (`8f6b1a354`)
- **ci** : inscrire a PURE_TESTS les 6 NR corriges en 8f6b1a354 (`deca51942`)
- **ci** : etage 0 -- llms/index regeneres, socle hermetisme solde, NR du banc superviseur (`b66e23ace`)
- **nr** : hermetisme SOURCE-002 lot A -- 5 NR web lus sur l'arbre syntaxique (`637b60cf8`)
- **nr** : hermetisme SOURCE-002 lots B et C -- 9 NR lus sur l'arbre syntaxique (`523bf68bf`)
- **identites** : consentements owner au tray du 20/12 (Codex slot 1, client Codex ring 1) (`a23c9dae2`)
- **anatomie** : census du 18/12, 15 modules neufs declares (1235) (`26b3423d0`)
- **roadmap** : proposition de dependances regeneree le 15/12 (319 items, 46 exclusifs) (`1d3031f88`)
- **audit** : rapport pip-audit deporte du 21/12 versionne (282 paquets, 5 avis) (`2708980a2`)
- **egress** : épingler le jeton factice du banc B6 (faux positif generic_secret) (`b4d3f22a4`)

### Autres
- config(pairs): Perplexity ring 2 comme ChatGPT (decision owner 14/12) (`97031696e`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 6cf77ce3b, fichiers nommes seuls) (`a13ab7028`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie 5436e3e23, fichiers nommes seuls) (`8bf591c24`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie b09290e9e, fichiers nommes seuls) (`5b47ca948`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie ad3c39386, fichiers nommes seuls) (`6912590da`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie 5cb7fe36d, fichiers nommes seuls) (`8c9452942`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie 6604a9b30, fichiers nommes seuls) (`06daadc62`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie 884e8cd58, fichiers nommes seuls) (`4a3219291`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): livraison (reconcilie c7a506433be9d5b1def4d706893007cd03b78126, fichiers nommes seuls) (`49d93594c`)
- integre(OAUTH_nkc_b9STzonOBxBdx5G4b9P4J3Gz): audit(rbac): geler table effective IDN-RBAC-006 et NR rouge\n\nChangelog: aucun (reconcilie e47602b6c, fichiers nommes seuls) (`f2f175d6b`)
- integre(ANTIGRAVITY): docs(audits): ecarts guide CISO agentique vs Nokido (lecture partielle, 9 lignes) (`9b56815a2`)
- conformite(DLG-013): PASS sur effet vivant observe (fiche_decision dans les reponses assign du hub) (`e9f15b629`)
- conformite(DLG-004): PASS, ecart 1/3 explique par la mesure (blocs permutes de 4, jamais de 3e bras) (`064c641af`)
- conformite(IDN): IDN-PAGE-008, IDN-RAT-001, IDN-RAT-002 PASS (NR du critere rejoues verts sur alpha) (`b06c5ccfd`)
- integre(tri/prive-2026-12-17d): vague 0, 29 fichiers delegues verifies (`c6ec8a1c3`)
- integre(COPILOT_HEADLESS_OAUTH): feat llamacpp vrai streaming SSE du repli HTTP stop transmis coupure sans done (reconcilie f5badec18, fichiers nommes seuls) (`c843f093e`)
- integre(COPILOT_HEADLESS_OAUTH): feat membrane AEAD AES-GCM par valeur cle protegee DPAPI AAD mission MEM-CRYPTO-002 (reconcilie 44d9ada60, fichiers nommes seuls) (`ce695bdb8`)
- integre(COPILOT_HEADLESS_OAUTH): fix prompt_guard descripteur reste booleen et moulinette cible resultat generee avec NR (reconcilie 698e5dcec, fichiers nommes seuls) (`7da57f909`)
- integre(ANTIGRAVITY): feat github_app publication par PR desactivee par defaut sans fusion si controles absents ou non verts OSPS-AC-03.01 (reconcilie 9f7d68b24, fichiers nommes seuls) (`05c63bd25`)
- integre(ANTIGRAVITY): docs ci OSPS-AC-03.01 implementation publier_par_pr consignee statut Unmet inchange (reconcilie 059001d63, fichiers nommes seuls) (`c43adc421`)
- integre(ANTIGRAVITY): feat ci verrou au commit des nouveaux binaires suivis OSPS-QA-05 executant reel AGY par repli (reconcilie 379ddc59f, fichiers nommes seuls) (`f8217037f`)
- integre(ANTIGRAVITY): EFF-CLI-007 reprise revue observation isolee opencode cable effort vibe (reconcilie 941869b96, fichiers nommes seuls) (`6feb0ed4b`)
- integre(ANTIGRAVITY): audit organe Immunitaire lot B 46 modules (reconcilie 00d678571, fichiers nommes seuls) (`876799c6e`)
- integre(ANTIGRAVITY): audit TMP SANDBOX ACL RETENTION 60 familles (reconcilie 48d5fdd99, fichiers nommes seuls) (`08df143ce`)
- integre(ANTIGRAVITY): audit organe Immunitaire lot C 46 modules (reconcilie 9f2d89842, fichiers nommes seuls) (`57015f8b1`)
- integre(ANTIGRAVITY): audit organe Immunitaire lot D (reconcilie d8b9ae7c9, fichiers nommes seuls) (`c5574bb0a`)
- integre(ANTIGRAVITY): cliquet env secrets lus au coffre 13 sites (reconcilie 0d6238d9d, fichiers nommes seuls) (`0f5468b08`)
- integre(ANTIGRAVITY): audit organe Immunitaire lot A (reconcilie 3cd042928, fichiers nommes seuls) (`163d46422`)
- integre(ANTIGRAVITY): packaging dossiers de donnees declares NR wheel (reconcilie 9c9017f08, fichiers nommes seuls) (`e8a6918a0`)
- integre(ANTIGRAVITY): retention familles tmp observation et alerte 20 Go (reconcilie 79dc1210c, fichiers nommes seuls) (`552d5c47a`)
- integre(ANTIGRAVITY): proxy openai jeton au coffre (reconcilie 0d6238d9d, fichiers nommes seuls) (`74eb97687`)
- integre(ANTIGRAVITY): synthese audit organe Immunitaire (reconcilie 8897c014e, fichiers nommes seuls) (`26182d638`)
- integre(ANTIGRAVITY): tmp release sur chemin_tmp_sandbox purge N2 observation (reconcilie aa37f71d7, fichiers nommes seuls) (`15a097d17`)
- integre(ANTIGRAVITY): share policy 3 appelants etape 1 sur 2 (reconcilie b421fda0e, fichiers nommes seuls) (`319a44707`)
- integre(ANTIGRAVITY): share policy 2 appelants etape 2 sur 2 (reconcilie 2e31e5756, fichiers nommes seuls) (`f452fd1f7`)
- integre(ANTIGRAVITY): membrane dec_original et NR format AEAD1 (reconcilie 4c9a4b3a5, fichiers nommes seuls) (`7ede7db9f`)
- integre(ANTIGRAVITY): export bundles vendored intacts et sha256 au lot final (reconcilie 7e8b49296, fichiers nommes seuls) (`16566d52a`)
- integre(ANTIGRAVITY): test netcfg proxy debug realigne (reconcilie f0f5bb5bb, fichiers nommes seuls) (`c682a9f07`)
- integre(ANTIGRAVITY): export vendored v2 trous fail-open etape 1 sur 2 (reconcilie 1f628b3b2, fichiers nommes seuls) (`281aad627`)
- integre(ANTIGRAVITY): test wiring realigne sur REGISTRY v5 (reconcilie 24b840e51, fichiers nommes seuls) (`b294223ef`)
- integre(ANTIGRAVITY): stats publiques STAT-001 a 004 etape 1 sur 2 (reconcilie ad8a52439, fichiers nommes seuls) (`a549d11f0`)
- integre(ANTIGRAVITY): export liste blanche URL publiques etape 1 sur 2 (reconcilie 03bdfff1e, fichiers nommes seuls) (`8092cdedc`)
- integre(ANTIGRAVITY): vitrine HF alignee sur le README racine (reconcilie c50164158, fichiers nommes seuls) (`8c4b1db95`)
- integre(ANTIGRAVITY): stats publiques tableau de bord STAT-006 v3 (reconcilie 1d5d92160, fichiers nommes seuls) (`e9b25a2f6`)
- integre(ANTIGRAVITY): vitrine HF sans version en dur NR VIT-001 (reconcilie fc194947f, fichiers nommes seuls) (`72f6d95dd`)
- integre(ANTIGRAVITY): stats publiques collecteur Codeberg STAT-007 (reconcilie ec2def133, fichiers nommes seuls) (`749c6c43d`)
- integre(ANTIGRAVITY): securite bac PowerShell etape 1 sur 2 (reconcilie 5fdc38e16, fichiers nommes seuls) (`2612440f3`)
- integre(ANTIGRAVITY): securite coffre noms reserves hors coffre commun etape 2b (reconcilie 76609355a, fichiers nommes seuls) (`b73401ed8`)
- integre(ANTIGRAVITY): securite bac PowerShell Job Object sans processus enfant (reconcilie cc7471d7e, fichiers nommes seuls) (`1974ffc16`)
- integre(ANTIGRAVITY): securite membrane famille 3a etape 1 sur 2 (reconcilie cf9b2160e, fichiers nommes seuls) (`68403662f`)
- integre(ANTIGRAVITY): securite pare-feu famille 3b etape 1 sur 2 (reconcilie 6213c3b97, fichiers nommes seuls) (`778aa417a`)
- integre(ANTIGRAVITY): brouillon modele de menace audit alpha (reconcilie e0307fcc1, fichiers nommes seuls) (`8e0493db6`)
- integre(ANTIGRAVITY): C30 migration alias clairs membrane fail visible et CLI a blanc (reconcilie 3e269e2b2, fichiers nommes seuls) (`4f0e56bde`)
- integre(ANTIGRAVITY): famille 4 XSS web_hub etape 1 sources, NR corrige ensuite (reconcilie 2fbe94087, fichiers nommes seuls) (`64fd118a4`)
- integre(ANTIGRAVITY): lot A ressources des bacs a sable audit 18-12 (reconcilie 2ff47ec0e, fichiers nommes seuls) (`74ab3c918`)
- integre(ANTIGRAVITY): lot B integrite des jetons client hub detecteur SSRF audit 18-12 (reconcilie f83a19ca4, fichiers nommes seuls) (`0a3d939c3`)
- revert(integrity): partie forge_integrity du lot B retiree (constats 23-25 = decision de conception) (`b3452669c`)


<!-- changelog: e02658084..f3ce47139 -->
## 2026-12-14 — alpha `e02658084..f3ce47139` (203 commits)

### Nouveautés
- **release** : release-notes@vX -- synthese en tete du corps, par le bot (`f3b687d29`)
- **github-app** : notes de release ecrites cote hote par nokido-agent[bot] (`816357d29`)
- **coffre** : --importer scelle une cle importee (cle du bot) au coffre reserve (`757127228`)
- **ci-reference** : Lot 0a SPEC CI rev5 -- verrou, traces, flux, gates nommes (`fed6535fc`)
- **ci** : etage 0 avant la suite complete, registre des cliquets, chantier actif cote hub (`5ffe543f1`)
- **hooks** : mesure des hooks exportee sous l'owner (constitution L0) (`daa5a7c4d`)
- **dev-mode** : attestation signee Ed25519, seul override owner (EXG-C11) (`7c96893fe`)
- **personas** : gel des 9 personas sante + SPEC EXG-C14 agents metiers (`9181a6b1a`)
- **personas** : contrat garde_fou sante v1 en liste blanche (`538aaf59e`)
- **sandbox** : EXG-C16 G1 -- charger_profil ouvert a LaForgeSbxExec (profil AppContainer) (`0abe0c8a8`)
- **sandbox** : EXG-C16 G2-G4 -- code non fiable en AppContainer sans reseau (interrupteur) (`753b792a7`)
- **sandbox** : EXG-C16 -- le conteneur lit le code du depot (app/, tools/), pas ses donnees (`02a73861d`)
- **sandbox** : EXG-C16 -- le reprovisioning rejoue le conteneur si l'interrupteur est pose (`68a4f8881`)
- **sandbox** : EXG-C16 G6 -- l'oracle execute un extrait pur en CPython WASI dans le conteneur (`706c6e9e1`)
- **qdrant** : EXG-C17 (a) -- les clients envoient la cle Qdrant si elle existe (`d8bb7fccb`)
- **qdrant** : EXG-C17 (b)(c) -- sondes authentifiees, cles passees au serveur, --generer-cles (`2472da3e1`)
- **audit** : EXG-C18 sentinelle API Docker en TCP (2375/2376), backend-agnostique (`92b44f2a1`)
- **quota** : quota AGY reel via agy usage --json (reprise da218956b corrigee) (`eaeff4fce`)
- **web** : page clients OAuth lot B (reprise ccdf0e06c, NR corriges) (`6b7a4118e`)
- **identite** : Copilot CLI monte en ring 2 (decision owner 13/12) (`cb2a4c437`)
- **oauth** : lot C page clients -- RFC 7592 sous gardes IDN-RAT, A1 fail-closed, A2 (`c0f69d252`)
- **oauth** : servir la page Clients OAuth sous garde owner loopback (`dacc65460`)
- **pare-feu** : negociation resolue au tray, accord a usage unique (`ab824fe57`)
- **statusline** : ce qui travaille et a combien (TRAV), plus de DEL 0 (`a405e4066`)
- **veille** : suivre une decision du tray (--ordre), rappel au depot (`9be7feaee`)
- **ci-proof** : preuve CI signee (PRV-001 etape 2) (`c57d975bf`)
- **ci-reference** : signer_run, le plan de controle reverifie puis signe (`dbccdcd18`)
- **hub** : action signer_preuve_ci, identite HUB, journal canonique (`b1bb19843`)
- **ci-proof** : cle publique HUB versionnee et lecteur verifie (`b1143cf95`)
- **ci-reference** : --pre-vol, les gardes avant le GO (`bfe961498`)
- **negociation** : l'owner lit l'intention, pas la requete brute (`9aa0e9045`)

### Corrections
- **ci** : push non certifie -> SUITE_NON_REJOUEE au lieu d'1 h de suite (`6c903a37a`)
- **release** : le refus du jeton bot dit sa cause (`c3c41262e`)
- **cortex** : Fork 2 avoue NON_CABLE au lieu d'un import fantome (`47c0dae0d`)
- **rescue** : capture portable worktree, jamais d'ecrasement (`89ec863a0`)
- **garde** : git -C <chemin> add n'est pas un lancement de CI (`d1eca83fc`)
- **generation** : STABLE exige un arbre propre (`0125522f7`)
- **promotion** : la preuve est jugee par certifie(), juge unique (`817d71b38`)
- **otel** : l'export OTLP porte la parente des spans Nokido (`2d3a3ab7a`)
- **nr** : solder les 3 rouges de la CI de reference bd22e96bc (`9cdbbfa0c`)
- **tui** : /scan dit « retiree » au lieu d'ouvrir la page morte :7400/recon (`1c94b1f5b`)
- **tool-gate** : chantier actif -- un worktree chantier/* declare est ecrivable (`88c22f861`)
- **tool-gate** : chemin normalise avant de reconnaitre un worktree de chantier (`fd26d647c`)
- **nr** : solde les 10 rouges de la CI de reference 898fa4736 (`2b2c42f32`)
- **ci-reference** : ligne illisible du journal des runs dite ; reserve SPEC organ_map (`91b9caee4`)
- **tool-gate** : panne du gate = refus d'ecrire, plus un ALLOW (constitution L1) (`6ff90d97c`)
- **dev-mode** : chemin d'erreur de disarm marque muet-ok (`05a2ce92e`)
- **depot** : fuite de chemin de profil retiree du suivi, EXG-C13 (liste blanche) (`d8f070ac0`)
- **securite** : Compose local en loopback, .gitleaksignore non publie (`9a85c8526`)
- **securite** : gateway a identite prouvee, images epinglees, cache sans pickle (`57451b7e7`)
- **securite** : code genere sans secrets du hub, ClawHub confine (`eeaa440dc`)
- **securite** : web_service gele, plus aucun shell=True actif (`0f68af0d7`)
- **securite** : FORGE_DEV_MODE n'allege plus run python (EXG-C11) (`74f0c18d9`)
- **securite** : R5 -- code non fiable sous un compte sans secrets (`38d5fa704`)
- **sandbox** : provisionnement sans blocage ni creds desynchronises (`c452c4b83`)
- **securite** : SQL lie dans mcp_bridge, pas de shell dicte au proxy cloud (`3ac88d312`)
- **sandbox** : le groupe du bac ne lit plus que laforge_py314 (`74a70e5eb`)
- **mcp_bridge** : query_rag passe par rag_fts, plus de balayage LIKE (`f5bb74b28`)
- **sandbox** : retire le DENY sur les envs conda (hardlinks partages) (`544b11e53`)
- **heartbeat** : pid d'un pouls jamais interpole dans un shell (`f26e2db95`)
- **securite** : SQL n°2 et n°4 de l'audit Copilot (`d8d82ecb5`)
- **census** : code d'un modele distant juge seulement sous un compte du bac (`adc4e52d7`)
- **securite** : tout code d'agent ou de modele sous le compte sans secrets (`9f8ebae88`)
- **securite** : dispatcher run_python des plans sous le compte sans secrets (`17a77dda4`)
- **securite** : routes run du hub fermees au compte du bac par loopback (`6691be0dc`)
- **securite** : API d'admin de Caddy coupee (`266ba549d`)
- **securite** : artefacts de confiance de sandbox/ hors de portee du bac (`667a51895`)
- **securite** : sortie reseau d'ollama coupee (voie de sortie du bac) (`bec682efc`)
- **sandbox** : provisionnement idempotent, passes icacls /T evitees si deja heritables (`3b802c654`)
- **sandbox** : identifiants du bac illisibles != compte non provisionne (R5) (`5b36f5c56`)
- **sandbox** : EXG-C16 scripts du bac ecrits dans le dossier du conteneur (`9d24ff658`)
- **sandbox** : EXG-C16 G3 -- ACE du conteneur en explicite sur l'env (liens durs pkgs) (`f0f8bd274`)
- **run** : run python dit son code de sortie non nul ; EXG-C16 prouve par le chemin reel (`7c805f839`)
- **sandbox** : EXG-C16 -- jamais de grant sur la racine du depot pour le conteneur (`340dab158`)
- **sandbox** : EXG-C16 G5 -- le conteneur accede a la station et au bureau du lanceur (`379ee9527`)
- **veille** : AGY (gemini_cli) reintegre le 13/12, quota OAuth rendu (owner) (`ee195621b`)
- **bac** : EXG-C19 heritage de handles limite aux handles standard (HANDLE_LIST) (`8589638ec`)
- **hub** : empreinte canonique d'integrer hors de la boucle asyncio (`5b24060e6`)
- **oauth** : audience RFC 8693 inscrite dans le jeton echange (`5f3d7a4ed`)
- **ci** : garde-pure -- 23 NR ajoutes declares (10 PURE_TESTS, 13 poste requis) (`1778fdcc7`)
- **gardes** : la CI vit de son cote, negociation par elicitation (`723abeba8`)
- **tray** : les decisions de la source reviennent au hub (`bd93202ce`)
- **oauth** : jeton d'un client absent ou INCONNU refuse (fail-open) (`c3e58fbde`)
- **ci** : 3 rouges de la CI e389 (import sys, RFC 7592, specs) + audit Copilot (`af7e4a4ae`)
- **admission** : une CI = Python qui EXECUTE ci_local, pas sa mention (`a317a1950`)
- **ci-reference** : instantane d'arbre lie au SHA sous le compte des jobs (`1ddb1f028`)
- **hub** : search_recent par rag_fts, hors de la boucle d'evenements (`e4ad90d36`)
- **signature** : typ JWS explicite et exige a la verification (`68c21cc43`)
- **ci-proof** : JUnit illisible journalise, git status errors=replace (`5a642a9e3`)
- **ci-proof** : etat_arbre lisible sous le compte des jobs (`73918b284`)
- **hub** : signer_preuve_ci declaree dans le schema de l'outil hub (`6ef33fec1`)
- **ci-proof** : une seule lecture de ci_proof.json pour verifier et signer (`7f369d335`)
- **ci** : shard -- fermeture du job objet et detection OOM dites (`3ea4ae6b2`)
- **tests** : instantane MCP et plafond de poids suivent signer_preuve_ci (`8849d5b68`)
- **identites** : client OAuth de Copilot CLI rattache a COPILOT_CLI (`84caca0c6`)
- **ci-reference** : signer_run refuse une preuve JSON non-objet (S6) (`36cb61a06`)
- **tests** : 2 regressions de la CI de reference 31521c596 (`73da45888`)
- **tests** : NR demandes_owner isoles du LLM local (CI ref 31521c596) (`d44dc350c`)
- **bac,lean** : causes d'echec CI lisibles (groupes A et B, CI ref 31521c596) (`510c30f71`)
- **bac** : regression de 510c30f71 + revue Copilot v3 verifiee (`6e0f2112b`)
- **ci_local** : les blocs --impacte gardent le cacheprovider sous testmon (`a42e49a32`)
- **dist** : git show rev:chemin suivi de --, plus de Filename too long (`abc55f482`)
- **sandbox** : un worktree lit les identifiants du bac dans son depot principal (`6dd816784`)
- **lean** : parallelisme Lean borne, plus d'echec .olean sous plafond memoire (`c1d5426f1`)
- **ui** : plus d'import faiss inutilise, l'import d'un handler passe de 2486 a 67 Mo (`2fae1c616`)
- **ci** : OpenMP borne a 1 thread dans les sous-processus CI, plus d'OOM de shard (`f8f613935`)
- **securite** : leurre Slack de red team assemble a la compilation, plus de faux secret en clair (`f589c2952`)
- **egress** : liste blanche sandbox/ au public, exception nominative '!chemin' (`789c0a203`)
- **egress** : juge unique canonique, scan de promotion sans contournement (`024d11902`)

### Documentation
- aligner MANUAL, guide de survie, wiki et README sur le code vivant (`7ebdaa3cb`)
- **llms** : llms-full.txt suit la preuve NPU du README (`575edc96f`)
- **gouvernance** : SPEC constitution, policy, adaptateurs rev1 (`8ecd5ebbf`)
- **gouvernance** : SPEC constitution rev2, decisions owner (`89728d035`)
- **gouvernance** : SPEC constitution rev3, mode dev et roles metier (`ea632f439`)
- **index** : regenere docs/INDEX.md (SPEC EXG-C14) (`15a4e0339`)
- **constitution** : EXG-C15 code non fiable sans secrets + contrat sante (`19934b7ec`)
- **constitution** : EXG-C15 compte exec PROUVE apres restart hub (`5c94b1f17`)
- **constitution** : EXG-C15 oracle et shell PROUVES sous le compte sans secrets (`e30fe37c4`)
- **constitution** : EXG-C15 loopback -- routes run et admin Caddy fermes, restes ouverts nommes (`dff15cfb8`)
- **constitution** : EXG-C15 sortie -- ollama relais coupe, canal DNS du bac mesure (residuel) (`3d0881937`)
- **constitution** : EXG-C15 canal ICMP du bac hors ligne mesure (`2eab47c94`)
- **constitution** : EXG-C16 proposee -- code non fiable en AppContainer sans reseau (`eff27db1a`)
- **constitution** : EXG-C16 criteres 2-5 mesures (AppContainer coupe DNS, ICMP, TCP, loopback) (`c1d8d6ada`)
- **constitution** : EXG-C16 criteres 1 et 6 mesures (python en conteneur, arbre owner refuse) (`34c0c35b8`)
- **spec** : EXG-C16 G5 prouve par le chemin reel (`65a783554`)
- **spec** : EXG-C16 -- correction, CPython WASI existe (affirme absent a tort) (`c8ab6104a`)
- **spec** : EXG-C16 G6 prouve par le chemin reel (oracle WASI dans le conteneur) (`867c26bc4`)
- **spec** : EXG-C17 prouve -- Qdrant exige ses cles (401 sans, 403 en ecriture lecture seule) (`074c9f6ce`)
- **gouvernance** : matrice conformite identite (SPIFFE, CapBAC, JWS) (`2a4cdd459`)
- **gouvernance** : registre des comptes PARTIEL (owner sans label) (`3a409f8f3`)
- **identite** : etats IDN-NOM/AGY apres 958ef79ef ; note consentement a venir (`4cc8ee506`)
- **identite** : spec page locale Clients OAuth (IDN-PAGE-001..008, RFC) (`809dd4eef`)
- **identite** : SPIFFE forme longue, RFC 7592 complete sous gardes IDN-RAT (`e87c5d64a`)
- **identite** : spec executeur Copilot CLI headless (IDN-COP-001..009) (`db5bd9531`)
- **identite** : isolement des executeurs delegues IDN-EXE-001..008 (mesure 13/12) (`8a717396c`)
- **identite** : IDN-EXE-009/010 bac Docker autogere, parametrable par executeur (`273c91217`)
- **gouvernance** : spec du proxy de session CLI (`47182a2f4`)
- index a jour (spec proxy de session CLI) (`cacc54e87`)
- **gouvernance** : proxy CLI, reservation/restitution et preuve de console (`252094220`)
- **ci** : spec provenance de bout en bout CI -> release publique (`00a49d03d`)
- **gouvernance** : spec arbre des capacites a roles croises (`7964f76d3`)
- index des docs et specs produit regeneres (etage 0 CI) (`35324f787`)
- **ci** : PRV-001 conception retenue -- signature par le hub, verificateur Rust (`19a1f1040`)
- **ci** : PRV-TSA -- horodatage qualifie eIDAS des SHA certifies (`5f5deda69`)
- **ci** : apport ChatGPT horodatage/INPI digere pour PRV-TSA (`dc84dcd7b`)
- **ci** : revue AGY verifiee par attaque + tour d'experts PRV-001 (`b7ea4f544`)
- **conformite** : matrice reglementaire de commercialisation digeree (`2a9a65fd9`)
- **specs** : retro-spec regeneree apres l'instantane MCP (8849d5b68) (`17e07e061`)
- **specs** : retro-spec regeneree (pre-CI apres S6) (`8860b83a8`)
- **specs** : retro-spec regeneree (pre-CI apres 369791aa2) (`a446fc075`)
- **specs** : regeneration apres 510c30f71 et 6e0f2112b (`c68ddcd4d`)
- **maturite** : contrat TRL par profil + NTP (tenue de promesse) (`60239d9de`)
- **maturite** : correspondance code resolue (fichier:ligne), signature CI nuancee (`0b780dce3`)
- **maturite** : EX-FED-01..03, les cartes du corps comme sources de preuve (`222cd1337`)
- **maturite** : EX-FED-04/05, coffre Obsidian comme rendu, collision VERIFIED (`4941334cf`)
- **maturite** : niveaux MLTRL marques non sources (revue du livrable AGY) (`99a4492e0`)
- **maturite** : niveaux MLTRL 0-9 sources sur l'article primaire (`c508328f4`)
- **identite** : IDN-COP-001/004 mesures sous le compte owner (`dd8fd059a`)
- **specs** : regeneration (03_APPFLOW perimee, rouge CI 948cf68cd) (`f3ce47139`)

### Maintenance
- **registry** : marquer muet-ok le repli nominal hors flux SSE (`c5699f28f`)
- **ci** : inscrire les 3 NR du 12/12 dans PURE_TESTS (`5953821e7`)
- **public** : suite pure sur push main, bloquante sur main (`ec1e22e64`)
- **rescue** : subprocess texte avec errors=replace dans le NR (`8139d35ea`)
- **ci** : NR du bot hermetiques, schema github a jour, PURE_TESTS (`33051d173`)
- **tool-gate** : errors=replace sur le sous-processus du NR fail-closed (`0d650c47d`)
- **appui** : retirer le test d'appui d'un module jamais suivi (`321cc860b`)
- **sandbox** : ps() -- expiration de relecture marquee muet-ok (`21426c822`)
- **miroirs** : secrets de publication dans l'environnement « miroirs » (`6f46e9bbf`)
- **audit** : marquer muet-ok la cle PortProxy absente (aucune regle) (`5cb0aa835`)
- **services** : NokidoTaskExecutorAntigravity reactive, quota AGY rendu (owner 13/12) (`6621280cd`)
- **nr** : matrice loopback a jour d'EXG-C15 (dimension compte de l'appelant) + SPEC EXG-C19 prouve (`35d2afd80`)
- **nr** : IDN-SIG-001 reel (tautologie retiree), etats matrice (`803c2d746`)
- **oauth** : A1 observe le comportement, index des docs a jour (`2c9832eca`)
- **hermetisme** : livraison AGY corrigee, rappel sans compteur vivant (`a013d4cd1`)
- **garde-pure** : NR du miroir du tray dans PURE_TESTS (`ceebd1cc2`)
- **bac** : skip motive quand les identifiants du bac sont illisibles (`8d5c62421`)
- **ci** : ACL installeur capte icacls direct ; recon_run dit sa reponse (`d4a588ba3`)
- **ci** : 8 NR du 13/12 inscrits dans PURE_TESTS (`0f4c8957a`)
- **nr** : durcir NR TOCTOU et boucle hub (revue Copilot web v2) (`369791aa2`)
- **negociation** : intention observee par comportement au depot tray (`54f11f92f`)
- **maturite** : NR du niveau de tenue de promesse (rouge attendu) (`cf15d6284`)
- **securite** : fixtures factices sans motif de secret en clair, NR etendu au depot (`03515277f`)
- **ci** : NR borne OpenMP par comportement, plus par lecture de source (`9819a532b`)
- **ci** : 7 rouges de la CI 948cf68cd (tests, pas le code) (`24733bfb6`)

### Autres
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie ab1fe3d2d, fichiers nommes seuls) (`dc0e0ead4`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 9213d2e7e, fichiers nommes seuls) (`2a6dd94d3`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 23c9538df, fichiers nommes seuls) (`958ef79ef`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 11045a01a, fichiers nommes seuls) (`2f8307ab0`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 533317c48, fichiers nommes seuls) (`aec70f001`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 28055533d, fichiers nommes seuls) (`ebb5e702f`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): fix(membrane): 4 fuites P0 fail-closed MEM-CRYPTO/EGRESS/RESTORE (AGY 811ec19f8, NR corrige a part) (reconcilie 811ec19f8, fichiers nommes seuls) (`00a65bc92`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): test(membrane): NR P0 corrige (reprise agt_claude du NR AGY) (reconcilie 4d8e8c2d4, fichiers nommes seuls) (`2a1f74c03`)
- integre(ANTIGRAVITY): livraison (reconcilie 0fa2f4719, fichiers nommes seuls) (`18b5d3a22`)
- integre(ANTIGRAVITY): livraison (reconcilie 1f4ff9524, fichiers nommes seuls) (`cf0bac21e`)
- integre(ANTIGRAVITY): livraison (reconcilie e301a91eb, fichiers nommes seuls) (`9338c6e7c`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie e7e86ad63, fichiers nommes seuls) (`bf776e154`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie bef092acb, fichiers nommes seuls) (`9a42465e7`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 2edcc742e, fichiers nommes seuls) (`cfc0f111b`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 9729f8efe, fichiers nommes seuls) (`ef3153921`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie b688d629f, fichiers nommes seuls) (`9680206a1`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 776e04610, fichiers nommes seuls) (`751e67b5b`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 05262b5b4, fichiers nommes seuls) (`9a93d4747`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 004964345, fichiers nommes seuls) (`9e72313c6`)


<!-- changelog: 91f14420e..0f68af0d7 -->
## 2026-12-12 — alpha `91f14420e..0f68af0d7` (5 commits)

### Nouveautés
- **personas** : gel des 9 personas sante + SPEC EXG-C14 agents metiers (`9181a6b1a`)

### Corrections
- **securite** : Compose local en loopback, .gitleaksignore non publie (`9a85c8526`)
- **securite** : gateway a identite prouvee, images epinglees, cache sans pickle (`57451b7e7`)
- **securite** : code genere sans secrets du hub, ClawHub confine (`eeaa440dc`)
- **securite** : web_service gele, plus aucun shell=True actif (`0f68af0d7`)


<!-- changelog: 14eddd08e..d8f070ac0 -->
## 2026-12-12 — alpha `14eddd08e..d8f070ac0` (3 commits)

### Nouveautés
- **dev-mode** : le mode dev se prouve par une attestation signee verifiable par tous les gardes, seul override de l'owner (`7c96893fe`)

### Corrections
- **depot** : le depot ne suit plus de chemin portant le profil de l'owner (sorties de build Cython) ; .gitignore assaini (`d8f070ac0`)

<!-- changelog: 0d15c897c..0d650c47d -->
## 2026-12-12 — alpha `0d15c897c..0d650c47d` (4 commits)

### Nouveautés
- **hooks** : la mesure des hooks Claude est exportee a chaque demarrage et jugee conforme seulement si elle est complete et prise par l'owner (`daa5a7c4d`)

### Corrections
- **tool-gate** : forge_tool_gate refuse l'ecriture et le shell quand il tombe en panne au lieu de les laisser passer (`6ff90d97c`)

<!-- changelog: 5abbb01bd..89728d035 -->
## 2026-12-12 — alpha `5abbb01bd..89728d035` (2 commits)

### Documentation
- **gouvernance** : SPEC de gouvernance : constitution, policy operationnelle et adaptateurs de surface (`8ecd5ebbf`)

<!-- changelog: 732b25de9..5ffe543f1 -->
## 2026-12-12 — alpha `732b25de9..5ffe543f1` (1 commit)

### Nouveautés
- **ci** : etage 0 avant la suite complete, registre des cliquets, chantier actif cote hub (`5ffe543f1`)

<!-- changelog: 898fa4736..91b9caee4 -->
## 2026-12-12 — alpha `898fa4736..91b9caee4` (5 commits)

### Nouveautés
- **ci-reference** : Lot 0a SPEC CI rev5 -- verrou, traces, flux, gates nommes (`fed6535fc`)

### Corrections
- **tool-gate** : chantier actif -- un worktree chantier/* declare est ecrivable (`88c22f861`)
- **tool-gate** : chemin normalise avant de reconnaitre un worktree de chantier (`fd26d647c`)
- **nr** : solde les 10 rouges de la CI de reference 898fa4736 (`2b2c42f32`)
- **ci-reference** : ligne illisible du journal des runs dite ; reserve SPEC organ_map (`91b9caee4`)

<!-- changelog: bd22e96bc..575edc96f -->
## 2026-12-12 — alpha `bd22e96bc..575edc96f` (4 commits)

### Corrections
- **nr** : solder les 3 rouges de la CI de reference bd22e96bc (`9cdbbfa0c`)
- **tui** : /scan dit « retiree » au lieu d'ouvrir la page morte :7400/recon (`1c94b1f5b`)

### Documentation
- aligner MANUAL, guide de survie, wiki et README sur le code vivant (`7ebdaa3cb`)
- **llms** : llms-full.txt suit la preuve NPU du README (`575edc96f`)

<!-- changelog: 805a17b72..33051d173 -->
## 2026-12-12 — alpha `805a17b72..33051d173` (9 commits)

### Corrections
- **cortex** : Fork 2 avoue NON_CABLE au lieu d'un import fantome (`47c0dae0d`)
- **rescue** : capture portable worktree, jamais d'ecrasement (`89ec863a0`)
- **garde** : git -C <chemin> add n'est pas un lancement de CI (`d1eca83fc`)
- **generation** : STABLE exige un arbre propre (`0125522f7`)
- **promotion** : la preuve est jugee par certifie(), juge unique (`817d71b38`)
- **otel** : l'export OTLP porte la parente des spans Nokido (`2d3a3ab7a`)

### Maintenance
- **public** : suite pure sur push main, bloquante sur main (`ec1e22e64`)
- **rescue** : subprocess texte avec errors=replace dans le NR (`8139d35ea`)
- **ci** : NR du bot hermetiques, schema github a jour, PURE_TESTS (`33051d173`)

<!-- changelog: 21f103aee..9d979afa6 -->
## 2026-12-11 — alpha `21f103aee..9d979afa6` (21 commits)

### Corrections
- **ui-campaign** : attente entiere si requete emise, menu commun non dedoublonne par defaut (`8cb8c076d`)
- **ui-campaign** : budget interne 480 -> 720 s sur mesure (owner 11/12), job GitHub borne a 15 min (`71f9cd1e9`)
- **reports** : 20 journaux recents par categorie (owner 11/12) ; changelog des lots ui-acceptance et reprise de preuve (`cc7b708f7`)
- **ui-campaign** : preparation de /graph/ alignee sur la page (karate_club), etape bornee a 4 s, attente fondee sur les reponses recues (`15c7fd146`)
- **ui-campaign** : page finale d'un service non relaye jugee telle quelle ; NR du bail dans la suite pure (`8231d0d13`)
- **ui-campaign** : navigation interrompue reprise une fois, route non ouverte aux clics interdit le vert (`0f3e3556d`)
- **webhub** : service a la demande ni eteint trop tot par une page morte, ni refuse au reveil apres sommeil volontaire (`e4115bddf`)
- **ui-campaign** : le registre ne fait plus revisiter une page retiree du programme (@7420/) (`ca31f9048`)
- **tests** : rouges du run 48821622405 independants du poste ; release : page optionnelle 7430 exemptee si absence prouvee ; pytest-pur 90 min (`2d33facaa`)
- **ci** : ui-acceptance echoue sans coffre ni jeton au lieu de sortir vert sans juger (`9d979afa6`)

### Performance
- **reports** : inventaire des journaux en un seul parcours (1,4-4,4 s -> 0,16 s par affichage) (`7922bb660`)

### Maintenance
- **ui-campaign** : cause des 137 s de /graph/ rectifiee (page d'attente, pas la valeur karate) (`2753fd1bc`)
- **ui-acceptance** : budget interne 900 s et borne du job 20 min, sur mesure (owner 11/12) (`0b76fea1a`)
- **etat** : consentements owner au tray (LM Studio 09/12, Codex 10/12), ecrits par le tray et jamais commites (`a4efc4235`)
- **release** : 0.22.0 (`59a35271e`)

### Autres
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): lot 1 ui-acceptance mesurable : reports borne, tokenize incomplet, cause nommee (reconcilie 56eb653b8, fichiers nommes seuls) (`1df32023c`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): lot 2 le runner reprend la preuve sous le lock de la suite (--env-lock) (reconcilie 1cd3ced74, fichiers nommes seuls) (`4594ec8bf`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): lot 3 passe de clics : attentes sur condition, rechargement conditionnel, durees par route (reconcilie 349208340, fichiers nommes seuls) (`f6f3f5be1`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): lot 2 bis le runner reutilise l'environnement du lock de l'arbre principal (reconcilie e6eb4056e, fichiers nommes seuls) (`ae44dde5e`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): recharger une page de service a la demande n'eteint plus le service, la campagne attend la vraie page (reconcilie a18fd2a60, fichiers nommes seuls) (`831b16dd9`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): campagne UI : reveil de service non intercepte et journalise, --routes diagnostic, echantillon /docs (reconcilie f16f3d948, fichiers nommes seuls) (`04bb5701c`)

<!-- changelog: 8e1eca385..448a6d8bc -->
## 2026-12-11 — alpha `8e1eca385..448a6d8bc` (3 commits)

### Corrections
- **ci** : CHANGELOG bloquant avant la certification ; une passe partielle n'accuse plus un test stable (`448a6d8bc`)

### Autres
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): T1 du rejeu 8 hermetique au basetemp de bloc herite (cause prouvee job_f04b7fc695d7) (reconcilie c33a29803, fichiers nommes seuls) (`e70e32de6`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): garde-pure du push jouee avant la certification (sans la comparaison d'environnement, hors candidat) (reconcilie e9d7ff188, fichiers nommes seuls) (`4b73e0c01`)

## 2026-12-10 — non poussé : contre-revue du pair sur les rouges

- **tests** : les faux dépôts des pytest internes portent leur frontière (`pytest.ini`, `-c`/`--confcutdir`) ; B2 mesuré par `config.inipath` (ancien montage : `pyproject.toml` réel ; corrigé : faux dépôt).
- **ui-campagne** : lancement et fermeture du navigateur bornés par le budget restant, pré-contrôle et sonde sans attente après annulation, pilote tué si la fermeture ne répond pas.
- **banc SNN** : NR, l'import n'exécute aucune recette.
- **WinError 2 du rejeu `3d9b52fbd`** : cas B (pytest démarre, échoue en collecte). Le pytest interne de `test_le_gate_decoupe_en_blocs_et_agrege` avait pris le `pyproject.toml` du dépôt principal et `lstat` un temporaire voisin disparu (`lean_verify_*`) : même cause que B2.

<!-- changelog: c860a34bc..740175962 -->
## 2026-12-10 — alpha `c860a34bc..740175962` (1 commit)

### Corrections
- **ci** : les 56 NR en attente tournent enfin ; un journal de piles inaccessible ne tue plus les taches (`740175962`)

<!-- changelog: 3d9b52fbd..c860a34bc -->
## 2026-12-10 — alpha `3d9b52fbd..c860a34bc` (12 commits)

### Corrections
- **ci** : ligne env-lock attribuable (role, certifiant, racine) pour prouver l'enfant --reference (`4801bd35e`)
- **ci** : audit des capacites, un non mesure sans divergence sort en 2 (NON MESURE), jamais 0 (`8f5f7e4fd`)
- **merge-gate** : verrou d'integration dans le git commun, jamais dans l'arbre (sous-module, worktree) (`91c788fef`)
- **merge-gate** : verrou fichier indisponible journalise, attentes et fermeture marquees muet-ok (`c7cf18c50`)
- **memoire** : une erreur repetee est reconnue toute la journee, pas dans la seule minute (`c860a34bc`)

### Maintenance
- **nr** : plafond journalier hermetique, surcharge datee du poste neutralisee (`a1cc1ef08`)
- **nr** : env-lock transmis au worktree de reference, NR comportementaux (sans lecture de source) (`f4a1cd4aa`)
- **audit** : rapport pip-audit deporte du 10/12 versionne (282 paquets, 2 vulnerabilites) (`8908d1923`)

### Autres
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE rouges du rejeu 3d9b52fbd lot et revue grille du pair (reconcilie 4dba30bd2, fichiers nommes seuls) (`d901bb6e9`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE contre-revue du pair NR jumeau isole B2 prouve faux depots bornes (reconcilie e60a630e6, fichiers nommes seuls) (`4d898603f`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE rouges du rejeu 4d898603f env lock du worktree cliquets interface par route sans NR lisant la source (reconcilie e571f60c9, fichiers nommes seuls) (`cf435a4be`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE rouges du rejeu 8908d1923 lanceur de venv Windows et interpreteur de base (reconcilie 77dd523b9, fichiers nommes seuls) (`7f0fca394`)

<!-- changelog: ee90f60d4..3d9b52fbd -->
## 2026-12-10 — alpha `ee90f60d4..3d9b52fbd` (1 commit)

### Autres
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE trous avant GO audit paquet saute illisible releve advisor changelog voie officielle (reconcilie 38b2c962a, fichiers nommes seuls) (`3d9b52fbd`)

<!-- changelog: 7b35bc3d5..ee90f60d4 -->
## 2026-12-10 — alpha `7b35bc3d5..ee90f60d4` (245 commits)

### Nouveautés
- **ui-campagne** : catalogue des endpoints visibles par route + doc-organes jugee ; liens directs vers /hub (`b3cf863fc`)
- **ui-campagne** : le menu est la source des routes jugees (12 pages du menu n'etaient jugees par personne) (`ada049ce0`)
- **pre-push** : cliquet d'audit securite deterministe (diff x findings OUVERT du registre), non bloquant (`3a238f89c`)
- **job_watch** : --battement S -- decompte (heure, ecoule depuis le depart du job, derniere ligne) (`46b6ff7d9`)
- **secrets** : migrate_secrets_to_wcm --depuis-coffre-machine ; fix: le dry-run n'affiche plus de prefixe de valeur (`58bc0bc3e`)
- **secrets** : coffre UTILISATEUR sous Windows (DPAPI portee utilisateur), lu par le magasin personnel (`cbe6471c4`)
- **secrets** : prereglages trusted/owner des noms reserves (`608577b7a`)
- **ci** : blocs de la suite pure en shards paralleles isoles (paralleles=N) (`08732614e`)
- **ci** : --turbo execute la suite pure en shards isoles ; xdist sur NOKIDO_CI_TURBO_XDIST=1 (`ef37d00b3`)
- **ingest** : forge_ingest_github_repo lit les notebooks .ipynb (`083884461`)
- **executeur** : plafond API Claude releve par surcharge datee, lue a chaque lancement (`810cea0af`)
- **bancs** : banc evaluation detecteur UI NPU et audit licence OmniParser (`b542a1d83`)
- **gouvernance** : pipelines officiels incontournables, registre et garde (reprise de 51b93ec09 sans sandbox/cache) (`2dd6c8ab8`)
- **registry** : refus a l'assignation d'un document cite non servi (`50760d337`)
- **admission** : rss_cap_mb transmis par les deux voies run_job (CI-RAM-ADMISSION-004) (`ca2ec3fcf`)
- **pair** : RAG des pairs ouvert selon le ring (lecons + fiches memoire pour ring <= 2) (`8c4f52437`)
- **ci** : preflight de certification en lecture seule + reprise jugee sur l'env qui servira (`53799e410`)
- **executor** : le headless Claude peut lancer des sous-agents (outil Agent) (`2b9bd2925`)

### Corrections
- **postal** : session expiree dite (401 -> se reconnecter), pair a etiquette auto-declaree NON_RELIE (`10c5e09db`)
- **ui-campagne** : rouges /reports/ (capture pleine page -> repli zone visible, dit) et /dashboard (contrat aligne sur /hub) (`3e33bf75e`)
- **ui-campagne** : catalogue en liste blanche (taille non annoncee = INCONNUE) ; lien « ouvrir » des organes direct vers /hub (`a74666e6e`)
- **ui-campagne** : flux SSE ranges a part ; « ouvrir » des organes direct meme sur une origine sans chemin (`220480505`)
- **ui-campagne** : nom de capture valide sous Windows (route a query) ; corps de page sans le menu commun (`4e0572890`)
- **push** : garde-pure ne bloque plus un depot sans NR ajoute (push du parent) (`5d3a34560`)
- **secrets** : un nom reserve FERME ne se lit plus dans os.environ (interrupteur observe) (`77fc701ad`)
- **admission** : aucun job admis pendant une CI sur ce poste (runner GitHub auto-heberge) (`b169ae52c`)
- **ci** : plafond de silence absolu du veilleur de suite -- un controleur xdist fige sans worker mort est tue et NOMME (`f099803c8`)
- **admission** : un ci_local orphelin est NOMME (age, parent mort) dans le motif de refus (`042a88b87`)
- **ci** : l'arbre de ci_local meurt avec lui, et ci_local meurt avec son runner (Job Object + veilleur) (`51e99772d`)
- **gate** : run action=python avec un chemin .py signale (rien ne s'y execute, sortie vide sans erreur) (`80bf54ee2`)
- **hub** : les routes run refusent une page d'un autre site, meme par le loopback (audit secu 08/12) (`08498244a`)
- **vectorisation** : la campagne Kaggle se regle sur le tier chaud, le chaud non exporte a une voie locale bornee (`ef3a71362`)
- **hub** : une route admin sans portee exige un JWT admin:*, jamais un JWT etroit (audit secu 08/12) (`c2b79859b`)
- **hub** : jetons d'agents relus au coffre toutes les 60 s, en place (audit secu 08/12) (`86323c58b`)
- **takehome** : registre ancre hors du fichier, verdict rattache au registre, modele non nomme = inconnu (`de9ea5a87`)
- **agent_proxy** : import du SDK google.genai hors de la boucle (gel du hub 4,1 s prouve) (`f691e1217`)
- **tests** : COF-1 etendu -- le coffre factice pytest simule aussi les 6 noms reserves en transition (`16c7e9515`)
- **hub** : relecture des jetons d'agents HORS de la boucle (thread, une seule en vol, jamais de table vide) (`b8d774f77`)
- **secrets** : migrate_secrets_to_wcm utilise le keyring que lit get_secret (accesseur retire -> AttributeError) (`58cc07f65`)
- **secrets** : l'interrupteur coffre_bloquant illisible n'est plus avale en silence (`5bc98e086`)
- **secrets** : repli coffre utilisateur quand keyring refuse l'ecriture (`b371eaaa5`)
- **secrets** : l'echec de migration dit le code Windows, jamais le message (`d28d7d90d`)
- **secrets** : le BILAN compte le repli coffre utilisateur comme succes (`0c52a019e`)
- **sandbox** : trusted_script charge le profil du compte pour une liste blanche (`3deb5c99c`)
- **bash_guard** : le texte d'un message git n'est pas une lecture de fichier (`9946787f6`)
- **secrets** : un observateur qui leve ne casse plus get_secret (`9ca4976df`)
- **tests** : la suite n'arme jamais les metriques OTel (gel de fin de suite) (`64b21891f`)
- **vitals** : serialiser tout appel natif PDH partage entre fils (`558223e91`)
- **vitals** : un refus PDH ne se cache plus derriere le volume libre psutil (`bb6ae9bcd`)
- **audit** : _callers sans inspect.stack ; NR crawl sans reveil Docker reel (`f0417b527`)
- **ci** : un silence prolonge est attribue par les journaux de vol avant de renoncer a la reprise (`93cb1ac57`)
- **ci** : shards plafonnes par la RAM, pic memoire par shard ; preuve sans double compte ni rachat sur le fusionne (`e881dd32c`)
- **tests** : doublures de fournisseur conformes au contrat lu par ask() (name), NR AST du contrat (`53e67fd42`)
- **dist** : manifestes rescelles sur requirements.txt (change par c78c286a7 sans rescellement) (`de08d0b60`)
- **ci** : --impacte ne confie plus a testmon un diff qui touche un fichier global (`b545fd365`)
- **hygiene** : 8 gardes statiques du lot CI hygiene (recupere du worktree delegue) (`d37c6b07b`)
- **executeur** : les delegues claude -p peuvent lire leurs tests (pipes de lecture permis) (`6200d9e50`)
- **tests** : NR proxy RAG hermetique + drapeau --incremental teste par cablage AST et comportement (`60cad36a2`)
- **tests** : NR alerte 996 hermetique (modele statique et sonde :8099 doubles) ; realerte selon le delai owner du 26/11 (`089a3810c`)
- **web_hub** : les echecs du balayeur d'intentions ne sont plus muets (`e5ba9623a`)
- **ingest** : forge_ingest_github_repo accepte une balise (--ref refs/tags/<nom>) (`f50cc6177`)
- **crypto** : cles HMAC < 32 octets refusees hors du hub (forge_auth_jwt, forge_persona_tpm), RFC 7518 3.2 (`358955940`)
- **coffre** : source_sha lu sous un compte non proprietaire (safe.directory), echec git dit (`4bb4e6078`)
- **docker_keeper** : sonde sans faux mort (reprise de ae574cced, code seul) (`049d9df82`)
- **oauth** : preinscrire le client MCP de LM Studio (`3b2c448f2`)
- **executor** : une date n'est pas une preuve de commit (`b995af6e3`)
- **executor** : subprocess git en utf-8 errors=replace (`dacb463f2`)
- **hooks** : budget de volume interactif ne bloque plus les taches deleguees (`0fca1f0ec`)
- **secrets** : le BLOQUE de l'interrupteur du coffre n'est plus avale par get_secret (fail-open latent) (`29adc8d22`)
- **tests** : registre des surfaces indisponibles vierge par test ; CLA vers blob/main (`595392357`)
- **tests** : 5 NR en retard sur le code vivant (rejeu ca2ec3fcf, lot L5) (`a089f074b`)
- **docs** : l'index des docs ne liste que les docs suivis par git (`e86238f89`)
- **ci** : 6 rouges du rejeu e86238f89 (shards paralleles, ordre, cliquets) (`0188b03bc`)
- **roadmap** : 2 chemins d'erreur muets du gardien (gate recidive) (`19bce8d41`)
- **executeur** : confiner le pytest du rejeu RED a son worktree jetable (`f05be0913`)
- **lats** : confiner le pytest du bac (--rootdir/--confcutdir = le bac) (`82efb5e6d`)
- **ci** : hermetisme des NR en worktree propre + scripts executes a l'import (`fefc95473`)
- **deps** : monter 4 paquets vulnerables du lock distribue (36 CVE corrigeables) (`ff2f9d7ac`)
- **deps** : filelock 4.3.0 et soupsieve 4.0.0 (CVE restantes du lock distribue) (`29743c370`)
- **ci** : le mode certifiant atteint assurer_env (require-hashes, lock sans hash = ECHEC) (`be3f16ed2`)

### Performance
- **mcp** : catalogue allege 9690 -> 8534 tokens sous le cliquet 8691, snapshot de structure realigne (`192f78cc8`)

### Documentation
- **securite** : 16 candidats de l'audit quick du 08/12 au registre (A VERIFIER, aucun confirme) (`a097022d4`)
- **securite** : hub/anonymous-run-routes confirme puis corrige, constat apres restart (401 cross-site) (`4d0bfff49`)
- **securite** : cors-star-anonymous-read PARTIEL (config confirmee, route sensible gardee, inventaire GET anonymes a faire) (`257f1d697`)
- **veilles** : fiche methodes transferables des harnais tiers vers le banc take-home (livraison 222fd5600) (`fd758bdf7`)
- **securite** : admin-jwt-no-scope et agent-tokens-no-reload en production (restart-hub 08/12 20:13) (`14d7849f0`)
- **securite** : CRITIQUE -- 6 secrets reserves en transition lisibles par le bac via le coffre machine (mesure + plan accorde) (`c3b40af60`)
- **securite** : secrets reserves lisibles par le bac = trou n1 du chantier P0 courtage du 02/12 ; appelants du bac mesures (job_3e77fe9d55ba) (`3a11140ca`)
- **ci** : matrice, P0-B integre (aecbf29cf) et ligne lock alignee sur P0-C (`4e0c6ec4a`)
- **regles** : evolution importante = specification verifiable + code vivant + preuve d'effet (`24d0ca1e5`)
- **ci** : exigences PROOF-* PASS sur preuve rejouee (9fb6f58c1, job_ef9940a8cab6) (`406f23b73`)
- **ci** : R9, portee des statuts Met (alpha) face au badge qui juge le depot public (`a3ad3232f`)
- **audit** : §3 ter echantillon documentaire par organe (30 modules, mesure job_4b63ff991eba) (`e571fdd7d`)
- **ci** : R9 pointe vers l'audit Passing public, repo_interim UNMET corrige R9.3 (`7986a1f8e`)
- **ci** : R9 reflete l'audit Passing lot 3 (37/3/26/1) (`fec87dda2`)
- **ci** : release_notes_vulns N/A justifie (dependances hors perimetre, 0 vuln publique du projet) (`7e561603b`)
- **ci** : R10 exigences verifiables (voie publique intermediaire, longueur cles HMAC, coffre Obsidian, notes de release) (`39afa6f72`)
- **ci** : CRYPTO-HMAC-ROT-001 PASS (cle persona absente au coffre, fichier 32 octets ; mesure owner) (`e2f438633`)
- **ci** : CRYPTO-HMAC-ROT-001 UNKNOWN : cle persona non servie au compte owner != absente du coffre reserve (SYSTEM) (`d7c263381`)
- **ci** : PUB-INTERIM-001/002 relus contre forge_dist_publish (delta deja reel, ecart = pas de voie sans tag) (`c01bdcdc9`)
- **ci** : R11 reaffectation de tache = acte trace, lie, chaine (DELEG-REAFF-001..004) ; REL-NOTES et LIENS mis a jour (`e578c8e22`)
- **ci** : R11 DELEG-REAFF-001/004 PASS (code, 73c9b966f), 003 PARTIEL (chaine non signe) (`d05e7b893`)
- **ci** : rapport rejeu, troncature au bloc 5/16 = arret voulu (job_kill, decision owner), pas une panne (`aa4c0ac76`)
- **ci** : reconciliation, e05295582 ABANDONNE (v1 rejetee, remplacee par 7385f8a5e) (`9a0e016ee`)
- **ci** : matrice, coffre PREUVE/VUES : effet mesure apres regeneration (job_5ee8ad1d0d28) (`2ec5e2c13`)
- **ci** : matrice, DOC-COFFRE-PREUVE-001 repasse FAIL (VERIFIED = test mentionne, pas test reussi) (`a0eb61e23`)
- **ci** : reconciliation, decisions owner 09/12 (docs critere strict, banc prive hors depot, rings = ring par effet de bord) (`3fd3967fb`)
- **ci** : SLSA-GEN-CHOIX-001, trois candidats et test EXTPARAM (generateur archive constate 2026-12-02) (`89e363ef1`)
- **audits** : erratum mesure RAM, journal des refus existe (117 refus 02-09/12) (`c89b3ca9a`)
- **adr** : expurger le sujet prive des ADR 012, 015, 023 et de DECISIONS (`731989fa0`)
- **ci** : matrice R14 -- hashes de distribution (FAIL) et audit des manifestes bloquant (`cefa04555`)
- **ci** : INTEGRE P0-3a matrice mesuree (fusion 3 voies avec la section PROV) (`ee90f60d4`)

### Maintenance
- **ci** : 3 NR du 08/12 dans PURE_TESTS (gate run python, hub cross-site, Kaggle tier chaud) (`6c32988cc`)
- **ci** : NR admin JWT + jetons d'agents rafraichis dans PURE_TESTS (`7f80d8db8`)
- **ci** : NR take-home registre/modele dans PURE_TESTS ; muet-ok qualifies (garde recidive) (`8a93536c3`)
- **ci** : NR import SDK hors boucle dans PURE_TESTS (`73ebf6b61`)
- **nr** : la provenance trusted_script tolere le PYTHONPATH racine (`100cbd97a`)
- **nr** : sortie du garde lue avec errors=replace (`e006dfc7d`)
- **ci** : declarer les 3 NR purs du 08/12 dans PURE_TESTS (`87cf3b4ef`)
- **web_hub** : /dashboard est un alias 308 du portail unique, tester le renderer (`9b1f284d9`)
- **postal** : exiger l'echappement de m.from/m.to, pas un litteral (`45865a561`)
- **style** : /dashboard/diag rend une carte par etat, ne plus figer 4 KPI (`c7f261c5b`)
- **nr** : gardien ollama -- attente 60 s et liste des vrais processus neutralisees (`4445a0f00`)
- **nr** : crawl 429 garantit aucun reveil Docker, temoin que la garantie mord (`816a0730c`)
- **selfhosted** : cancel-in-progress false -- une mesure en cours n'est plus sacrifiee au push suivant (`59df34666`)
- **hub** : NR comportementaux du cablage accord owner et ordres bureau ; retrait des NR de migration du 26/09 (`496bc2345`)
- **hub** : retire les 2 scripts de migration elicitation/ordres_bureau, moteur de patch dans le patcher SSE (`7e7366f67`)
- **ci** : decisions turbo pures et NR comportementaux, fin des sous-chaines du source (`0d9b75fac`)
- **ui** : doublure CONFORME de /dashboard alignee sur la page reelle (`898b82017`)
- **inventaires** : retrait des 2 patchers supprimes par 7e7366f67 (`f0b71085f`)
- **ci** : NR P0-A3 verifie un repertoire temporaire de session, pas hors depot (`b8dfc13a2`)
- **nr** : chemin absolu hors worktree, hermetique (faux depot) et aligne sur la regle anti-evasion (`65809d58a`)
- **etat** : ecritures d'organes jamais commitees (consentements tray, liens de veille, apport OmniRoute, campagne UI, exception V:) (`8bd08fa5e`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_0068ae1a_1796701367_oauth_nkc_nb_cvt (`e0fe6f02b`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_03343118_1796701943_oauth_nkc_nb_cvt (`18095d475`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_07323fc8_1796701946_oauth_nkc_nb_cvt (`f966b0c2a`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_0068ae1a_1796701367_oauth_nkc_nb_cvt (`841c383d3`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_03343118_1796701943_oauth_nkc_nb_cvt (`113099d0a`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_07323fc8_1796701946_oauth_nkc_nb_cvt (`1c0b1e4df`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_0b233ea0_1796698869_oauth_nkc_nb_cvt (`eadea28c8`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_15cb5bf5_1796701500_oauth_nkc_nb_cvt (`dc27ba4fa`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_15cb5bf5_1796701500_oauth_nkc_nb_cvt (`527f860d6`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_36f008af_1795373303_oauth_nkc_nb_cvt (`1e24cb591`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_36f008af_1795373303_oauth_nkc_nb_cvt (`fa71932fe`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_50cc5f34_1795440056_oauth_nkc_nb_cvt (`6d3810fba`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_50cc5f34_1795440056_oauth_nkc_nb_cvt (`d5e1bdaa2`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_88fea7cc_1795220039_oauth_nkc_nb_cvt (`b019357fe`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_963693f1_1796688119_oauth_nkc_nb_cvt (`7a760fd8d`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_a35d8a2d_1796701942_oauth_nkc_nb_cvt (`ca3ae1860`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_a35d8a2d_1796701942_oauth_nkc_nb_cvt (`d844e8e34`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_a703d08f_1796703302_oauth_nkc_nb_cvt (`08227b490`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_a703d08f_1796703302_oauth_nkc_nb_cvt (`8b3c435a3`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_cb26fdc6_1796696756_oauth_nkc_nb_cvt (`03e95f776`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_cb26fdc6_1796696756_oauth_nkc_nb_cvt (`7b041f3e7`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_d58bd48b_1796701499_oauth_nkc_nb_cvt (`e24c8a5df`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_d58bd48b_1796701499_oauth_nkc_nb_cvt (`1dee6c5d2`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_df604b89_1796701502_oauth_nkc_nb_cvt (`d1801d36c`)
- **CLAUDE_HEADLESS_OAUTH** : livraison de la tache job_df604b89_1796701502_oauth_nkc_nb_cvt (`cae10fe40`)
- **veille** : NR isolation de create_job contre pollution de la base de production (`f2c421b08`)
- **agy** : RED -- feat(bancs): banc evaluation detecteur UI NPU et audit licence OmniParser (`b36611b4c`)
- **CLAUDE_HEADLESS** : livraison de la tache job_4bc20acf_1796843296_oauth_nkc_nb_cvt (`f6899843e`)
- **CLAUDE_HEADLESS_OAUTH** : RED -- chore(CLAUDE_HEADLESS_OAUTH): livraison de la tache job_6ca16bb2_1796688097_oauth_nkc_nb_cvt (`977de1e93`)
- **services** : NokidoTaskExecutor LAFORGE_TASK_PARALLEL=5 (choix owner 10/12) (`077a1d7e3`)
- **nr** : subprocess texte avec errors=replace (gate firehose) (`7ff1c512f`)
- **deps** : re-figer le lock runtime sur l'env laforge_py314 (281 paquets) (`e279e94d7`)
- **lock** : role certification-suite et index torch cpu dans le lock py314 (`f9034d0b4`)
- **lock** : empreintes sha256 des deux locks (CI-LOCK-HASH-001) (`273c87046`)

### Autres
- integre(CLAUDE_HEADLESS): test(ci): lot tray_mrtr, tests alignes sur le repli tray du 03/12 (reconcilie 523b51de5, fichiers nommes seuls) (`c9b266428`)
- integre(CLAUDE_HEADLESS): test(ci): lot dispatch_cout, statique a42ad089e isole + LEXICAL_DEGRADE (reconcilie 01eba6d1d, fichiers nommes seuls) (`e0ca74c66`)
- integre(CLAUDE_HEADLESS): test(ci): lot publication, dist_publish sans appel au hub reel (reconcilie 69510d46c, fichiers nommes seuls) (`6786dcc35`)
- integre(CLAUDE_HEADLESS): test(ci): lot alertes_regulation, tests isoles de l'etat machine (sans test_alerte, corrige a part) (reconcilie 6ad76c2ef, fichiers nommes seuls) (`a2e38692d`)
- integre(CLAUDE_HEADLESS): docs(ci): matrice de conformite CI/CD (DORA, SRE, SLSA 1.2, 12-factor, contrat de preuve), lot convergence 1/2 (reconcilie 1007278ba, fichiers nommes seuls) (`6d5acd198`)
- integre(CLAUDE_HEADLESS): docs(ci): etude d'ecart du depot public (contribution, provenance SLSA 1.2, multiplateforme), lot convergence 2/2 (reconcilie 1ae2f1557, fichiers nommes seuls) (`29bbfae3f`)
- integre(CLAUDE_HEADLESS): fix(ci): P0-A le verdict TIMEOUT vient du delai mesure par le lanceur, jamais d'un texte imprime par un test (reconcilie 5c5d84490, fichiers nommes seuls) (`42916ff53`)
- integre(CLAUDE_HEADLESS): fix(ci): P0-C sans verrou de dependances la preuve n'est pas certifiante (liste blanche) (reconcilie 7b7726a1d, fichiers nommes seuls) (`3fff92ff8`)
- integre(CLAUDE_HEADLESS): test(ci): P0-D tout job pull_request_target reste sur (pas de checkout de PR, permissions, actions epinglees) (reconcilie 1ddd44e77, fichiers nommes seuls) (`48d15ba02`)
- integre(CLAUDE_HEADLESS): fix(ci): P0-B test absent jamais vert par test, skip execute, verdict recalcule par bloc, arbre exact (reconcilie 76bb8dfde, fichiers nommes seuls) (`aecbf29cf`)
- integre(CLAUDE_HEADLESS): docs(ci): matrice = registre SLSA v1.2 exigence par exigence, priorites corrigees (L2 hebergee) (reconcilie 7e3eca717, fichiers nommes seuls) (`eea01ec48`)
- integre(CLAUDE_HEADLESS): docs(ci): matrice, contrat cible 8 domaines, etat reel, NR positif et negatif, correspondance (reconcilie 6d97369c3, fichiers nommes seuls) (`f0311b54e`)
- integre(CLAUDE_HEADLESS): fix(ci): P0-A3 sous pytest jamais le vrai repertoire de preuve (conftest force, ecrivain refuse) (reconcilie 098baf59d, fichiers nommes seuls) (`8ee8a8fc8`)
- integre(CLAUDE_HEADLESS): docs(ci): matrice en referentiel d'exigences RFC 2119, Build L3 et profil L4-ready (reconcilie 7286a2dc6, fichiers nommes seuls) (`9fb6f58c1`)
- integre(CLAUDE_HEADLESS): docs(ci): matrice, referentiel croise R8 (3 qualifications, 6 domaines, 26 citations NIST verifiees) (reconcilie 414ad018a, fichiers nommes seuls) (`dd042bfe0`)
- integre(CLAUDE_HEADLESS): docs(ci): matrice, exigences in-toto et TUF, auto-evaluation OpenSSF Passing et OSPS Baseline (reconcilie cc1337b6b, fichiers nommes seuls) (`659216959`)
- integre(CLAUDE_HEADLESS): docs(ci): audit OpenSSF Passing, 67 criteres, repo_interim UNMET, 53 UNKNOWN faute de lecture publique (reconcilie acf10967f, fichiers nommes seuls) (`2a18ed29e`)
- integre(CLAUDE_HEADLESS): docs: audit de maturite documentaire (partiel, limites declarees, echantillon par organe a faire) (reconcilie 9e0b0383d, fichiers nommes seuls) (`72beaf12a`)
- integre(CLAUDE_HEADLESS): docs(ci): audit Passing sur copie publique, 24 MET / 1 UNMET / 42 UNKNOWN, ecarts exacts §5 (reconcilie 8fc738563, fichiers nommes seuls) (`17b98f499`)
- integre(CLAUDE_HEADLESS): docs(ci): audit Passing lot 3, 37 MET / 3 UNMET / 26 UNKNOWN / 1 N/A, crypto et releases relus (reconcilie ebfab2087, fichiers nommes seuls) (`720c3e163`)
- integre(CLAUDE_HEADLESS): docs: audit documentaire lot 2, docsets et coffre Obsidian mesures, plan reordonne (reconcilie d279d64b4, fichiers nommes seuls) (`40705734c`)
- integre(OPENCODE_GPTOSS): docs(ci): brouillons des notes de 7 releases v0.20.10 a v0.21.0 (REL-NOTES-001), relus (reconcilie 3e22aec2e, fichiers nommes seuls) (`030ff6cb1`)
- integre(CLAUDE_HEADLESS): feat(task): reaffectation explicite, liee et chainee (DELEG-REAFF-001/003/004) (reconcilie 925541cb9, fichiers nommes seuls) (`73c9b966f`)
- integre(CLAUDE_HEADLESS): fix(pair): deliberation sur grand modele (non latent), capsule sans chemin prive, client vide refuse, repondu trace (reconcilie f88c6c56b, fichiers nommes seuls) (`dae67c7a0`)
- integre(CLAUDE_HEADLESS): feat(R11): tache remplacee (superseded) ne livre pas -- executeur et merge gate refusent (DELEG-REAFF-002) (reconcilie ebd10e8c1, fichiers nommes seuls) (`16a87d8e2`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 5e018deb0, fichiers nommes seuls) (`7933850c3`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 855196609, fichiers nommes seuls) (`1443c97ce`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 125399ae0, fichiers nommes seuls) (`4c01fce69`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 764a2e29f, fichiers nommes seuls) (`c24ddf405`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 6e3641046, fichiers nommes seuls) (`36c92d7eb`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie df28ef6f9, fichiers nommes seuls) (`92fafd2fa`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 2b6f38dd9, fichiers nommes seuls) (`8b920cdca`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 791069909, fichiers nommes seuls) (`7385f8a5e`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie df096ec3c, fichiers nommes seuls) (`b5be53e48`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 20d863ebb, fichiers nommes seuls) (`3f59686cf`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie a545c12ac, fichiers nommes seuls) (`be13a7708`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 678c0065b, fichiers nommes seuls) (`c818c7e8c`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 1fb10e1eb, fichiers nommes seuls) (`30f0c4a99`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 36080f945, fichiers nommes seuls) (`9e069a313`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 16fa0f54f, fichiers nommes seuls) (`5525eb747`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie c58cea058, fichiers nommes seuls) (`c6efa483c`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie cabadbee2, fichiers nommes seuls) (`adb8c0488`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 68ff9eaf2, fichiers nommes seuls) (`c918cc3e0`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie c9b26901e, fichiers nommes seuls) (`fba64fbeb`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie ef7ba64d5, fichiers nommes seuls) (`9ea92b357`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 5c9975f90, fichiers nommes seuls) (`8ddfaa908`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 896a84c5f, fichiers nommes seuls) (`f11ee2899`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie d3fc8c659, fichiers nommes seuls) (`7488abd81`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie b0afcfe20, fichiers nommes seuls) (`97b94b53c`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 716a7fa59, fichiers nommes seuls) (`0d08a1472`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 7899453fc, fichiers nommes seuls) (`a9cf4e6cf`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie df2311e1e, fichiers nommes seuls) (`7828aa720`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie cbcd3a238, fichiers nommes seuls) (`1ab950cbc`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie a705b1832, fichiers nommes seuls) (`58a295105`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 4d10c9b9c, fichiers nommes seuls) (`3b248bb3f`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 7ede349d8, fichiers nommes seuls) (`1c49a0d2d`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 7d05048b8, fichiers nommes seuls) (`043fce9b8`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 7f142eb8f, fichiers nommes seuls) (`dbb746d47`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 666f152b5, fichiers nommes seuls) (`387d932c6`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie cfed6b9d6, fichiers nommes seuls) (`358fbc5de`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie c20799e08, fichiers nommes seuls) (`cd24ad383`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie cca191fa6, fichiers nommes seuls) (`44ab39a0f`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 4f861d2d2, fichiers nommes seuls) (`957d84cba`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie 95f170403, fichiers nommes seuls) (`5e951499f`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): livraison (reconcilie bb1b69c64, fichiers nommes seuls) (`29883f964`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): fix(ci): rouges rejeu 10/12 -- basetemp de bloc reconnu par le juge de preuve + 3 NR a jour (reconcilie b4c6ed1ae82f9c4c0b963af1e84a527db6036ed2, fichiers nommes seuls) (`631e57d04`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): fix(tests): rouges rejeu 10/12 lot A -- organe declare, demarrage isole, cartouches, schemas MCP (reconcilie 5248499b8, fichiers nommes seuls) (`ce251b23b`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): fix(tests): rouges rejeu 10/12 lot L2 -- racine des donnees (equivalente sur clone), plafonds mesures, socle suite pure (reconcilie 8af7faf79, fichiers nommes seuls) (`cdd32c3be`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): fix(tests): rouges rejeu 10/12 lot L3 partiel -- verdict du juge, jeton de garde (reconcilie 8067aa783, fichiers nommes seuls) (`6e2c5d71d`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): docs adr rattrapage ADR 004 a 029 et DECISIONS lot 7d9397a1 sans la 023 (reconcilie 1484b6922, fichiers nommes seuls) (`72e8113b9`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): docs index et llms-full regeneres depuis l arbre suivi (reconcilie f128f6f7b, fichiers nommes seuls) (`0eae94466`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): feat ci reference raccordee au preflight env lock et preuves partagees P0-1 (reconcilie afc77e187, fichiers nommes seuls) (`0cfb6cbe6`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): docs ci contrat des locks et env de certification P0-2 (reconcilie cd9ed8f4c, fichiers nommes seuls) (`27204783f`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE C2 env-lock certifie par le lock runtime py314 et roles des locks (reconcilie 05f1c88b9, fichiers nommes seuls) (`eeea1440c`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE C1 trace advisor et cache par tache et invite de consultation stable (reconcilie 58e12928c, fichiers nommes seuls) (`d309a3bfc`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE C3 empreintes sha256 des locks et require-hashes en mode certifiant (reconcilie 7697c17f5, fichiers nommes seuls) (`8e5527709`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE contrat de provenance continue document seul (reconcilie 50e503b9e, fichiers nommes seuls) (`928892388`)
- integre(OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o): INTEGRE P0-3a env certifiant construit preflight mesure couverture des NR hors matrice (reconcilie a0126fa7a, fichiers nommes seuls) (`d0b0e830c`)


<!-- changelog: 5b3edac0a..296946277 -->
## 2026-12-08 — alpha `5b3edac0a..296946277` (7 commits)

### Nouveautés
- **veille-versions** : flux releases MCP/A2A/ACP pour confronter versions servies et publiees (`f82df0471`)
- **doc-organes** : chaque ligne d'organe documentee + versions publiees mesurees (`a11b3d505`)

### Corrections
- **doc-organes** : une passe partagee, prechauffage, perime servi -- plus de lignes figees au chargement a froid (`105b4ce46`)
- **wiki-modules** : premiere phrase sans banniere, en-tete CONTRAINTE ni mojibake (`61a2741d9`)

### Documentation
- **wiki** : 20-Modules-Reference regeneree (extracteur durci : 1817/2623 documentes) (`057dcbb06`)
- **hub** : docstring de tete lisible (mojibake irreparable, definition reelle) (`bd66569be`)
- **readme** : logos reels sur les pastilles (slugs Simple Icons prouves par rendu shields.io) (`296946277`)

<!-- changelog: 1bc23dd5e..a9c836ef8 -->
## 2026-12-08 — alpha `1bc23dd5e..a9c836ef8` (2 commits)

### Nouveautés
- **doc-organes** : exposition par perimetre RBAC et protocoles MCP/A2A/ACP/M2M (`a9c836ef8`)

### Corrections
- **securite,doc** : failles du partage fail-closed + doc par organe vivante (`02c696e5c`)

<!-- changelog: 11ff2f7fa..1bc23dd5e -->
## 2026-12-08 — rattrapage 11ff2f7fa..1bc23dd5e (3431 commits, branche alpha)

Le journal n'était plus alimenté depuis 11ff2f7fa. Résumé par rubrique (décision owner 08/12) ; le détail commit par
commit se lit par `git log 11ff2f7fa..1bc23dd5e`. À partir d'ici, une section par push.

- **Corrections** : 1380 commits — portées les plus touchées : veille (133), executeur (63), executor (58), docker (34), ci (30), tests (26), securite (26), agy (25)
- **Maintenance** : 854 commits — portées les plus touchées : CLAUDE_HEADLESS (145), CLAUDE_HEADLESS_OAUTH (143), agy (127), nr (82), ci (21), local (12), OPENCODE_DEFAUT2 (12), veille (12)
- **Nouveautés** : 631 commits — portées les plus touchées : veille (73), oauth (26), bancs (22), executor (18), rsi (17), hub (14), soif (14), moltbook (13)
- **Autres** : 297 commits — portées les plus touchées : client OAuth (identifiant masqué) (117), ANTIGRAVITY (57), sans portée (23), CLAUDE_HEADLESS_OAUTH (19), OPENCODE_GLM (13), OPENCODE_GPTOSS (8), OPENCODE_DEFAUT3 (6), MISTRAL (5)
- **Documentation** : 253 commits — portées les plus touchées : rapports (27), audit (23), veille (17), veilles (15), specs (13), enquete (13), nod (13), readme (9)
- **Performance** : 16 commits — portées les plus touchées : mcp (4), agy (2), introspect (1), acp (1), executeur-agy (1), executor (1), vibe (1), cli (1)

<!-- changelog: 6c1692ccc..11ff2f7fa -->
## 2026-10-26 — alpha `6c1692ccc..11ff2f7fa` (14 commits)

### Nouveautés
- **motivation** : taux de pertinence par organe producteur ; le bruit coupe son robinet (`3b0138227`)
- **rel** : la CI de reference (baseline) emet ses REL hors du worktree de preuve (`d810283fd`)
- **bfcl** : canari de 3 cas temoins, passe arretee sans mesure si le fournisseur est en panne (`416565d0c`)
- **humaneval** : canari de 3 cas temoins, comme BFCL (`6eac1a960`)
- **self_patcher** : contrat Fail-to-Pass sur les propositions REL (`01640ffed`)
- **identites** : EPISTEMIC au registre (ring 3), la soif depose ses enquetes de code (`76f6e607d`)
- **self_patcher** : seconde passe nourrie du verdict du juge (REL, 2 passes max) (`6a2cf78b3`)

### Corrections
- **bump_superrepo** : le commit ne porte que les gitlinks (pathspec) (`c7c08ed49`)
- **soif** : veto de sommeil borne pendant l'examen (`38bc08ec1`)
- **self_patcher** : un candidat AMELIORE compte ; le test F2P n'efface pas le perimetre (`29155f17a`)
- **regulation** : les NR n'ecrivent plus de veto vivant ; le refus RAM interdit l'appel direct (`b180bdb8e`)

### Maintenance
- **hygiene** : deux chemins d'erreur muets signales a chaque commit (`65d0cc2bd`)
- **admission** : tests hermetiques a la RAM reelle ; sous-processus borne sous la suite (`d3ac41625`)
- **introspect** : ne compter que les lectures du depot fouille (`11ff2f7fa`)

<!-- changelog: cf1e3b7c2..3e426a4a5 -->
## 2026-10-26 — alpha `cf1e3b7c2..3e426a4a5` (29 commits)

### Nouveautés
- **epistemic** : enquete de code armee (LAFORGE_EPISTEMIC_ENQUETE_CODE=1) (`912fec61d`)
- **motivation** : la decision de l'integrateur prime sur le verdict automatique (`0d393738b`)
- **motivation** : rattrapage integrateur_retro debranchable (NOKIDO_MOTIVATION_SANS_RETRO=1) (`556540f78`)
- **web** : repli gratuit Ollama Cloud quand SearXNG ne trouve rien (`d2b5dd12b`)
- **eval_fitness** : aucune proposition sur une non-mesure (perimee ou dominee par les pannes) (`1d73ff281`)
- **self_patcher** : rapports d'erreur localises (REL) depuis les tests rouges JUnit (`9868bb7d7`)
- **ci_local** : un echec confirme par le JUnit emet ses REL pour le self-patcher (`d8da40dae`)
- **autonomous_loops** : releve cognitif emis chaque jour (motif cognitive_emit) (`fb2763a0a`)
- **rel** : un echec d'assertion est localise par le symbole que cite pytest (`a5c5bf7ff`)
- **self_patcher** : le correctif est genere par un modele fort gratuit, le local en repli (`b3361f071`)

### Corrections
- **self_patcher** : une simulation --dry-run ne consomme plus les propositions (`9ae498fa9`)
- **blackboard** : blackboard_read_zone cible un fait par key, key_prefix et limit (`5f9e81cc5`)
- **self_patcher** : le patcher obtient enfin une reponse du modele, une panne ne consomme plus (`49783c43e`)
- **self_patcher** : un refus du hub rendu en texte ne consomme plus la proposition (`561fc5b19`)
- **self_patcher** : la provenance du jeton est dite au journal (jamais la valeur) (`1f5aedb22`)
- **self_patcher** : l'identite est dite par main(), pas a l'import (journal non configure) (`17550a81e`)
- **self_patcher** : la racine dans sys.path -- le demon trouve enfin nokido_agent (vu UNKNOWN sinon) (`fd5d8e81b`)
- **bfcl** : une erreur d'appel fournisseur est une llm_error, pas un no_parse ; raison par cas (`e3a30aa33`)
- **rotation** : l'historique git est lu en flux (sonde tuee a 7,9 Go de RSS le 26/10) (`79fd1e00f`)
- **eval_fitness** : regression et baseline sur les seules MESURES valides (`bf92e7585`)
- **bfcl** : modele Groq servi (llama-3.3-70b-versatile retire -> HTTP 404) (`ccb409a51`)
- **bfcl** : Groq reessaye sur 429 (backoff _retry_post) (`576250ce6`)
- **bfcl** : modele Cerebras = celui que sert le hub (llama3.1-70b retire -> 404) (`8d8febfcd`)
- **ci** : les 4 causes du rouge de la CI de reference e9fef5f1d (`83a553308`)
- **anatomie** : forge_rel_depuis_junit declare son organe (immunitaire) (`3e426a4a5`)

### Documentation
- **services** : identite du self-patcher -- essai runAs sans effet consigne (`0cf69a094`)

### Maintenance
- **motivation** : subprocess du NR decision en errors=replace (`182812d30`)
- **juge** : le cas d'evasion est hermetique (faux depot), ou que tourne pytest (`54326c142`)
- **juge** : subprocess rev-parse en errors=replace (`b9aadac66`)

<!-- changelog: 360f3e9d9..b4ba9ec14 -->
## 2026-10-25 — alpha `360f3e9d9..b4ba9ec14` (1 commit)

### Corrections
- **homeostat** : un reveil Docker seul ne bloque plus l'eviction (libere au lieu de freiner) (`b4ba9ec14`)

<!-- changelog: 25bad8ccb..9f35466e9 -->
## 2026-10-25 — alpha `25bad8ccb..9f35466e9` (5 commits)

### Corrections
- **executeur** : ecarter de la livraison tout ce que le gate transitoires refuse (`f85aed7b9`)
- **eviction** : au-dela de 90 % de RAM, cumuler les candidats Hamilton jusqu'au manque (`9f35466e9`)

### Documentation
- **homeostat** : rapport d'enquete -- constat AGY illisible, piste spawn_as_sandbox (aucun correctif) (`913c32426`)
- **gouvernance** : leviers d'isolation shell Codex/Copilot CLI/Cline (sources officielles) (`306b13a51`)

### Maintenance
- **ring** : plancher de ensure_service sur base temoin du kill-switch (5 rouges CI GitHub) (`007c7c085`)

<!-- changelog: 9ad5e9045..6d29e9a12 -->
## 2026-10-25 — alpha `9ad5e9045..6d29e9a12` (1 commit)

### Nouveautés
- **securite** : lanceur Codex au coffre seul (P0, schema hybride Vibe) (`6d29e9a12`)

<!-- changelog: 18c5ee967..fb48d275a -->
## 2026-10-25 — alpha `18c5ee967..fb48d275a` (5 commits)

### Nouveautés
- **epistemic** : la soif interne depose une enquete de code (observation par defaut) (`0d2bfe182`)
- **eval_fitness** : objectif d'amelioration -- proposition quand un banc est sous sa cible (`fc55d61ef`)
- **superviseur** : NokidoAutoEvolution declare a la demande (producteur reforme) (`9e0592274`)

### Corrections
- **auto_evolution** : plus aucun redemarrage, erreurs reelles dedoublonnees (reforme) (`5cb804db0`)

### Maintenance
- **epistemic** : interrupteurs lus par forge_drapeau_env.actif (cliquet duplication) (`fb48d275a`)

<!-- changelog: f9f6e2637..7f92f9627 -->
## 2026-10-25 — alpha `f9f6e2637..7f92f9627` (8 commits)

### Nouveautés
- **securite** : P0 mesure en profil jetable de l'en-tete MCP depuis une variable (`e9d44ba54`)

### Corrections
- **rotation** : inventorier aussi Nokido/.claude/settings.local.json (litteraux en clair) (`62d5eb63f`)

### Documentation
- **i18n** : 7 traductions du README alignees sur l'anglais (OPENCODE_GLM, job_1da9922b) (`3ec66a91a`)
- **securite** : etude P0 jetons clients au coffre seul, phase 1 (CLAUDE_HEADLESS job_1f6b83a6) (`26de391fc`)
- **securite** : P0 phase 2 documentaire -- mecanismes natifs en-tete depuis variable par client (`7e51d25ef`)
- **i18n** : lien mort du README francais vers le manifeste (../../MANIFESTO.md) (`e11079ee9`)

### Maintenance
- **index_advisor** : racines hors depot testees avec un depot explicite (rouge sur le runner GitHub) (`8bcbc1da3`)
- **securite** : la mesure P0 reutilise say() de forge_push_sovereign (cliquet duplication) (`7f92f9627`)

<!-- changelog: 12a05561c..fd4b1f37f -->
## 2026-10-25 — alpha `12a05561c..fd4b1f37f` (327 commits)

### Nouveautés
- **db_backup** : --chiffrer -- archive NKBK1 (zstd + AES-256-GCM par blocs, cle dediee NOKIDO_BACKUP_KEY), copie en clair effacee (`d3765bd29`)
- **merge_gate** : --verifier-livraison -- verdict nokido.delivery-verdict/1, enveloppe de oracle_gele (`7061b2db8`)
- **release** : la promotion reprend le pack candidat a arbre git identique (pack_reutilisable), relu par l'importeur du dist (`69bec828d`)
- **essaim** : census --essaim ecrit swarm_membres_vivants.json, forge_cli_swarm le lit (GREEN AGY cb3f1114f) (`6b7005ae8`)
- **release** : certification HERITEE par diff restreint (--herite-de / --certification-heritee-de) (`42148ccbd`)
- **pack** : cache de vecteurs du pack natif (--cache-pack : seuls les fragments neufs passent par bge-m3) (`89e863565`)
- **essaim** : candidats_frais nourrit l'essaim avec les verdicts --cible joignables de moins de 6 h (`1eca350fd`)
- **dist_promotion** : la repetition audite les manifestes livres (regle du tag) (`d4993bf82`)
- **roadmap** : chronologie en vagues et ordre logique deduit (`ad82ba6db`)
- **roadmap** : chemin critique herite, empreinte fichiers, fusions, Tarjan (`50b7702e2`)
- **pack_import** : --db, cible explicite ; base absente refusee (`a7a7619f9`)
- **roadmap** : item en cours jamais reattribue, remplace:, la carte prime sur une citation inverse (`04f529664`)
- **index_advisor** : chasse hors depot, index lus en entier, aucun site perdu (`5393a0857`)
- **acceptance** : la recette provisionne le chiffrement en CI avant tout refus (`e7888a61c`)
- **migrate_env_secret** : lit et retire aussi « Libelle: valeur » (`78b69523a`)
- **publish_multi** : wiki SourceForge publie par l'API Allura (`33bca9a9c`)
- **index_advisor** : --portee, racines hors depot et leurs etats en une ligne JSON (`4804154fa`)
- **intent_verifier** : --memoire --dist, regles de la memoire mesurees contre le corps distribue (`872be9980`)
- **services** : executeur NokidoTaskExecutorClaude (CLAUDE_HEADLESS) declare DESARME, arme sur GO owner apres worktree (`8105708b4`)
- **services** : arme NokidoTaskExecutorClaude sur GO owner (worktree cree) (`27fe58b26`)
- **lanceur** : nokido_claude -- session Claude Code sur la cle API du workspace Nokido (credits promo hors Claude Code /login), refus sans cle (`cd72b6082`)
- **nokido_claude** : cache 1 h et compaction a 200k sur cle API (`28d3c10fc`)
- **contexte** : P0 instrument de ventilation du contexte par source (`0eab5d802`)
- **hooks** : P1a un rappel de hook identique n'est pas reinjecte (forge_hook_rappel) (`99c46690a`)
- **contexte** : P0 compte les chaines d'outils sans texte (code mode) (`fb8efe6fe`)
- **run** : P1 levier 2 -- sortie de run bornee a l'entree pour les agents LLM (`5b657d2d6`)
- **regles** : mode --resserrer de forge_rules_deport_section (P1 levier 3) (`5cea4c6a5`)
- **executor** : une surface marquee indisponible expire apres un TTL (LAFORGE_SURFACE_INDISPO_TTL_S, 1800 s par defaut) (`113bcd06e`)
- **nokido_claude** : mode --boucle -- interactif sur les credits API via claude -p (`f7e3108b6`)
- **identite** : phase 1 -- inventaire mesure des identites par canal et provenance (`f0f3b330d`)
- **identites** : unifie les en-tetes MCP sur forge_mcp_json_sync (+provenance) (`3bd720eea`)
- **executeur** : claude -p en --bare (sans hooks ni contexte owner, MCP explicite) (`1a403e920`)
- **headless** : nokido_headless.py -- facade unique claude/agy/opencode/vibe (provenance validee, reutilise l'executeur) (`d069ee632`)
- **identites** : l'audit MCP journalise le transport SIGNALE (X-Transport) a cote du canal declare (`793833e84`)
- **identites** : le videur emet un evenement d'authentification structure par decision (`cab9f09fa`)
- **identites** : le headersHelper journalise l'entrypoint Claude (mesure avant identite par surface) (`913e00178`)
- **identites** : le hub transmet LaForge-Provenance au videur ; rotation de auth_events.jsonl (`6a8a2ca2c`)
- **identites** : 7 identites au registre pour les lecteurs maitre-seul (etape 3, aucun repli retire) (`e0ad971a8`)
- **identites** : lecteurs maitre-seul via forge_hub_client (jeton propre ou a bail, repli dit et sans nom) (`d933e64b4`)
- **chiffrement** : nokido-composants --installer-chiffrement (provisionnement opt-in hors CI) (`6861d1fe5`)
- **governed_edit** : un executeur ecrit dans SON worktree, jamais dans l'arbre partage (etape 2) (`3039e0526`)
- **chiffrement** : le refus --sans-chiffrement expire a 30 jours (date illisible = perime) (`85b315e6b`)
- **capability_gate** : le journal des refus porte la commande caviardee et est_sonde (mesure des faux refus) (`dfe23c5b7`)
- **reaffectation** : ordre hedoniste ARME sur la mesure de tasks.db (14 jours, panne fournisseur neutre) (`38ca0750a`)
- **ci_reference** : refus de partir sans audit pip FRAIS des manifestes livres (pre-controle du tag) (`67382c4b2`)
- **contexte** : mesure P1a des repetitions d'injections de hooks, en lecture seule (`b03dec2b2`)
- **governed_commit** : jouer les NR impactes avant le commit et refuser si rouge (methode A) (`5643c0864`)
- **ci_local** : le pre-controle reproduit le profil de la CI de reference des qu'un fichier d'infra est touche (methode B) (`1d70e55fa`)
- **snapshot** : plan de la phase 0 du raffinage (archive externe sur E:) en SIMULATION, --plan-phase0 (`e9032818e`)
- **savoir_census** : atlas des donnees, premiere livraison -- six statuts distincts par magasin (--atlas) (`9a03b9529`)
- **bench** : juge anti-triche du banc take-home Anthropic (pilote du cycle conseil, GO owner 24/10) (`693ed0c83`)
- **vibe** : cle Mistral HYBRIDE sans clair sur disque -- injection coffre au lancement + trousseau Windows (owner 24/10) (`82bcd63b4`)
- **garde** : budget d'etapes SQLite par requete sur embeddings.db dans le preambule run (`373f46451`)
- **matrice** : QUOTA_EPUISE avec echeance, voie gelee jamais notee 0.0 (`54fc79122`)
- **embed** : index partiel de travail du rattrapage, outil de creation de nuit (`7a7be0a15`)
- **catalogue** : ollama_cloud limite au palier FREE (7 modeles), geler_voie branche dans la matrice (`3e3ce9f0e`)
- **embed** : le rapport de creation compte le travail restant (index seul) (`4cdd0b257`)
- **executeur** : quota epuise ou delai -> repli OpenCode sur ollama_cloud FREE (`9ce8bddfc`)
- **statusline** : delegations en cours visibles en bas du terminal (`2aaba1055`)
- **chain_executor** : une seule veille wj_ en cours a la fois, satiete RAM sans eviction (`7b3942a3e`)
- **rag** : inventaire des docs ingerees par page, par plages d'index, doublons bornes (`ac669d992`)
- **routeur** : conseiller souverain -- cas d'usage conseil, Ollama Cloud free, escalade vers Claude en dernier (`6c5193f2f`)
- **executeur** : conseiller souverain aux points de controle des voies gratuites (OpenCode, Vibe) (`28f7b1814`)
- **retrieval_sweep** : mode --couverture des veilles de E: (mesure seule, source exacte par index) (`d2abe885f`)
- **executeur** : signaler LIVRAISON SANS NR et RED NON OBSERVE (observation, non bloquant) (`718f6698a`)
- **moelle** : phase B -- synthese par theme x surface, free tier puis relecture du conseiller (`bc4fd2fc5`)
- **regulation** : bareme RAM a 4 paliers, l'intention tient jusqu'a la detresse (`2b9e428e7`)

### Corrections
- **securite** : coupure du cache disque dspy RELUE et son echec DIT (MITIGATION_CACHE_DISQUE) (`5c5c2f328`)
- **skill_curator** : instance deja vivante -> code de sortie du contrat (75), plus 0 (`25f653f30`)
- **provider_watcher** : un catalogue qui repond = status transport (grade T), plus ok/A (`61bd00a46`)
- **release** : build_rag_pack cherche le candidat dans le dossier --pack-seul (DOSSIERS_PACK_CANDIDAT), copie puis relit (`a549aded6`)
- **release** : TestPyPI attend l'audit des dependances livrees (needs: [build, audit-deps]) (`3115857f5`)
- **census** : modeles non chat ecartes (asr/speech/audio/ocr), fournisseur sans candidat inscrit NON_SONDE avec ses decomptes (`2f30d482a`)
- **essaim** : porteurs du proxy par table declaree quand l'hote est illisible (PORTEURS_DECLARES, filtree sur le registre) (`0b548b37d`)
- **essaim** : un membre ecarte garde et imprime sa raison (erreur rendue ou exception) (`2fb96b9cb`)
- **post_commit** : STATS du README par MAX(rowid), plus deux balayages de 46 Go (`c982b7537`)
- **index_advisor** : une entree illisible est comptee, plus avalee (`5f63bf1fc`)
- **index_advisor** : ORDER BY rowid DESC LIMIT sans WHERE classe borne, plus balayage (`39ccb7ed5`)
- **index_advisor** : C: hors depot et temporaires parcourus, budget global dit (`866b62486`)
- **index_advisor** : budget aux disques de donnees d'abord ; ni doublons de casse ni bruit (`a45c8e41c`)
- **index_advisor** : le point final d'une phrase ne cree plus de racine distincte (`e64f2469d`)
- **index_advisor** : dossiers systeme de C: hors parcours, dits ECARTE (`950a82abe`)
- **dev_mode** : console non admin dite d'abord, jeton dit EXPIRE/ACTIF, sortie nommee (`3fa85a027`)
- **tray** : la route des commandes se decouvre depuis le corps distribue (`0d72726c1`)
- **roadmap** : [OUVERT]/[EN COURS]/[A FAIRE] jouables, [A DECIDER]/[PROPOSE a valider] = decision owner (`9bdfe5d41`)
- **roadmap** : arbre() compte l'etat OUVERT (regression de 9bdfe5d41) (`aa1ec98a7`)
- **bash_guard** : Monitor admet forge_job_watch_cli --delegations [--de AGENT], forme close (GO owner 22/10) (`b59f7b1fc`)
- **contexte** : NR subprocess avec errors=replace (gate firehose) (`8f69ab5f1`)
- **contexte** : hook a contenu chaine ventile par balise + resume par famille (`172ae64c4`)
- **ci** : NR du lanceur et de l'instrument P0 dans PURE_TESTS, sous-processus borne sous 30 s (`86c78d0cc`)
- **executor** : la voie AGY committe explicitement le travail livre (_committer_pour_agent), preservation en echec -- rouge CI test_agy_worktree_et_effet_nr (`b7ba35bde`)
- **intent_verifier** : agent_messages resolu par forge_db_path.m2m_path (interrupteur global) -- rouge CI test_m2m_hors_embeddings_nr (`656602f3d`)
- **executor** : le compteur de budget claude -p ecrit sous un nom de fichier .json explicite -- rouge CI test_pouls_canon_nr (faux pouls brut 26 > 25) (`aecaf8769`)
- **hooks** : forge_hook_rappel prend sa racine par forge_db_path.racine_donnees, s'ouvre sans racine (`9bdcdd32b`)
- **test** : cache tiktoken du depot principal pour le NR dspy lance depuis un worktree -- rouge CI 172ae64c4 (WinError 10013 hors ligne) (`2bd6aee1b`)
- **identite** : CLAUDE_HEADLESS authentifie au hub par headersHelper (forge_mcp_entetes) (`11c62f906`)
- **executeur** : un rapport qui PARLE de 401 n'est pas un echec d'authentification (`b291cea43`)
- **identites** : la synchro Claude Desktop conserve LAFORGE_AGENT=CLAUDE_DESKTOP (`371583543`)
- **identites** : une seule variable d'identite LAFORGE_AGENT (provision, connect, bridge) (`0689aec0c`)
- **cache** : compteurs de cache inconnus = None et transmis au journal (forge_agent_proxy) (`b6404f66d`)
- **headless** : opencode run --auto --format json (sinon bloque sur confirmation interactive) (`28624b809`)
- **executeur** : claude -p recoit ses propres reglages (Write autorise) sans toucher a SCRUB (`a01bbe2af`)
- **executeur** : une tache RESERVE A <agent> n'est jamais reaffectee (echec -> NEED_HUMAN_APPROVAL) (`3b66fd6a6`)
- **securite** : le repli du hub applique aussi la borne du jeton maitre (parite avec le videur) (`c5ecff294`)
- **securite** : un bearer a 3 parties hors format maison est refuse explicitement (plus de repli en bearer brut ; JWT standard = etape 4) (`35a8d6559`)
- **audit** : le transport signale survit a la troncature de mcp_audit (meta place tot) (`736e8ef76`)
- **audit** : le ring redevient lisible dans mcp_audit (transport apres ring, coupe 160) (`dde0f214e`)
- **task** : result sans task_id valide est refuse explicitement (plus de ok sans effet) (`3f07e00dd`)
- **executeur** : le juge n'attribue plus au delegue les commits d'alpha (rev-list --not alpha) (`5d5aee344`)
- **roadmap_keeper** : porte OWNER -- une decision deja prise n'attend plus l'owner, seul un geste explicite (`bef618f0e`)
- **juge** : lire pointer_ref et intent echappes du flux stream-json de CLAUDE_HEADLESS (`bef72ab24`)
- **pair** : limiteur du code d'appariement (POST /consentement) + journal d'acces C6 (`2faf55646`)
- **pair** : ring inconnu = refus sur TOUS les outils de la passerelle des pairs (liste blanche) (`f265bd067`)
- **ci_local** : declarer dans PURE_TESTS les 6 NR integres le 22/10 soir (cliquet suite pure rouge) (`0ffd90fdc`)
- **juge** : un artefact present dans le worktree de l'executeur n'est plus « declare absent » ; pointer_ref composite juge morceau par morceau (`2269346ba`)
- **lanceurs** : masquer le site utilisateur Python pour l'interprete de BASE miniforge seulement (etape 1) (`62cb1a9d9`)
- **videur** : un jeton partage prend le ring le moins privilegie, aucun en-tete ne le fait monter (CODEX) (`04b231cab`)
- **videur** : GREEN -- principal = identite prouvee par le jeton, en-tete X-Agent-Name journalise a part (principal_annonce) ; chemin muet de la boucle des jetons journalise (`b314096c0`)
- **ask** : GREEN -- texte provider vide = echec explicite nomme ; journaux cloud signes par l'acteur resolu (repris de 5c9d9158c, CODEX, sans la partie hub refusee) (`dd461ccf2`)
- **installeur** : resoudre_home -- --home > LAFORGE_OWNER_HOME > profil courant ; profil de service refuse (rc 2) (`363fae38b`)
- **installeur** : vibe_config -- VIBE_HOME/config.toml si posee, sinon ~/.vibe (`3a128c419`)
- **swarm** : repli DEFAULT_MEMBERS = groq, cerebras, mistral_free, openrouter_free (exclusion EXCLUS_PROXY du census) (`d5fc85f77`)
- **depot** : versionner tools/forge_effect_surface.py (M0 surface d'effets, immunitaire) (`6e0c9eb4d`)
- **guetteur** : filtre OTLP resserre aux lignes qui nomment l'exportateur (`c0e892b36`)
- **mesure** : _classer ignore les caracteres invisibles (Cf, Z*) avant de juger une reponse vide (`836ebb619`)
- **installeur** : profil AGY deny = command(*), write_file(*), edit_file(*) (`dbb525a9c`)
- **tests** : fausses _juger_livraison alignees sur la signature reelle (desc=) -- 19 NR rouges depuis 25f2c1d6e (`bf0f86739`)
- **tests** : NR act_as aligne sur la decision owner 24/10 (agent = identite prouvee) (`88fc43359`)
- **roadmap** : refus CLOS ne s'avale plus quand son journal echoue + NR subprocess errors=replace (`63b7aad13`)
- **roadmap** : un sha dont le commit porte son test vaut preuve de cloture (112 -> 34 CLOS sans preuve) (`33663c1be`)
- **cliquet** : le temporaire atomique d'un etat JSON n'est pas un pouls (26 -> 25 ecrivains bruts, plafond tenu) (`0dba0ecfc`)
- **securite** : depot des pairs -- secret refuse des le FRAGMENT, fragments porteurs purges apres refus (`8cddaaebf`)
- **tokenizer** : comptage Mistral EXACT (repli Tekken) + fournisseurs *_free routes vers leur famille (`45db26b6c`)
- **token_usage** : un fournisseur de palier gratuit (suffixe _free) est compte FREE, pas UNKNOWN_PRICING (`8910c8a05`)
- **sante** : gemma_up ne vaut plus etat de l'organe llama (fausse alarme permanente) (`846f73fa0`)
- **embed** : le rattrapage ne retraverse plus la base a chaque reboot (`6e2926f5d`)
- **llm-dashboard** : ollama_cloud et OLLAMA_API_KEY dans la table des fournisseurs (`aa558faca`)
- **rag** : rag_warmup_spawn defini dans forge_rag_warmup (import casse de forge_web_service) (`c0fbbd783`)
- **executeur** : verdict_effet ecrit et echec explicite sur RIEN_PRODUIT, toutes voies (`4a3601eef`)
- **tests** : fast_test_runner sous compte bac a sable -- interpreteur courant, cibles multiples (`b4c87bb93`)
- **executeur** : les fichiers transitoires ne font plus refuser le commit d'un agent (`734358cb5`)
- **tool_scope** : forge_deep_explore au noyau du scope (regression e9707fb40) (`282ed0d55`)
- **skill_curator** : pid recycle du pidfile ecarte (heure de creation) (`9cb44a5ad`)
- **executeur** : au demarrage, requalifie les taches running orphelines (vivacite prouvee) (`9886dc46c`)
- **executeur** : reaffectation a palier egal vers la file la plus courte, meme fichier = meme file (`daf0f0ffa`)
- **ci_local** : basetemp exclusif quand un autre ci_local vivant le tient (`da73957d8`)
- **veille** : refine garde les cibles donnees devant des articles mieux notes (`e56089b16`)
- **census** : liste blanche chat, etats 402/422/429/504 distincts, budget raisonnement 256, timeout nvidia (`86a929a50`)
- **router** : s'importe avec app/ seul -- palier Ollama Cloud pose la racine avant nokido_agent (`1c4a89470`)
- **executeur** : la delegation en vol pose un veto de sommeil (intention > regulation) (`2e63349f5`)
- **regulation** : le palier CALME s'emet a 0.05, il n'eteint plus l'hormone (`b79bb376e`)
- **rotation** : l'inventaire examine Copilot CLI et Cline VS Code (`2841829b0`)
- **executeur** : commit refuse par le depot = echec nomme ; reclamer rafraichit le bail (`0d2479317`)
- **dist** : l'audit pip-audit des manifestes a un cache inscriptible et dit pourquoi il echoue (`73aaaa3e2`)
- **dist** : empreinte de requirements.txt rescellee dans les 4 manifestes de plateforme (`e7c3ea9ff`)
- **hub** : contrat run (network/sandbox decrits dans leurs parametres) et audit dont le meta survit a la troncature (`1c8f86e2a`)
- **cliquets** : 4 cliquets de la CI 50221f9ca au vert sans les desserrer (`1021fb487`)
- **routeur** : le cache tiktoken verifie est trouve depuis un worktree (CI, executeurs) (`7991f0daa`)
- **anatomie** : 3 modules non classes declarent leur organe (gate census --check vert) (`303bbdfd3`)
- **ci** : gates secrets/golden/duplication verts -- self_patcher passe par le coffre, 3 exceptions motivees au socle (`47f90dc97`)
- **changelog** : une section non poussee de meme base est remplacee, jamais doublee (`9b46a3a55`)
- **mesure** : le compteur ad hoc compte les fichiers illisibles au lieu de les taire (`87f0cc210`)
- **lane** : un job mort (pid disparu) libere sa lane (`d685684d5`)
- **egress** : 2 faux positifs generic_secret qui bloquaient le push (valeur factice composee, nom de cle renomme) (`fd4b1f37f`)

### Performance
- **sante** : audit_tables_empty sonde 5 lignes au plus au lieu de COUNT(*) sur ~110 tables (P0 chasse, RED c0778919d) ; cliquet chemin chaud : exception update_readme_stats retiree (`bfc744b78`)
- **sante** : audit_messages estime les journaux par MAX(rowid) (_estimer_lignes, None si illisible) au lieu de COUNT(*) ; NR P0 3/3 vert, 42 verts (`47c8e32b7`)
- **proprioception** : plus de COUNT(*) massif (estimation bornee, inconnu jamais 0) (`9f5dc19c8`)
- **trace_viz** : diagnostics bornes (MAX(rowid) + fenetre des 20 000 dernieres lignes, illisible = None) (`60826f652`)
- **trace_viz** : list_traces / exec_list_traces bornes avant le GROUP BY ; LIKE event_log mesures, laisses (`549b178bd`)
- **rag** : cache dense par index couvrants, plus de relecture des 45 Go (levier 1) (`ce7132d03`)
- **autonomous_loops** : lectures massives bornees -- fenetre rowid sur agent_messages, INDEXED BY created_at (`b092826ec`)

### Sécurité
- **deps** : pypdf 6.21.2, GitPython 3.2.1, filelock 4.2.1, setuptools 84.1.0 (`50221f9ca`)

### Documentation
- **acceptance** : NON_TESTE macOS adosse a la mesure kern.hv_support=0 (sonde du 21/10) (`8db0b4ac6`)
- **skills** : lot 1 -- regles de la memoire de session versees au corps distribue (`010b3ec1b`)
- **enquete** : relance de NokidoSkillCurator du 20/10 08:13:06 -- wake circadien + pidfile perime (PID recycle) (`600d2ca8d`)
- **regles** : P1 levier 3 -- noyau resident RULES_SHARED.md allege de 28 %, rien de perdu (`a61edd93d`)
- **rules** : retirer le gabarit des 8 sections DEPOREES de RULES_SHARED.md (-2 460 octets par tour) (`26760479d`)
- **interoception** : contrat par identite et endpoint + contre-audit des pistes AGY (CODEX, 23/10) (`ff03995ff`)
- **biomimetique** : rapatrier les propositions AGY du 23/10, corrigees sur le contre-audit Codex (`5c294a868`)
- **agy** : libelles exacts -- ex-Gemini CLI (mort le 04/07) vs AGY ; source de capture tarie signalee (`f2c33db87`)
- **gouvernance** : leviers Codex/Copilot/Cline -- aucun shell bloque OBSERVE, cles Codex DECLAREES (source 3c73410ea) (`39c8a755e`)
- **identites** : identite des endpoints providers et methode de routage, passeport propose (source OPENCODE_GPTOSS b0020db71) (`c8e778b28`)
- **identites** : voies de jonction LLM et couverture de mesure ; trous : Ollama Cloud, LiteLLM, Cloudflare (source OPENCODE_GPTOSS 855e08f53) (`8b8a2df9f`)
- **identites** : inventaire provenance des surfaces -- CLI vu comme CLAUDE, transport lu du registre et non observe, AGY/IDE/GEMINI et Codex CLI/desktop confondus (source CLAUDE_HEADLESS 09d2010d0) ; gemini_cli != AGY (`ffae728ac`)
- **strategie** : point roadmaps (55,9 % -> 65 %), 5 fronts par causalite, gestionnaire + executants sur le modele llm-council (briques existantes), pistes externes a verifier (`39975e7e2`)
- **decisions** : decisions owner du 24/10 -- planificateur (item seul), sous-agents (essai Claude sur accord, gratuits des que possible), Mammouth (gel + repli) (`c7f42b0f2`)
- **regles** : sous-agents -- Claude seulement sur accord explicite owner, LLM gratuits des que possible (owner 24/10) (`6efc2153c`)
- **i18n** : RAM et disque des 7 traductions alignes sur la page anglaise mesuree (`cc1c02e10`)

### Maintenance
- **nr** : sortie du sous-processus dspy decodee avec errors=replace (gate firehose) (`5ef6b9d1c`)
- **nr** : RED -- SkillCurator face a une instance vivante doit rendre le code de sortie du contrat (75), pas 0 (`c58244c10`)
- **pure** : NR du code de sortie dedie du SkillCurator (`7e21eb50b`)
- **nr** : RED -- sauvegarde de embeddings.db en archive chiffree (AES-256-GCM par blocs, cle dediee NOKIDO_BACKUP_KEY), copie en clair effacee (`3322ae175`)
- **pure** : NR de l'archive chiffree des sauvegardes (`f00c553c2`)
- **nr** : RED -- verificateur de livraison (nokido.delivery-verdict/1), enveloppe de oracle_gele (`984b7080b`)
- **nr** : RED -- un ping de catalogue (forge_provider_watcher) ecrit status=transport, jamais ok (`a697c9d68`)
- **pure** : NR transport != capacite (provider_watcher) et verificateur de livraison (`4bfced670`)
- **nr** : RED -- essaim free tier CABLE : census --essaim ecrit swarm_membres_vivants.json, forge_cli_swarm le lit (`6951e06cf`)
- **nr** : RED -- la promotion reprend le pack candidat a arbre git identique (decision owner 21/10) (`601a131d4`)
- **nr** : RED -- build_rag_pack va chercher le candidat dans le dossier --pack-seul (chemin reel de la promotion) (`805d9ee4f`)
- **nr** : sorties de sous-processus decodees avec errors=replace (gate firehose, 5 NR) (`c482bb6be`)
- **nr** : RED -- TestPyPI inatteignable sans l'audit des dependances livrees (`71091c114`)
- **release** : 0.20.14 (`b98f97c89`)
- **nr** : RED -- certification heritee par diff restreint (version, CHANGELOG, workflows) d'un ancetre certifie (`b86c0c571`)
- **nr** : RED -- cache de vecteurs du pack natif (seuls les fragments neufs passent par bge-m3) (`bce1a466d`)
- **nr** : RED -- census : modeles non chat ecartes, fournisseur sans candidat DIT NON_SONDE (`273f4aecb`)
- **nr** : RED -- candidats_frais prend les verdicts --cible joignables horodates de moins de 6 h (`8ccfbb728`)
- **census** : silence volontaire sur une date de verdict illisible marque muet-ok (`a1d572bf6`)
- **nr** : RED -- porteurs de l'essaim trouves dans le VRAI registre du proxy (aucun provider n'expose son URL) (`eed0f93de`)
- **nr** : RED -- la repetition audite les manifestes livres avec la regle du tag (avant l'essai et la promotion) (`3ddc7e3a3`)
- **nr** : RED -- un membre KO de l'essaim garde et imprime sa raison (`d4e5eb792`)
- **nr** : RED -- chronologie et ordre logique deduit dans la resolution des roadmaps (`6d816bf6a`)
- **nr** : RED -- chemin critique herite, empreinte fichiers et fusions dans les vagues (`08a41dce5`)
- **nr** : RED -- un item en cours n'est jamais reattribue ; subsomption remplace: (`c9b1a9032`)
- **nr** : RED -- la carte des dependances prime sur une citation inverse (`94e3c518b`)
- **nr** : RED -- la recette provisionne le chiffrement en CI avant tout refus (`b0e9655e5`)
- **nr** : RED -- l'ecrivain STATS du README mesure de facon bornee et dit son echec (`387d5f4fd`)
- **nr** : RED -- le chasseur de lectures massives voit les autres disques, les index lus en entier et chaque site (`8fca0ff2f`)
- **nr** : RED -- l'importeur de pack accepte une cible --db explicite (`3cf230951`)
- **nr** : RED -- la migration .env -> coffre lit « Libelle: valeur » (`386b87327`)
- **nr** : RED -- publish_multi publie le wiki SourceForge par l'API Allura (`498ed5c0b`)
- **nr** : RED -- ORDER BY rowid DESC LIMIT sans WHERE est borne, pas un balayage (`26fb49823`)
- **nr** : RED -- le chasseur couvre C: hors depot et les dossiers temporaires (`0810faa85`)
- **nr** : RED -- forge_db_index_advisor --portee, parcours hors depot seul, sans SQL (`80593f885`)
- **nr** : RED -- le budget du parcours va aux disques de donnees ; ni doublons de casse ni bruit (`ef00ea658`)
- **nr** : RED -- un point final de phrase ne cree pas de racine distincte (`92b042c85`)
- **nr** : RED -- les dossiers systeme (C:/Windows, C:/Program Files) sortent du parcours (`24193e2b7`)
- **nr** : RED -- arm en console non admin nomme la vraie cause et l'etat du jeton (`64483bfa4`)
- **nr** : RED -- la route du tray se decouvre depuis le corps distribue (`737ba82c8`)
- **nr** : RED -- les regles de la memoire de session sont mesurees contre le corps distribue (`bcae4c544`)
- **nr** : RED -- l'arbre reconnait [OUVERT] et les marqueurs de decision owner (`6befc43a0`)
- **nr** : RED -- executeur CLAUDE_HEADLESS, claude -p sur credits API, refus sans cle = politique owner reversible (`0f5f1354b`)
- **nr** : RED -- suivi des delegations par Nokido (forge_job_watch_cli --delegations), visible de tout CLI (`7332e24ec`)
- **CLAUDE_HEADLESS** : livraison de la tache job_15240731_1792654034_claude_task_assi (`c0778919d`)
- **nr** : bornes pytest sur deux tests au chemin reel -- rouge CI cliquet test_sous_processus_borne_sous_la_suite_nr (19 > 18) (`1b51c5fe7`)
- **executeur** : marque muet-ok les lignes non JSON de _cout_claude (`14de8a722`)
- **executeur** : plafond journalier CLAUDE_HEADLESS 3 -> 6 $ (decision owner 22/10) (`fbe061b1a`)
- **executeur** : plafond CLAUDE_HEADLESS 6 $ par defaut du code (l'env services.toml n'est pas relu au restart) (`a0872490b`)
- **executeur** : plus de plafond de depenses CLAUDE_HEADLESS par defaut (decision owner 22/10) (`b15664fdc`)
- **videur** : tests perimes mis au contrat anti-spoof (8291bf257) -- jeton d'agent prouve, aucun ring monte (`0f87643ab`)
- **git** : ignorer .hypothesis/ et sandbox/hub_run_id (artefacts commites par les executeurs) (`b38ca051c`)
- **workflow** : submit -> ecrire_plan (submit deprecie) ; codemod des muets applicable par LOTS (`4cecac5c7`)
- **muets** : lot 1 du codemod (4 fichiers, 8 sites journalises en debug) (`26bcfb077`)
- **pair** : protection de la passerelle :8793 MESUREE en memoire (13 NR verts, C6 journal d'acces ABSENT en xfail strict) (`f6d60e9d3`)
- **videur** : RED -- le journal porte le principal PROUVE, l'en-tete X-Agent-Name a part (principal_annonce) (`8d3c7a329`)
- **ask** : RED -- texte provider vide = echec explicite ; l'acteur resolu atteint log_cloud_* et le moniteur de tokens (repris de 5c9d9158c, CODEX) (`2501d4914`)
- **installeur** : RED -- --govern gouverne le profil de l'owner, jamais celui d'un compte de service (`f2eeb2a49`)
- **installeur** : RED -- --govern gouverne VIBE_HOME/config.toml, la config que Vibe lit (`eef85fc04`)
- **swarm** : RED -- membres par defaut sans client mort ni abonnement owner (`1e44493c8`)
- **guetteur** : RED -- une vraie panne de connexion (hub :8766 eteint) garde son motif (`eccdd29d8`)
- **mesure** : RED -- une reponse faite seulement d'espaces Unicode invisibles est VIDE (`d97f1f37b`)
- **installeur** : RED -- le profil AGY refuse l'ecriture native (write_file, edit_file) (`c1b53ae99`)
- **executeur** : une cible de reaffectation en repos n'est jamais choisie ; toutes en repos -> la tache reste (`385bb1731`)
- **embed** : chemin muet legitime marque dans forge_index_travail_embed (`4ba4ec1fc`)
- **git** : ignorer nokido.lock, verrou transitoire qui bloquait les commits d'executant (`588f8416a`)
- **retrieval_sweep** : chemins muets de --couverture marques, limite des fichiers illisibles dite (`9a29e6eb0`)
- **sdk** : le SDK anthropic reste installe dans l'interpreteur (garde de regression) (`dd2d529fc`)
- **router** : NR import sans racine -- subprocess texte avec errors=replace (garde firehose) (`0e0510012`)
- **nr** : cliquet COUNT rag_chunks -- subprocess git en utf-8 errors=replace (`2c0b39b85`)
- **suite-pure** : les 15 NR du lot 24-25/10 entrent dans PURE_TESTS ; NR routeur borne (`9e6efc1f3`)
- **ring** : planchers de ring sur base temoin effective ; ILLISIBLE refuse sur le vrai chemin du kill-switch (`bf09a33c0`)
- **journal** : l'inventaire des handlers parse le hub une fois (worker xdist tue en CI d3090d24b) (`bf6623a3b`)

### Autres
- integre(?): livraison (reconcilie 74ca3bed5, fichiers nommes seuls) (`79798b34f`)
- integre(?): livraison (reconcilie fa4f1d817, fichiers nommes seuls) (`445342749`)
- integre(?): livraison (reconcilie 47a03401d, fichiers nommes seuls) (`e37d72e00`)
- integre(ANTIGRAVITY): reaffectation sur echec d'authentification, surface marquee indisponible (fef50f4d6) (`1d8382536`)
- integre(OPENCODE_GLM): temoin d'armement du traceur d'import (ce1aed949), attendus du test existant retablis exacts, fichiers parasites ecartes (`0363046fc`)
- integre(OPENCODE_GPTOSS): executeur CLAUDE_HEADLESS -- claude -p sur credits API (cle du coffre), refus sans cle = politique owner reversible (config/claude_headless.json), plafond 3 $/jour (eeee46bac) (`e994ec5e6`)
- integre(OPENCODE_GLM): suivi des delegations visible de tout CLI -- forge_job_watch_cli --delegations, transitions, gels (4a360888f) (`7c56a7d4d`)
- integre(OPENCODE_GPTOSS): le verdict d'une delegation se lit sur l'artefact -- LIVRE_NON_COMMITTE jamais FAILURE, travail copie avant synchro du worktree (8437081f2, NR verts) (`5e542937d`)
- integre(CLAUDE_HEADLESS): chemins d'erreur muets du suivi marques muet-ok (f9eef4d2e) -- 1er run claude -p sur credits API, 0,0072 $ (`e899535bd`)
- integre(WORKER_CODE): subprocess texte avec errors=replace dans le NR bash_guard (50f4a8d46, local, 3 verts) (`daf8c72e0`)
- integre(CLAUDE_HEADLESS): un double None du conftest leve bien ImportError (attribut du paquet retire) (a49303ff6, 23 verts) (`3951f4593`)
- config(executeurs): OPENCODE_NEMOTRON suspendu au registre -- modele Nvidia introuvable sur le compte, le repli lui envoyait encore des taches (`d43daad60`)
- Revert "integre(OPENCODE_GLM): temoin d'armement du traceur d'import (ce1aed949), attendus du test existant retablis exacts, fichiers parasites ecartes" (`31d3f7717`)
- integre(CLAUDE_HEADLESS): nuit du 23-24/10 -- paliers modele+effort, census etendu + bancs, identite principal/declared, colonnes tasks, mesure et allegement des schemas MCP, scope par role, retention des veilles, commit en deux temps, capture AGY, juge RIEN_PRODUIT, import robuste (`e9707fb40`)
- integre(CLAUDE_HEADLESS): capture AGY sur le schema REEL (USER_EXPLICIT->user, MODEL->assistant, SYSTEM->system ; thinking non ingere ; tokens portes) (`ffd42ef9a`)
- integre(CLAUDE_HEADLESS): scope de role desarme tant que le snapshot d'usage n'existe pas (regression e9707fb40) (`f405b7a72`)
- integre(CLAUDE_HEADLESS): indexeur AGY sans echec masque + roles normalises ; ring_enforcement verifie le refus RBAC reel (`02fd6798c`)
- integre(CLAUDE_HEADLESS): bancs du proxy limites aux fournisseurs gratuits verifies ; cout inconnu jamais affiche 0 (`3676d6e14`)
- integre(CLAUDE_HEADLESS): bancs -- sortie de sous-processus decodee sans exception, remplacement signale (`decdeda5f`)
- integre(CLAUDE_HEADLESS): juge -- tache TDD aux tests deja verts sur le commit RED = PARTIEL (RED_NON_OBSERVE) (`debd0a5c5`)
- integre(CLAUDE_HEADLESS): _identite_inbox reconnait les baux signes -- fin des bad_token des organes a bail (`f49c73518`)
- integre(CLAUDE_HEADLESS): bancs -- persistance au census, chemins depuis la racine, banc code durci (18 items), vibe nomme, cible local:ollama 7b (`e9442e497`)
- integre(CLAUDE_HEADLESS): installeur --govern (profils par CLI) + MCP 2026-07-28 lot 1 additif (`8c262cb97`)
- integre(CLAUDE_HEADLESS): census, reponse d'erreur du proxy = erreur hors denominateur (`e72474756`)
- integre(CLAUDE_HEADLESS): MCP 2026-07-28 lot 2 -- trace W3C + baggage, declared legacy depuis initialize (`40ac4d121`)
- integre(CLAUDE_HEADLESS): MCP lot 3 -- baggage decode URL, chemin muet journalise, NR separation declare/principal (`dc37c0c88`)
- integre(CLAUDE_HEADLESS): videur, agent = identite prouvee (decision owner 24/10) (`39db5579e`)
- integre(CLAUDE_HEADLESS): MCP 2026-07-28 lot 5 -- Mcp-Name Base64 decode+compare, Mcp-Param-*, data -32022, resultType tools/list, etat E-01..E-24 (`c2e13ea30`)
- integre(OPENCODE_GPTOSS): catalogue -- ollama_cloud mesure (OLLAMA_API_KEY), LiteLLM et Cloudflare hors perimetre motives (`ded0e380a`)
- integre(CLAUDE_HEADLESS): identites phase 2a -- transport signale journalise (request transmis a _log_network), pont sans sous-processus (ctypes) (`d77d2e070`)
- integre(CLAUDE_HEADLESS): juge -- livrable nomme prime sur « ne modifie aucun code » ; NON LIVRE par panne fournisseur reaffecte (`1bcbb5416`)
- integre(OPENCODE_GPTOSS): en-tete contexte_execution (compte, profil reel, reseau, coffre lisible, service) dans les rapports census et catalogue (`76de6c132`)
- integre(CLAUDE_HEADLESS): depot long securise des pairs -- fragments verifies, pointeur pairdoc, promotion owner en .md (source 08e4ce88a + d9bcc1944, 56 NR ; basetemp hors depot requis par le garde de promotion) (`16d0a1610`)
- integre(CLAUDE_HEADLESS): P0 -- primitive Mesure (statuts explicites, temoin, liste blanche) dans app/forge_mesure.py, gate ad hoc informatif (`b45d94c1f`)
- integre(OPENCODE_NEMOTRON): export OTLP coupe une fois si le collecteur (Jaeger optionnel, :4318) est absent ; le guetteur ignore ce bruit (`3fcb3c1c9`)
- integre(CLAUDE_HEADLESS): juge phase 2 -- contrat de livrable [LIVRABLE_CONTRAT] lu en priorite, 5 mutants negatifs rejetes (`25f2c1d6e`)
- integre(CLAUDE_HEADLESS): P0 phase A2 -- prequalifier (temoin obligatoire), exiger_tools, artefact_reference dans app/forge_mesure.py (`07219a2e7`)
- integre(CLAUDE_HEADLESS): essaim -- membres choisis par force OBSERVEE (census + matrice), UNKNOWN en dernier, repli si registre sans force (`4badf6557`)
- integre(CLAUDE_HEADLESS): veille -- la fin de chaine relache sa reclamation Docker (compteur, derniere = arret immediat) ; 0 resultat de recherche = completed_empty, rien d'ingere (`d29ec57f7`)
- integre(CLAUDE_HEADLESS): admission -- lecture fraiche prioritaire, re-mesure si divergence > 10 points, refus conservateur journalise ram_desaccord (`50cc6ec7c`)
- integre(CLAUDE_HEADLESS): executeur -- coupe-circuit OpenCode (2 pannes fournisseur en 30 min = repos, reaffectation hors famille), veille ACP 600 s pour L/raisonnement, M/L pas a OpenCode par defaut (`fc5592ab8`)
- integre(CLAUDE_HEADLESS): docker -- arret du moteur verifie (docker desktop stop puis wsl --terminate des seules distributions docker), crawl4ai sans relance (`6b7826fb9`)
- integre(CLAUDE_HEADLESS): resource_manager -- llama-server non justifies auto-regules (liste blanche des lanceurs Nokido, etranger jamais tue), runners ollama decharges (keep_alive=0) (`16fc78c07`)
- integre(CLAUDE_HEADLESS): quality gate CLOS cote moteur d'etat + contrat canonique lu + NR --plan isole (`e1896ff36`)
- integre(CLAUDE_HEADLESS): garde CLOS branchee sur l'ecrivain reel du tableau noir (observation) + safe.directory (`7754f30e8`)
- integre(CLAUDE_HEADLESS): stats README par mesure bornee entre marqueurs + juge take-home qui diagnostique (`610ba4adb`)
- integre(ANTIGRAVITY): arret Docker VERIFIE -- etat reel ARRETE / ENCORE_VIVANT / ILLISIBLE apres arret demande (`72fabe685`)
- integre(CLAUDE_HEADLESS): coupe-circuit OpenCode -- une boucle sans progres est une panne (cliquet + NR chemin reel) (`71411d858`)
- integre(CODEX,MISTRAL): cliquet liste blanche llama-server + inventaire source des leviers Codex/Copilot/Cline (`e053be44a`)
- integre(OPENCODE_GLM): census -- une unite dont TOUTES les reponses sont en erreur est INDISPONIBLE, jamais 0.0 (`6575ccd01`)
- integre(CLAUDE_HEADLESS): canal M2M roadmap_item (decision owner 24/10) + marqueur M2M:BEGIN retabli (cause des blocs dupliques) (`0370bea83`)
- integre(?): livraison (reconcilie 02a6edd98, fichiers nommes seuls) (`c22308913`)
- integre(?): livraison (reconcilie a88dee0a5, fichiers nommes seuls) (`42c2ecc4e`)
- integre(?): livraison (reconcilie 8c5f1ee16, fichiers nommes seuls) (`7c94849b9`)
- integre(CLAUDE_HEADLESS): sante -- COUNT agent_messages borne a une fenetre de rowid (job_b33fd7c4) (`1c50935ef`)
- integre(CLAUDE_HEADLESS): soin cible -- la coagulation ne lance que le remede de la lesion (job_b16ca4de) (`29b0ecb09`)
- integre(?): livraison (reconcilie 18513f7d8, fichiers nommes seuls) (`cf1cdeefb`)
- integre(CLAUDE_HEADLESS): capture AGY verifiee chaque jour sur l'artefact (job_08cedec9) (`1891f9a3d`)
- integre(CLAUDE_HEADLESS): epistemic_recompute incremental sur rowid, borne, plan fige (job_023a883e) (`27c26c126`)
- integre(?): livraison (reconcilie 1946b6b6a, fichiers nommes seuls) (`584ec4354`)
- integre(?): livraison (reconcilie 9d2f8b481, fichiers nommes seuls) (`dd6cf6e09`)
- integre(?): livraison (reconcilie 7b5efbf89, fichiers nommes seuls) (`3bb14f00d`)
- integre(CLAUDE_HEADLESS): balayages periodiques bornes + chemin complet du gate qualite (job_9c12452d, job_79896f13) (`d40d088a2`)
- integre(?): livraison (reconcilie 9a482f899, fichiers nommes seuls) (`d4f28904c`)
- integre(?): livraison (reconcilie b9eee6d1a, fichiers nommes seuls) (`e01ebf584`)
- integre(?): livraison (reconcilie 83001a221, fichiers nommes seuls) (`c747975d1`)


<!-- changelog: 4a259ea58..b98f97c89 -->
## 2026-10-21 — alpha `4a259ea58..b98f97c89` (27 commits)

### Nouveautés
- **db_backup** : --chiffrer -- archive NKBK1 (zstd + AES-256-GCM par blocs, cle dediee NOKIDO_BACKUP_KEY), copie en clair effacee (`d3765bd29`)
- **merge_gate** : --verifier-livraison -- verdict nokido.delivery-verdict/1, enveloppe de oracle_gele (`7061b2db8`)
- **release** : la promotion reprend le pack candidat a arbre git identique (pack_reutilisable), relu par l'importeur du dist (`69bec828d`)
- **essaim** : census --essaim ecrit swarm_membres_vivants.json, forge_cli_swarm le lit (GREEN AGY cb3f1114f) (`6b7005ae8`)

### Corrections
- **securite** : coupure du cache disque dspy RELUE et son echec DIT (MITIGATION_CACHE_DISQUE) (`5c5c2f328`)
- **skill_curator** : instance deja vivante -> code de sortie du contrat (75), plus 0 (`25f653f30`)
- **provider_watcher** : un catalogue qui repond = status transport (grade T), plus ok/A (`61bd00a46`)
- **release** : build_rag_pack cherche le candidat dans le dossier --pack-seul (DOSSIERS_PACK_CANDIDAT), copie puis relit (`a549aded6`)
- **release** : TestPyPI attend l'audit des dependances livrees (needs: [build, audit-deps]) (`3115857f5`)

### Documentation
- **acceptance** : NON_TESTE macOS adosse a la mesure kern.hv_support=0 (sonde du 21/10) (`8db0b4ac6`)

### Maintenance
- **nr** : sortie du sous-processus dspy decodee avec errors=replace (gate firehose) (`5ef6b9d1c`)
- **nr** : RED -- SkillCurator face a une instance vivante doit rendre le code de sortie du contrat (75), pas 0 (`c58244c10`)
- **pure** : NR du code de sortie dedie du SkillCurator (`7e21eb50b`)
- **nr** : RED -- sauvegarde de embeddings.db en archive chiffree (AES-256-GCM par blocs, cle dediee NOKIDO_BACKUP_KEY), copie en clair effacee (`3322ae175`)
- **pure** : NR de l'archive chiffree des sauvegardes (`f00c553c2`)
- **nr** : RED -- verificateur de livraison (nokido.delivery-verdict/1), enveloppe de oracle_gele (`984b7080b`)
- **nr** : RED -- un ping de catalogue (forge_provider_watcher) ecrit status=transport, jamais ok (`a697c9d68`)
- **pure** : NR transport != capacite (provider_watcher) et verificateur de livraison (`4bfced670`)
- **nr** : RED -- essaim free tier CABLE : census --essaim ecrit swarm_membres_vivants.json, forge_cli_swarm le lit (`6951e06cf`)
- **nr** : RED -- la promotion reprend le pack candidat a arbre git identique (decision owner 21/10) (`601a131d4`)
- **nr** : RED -- build_rag_pack va chercher le candidat dans le dossier --pack-seul (chemin reel de la promotion) (`805d9ee4f`)
- **nr** : sorties de sous-processus decodees avec errors=replace (gate firehose, 5 NR) (`c482bb6be`)
- **nr** : RED -- TestPyPI inatteignable sans l'audit des dependances livrees (`71091c114`)
- **release** : 0.20.14 (`b98f97c89`)

### Autres
- integre(?): livraison (reconcilie 74ca3bed5, fichiers nommes seuls) (`79798b34f`)
- integre(?): livraison (reconcilie fa4f1d817, fichiers nommes seuls) (`445342749`)
- integre(?): livraison (reconcilie 47a03401d, fichiers nommes seuls) (`e37d72e00`)

<!-- changelog: 4c2ae4a5e..301807ecf -->
## 2026-10-21 — alpha `4c2ae4a5e..301807ecf` (3 commits)

### Corrections
- **db_backup** : le controle FTS s'annonce avant de commencer et dit sa duree (`708754427`)
- **securite** : aiohttp 3.14.4 pillow 13.0.0 certifi 2026.10.19 claude-agent-sdk 0.2.121 ; tokenizers 0.22.2 (`301807ecf`)

### Maintenance
- **db_backup** : RED -- le controle FTS est annonce avant de commencer et sa duree dite (`78453a6f6`)

<!-- changelog: 9e516a617..3548d87fb -->
## 2026-10-21 — alpha `9e516a617..3548d87fb` (5 commits)

### Corrections
- **acceptance** : le modele ollama se tire par l'API HTTP /api/pull (Windows) (`3548d87fb`)

### Maintenance
- **sonde** : pourquoi docker exec ollama est inoperant sur windows-latest (WSL2, DOCKER_HOST tcp) (`69ae05058`)
- **sonde** : ollama Windows -- WSL garde vivant comme la recette, et qui tient le port 11434 (`484d8779e`)
- **sonde** : ollama Windows -- chaque resultat aussi dans le journal (Tee-Object) (`080d55576`)
- **acceptance** : RED -- le modele ollama se tire par l'API HTTP /api/pull (`03e97d7f1`)

<!-- changelog: fb3f47188..c56bc163e -->
## 2026-10-21 — alpha `fb3f47188..c56bc163e` (4 commits)

### Corrections
- **conftest** : un double de sys.modules pose aussi l'attribut du paquet parent (`e104b0a1d`)
- **acceptance** : un 404 ollama rend le pull, ollama list et api/tags (3 observateurs) (`c56bc163e`)

### Maintenance
- **conftest** : RED -- un double de sys.modules tient contre l'attribut du paquet (`2016a8697`)
- **acceptance** : RED -- un 404 apres un pull reussi rend la sortie du pull et ollama list (`5bf22a26a`)

<!-- changelog: 5fb8861f1..2be55bd95 -->
## 2026-10-20 — alpha `5fb8861f1..2be55bd95` (10 commits)

### Corrections
- **vibe** : codestral selectionnable et actif dans l'interactif (Medium en 429) (`883cdb5c0`)
- **bail** : chaque decision de bail laisse une ligne au journal du hub (`f73c915c2`)
- **vibe** : codestral sans raisonnement dans l'interactif (400 code 3051) (`5d406771f`)
- **acceptance** : ollama dit la cause de son echec ; runner macOS sans Docker NON_TESTE (`2082761c3`)
- **test** : doubles du pack poses aussi sur le paquet (rouge dependant de l'ordre) (`6806abc6f`)
- **hook** : le hook Stop lit la fin de la transcription, jamais le fichier entier (`2be55bd95`)

### Documentation
- **supervisor** : enquete faux crash du SkillCurator (livraison AGY 4701b0fb5) (`023d3796e`)

### Maintenance
- **bail** : RED -- chaque decision de bail est journalisee au hub (`6e7a4eeb1`)
- **acceptance** : RED -- ollama dit la cause de son echec ; runner macOS sans Docker NON_TESTE (`7f8195a35`)
- **sonde** : Docker sur le runner macOS mesure (colima), pas declare absent (`a0d817b12`)

<!-- changelog: d8e8b7b0c..1f800ffb4 -->
## 2026-10-20 — alpha `d8e8b7b0c..1f800ffb4` (2 commits)

### Nouveautés
- **release** : outil de promotion du dist versionne (dist_promotion) (`61418f3b7`)

### Maintenance
- **release** : 0.20.13 (`1f800ffb4`)

<!-- changelog: fb9d1b5fb..1ab99bcfd -->
## 2026-10-20 — alpha `fb9d1b5fb..1ab99bcfd` (82 commits)

### Nouveautés
- **pack** : inventaire par famille de source avant le pack par licence (`500cbdf91`)
- **pack** : Knowledge Pack par source et par licence (export et manifeste) (`1f3397388`)
- **pack** : drapeau --sources et mesure sans ecriture de l export par source (`4f43198ea`)
- **rfc** : l audit RFC couvre les 26 normes citees par le code (`06d8a9d3d`)
- **ingest** : manuel OpenStax ingere en prive, cite au chapitre et a la section (`e722cfd04`)
- **ingest** : OpenStax a un commit epingle, citation selon la licence de la collection (`d5f5165d3`)
- **docker** : la reclamation crawl4ai se relache (GREEN OPENCODE_GLM) (`bafe91f4f`)
- **pack** : la famille d une source github est son depot (GREEN MISTRAL) (`a78a98463`)
- **pack** : un pack par source lit le domaine de son composant (GREEN MISTRAL corrige) (`7cf360886`)
- **dist** : macOS arm64 et x64 plateformes de la distribution publique (GREEN MISTRAL) (`f33edd4b9`)
- **pack** : declare les packs RFC (IETF TLP 5.0) et physiologie OpenStax (CC BY 4.0) (`56f7a1366`)
- **essaim** : census de l essaim cloud - membres prouves vivants et repli dit (GREEN GLM repris) (`5a18e254b`)
- **pack** : importe les packs par source en flux (GREEN OPENCODE_GPTOSS) (`7e2567749`)
- **base** : controle FTS5 de rag_fts sur une copie de forge_db_backup (`085ee4517`)
- **release** : la release construit et verifie chaque pack par source (GREEN GPTOSS corrige) (`68b46e182`)
- **rag** : desactive les chunks des fichiers de Nokido disparus (a blanc par defaut) (`1ab99bcfd`)

### Corrections
- **coagulation** : inhibiteur et periode refractaire -- un signal du soin ne relance plus le soin (fin de la CIVD) (`8a36b37ae`)
- **dist** : la recette mesure Docker Engine dans WSL2 sous Windows (`2a26f90c8`)
- **dist** : l etape imports ne declare plus 9 services bloques par pywin32 (`6affc306f`)
- **dist** : la relecture des .pth dit un site utilisateur illisible (`50edd3ebb`)
- **hook** : la consigne de langue francaise part a chaque tour en derniere ligne (`b0c36b5f3`)
- **pack** : Redis retire (CC BY-NC-SA) et 8 docsets du lot 2 declares (`d749b4f2d`)
- **rfc** : l audit RFC insere la racine du depot et se lance seul (`ad6ced1f4`)
- **executeur** : le juge dit RIEN PRODUIT et refuse une delegation sans effet (`5b38ba65b`)
- **docker** : l arret gouverne attend l effet et ne reussit que sur un moteur eteint (`aca4286ed`)
- **deport** : la selection des fragments a vectoriser passe par l index partiel (`bbd1e17d3`)
- **executeur** : juge lit la transcription Vibe caviardee et refuse un py qui ne compile pas (`7adf9403e`)
- **executeur** : RIEN PRODUIT compte comme marque de livraison vide (`95fc1aacd`)
- **executeur** : Vibe codestral durci - search_replace impose et 60 tours (`ae90abf6f`)
- **executeur** : sans commit produit un pointeur de commit n est pas livre (GREEN MISTRAL) (`4f704e9b9`)
- **nr** : sources fantomes mesurees sur le code de Nokido par l index et non par un LIKE (`2b98a2fb9`)
- **executeur** : un commit refuse par le scorecard est un echec nomme (`cfafbee8d`)
- **memoire** : consolidateur a garde cible et sans cycle au reveil (GREEN GPTOSS) (`f67790ce8`)
- **base** : la sauvegarde va sur E: par defaut et jamais dans le depot (GREEN MISTRAL corrige) (`b9850e9c3`)
- **securite** : la coupure reseau du compte offline est reposee a chaque demarrage (GREEN GPTOSS) (`7e63b558a`)

### Documentation
- **nr** : corrige le diagnostic de job_aa2229e3 dans le NR rien produit (`71ce6b869`)

### Maintenance
- **sonde** : windows-latest peut-il faire tourner WSL2 et des conteneurs Docker Linux ? (mesure avant integration) (`8e91f48d3`)
- **sonde** : etape Docker dans WSL2 sans guillemetage pwsh vers bash (1re passe : dockerd jamais lance) (`706370f54`)
- **coagulation** : RED inhibiteur et periode refractaire -- fin de la CIVD (soin relance par ses propres signaux) (`3fe6b5fb3`)
- **sonde** : dockerd au premier plan d'un wsl -e tenu par Start-Process (passe 2 : jamais lance) (`c3fd7ef6d`)
- **cliquet** : COUNT(*) FROM rag_chunks executes ne grandit pas -- zero dans remediation et coagulation (`0f5cf9a39`)
- **sonde** : docker deja servi par systemd dans WSL2 -- mesure dans WSL puis pont TCP vers Windows (`d3bac2c42`)
- **nr** : RED Docker mesure par WSL2 sous Windows dans la recette (`c9275e52a`)
- **nr** : RED gardes de plateforme et .pth dans l etape imports de la recette (`d364c2585`)
- **nr** : RED chiffrement at-rest obligatoire par defaut a l installation (`926cea135`)
- **nr** : RED inventaire par famille de source avant le pack par licence (`b1be01aff`)
- **nr** : RED Knowledge Pack par source et par licence (`3da998863`)
- **nr** : RED drapeau --sources de l export du Knowledge Pack (`0e39160e0`)
- **nr** : RED cliquet - toute RFC citee par le code est dans l audit RFC (`f017e936e`)
- **nr** : RED le hook de chaque tour rappelle la langue francaise en dernier (`24a35e25f`)
- **nr** : RED la CI publique provisionne le chiffrement sinon refus dit (`f00e3ba35`)
- **nr** : RED le pack RFC joint la legende d origine de chaque RFC (`e51c8c386`)
- **nr** : RED l audit RFC se lance seul hors de la racine (`fc1fa1cb1`)
- **nr** : RED le juge refuse une delegation qui ne produit rien (`c8160edbd`)
- **registre** : MISTRAL reactive a l essai sur decision owner, suspension gelee en historique (`c59b21224`)
- **nr** : RED la reclamation crawl4ai se relache, l arret gouverne aussi (`2dbd7cfdc`)
- **nr** : RED l arret gouverne de Docker se juge sur le moteur (`6a8ec4d29`)
- **nr** : RED ingestion privee du manuel OpenStax Anatomy and Physiology 2e (`d67b4bb39`)
- **nr** : RED OpenStax ingere a un commit epingle, citation selon sa licence (`583bc3d6c`)
- **nr** : RED la selection de DeportEmbed passe par l index partiel (`57be4dacc`)
- **executeur** : RED transcription Vibe caviardee illisible par le juge (`a2a460507`)
- **executeur** : RED un py livre qui ne compile pas est refuse (`de1214272`)
- **executeur** : RED une livraison vide jugee RIEN PRODUIT a le verdict VIDE (`c7942a5ec`)
- **executeur** : RED Vibe codestral durci (search_replace et 60 tours) (`9b87e5e5e`)
- **executeur** : RED sans commit produit un pointeur de commit n est pas une livraison (`3652db372`)
- **pack** : RED la famille d une source github est son depot (`c3122606b`)
- **pack** : RED un pack par source peut venir d un autre domaine que reference (`2d4848d53`)
- **dist** : RED macOS est une plateforme de la distribution publique (`f07a66d62`)
- **securite** : RED la coupure reseau du compte offline survit au redemarrage (`bea4d4ed2`)
- **pack** : RED le manifeste declare les packs RFC et physiologie (`5ede32f63`)
- **pack** : RED un pack par source s importe en flux (`d37cf9636`)
- **registre** : consigne l issue de l essai de Mistral (reste actif) (`5323c0776`)
- **memoire** : RED MemoryConsolidator garde cible et pas de cycle au reveil (`384556b93`)
- **executeur** : RED un commit refuse par le scorecard n est pas un succes (`6ec59a2e9`)
- **base** : RED controle FTS5 de rag_fts sur une copie et jamais sur la base vivante (`02d7435dc`)
- **release** : RED la release construit et verifie chaque pack par source (`f83b3c1f7`)
- **base** : RED une sauvegarde de la base ne se pose jamais par defaut dans le depot (`02d0e9e5b`)
- **rag** : RED les chunks d un fichier disparu se desactivent par la primitive existante (`ce9f69294`)
- **vibe** : config interactive reecrite par Vibe 3.0.1 (modele mistral-medium-3.5) (`b5392fa00`)

### Autres
- integre(OPENCODE_GPTOSS): chiffrement at-rest obligatoire par defaut (GREEN du RED 926cea135) (`230f9e15b`)
- integre(OPENCODE_GPTOSS): le pack RFC joint la legende d origine de chaque RFC (GREEN du RED e51c8c386) (`d5eb7fbaa`)
- integre(OPENCODE_GPTOSS): la CI publique provisionne le chiffrement, sinon refus dit (GREEN du RED f00e3ba35) (`f8bf42e3d`)

<!-- changelog: a9ca513a0..ad78faa5d -->
## 2026-10-20 — alpha `a9ca513a0..ad78faa5d` (1 commit)

### Corrections
- **scorecard** : le pytest imbrique du scorecard est enracine dans le worktree livre (derogation owner) (`ad78faa5d`)

<!-- changelog: 46c8adfa5..532e47a46 -->
## 2026-10-20 — alpha `46c8adfa5..532e47a46` (2 commits)

### Corrections
- **mutation_judge** : le pytest imbrique de mesurer est enracine dans son dossier (--rootdir et --confcutdir) (`532e47a46`)

### Maintenance
- **ci** : RED un pytest imbrique (mesurer et scorecard) est enracine dans son dossier (`3be6fb7e6`)

<!-- changelog: 024d1016f..8c341f9b4 -->
## 2026-10-20 — alpha `024d1016f..8c341f9b4` (3 commits)

### Corrections
- **remediation** : dette d'embeddings lue sur le snapshot du producteur -- plus de balayage de 46 Go par Coagulation (`43590f30f`)

### Maintenance
- **remediation** : RED la dette d'embeddings se lit sur le snapshot du producteur et non par un COUNT sur rag_chunks (`519181f6d`)
- **audit** : mesure pip-audit du 20/10 versionnee pour la CI de reference (`8c341f9b4`)

<!-- changelog: 63a63a812..ce1c266f1 -->
## 2026-10-20 — alpha `63a63a812..ce1c266f1` (2 commits)

### Corrections
- **heartbeat** : replace du pouls reessaye avant le repli tronquant ; mesurer sans cache pytest ; red_retroactif borne (`ce1c266f1`)

### Maintenance
- **heartbeat** : RED un replace refuse est reessaye avant le repli tronquant ; mesurer sans cache pytest (`d381e7263`)

<!-- changelog: 477e02f93..ea579c372 -->
## 2026-10-20 — alpha `477e02f93..ea579c372` (5 commits)

### Corrections
- **conftest** : tmp_path court (pytest<nom14>_<8>) sans lot -- la reference ne passe plus MAX_PATH (`159846c66`)
- **remediation** : check_oauth lit le profil owner -- illisible n'est plus un login manquant (`ea579c372`)

### Documentation
- **miroirs** : description des miroirs publics alignee sur l'About GitHub public (owner 20/10) (`75d55cde1`)

### Maintenance
- **conftest** : RED dossier tmp_path <= 31 car. (CI de reference 477e02f93 : '$GIT_DIR' too big) (`e86d85c4a`)
- **remediation** : RED le capteur oauth lit le profil owner et un fichier illisible n'est jamais un login absent (`ac2ecc103`)

<!-- changelog: 2e856b181..537a769e5 -->
## 2026-10-20 — alpha `2e856b181..537a769e5` (7 commits)

### Corrections
- **services** : Consolidator heartbeat_max_s derive de cycle_s (contrat du temps mort) (`0eaa85f32`)
- **hub** : patch ordres_bureau aligne sur handle_hub qui transmet la preuve d'identite (`46dbe52fe`)
- **tests** : veille rss -- l'alerte breaking du double ne lance plus la vraie analyse des ruptures (`cd4f2dce7`)
- **tests** : verrou de taille mesure le contenu en LF et ignore backups/ (gitignore) (`9b5920ca0`)
- **tools** : racine des donnees par forge_db_path dans 3 outils (cliquet racine_donnees 423 > 420) (`d751031d6`)
- **conftest** : lot du tmp_path O(1) nomme pytest_t<hash> -- coffre de test servi sous --turbo (`537a769e5`)

### Maintenance
- **conftest** : RED le lot du tmp_path O(1) porte un segment pytest (coffre de test refuse sous turbo) (`c081bc726`)

<!-- changelog: 2e3ae947c..4f3264017 -->
## 2026-10-20 — alpha `2e3ae947c..4f3264017` (2 commits)

### Corrections
- **tests** : deno test borne a 20 s sous la suite -- depassement = saut ILLISIBLE et non suite abattue (`4f3264017`)

### Maintenance
- **ci** : RED sous-processus borne sous le --timeout=30 de la suite (deno bloque = suite entiere abattue) (`b7da12f50`)

<!-- changelog: a19304976..556ffd705 -->
## 2026-10-20 — alpha `a19304976..556ffd705` (59 commits)

### Nouveautés
- **inventaire** : identifier_processus -- chaque runtime identifie par superviseur, job, battement ou parente, non-identifies listes et comptes (`3be6492ea`)
- **inventaire** : le nom du parent identifie le superviseur (nssm) et les processus client (shell/CLI) (`b132ee7d9`)
- **trace-import** : armer() laisse un temoin positif d'armement a cote de la trace (`9afd34f74`)
- **ordres** : un CLI pilote prouve recoit la demande admin dans sa session (A_DEMANDER) (`b21fd1de5`)
- **ordres** : la relance de pile demandee par un CLI pilote prouve monte aussi dans sa session (`1b800095a`)
- **golden** : instrument rappel@k du jeu de reference relu (GREEN de f2435d5b7) (`6bcc02adc`)
- **golden** : rappel@k branche sur le chemin reel du corps (sources / cle primaire / illisible = INCONNU) (`046100925`)
- **golden** : point d'entree de l'instrument rappel@k (main + BILAN qui nomme le retriever) (`11dc324d1`)
- **homeostat** : l'attribution SOI/NON_SOI lit l'identite prouvee des processus (GREEN de f182ad9e6) (`a4ec3c7a6`)

### Corrections
- **inventaire** : un port n'est inconnu que si son processus n'a aucune identite prouvee (`df6fd3b0d`)
- **executeur** : une re-delegation harness purge les marqueurs de l'essai precedent (`0586ed484`)
- **roadmap** : l'arbre saute les segments de decision PRISE pour lire l'etat de l'item (`11332bff1`)
- **tests** : plafond git sous le tmp de session et moteur timecode pose par le test respecte (`1a3a4d9de`)
- **executeur** : une reaffectation sur une base sans table tasks est illisible et dite (`1bf39119a`)
- **ci-ref** : pouls atomique / calque tray audio / cliquet racine golden / faux de test au contrat (`0bb4e8b99`)
- **executeur** : le repli quota reprend l'etat d'avant le premier tour pour preserver son travail (`8acea76e2`)
- **gate** : un run_job avec script_args en liste est vu et rappele au moment de l'appel (`28f1964ad`)
- **executeur** : le juge lit la reponse finale de Vibe et non sa transcription echappee (`6eaad8442`)
- **executeur** : une session en echec aux chemins preexistants est sauvegardee en copie (`102e5b453`)
- **inventaire** : la cadence declaree (cycle_s / heartbeat_max_s) fixe le seuil de pouls fige (`a9ba7a53c`)
- **registre** : handle_hub transmet au bureau des ordres la preuve d'identite de la requete (`469b1c87c`)
- **conftest** : tmp_path en O(1) -- un lot parmi 256 puis mkdtemp et plus aucun balayage du basetemp (`0b3c5da24`)
- **hamilton** : hysteresis -- une rechute rapide apres reprise double le calme exige (plus d'oscillation sleep/wake) (`86af4d3a0`)
- **hamilton** : un service ARRETE garde son suivi -- repris apres le calme et jamais resuspendu en boucle (`a92922c04`)
- **diagnostic** : un organe dont le dernier pouls dit fini=true est une tache TERMINEE et non un muet ou un mort (`9fbfbeea0`)
- **routeur** : le TTFT est MESURE apres une reponse reussie aux 3 sites d'appel et jamais estime (`bbc0ec202`)
- **skills** : skill_enricher assainit le nom de fichier de ses propositions et reprend son pouls (`556ffd705`)

### Documentation
- **golden** : corrige 028/041/047 a ce que les sources prouvent (relecture A_REVOIR) (`b228d986f`)
- **audit** : note CLAUDE sur le lot 3 AGY -- cle 1 close apres le drain Mistral et cle 4 conclue d'un silence (`c52cfc2d9`)

### Maintenance
- **inventaire** : RED tout processus d'execution est identifie par une preuve, jamais par un pid recycle (`881223f22`)
- **inventaire** : RED le superviseur (enfant de nssm) et les processus client (enfant de bash/CLI) sont nommes (`1f819ad57`)
- **inventaire** : RED un port dont le processus est identifie n'est plus liste inconnu (`1ed3ebd45`)
- **executeur** : RED -- une tache re-deleguee au harness relit le .done de l'essai precedent (`5e8b84ad1`)
- **homeostat** : RED -- l'attribution SOI/NON_SOI lit l'identite prouvee des processus (`f182ad9e6`)
- **conftest** : RED -- un git lance sous un tmp de test remonte au depot Nokido (`a6cd719ab`)
- **roadmap** : RED -- une decision PRISE en tete masque l'etat de l'item dans l'arbre (`b9e2abfa5`)
- **executeur** : RED -- le repli quota recalcule _sales_avant et masque le travail du premier tour (`bd83973ce`)
- **trace-import** : RED -- aucun temoin positif d'armement du traceur d'import (`76f6b581b`)
- **gate** : RED -- un run_job avec script_args en liste passe en litteral sans rappel (`53f09457a`)
- **executeur** : RED -- une reponse de lecture JUSTE de Vibe est jugee vide (transcription echappee) (`ff0e44b93`)
- **executeur** : RED -- une session en echec aux chemins tous preexistants n'est pas sauvegardee (`be8806696`)
- **inventaire** : RED -- la cadence declaree dans services.toml (cycle_s / heartbeat_max_s) est ignoree (`604c61622`)
- **ordres** : RED -- une demande admin d'un CLI pilote prouve passe encore par un dialogue qui expire (`86476c32a`)
- **ordres** : RED -- la relance de pile (cas d'origine) ignore le CLI pilote prouve (`786d8c255`)
- **registre** : RED -- handle_hub ne transmet pas la preuve d'identite deja posee pour la requete (`1054c2648`)
- **golden** : RED -- aucun instrument de rappel@10 sur le jeu de reference relu (`f2435d5b7`)
- **golden** : RED -- le rappel ne se branche pas sur le chemin reel du corps (preflight_check_verbose) (`75dc749aa`)
- **conftest** : RED -- tmp_path balaie tout le basetemp a chaque test (pre-controles tues par Timeout) (`ad7915e5f`)
- **golden** : RED -- forge_golden_rappel n'a pas de point d'entree qui mesure et ecrit son rapport (`d931879c3`)
- **hamilton** : RED -- une rechute rapide apres reprise ne durcit pas le calme exige (oscillation sleep/wake) (`a887b5510`)
- **hamilton** : RED -- un service ARRETE sous pression durable n'est jamais repris et se fait resuspendre (`4007375b4`)
- **diagnostic** : RED -- un organe qui a FINI sa tache est accuse « silencieux cense tourner » (`8a351af67`)
- **routeur** : RED -- le registre de confiance recoit la latence de CONFIGURATION avant l'appel et meme en echec (`c462860d5`)
- **ci-ref** : le NR du temoin de CI n'ecrit plus son journal dans le vrai dossier des references (`c931b4cce`)
- **skills** : RED -- skill_enricher meurt sur un domaine aux caracteres interdits et ne bat plus depuis le 30/04 (`aa3da9e1b`)

### Autres
- integre(ANTIGRAVITY): docs(audit): verifications cloture lot 2 roadmap (AGY job_bbc20a6f) (reconcilie ebbbcb436, fichiers nommes seuls) (`3264e8984`)
- integre(ANTIGRAVITY): docs(audit): verifications cloture lot 3 roadmap (AGY job_4b2b8102) (reconcilie 2df1be25c, fichiers nommes seuls) (`127bfbb7d`)
- integre(ANTIGRAVITY): docs(audit): sauvegardes executeurs ratees a 22:06 et 22:12 -- deux causes (AGY job_198d901b) (reconcilie 37572f37c, fichiers nommes seuls) (`3eb528600`)
- integre(ANTIGRAVITY): docs(audit): carte de l'identite prouvee du CLI pilote (AGY job_04ab2eb5) (sauvegarde job_04ab2eb5_1792445367_claude_handoff_next, fichiers nommes seuls) (`28c6cf144`)

<!-- changelog: ab17efaae..a19304976 -->
## 2026-10-19 — alpha `ab17efaae..a19304976` (388 commits)

### Corrections (posterieures a la generation de la section)
- **scorecard** : des NR livres dont la mesure est illisible sont NON MESURES, plus ROUGES (G2, patch applique par l'owner) (`a19304976`)

### Nouveautés
- **web_hub** : Option L recablee, applyFeatureFlags + refreshAll sur /dashboard (`9679f9505`)
- **searxng** : le keeper fait tourner la secret_key sans l'afficher, --rotate-secret (GREEN) (`f6c346aaa`)
- **searxng** : moteurs a API (github, arxiv, semantic scholar) dans general, --ensure-engines-api (GREEN) (`ccb86799b`)
- **roadmap** : applicateur des verifications verse dans le depot, cloture sur preuve, PERIME gere (`60adf3f70`)
- **roadmap** : une cle du tableau noir prouve un remplacement PERIME (GREEN) (`88cb0e285`)
- **epistemique** : reevaluer mesure_seule, les verdicts du juge qualifie se mesurent avant toute promotion (GREEN) (`564849e08`)
- **epistemique** : --rejuger-supports, re-jugement qualifie des supports en mesure seule (GREEN) (`50f4c23aa`)
- **executeurs** : 4 instances OpenCode modele par defaut supplementaires (owner : multiplier) (GREEN) (`434fcc516`)
- **epistemique** : accord inter-juges sur echantillon avant toute promotion, --accord-inter-juges (GREEN) (`7cd81e011`)
- **epistemique** : second juge local7b et --juge2 pour l'accord inter-juges (GREEN) (`94193763a`)
- **regulation** : travail_differe -- la coagulation differe sa passe lourde pendant un bail actif (GREEN de cea48997d) (`a777e9b79`)
- **veille** : la veille RSS confronte ses alertes aux imports reels via forge_diff_analyzer (C_06c, decision owner 18/10) (`4e1dd4077`)
- **boucle-a** : taux de repli reussi apres refus, domaine executeurs (mesure de base 0/2) (`b9b2a2cb5`)
- **circadien** : firePhase reveille ses organes a la demande, IngestDaemon et MemoryConsolidator rallumes (GREEN de 8705890be) (`f2b8fbac9`)
- **rsi** : embed.max_workers declare reglage L1 officiel, lu strictement par embed_batch_fast (GREEN de 6c77e1878, RSI action 4) (`e50d75968`)
- **rsi** : convergence_rsi -- repetition, essais par amelioration (gain HORS bruit relu dans la trace), conversion triage->juge ; temoin C0 = 0 amelioration validee (`614e5d0b4`)
- **reconciliation** : le merge gate integre un commit d'executeur relu par ses seuls fichiers nommes, restes ecartes et dits, dry-run par defaut (decision owner 18/10) (`7972c5a69`)
- **rsi** : pont ombre etape 1 -- selection du dossier A_TRAITER le plus recurrent, jamais un dossier deja soumis (decision owner 18/10) (`e88cb5d53`)
- **executor** : palier d'executeurs par taille, reaffectation sur motif de livraison, git status refuse hors racine de worktree (`2630156af`)
- **rsi** : pont ombre en liste blanche (MUTATION_CODE_JUGEE seul) + file owner ; plan marque historique hors unmet_intention (`905401dc3`)
- **roadmap** : arbre d'evolution --arbre en liste blanche (livraison OPENCODE_NEMOTRON job_094dea4e, non commitee par l'executeur, integree et relue) (`c7e1f498e`)
- **effort** : le routeur LLM emet token_events a chaque appel reussi (GREEN de 1b8e7a4fd) (`6d0e68942`)
- **swarm** : phase REDUCE deterministe forge_swarm_reducer, branchee sur les deux sorties de run_forge_swarm (GREEN de eb780d081) (`829681aa8`)
- **veille** : rejeu cible des releases perdues C_06b-4 (GREEN de 583d3ff87) (`43bd684ba`)
- **juge** : contrat de metrique (nom, valeur, bruit, sens MIN/MAX) dans juger_gain, correction eliminatoire (GREEN de dd849efa9) (`621f9f73a`)
- **rsi** : L1 juge une dimension a minimiser -- orientation MIN/MAX par dimension, inconnue = ecart (GREEN de 0ab2bad48) (`e5f609d20`)
- **juge** : capsule d'autopsie tracable et bornee ; mesurer garde l'extrait des echecs (GREEN de f512859a7) (`a4335129b`)
- **juge** : chaque verdict de juger_module_avec_gain porte sa capsule d'autopsie (GREEN de 55c791034) (`9998e6000`)
- **mutation** : la capsule d'autopsie du juge est reinjectee au tour suivant (GREEN de e800079eb) (`ffcc42b45`)
- **merge-gate** : oracle gele + promotion sur preuve independante (GREEN de 3a4831719) (`9294bebc8`)
- **rsi** : ratio REM et decision de ralentir l'exploration ; convergence lit l'orientation (GREEN de 37baf061c) (`ed9a3b57a`)
- **coeur** : capteur d'effort LLM et adrenaline graduee TTL 180 s (GREEN de 61b996477) (`b2f8e4a65`)
- **guet** : une archive Takeout mise de cote consigne sa structure, jamais son contenu (GREEN de e23f46357) (`61dca291d`)
- **pair** : journal du consentement OAuth et etat des demandes en attente (GREEN de 28e6c3ff9) (`5bd04971e`)
- **secrets** : coffre de test isole sous pytest seul ; test_hub_n verse en suite pure (GREEN de 7a6045229) (`eb51ea95f`)
- **veille** : texte PyPI enrichi de metadonnees reelles, veille normale et rejeu (GREEN de 6877eb8bc) (`fd4f3df6a`)
- **hamilton** : GREEN classe_hamilton (liste blanche VITAL/UTILE/DIFFERABLE) et ordre_delestage (SOI seulement, motif par decision) (`1980f8c89`)
- **hamilton** : GREEN plan_hamilton en OBSERVATION journalise a chaque delestage doux (hamilton_observe), la liste figee decide seule (`9f06c9d19`)
- **inventaire** : GREEN famille protheses regroupee dans collect() et memoire refusee rendue None (UNKNOWN != 0) (`fb8fd0858`)
- **gate** : GREEN est_sonde -- pytest, git d'ecriture et Bash git ne comptent plus comme sondes d'impulsion (decision owner, reste en observer) (`4ce670728`)
- **embed** : GREEN les fragments tronques par :8099 sont inscrits avec leur id (ids du lot en contextvar), le drain passe ses ids -- voie longue etape 1 (`75dac7e43`)
- **session** : GREEN la file owner du pont ombre (file_owner_ombre, dormante) est dite au demarrage de chaque session avec ses cibles ; registre illisible = ILLISIBLE (`cf8608c18`)
- **motivation** : GREEN recompense par resultat -- plaisir moins douleur, force par repondeur et classe, ordre hedoniste ; le corps sent via reward/punish (demande owner) (`0022a37b5`)
- **motivation** : GREEN --verdict et --force au point d'entree de forge_motivation : tout CLI consigne un resultat verifie et lit la force des repondeurs (`14d7610b5`)
- **roadmap** : GREEN planificateur AlphaGo -- PUCT (item x repondeur) sur la force mesuree, duel P0/P1 de code, --plan en OBSERVATION journalise (`08dec66f0`)
- **worktree** : GREEN un recalage impossible preserve tout l'etat sur preserve/<agent>-<ts> puis repart d'alpha (decision owner : jamais perdu) (`63fd216d3`)
- **scorecard** : GREEN juge du diff livre (pose par l'owner) + l'executeur refuse de committer un diff REJECTED ; Vibe passe sur mistral-medium-latest (`2db0d57de`)
- **tray** : GREEN un agent retire une commande du tray sur le retour colle par l'owner (extrait scanne, fail-closed), sinon refus comme avant (`6fa2936f7`)
- **web** : GREEN arbre d'evolution de la roadmap sur graph_viz (vue roadmap, --html autonome) (`01a5e6b4a`)
- **web** : GREEN route /api/roadmap/arbre pour la vue roadmap de graph_viz (wired_routes, app.py intact) (`59298b843`)
- **roadmap** : GREEN PUCT v2 ecarte les items en attente owner et les repondeurs en vol (dit attente_owner, occupes) (`061ebbc2a`)
- **executeur** : GREEN verdict automatique d'une delegation ratee + pointeur fichier::symbole juge sur le fichier (`bd1665c2b`)
- **acp** : GREEN veille de silence -- session OpenCode muette 300 s coupee (SilenceACP, TimeoutError) (`9f0a75b3b`)
- **executeur** : GREEN emetteur de transients (panne/vide) au tableau noir + interrupteur NOKIDO_VERDICT_AUTO coupe dans les NR (`340988789`)
- **hamilton** : GREEN pause avant arret et reprise apres calme durable, journalises en observation (`7d4238311`)
- **free-tier** : GREEN RED6 compteur d'echecs consecutifs et eviction du 429 persistant (seuil 3, 6 h) (`9dd4f4706`)
- **web** : GREEN page /roadmap/arbre servie par le portail (graph_viz vue roadmap) (`388e2b489`)
- **web** : GREEN agent porteur par noeud de l'arbre roadmap ; test_dashboard_html independant de l'etat vivant de la tuile graph (`cc6d9ef96`)
- **web** : GREEN tuile « Arbre roadmap » du tableau de bord vers /roadmap/arbre (derogation owner) (`d137e8b8d`)
- **ci** : GREEN resume lisible du gate ruff (codes comptes, fichiers) apres le gate (`ba96db66e`)
- **web** : GREEN vue /swarm/graphe agents -> taches (tasks.db, lecture seule, borne dite) sur le gabarit vis-network (`10b7cf1dd`)
- **essaim** : GREEN l'executeur publie task_running / task_done sur le bus (miroir reflexion.jsonl) ; coupe dans les NR (`090f4fb1d`)
- **essaim** : GREEN une trame M2M conforme est publiee sur le bus (m2m_frame) ; coupe dans les NR (`dacadf16d`)
- **free-tier** : GREEN RED4 registre unifie des surfaces (--registre-unifie, liste blanche, None si non mesure) (`6c21868a0`)
- **roadmap** : GREEN CURRENT_/NEXT_ hors du denominateur de l'arbre, nommes dans etats_globaux_exclus (decision owner) (`bbf44177d`)
- **sauvegarde** : integrer l'archive chiffree en flux (archive-flux / archive-verifier / archive-restaurer) depuis preserve/opencode_gptoss (`1f4ba7d2e`)
- **web** : GREEN arbre roadmap = hierarchie de resolution (citations -> aretes debloque, sans cycle) + une seule couche de boutons de zoom (`6aa2caf9a`)
- **roadmap** : GREEN l'arbre fusionne la carte des dependances docs/roadmap_dependances.json (inconnues ecartees et comptees) (`b143ff555`)
- **essaim** : GREEN la reclamation publie task_running (voie AGY) (`8da804a32`)
- **arene** : GREEN le merge gate journalise l'avis de l'arene en observation (jamais bloquant) (`312aa797c`)
- **docker** : GREEN crawl4ai.wanted -- le keeper demarre le conteneur existant a la demande, l'outil de crawl le reclame (`4140c9833`)
- **executeur** : GREEN la reaffectation trace le choix hedoniste (observation, decision inchangee) (`f77cb750f`)
- **hamilton** : GREEN_1+5 spawn_as_sandbox porte la classe (CRITIQUE hors gate, DIFFERABLE refuse sans mesure, INCONNU=NORMAL) (`891f312ef`)
- **hamilton** : GREEN_4 reconcile_jobs signale A_SUSPENDRE le DIFFERABLE survivant (jamais de kill) (`faa2b5b5a`)
- **hamilton** : GREEN la fiche d'un run_job porte classe DIFFERABLE (reconcile_jobs la lit) (`d8a537b9c`)
- **catalogue** : GREEN voies_joignables ecarte et nomme les couples que le census prouve morts (`73dcbf945`)
- **essaim** : GREEN codemod deterministe des chemins muets -- propose un patch, n'ecrit jamais la source (`f8706cde0`)
- **hamilton** : GREEN reconcile_jobs au boot du hub, en fond (derogation owner 19/10) (`f51fb4cbc`)
- GREEN citations LoRA (ask note et marque les morceaux cites), portes groupees par levier dans plan_puct, traceur d'import --trace-import (`cb5290873`)
- GREEN levier des portes pondere par _POIDS_PRIORITE ; session de tracage commune aux workers, lire_derniere_session (`defaadab2`)
- **lora** : GREEN palier 2 -- l'outil rag marque [chunk:id], pied [rag_recherche:rid], le repli BM25 note aussi (derogation owner 19/10) (`fdb5ea7be`)
- **vibe** : GREEN retour a codestral-latest ; invariant bloquant modele hors quota au census (reaffectation nommee) ; config perimee de l'executeur regeneree (`d395a27ee`)
- **observabilite** : GREEN provenance des reveils (table provenances, qui_a_reveille, --qui) + journal date des secretions et stabilite() (audit F, observation) au point de passage emit_signal (`acf8e4035`)
- **observabilite** : GREEN write_retry compte reprises et abandons sur verrou par producteur (audit 02, base dediee) ; NR du 19/10 declares dans PURE_TESTS (`01106d8d4`)
- **regulation** : GREEN la pression disque se regule -- executif Hamilton par debit d'E/S, fenetre de saturation, pause avant arret, reprise apres calme (owner 19/10, disque 100 %) (`2ada517d9`)
- **regulation** : GREEN ordre bureau audio-relancer (tray + UAC) et remedes hors corps proposes (audiodg -> audio-relancer, NEED_HUMAN_APPROVAL) (`2b36b46a3`)
- **regulation** : GREEN fuites de handles hors corps -- pente mesuree sur fenetre (absente, jamais 0), fuyards nommes, remede propose une fois par 6 h (owner 19/10) (`37861343e`)
- **docker** : GREEN decision owner crawl4ai -- docker update --restart=no + memoire bornee (NOKIDO_CRAWL4AI_MEM, 3g) au demarrage a la demande, image epinglee par empreinte (derive dite) (`bf45eb6af`)
- **web_hub** : GREEN page LOCALE de relecture owner du jeu de reference RAG -- /golden/relecture + POST /api/golden/relecture (verdicts filtres, fusionnes, rien ne sort de la machine) (`2fc25fe00`)
- **regulation** : GREEN executif Hamilton ARME pour la RAM -- DIFFERABLE du plus gros jusqu'au besoin, hors corps rien, vetos, RAM plancher 60 s, reprise apres calme, liste figee neutralisee (decision owner 19/10) (`520cd5b10`)
- **merge_gate** : --sauvegarde integre le travail sauve d'un executeur par la porte gouvernee (`9e0f2c1de`)
- **usage** : le modele SERVI et les tentatives atteignent token_usage ; usage REPORTED pour tout fournisseur OpenAI-compat (OPENCODE_NEMOTRON job_d4e2061c) (`5a7c3ce91`)
- **hamilton** : le chemin de confiance porte sa classe ; ensure_service et docker ensure-daemon declares CRITIQUE (`a258fdd51`)
- **search_replace** : blocs_depuis genere des blocs SEARCH/REPLACE verifies (repli governed_edit d'une sauvegarde) (`c865055d6`)
- **router** : un slot a capacite observee FRAICHE epuisee est ecarte ; un inconnu ne l'est jamais (`bfa664254`)
- **ordres_bureau** : un dialogue d'accord EXPIRE ou INDISPONIBLE laisse au tray la commande owner (`5601807bf`)
- **regulation** : gonflement_organe detecte un organe du corps qui gonfle par rapport a sa propre baseline (`19921e13c`)
- **arene** : l'arene observe aussi les integrations reelles (reconciliation --commit / --sauvegarde) (`4ebc9fe5d`)
- **regulation** : un hub qui gonfle par rapport a sa baseline est dit au pilote (audit organe_gonfle, 1 fois / 6 h) (`4ec234f7b`)

### Corrections
- **hook** : post-commit replie son journal sur sandbox/logs au lieu d'abandonner en silence (GREEN) (`f7ee3c8e6`)
- **ci** : archi-lint juge la mesure deportee sous compte owner, fin de l'anergie (GREEN) (`85e3630d7`)
- **semgrep** : regle no-anthropic-api-direct analysable (from anthropic import \$X) (`09a20f48a`)
- **archi-lint** : meme perimetre que golden-rules, _attic exclu (GREEN) (`8dd19568c`)
- **memoire** : le bloc proprioceptif date chaque ligne du bilan (GREEN) (`6f6dfec3b`)
- **whoami** : un service desactive par politique et arrete n'est plus degrade (GREEN, derogation owner) (`b5e14f086`)
- **routeur** : les veilles au pluriel et les depots GitHub trouvent leur skill et leur outil (GREEN) (`66694b52d`)
- **epistemique** : le rejugement mesure vise tous les verdicts du juge local (GREEN) (`41c79d25d`)
- **deps** : tokenizers 0.23.0, la version exigee par transformers 5.10.1 (GREEN) (`23ae4a48a`)
- **roadmap** : rapport de lot absent au commit = rc 2 dit, plus de JSONDecodeError (`81d3d4d38`)
- **test** : test_espace_illisible ne depend plus d'une sonde systeme reelle (integre 9aac407b0 de WORKER_CODE) (`fe63640af`)
- **rsi** : une reference de mesure vide interdit l'acte L1, abstention sans frein (GREEN de 611f0d676) (`e53e8955a`)
- **epistemique** : une paire de meme source est ecartee avant le juge et comptee (GREEN de bcb9df878) (`d1d4adbd0`)
- **guet** : le bilan JSON de l'ingestion GitHub (inserted) est lu, 0 = VIDE (`e87ba4105`)
- **rsi** : SURVIT != AMELIORE en L1 -- un reglage sans gain hors bruit est defait et prouve, sans frein (audit 18/10, decision owner) (`488896fc8`)
- **executeur** : Codex, Vibe et OpenCode excluent du commit les fichiers sales d'avant la tache (90bc00bee en balayait 6) (`bcc388fbf`)
- **rsi** : l'oscillateur L1 lit les verdicts passes et sature un reglage sans gain des deux cotes (audit 18/10) (`224d1e07d`)
- **boucles** : _llamacpp_chat sonde :8080 a 1 s (cache 60 s) et se replie sur Ollama :11434 au lieu d'attendre 30 s (audit 18/10) (`c2a472a82`)
- **juge** : ledger horodate, cause des REFUSE renseignee, banc etiquete qualification et exclu des taux avec l'historique (audit 18/10) (`626dabd20`)
- **cli-route** : un CLI route ET autonome est isole en worktree par defaut, off explicite respecte (audit 18/10, decision owner) (`51dcf7d30`)
- **ctl** : wake appelle POST /supervisor/service/start/<nom>, la route /wake n'existe pas (integre cafdbae37 de NEMOTRON) (`93f3c5fac`)
- **reconciliation** : sortie pytest lue avec errors=replace (signale par le gate firehose) (`4a08c46af`)
- **rsi** : le pont ombre ne retient un dossier que si son DERNIER reexamen est A_TRAITER (510f1aa5307f etait passe INDETERMINE) (`c4606ff85`)
- **consolidator** : amorce de la racine du depot (GREEN de 2d8f279dc) -- NokidoMemoryConsolidator ne crashe plus au lancement par chemin (`abb5e3f88`)
- **veille** : anti-doublon du rejeu dans rag_chunks_fts, par en-tete propre et par genre (temoins positifs reels) (`314b2e12e`)
- **veille** : l'anti-doublon du rejeu reconnait l'en-tete encode des tags a caracteres speciaux (langchain-core%3D%3D1.6.3) (`cf3244619`)
- **executor** : le travail d'une session OpenCode en echec est preserve sur la branche agent, marque INACHEVE (GREEN de 429b931f8) (`8141a16bc`)
- **effort** : call_cascade emet aussi token_events (GREEN du NR structurel) (`ce9af8950`)
- **rss-watch** : entree absente de la derniere passe = PERIMEE, jamais lue comme courante (GREEN de 4c19f61ff) (`1165cd211`)
- **intentions** : GREEN declare_wanted lit SANDBOX_INTENTIONS a chaque appel, les NR n'ecrivent plus dans le vrai sandbox (audit RAM) (`2ee65b530`)
- **lanceurs** : GREEN le demarrage ne reveille plus NokidoLlamaNative (~7 Go a chaque relance depuis le 15/10) ; appels au superviseur nommes NOKIDO_START/STOP (`d5821d3a3`)
- **keeper** : GREEN l'arret du drain n'est plus redemande sur le battement du processus deja arrete (471 ordres/5 min), un refus est retente (`758478257`)
- **gate** : GREEN le test de rafale redirige NOKIDO_GATE_JOURNAL, le journal reel ne mesure plus la suite de tests (`e6c365dbf`)
- **evolution** : GREEN le detecteur d'ecarts doc/code borne les noms de module -- plus de faux positifs test_ et .pyc dans la file owner (`087dd9148`)
- **embed** : journaliser l'erreur de lecture du secret MODAL_ENDPOINT_ENV (`a9f2bf782`)
- **gate** : GREEN le conseil subprocess dit sa condition -- permis sous le compte bac a sable (parite shell), refuse seulement hors (`be464d877`)
- **motivation** : expliciter les chemins d'erreur muets via logger.debug et muet-ok (`6e6cc8cd3`)
- **roadmap** : GREEN --plan ecrit son arbre dans sandbox/workspace (docs/ refuse au compte bac a sable) (`9f5c61092`)
- **executeur** : reaffectation d'un agent delegue jamais vers AGY, Vibe sans lecture de skills, _reaffecter tolere une tache sans agent (`04f379eab`)
- **executeur** : GREEN une delegation OpenCode refusee faute de jeton est reaffectee au palier ecrit, plus close en silence (`2e4c121f8`)
- **hook** : expliciter les exceptions muettes du capability-gate et tracer les etats perdus sur stderr (`087375355`)
- **hook** : marqueurs muet-ok sur la ligne except (forme lue par le gate de recidive), nudges du gate marques (`192354ea8`)
- **roadmap** : marquer muet-ok les deux replis du keeper (livraison Mistral ead32585b rejetee : indentation cassee) (`2277bc128`)
- **hub** : GREEN le compteur d'impulsions classe la sonde par est_sonde, comme le hook (derogation owner 18/10) (`0fec25ac6`)
- **inventaire** : GREEN un processus perdu pendant l'inventaire est compte illisible, jamais saute (`4c9aafcee`)
- **circadien** : GREEN tir par fenetre courante (doitTirer) -- un rattrapage hors fenetre ne bloque plus la nuit (P0) (`31999b686`)
- **secrets** : GREEN RED7 -- detail de delegation et journaux ACP caviardes par le redacteur existant (forge_log_redact) (`b38032ffa`)
- **circadien** : GREEN OfflineTrainer pose la racine du depot (nokido_agent) sous PY314T (`9e0ae9e0e`)
- **secrets** : GREEN RED7 harness -- output/screen/error caviardes avant le .result.json (`07fba211a`)
- **executeur** : GREEN lire_sortie_agy -- SUCCESS a reponse vide = echec nommant les refus du bac (faux vert job_3e380d6a) (`6775afd9d`)
- **embed** : GREEN requetes directes a :8099 bornees par le routeur (epistemic_veille, recherche dense du registre ; derogation owner) (`7c2498e1f`)
- **web** : GREEN vues roadmap/essaim lisibles et zoomables (zoom branche partout, forces figees, boites, clic-zoom, recherche) (`00b1f9dbd`)
- **sauvegarde** : GREEN seules les tables d'ombre FTS sont ecartees de l'archive chiffree (`fa0aba3a8`)
- **deps** : GREEN py7zr declare (extra sauvegarde, requirements.txt 1.1.4) + manifestes rescelles (`97078dfc8`)
- **trace_import** : les lignes illisibles ecartees sont comptees et dites (`60cacec5e`)
- **post-commit** : GREEN l'etape SKILL.md est non bloquante -- les cartes de modules se regenerent a nouveau au commit (`1567769ee`)
- **executeur** : GREEN une panne fournisseur en tete de sortie CLI n'est plus un succes, le motif la nomme ; .vibe/ et la config d'agent ne comptent plus comme travail (`4ed8e1c68`)
- **essaim** : GREEN le patch du codemod s'ecrit en LF et preserve les CRLF reels -- git apply l'accepte (`fc3623ca4`)
- **self-correction** : GREEN preflight_check dit [PREFLIGHT ILLISIBLE] quand FTS5 et LIKE sont en panne ; chaque niveau note sa panne (`07889a06a`)
- **pairs** : GREEN lire_reponses releve aussi PAIR:<nom du pair> (registre OAuth), jamais la boite d'un autre pair (`4e7d43d7a`)
- **curiosite** : GREEN capteur de soi casse = lacune capteur_illisible (priorite 9, sans gabarit de veille) (`8131ddeae`)
- **eval-fitness** : GREEN baseline qualifiee -- ABSENTE/ILLISIBLE = regressions None, illisible GELEE, disparus nommes, peremption 14 j (`d4a56303a`)
- **metacognition** : GREEN motifs erreur/aucun resultat ancres en tete de reponse (mention != echec) ; NR declares en CI (`c7823e04e`)
- **hook** : GREEN garde decision owner en prose dans le hook Stop -- OBSERVATION (journal sandbox/hooks/stop_decision_owner_prose.jsonl), bloquant seulement sous NOKIDO_GARDE_DECISION_PROSE=bloquant (decision owner 19/10) (`a5593f6d0`)
- **observabilite** : GREEN isolation harnais des reveils et registres (drapeaux Docker/crawl4ai, couplage, timecode) ; provenance + traceparent inscrite au registre des intentions ; emissions_journal et provenances au registre des logs (purge 14 j / 90 j) (`476fb31fb`)
- **securite** : GREEN /forge/debate, /forge/graph, /forge/recon ne servent plus aucun jeton (route anonyme) ; les pages le demandent une fois par onglet (sessionStorage) -- decision owner 19/10, releve claude.ai ; rotation FORGE_TOKEN_CLAUDE a suivre (`5fb4c1c11`)
- GREEN TUI lit la forme [chunk:] + pied [rag_recherche:] (pair_4ab8ef90b633af3f) ; transient caviarde et panne en tete seulement (VIDE ne se masque plus derriere un 429 cite) (pair_1df7144aae22bdf5) (`656e8320a`)
- **hamilton** : GREEN reconcile sans effet de bord (etat_ressources sans eviction ni journal, incidents au boot remontes) (pair_0891188ab09db024) ; DIFFERABLE refuse sur mesure non prouvee, liste blanche ram_pct/ram_total (pair_4892a3ef0987bab5) (`c264ca8e4`)
- **regulation** : GREEN le resume d'attribution nomme les detenteurs de handles avant la coupe du journal (audiodg 690705 etait coupe) (`56b6cd3fa`)
- **regulation** : chemins d'erreur du total disque marques muet-ok -- leur illisibilite est dite par le verdict ILLISIBLE (`f0791c424`)
- **restore** : forge_restore_from_head reecrit EN PLACE depuis HEAD quand le checkout est refuse (unlink) -- l'outil echouait sur le cas meme qu'il devait contourner (`90a5cedd4`)
- **rag** : GREEN meta a la demande en mode dense delegue -- le cache ne relit plus le texte de 1,15 M chunks (46,5 Go) a chaque recharge ; source/domaine/texte des seuls candidats lus par cle (owner 19/10, disque 100 %) (`449ef9c8c`)
- **executeurs** : aucun travail produit ne se perd -- COPIE de sauvegarde (sandbox/sauvegardes_executeurs/<agent>/<tache>/ + manifeste) quand aucun commit ne le garde : inacheve refuse par le scorecard, livraison rejetee, intention d'erreur (`d31564f96`)
- **pairs** : un depot de pair coupe a MAX_TEXTE le DIT (tronque recu/garde + note) ; proposer_fait, envoyer_message, soumettre_tache annoncent borne et format POINTEURS (owner 19/10) (`df1c53043`)
- **ci** : causes du rouge de la CI de reference 5b075e163 -- pages /swarm/graphe et /golden/relecture disent ILLISIBLE sans 5xx ; test_capture_sans_perte borne a 120 s (un test lent tuait toute la suite pure) (`24de73ccc`)
- **governed_edit** : un executeur OPENCODE_*/WORKER_CODE n'ecrit plus l'arbre partage (`30eb2af66`)
- **ci** : --impacte lit sa liste relative contre ROOT, plus contre le cwd du hub (`045efbda8`)
- **tests** : pytest ne devient plus proprietaire de l'echantillonnage du corps (`b2a89b5b1`)
- **merge_gate** : reconciliation atomique, motif de refus lisible, porte d'evolution avant tout git (`617611d1e`)
- **merge_gate** : le motif d'un commit refuse lit aussi stdout (cause du hook pre-commit) (`dc24d98d3`)
- **merge_gate** : des fichiers deja identiques dans alpha sont dits DEJA DANS ALPHA, plus COMMIT REFUSE (`bd9978a26`)
- **merge_gate** : l'annulation remet l'INDEX a HEAD avant l'arbre (fichier dont l'ecriture est refusee) (`0d99776fe`)
- **self_correction** : preflight_check_verbose dit ses pannes ; la veille ne lit plus une panne comme une lacune (`c6991bff6`)
- **merge_gate** : un dossier de sauvegarde relatif se lit contre la racine, pas le cwd du hub (`fd511157d`)
- **curiosity** : detect_stack_gaps dit son abstention quand l'inventaire ou le corpus est illisible (`27518acbe`)

### Performance
- **introspect** : un git grep par symbole pour callers+definitions, rg absent sonde une fois (GREEN) (`aa72c5f62`)
- **introspect** : les mots candidats prefiltres en un seul git grep (GREEN) (`ebbe6e927`)
- **callgraph** : index persistant entre processus (integre 332030813 de NEMOTRON, GREEN de c8072bbe9) (`de5b42186`)
- **panorama** : cache d'imports persistant entre processus (integre 85cc404d9 de NEMOTRON, GREEN de 9356d4517) -- introspect a froid 13,65 s -> 2,0 s avec l'index callgraph (`a6283ba55`)
- **active-inference** : GREEN signal_z recoit la prediction deja lue -- une connexion SQLite de moins par observation, resultat identique (`ded7d1a04`)

### Documentation
- **skill** : veille-rapide nomme forge_ingest_github_repo pour un depot GitHub (`f0247159f`)
- **veille** : economie de tokens des CLI payants, mesure AB-RESULTS et ecarts Nokido (`757a66fed`)
- **methode** : protocole de mesure des methodes de dev par couche (seuils couches 2-3 proposes a l'owner) (`d9e81e836`)
- **specs** : supervisor_phase8_plan marque plan historique (decision owner 18/10) (`09332be40`)
- **rapports** : enquete lecture seule ponts web ChatGPT/Gemini 20261018 (livree par OPENCODE_NEMOTRON, job_e2552d1b) (`55ec0a688`)
- **roadmap** : forge_gitgrasp non construit, gele au 18/10 (decision owner, instruction des ecarts doc/code) (`926b29005`)
- **benchmarks** : protocole A/B harness lift a 3 colonnes, metriques et seuils fixes avant mesure (`ced90e975`)
- **rapports** : matrice de capacites -- skills de Mistral Vibe NATIF, APPEL_PROUVE (31 skill.read dates du 18/10) (`6b951fe63`)
- **benchmarks** : tirage rejouable des 30 taches A/B (graine 20261019, pools prouves a la source, ecarts dits) (`b613015f5`)
- **roadmap** : carte des dependances (25 aretes proposees par AGY job_3bb4a252, relues) (`86816c5d2`)
- **methode** : golden dataset couche 3 (54 q, 8 domaines) construit par AGY 47d8546b2 -- sources verifiees par id ; relecture owner en attente (`1df4c9876`)
- **readme** : 17 extras (sauvegarde/py7zr ajoute le 19/10) -- gate capacites README vs code realigne (`6330c98d7`)
- **audit** : rapports AGY verifies -- RCA lecture disque du hub au boot (rag-dense-prewarm) et audit E routage demande vs servi (`71ff63262`)
- **readme** : RAM et disque mesures -- 24 GB recommandes (~12 GB prives mesures pour l'organisme complet), ~50 GB de disque (RAG ~47 GB) au lieu de 8 GB / 2 GB (owner 19/10) (`17016c93e`)
- **readme** : ancre morte du sommaire corrigee (#-ecosystem-mcp--multi-llm -> #-connect-an-external-agent, 6 badges) (`5b075e163`)
- **ecarts** : datation 2026-10-19 des 3 modules vises non construits (event_mesh, accelerator_router, voice_normalize) -- decision owner, 12 notes d'etat, 0 ligne retiree (`6fef80d68`)

### Maintenance
- **nr** : archi-lint juge la mesure deportee sous compte owner (RED) (`251bb399c`)
- **nr** : le hook post-commit ne s'abandonne plus en silence sur journal refuse (RED) (`2e139d3c0`)
- **hub** : test_hub_l suit les cartes reelles ; feature_ctf/tui geles ; 1re mesure archi-lint owner (`c1ba20bfd`)
- **nr** : archi-lint exclut _attic comme golden-rules (RED) (`1c907ed55`)
- **nr** : le bloc proprioceptif date chaque ligne du bilan (RED) (`0408a5956`)
- **whoami** : un service desactive par politique et arrete n'est pas degrade (RED) (`7c08b81e7`)
- **nr** : introspect, un git grep par symbole et rg absent sonde une fois (RED) (`e54488fd5`)
- **nr** : le routeur d'intention attrape les phrases owner ratees le 18/10 (RED) (`ab9ca4a01`)
- **nr** : introspect prefiltre les mots candidats en un seul git grep (RED) (`7e7ffa7e8`)
- **nr** : rotation de la secret_key SearXNG par le keeper (RED) (`101305bc7`)
- **nr** : SearXNG porte des moteurs a API dans general (RED) (`bc119b8c3`)
- **nr** : une cle du tableau noir prouve un remplacement PERIME (RED) (`1f10c47c4`)
- **epistemique** : le rejugement mesure sans promouvoir ni fermer (RED) (`38305f4c9`)
- **epistemique** : rejuger les supports en mesure seule (RED) (`389779546`)
- **epistemique** : le rejugement vise tous les verdicts du juge local (RED) (`057411008`)
- **executeurs** : au moins 4 instances OpenCode par defaut, chacune son service (RED) (`98cab7016`)
- **deps** : le lock respecte la contrainte de transformers sur tokenizers (RED) (`b7d156003`)
- **epistemique** : accord inter-juges sur echantillon avant promotion (RED) (`5a5d68347`)
- **epistemique** : second juge local plus grand, cerebras muet 10/10 (RED) (`d187c287e`)
- **red** : le circadien reveille ses organes a la demande (decision owner 18/10) (`8705890be`)
- **red** : le juge epistemique n'est jamais appele sur deux assertions de la meme source (`bcb9df878`)
- **nr** : la CI de reference prend son bail sous CI_REFERENCE, jamais SERVICES (`2c2ef7197`)
- **red** : une reference de mesure vide interdit l'acte L1 (cause de l'arret RSI du 15/10) (`611f0d676`)
- **red** : la coagulation differe sa passe lourde pendant un bail prioritaire actif (travail_differe) (`cea48997d`)
- **nr** : cliquet des ecrivains nus du RAG (app 40, tools 73), decision owner C_06 (`eb4f52c9f`)
- **red** : une tache non livree est reaffectee par le corps (_motif_reaffectation_apres -> _reaffecter) (`931881aea`)
- **red** : le cache d'imports du panorama survit au processus (cout a froid d'introspect 13,6 s, profil 18/10) (`9356d4517`)
- **red** : l'index callers/definitions survit au processus (_persister_index, cout a froid 6,9 s) (`c8072bbe9`)
- **coagulation** : repli muet de travail_differe marque avec sa raison (`ab9a37378`)
- **red** : embed.max_workers declare en reglage L1, lu strictement par le chemin reel (RSI action 4, decision owner) (`6c77e1878`)
- **red** : lot 1 de migration des ecrivains RAG nus de app/ (4 modules, 8 instructions) (`a98d010b5`)
- **ci** : declare les NR circadien, exclusion du commit executeur et index callgraph (`58dd9b04a`)
- **red** : palier d'executeurs par taille et capacite d'ecriture (decision owner 18/10) (`d6ed0538b`)
- **rag** : lot 1 des ecrivains nus de app/ passe par write_retry/open_writer, cliquet app 40 -> 32 (integre c4f627a9f de GPTOSS, GREEN de a98d010b5) (`94ce5f320`)
- **rsi** : RED pont ombre en liste blanche machine + file owner ; plan historique hors intention (`ffdf99a51`)
- **ci** : declare 17 NR du 18/10 (executeur, RSI L1, pont ombre, plan historique, integration) (`32668a769`)
- **ci** : isole test_router_dt_dimension_modele (crash natif pyarrow a l'import tardif, 2e occurrence 18/10) (`2043245d3`)
- **hub_web** : aligne sur la page actuelle (decision owner 18/10) et verse dans la suite pure (`c75b33b04`)
- **rag** : lot 2 des ecrivains nus de app/ passe par write_retry/open_writer (livraison OPENCODE_GPTOSS 38e25d514, relue) (`038095812`)
- **effort** : RED le routeur LLM emet token_events a chaque appel reussi (recepteur sans emetteur, 0 ligne mesuree) (`1b8e7a4fd`)
- **amorce** : RED tout service actif lance par chemin amorce la racine (liste DERIVEE de services.toml) (`2d8f279dc`)
- **swarm** : RED phase REDUCE deterministe (forge_swarm_reducer, decision owner 18/10) (`eb780d081`)
- **anatomie** : forge_roadmap_verif_appliquer declare l'organe du keeper (census : 0 module non classe) (`631c2e878`)
- **veille** : RED rejeu des releases perdues C_06b-4 (anti-doublon par phrase FTS, illisible = refus, dry-run sans ecriture) (`583d3ff87`)
- **juge** : RED contrat de metrique (valeur, bruit, sens MIN/MAX), correction eliminatoire -- chantier 1 du takehome (`dd849efa9`)
- **rsi** : RED L1 juge une dimension a minimiser (orientation MIN/MAX, inconnue = ecart) (`0ab2bad48`)
- **juge** : RED capsule d'autopsie tracable et bornee, extrait des echecs garde par mesurer (takehome chantier 2) (`f512859a7`)
- **juge** : RED chaque sortie de juger_module_avec_gain porte sa capsule (MEURT compris) (`55c791034`)
- **mutation** : RED la capsule d'autopsie est reinjectee au tour suivant de MutationCycle (`e800079eb`)
- **merge-gate** : RED oracle gele -- worktree isole au SHA, tests proteges, verdicts PASS/FAIL/INVALID/UNKNOWN, promotion = correction + gain (takehome chantier 5) (`3a4831719`)
- **executor** : RED le travail d'une session en echec est preserve (commit INACHEVE sur la branche agent) (`429b931f8`)
- **rsi** : RED ratio REM (gains valides / jetons + CPU), inconnu != 0, ralentir sur 3 fenetres connues ; convergence lit l'orientation (`37baf061c`)
- **coeur** : RED capteur d'effort LLM relatif a la mediane 24 h et adrenaline graduee TTL 180 s (`61b996477`)
- **guet** : RED une archive Takeout mise de cote consigne sa structure (jamais son contenu) (`e23f46357`)
- **pair** : RED journal du consentement OAuth et etat des demandes (decision owner 18/10) (`28e6c3ff9`)
- **effort** : RED chaque site litellm.completion du routeur emet l'effort (call_cascade ne le faisait pas : 0 ligne au temoin reel) (`8c7defa91`)
- **ci** : test_hub_l verse en suite pure (vert 14/14 depuis l'Option L 9679f9505), retire d'ISOLES_EN_REPARATION (`7fd69737b`)
- **ci** : test_embarque_dans_le_dist charge forge_dist_publish par fichier (dependait de l'ordre, rouge joue seul) (`7e510fe45`)
- **secrets** : RED coffre de test isole, servi seulement sous pytest et en dossier temporaire (decision owner) (`7a6045229`)
- **veille** : RED texte PyPI enrichi de metadonnees reelles (resume d'une ligne < 80 car. rejete par l'ingestion) (`6877eb8bc`)
- **rss-watch** : RED une entree absente de la derniere passe est PERIMEE, jamais lue comme courante (audit RAM) (`4c19f61ff`)
- **intentions** : RED les drapeaux *.wanted des NR ne touchent plus le vrai sandbox (audit RAM) (`a4f94a577`)
- **hamilton** : RED classement des services par liste blanche et delestage sous pression SOI seulement (audit RAM) (`5a5b90a30`)
- **hamilton** : RED plan Hamilton en observation greffe sur le delestage doux, comportement inchange (audit RAM) (`fe2f39502`)
- **inventaire** : RED famille protheses (wsl, docker, ollama, llama, lmstudio) et memoire illisible rendue None, pas 0 (audit RAM) (`79b6f65e2`)
- **lanceurs** : RED appels au superviseur nommes et plus d'activation de LlamaNative au demarrage (audit RAM, enquete AGY) (`874562877`)
- **keeper** : RED plus de rafale d'ordres d'arret du drain sur le battement d'un processus mort (471 ordres, enquete AGY) (`616a76025`)
- **gate** : RED les tests du garde d'impulsion n'ecrivent plus dans le vrai journal de mesure du bruit (`f03d99d3c`)
- **gate** : RED les actes (pytest, git d'ecriture, Bash git) ne comptent plus comme sondes d'impulsion (decision owner) (`a4652603b`)
- **embed** : RED inscrire les fragments tronques pour le vecteur avec leur id, la ou :8099 tronque (voie longue etape 1) (`e6472a003`)
- **executeur** : RED une tache de code d'un agent delegue n'est jamais reaffectee a AGY (1edb516b8 rejete) (`a150bfcb9`)
- **session** : RED la file owner du pont ombre est dite au demarrage de chaque session (p1_auto_amelioration) (`ae3ac5e41`)
- **motivation** : RED recompense par resultat -- plaisir moins douleur, force mesuree par repondeur et classe, gratuit avant payant (demande owner) (`0efafba70`)
- **motivation** : RED --verdict et --force traversent le point d'entree reel (tout CLI consigne et lit la force) (`6842e5365`)
- **evolution** : RED le detecteur d'ecarts doc/code borne les noms de module (faux positifs test_ et .pyc) (`6bbabe419`)
- **gate** : RED le conseil 'action=python INTERDIT subprocess' est faux sous le compte bac a sable (mesure 18/10) (`e76f23adc`)
- **executeur** : RED Vibe autonome ne lit plus les skills (62 appels skill/read_file, 0 sur le fichier vise, 18/10) (`25b8a49f8`)
- **embed** : corps commun _reglage_l1_entier pour embed.batch_size et embed.max_workers -- repare le cliquet clones (e50d75968) (`0a095b356`)
- **roadmap** : RED planificateur AlphaGo (PUCT item x repondeur) en observation, duel P0/P1 de code (decisions owner) (`d2ac53bdc`)
- **roadmap** : RED --plan sans arbre fourni ecrit son arbre dans le sandbox, pas dans docs/ (PermissionError mesure) (`b41eadbda`)
- **identites** : declarer OPENCODE_DEFAUT2-5 a l'identique d'OPENCODE_GLM (accord owner jetons 18/10) (`37e4878a1`)
- **executeur** : RED une delegation OpenCode refusee faute de jeton est reaffectee, pas perdue (4 taches perdues le 19/10) (`d03d63271`)
- **worktree** : RED un worktree bloque est preserve sur preserve/<agent>-<ts> puis repart d'alpha (decision owner : jamais perdu) (`584668a6d`)
- **scorecard** : RED le scorecard juge le diff livre et un diff casse n'est jamais committe (decision owner, ead32585b) (`ca77e190c`)
- **tray** : RED une commande dont l'owner a colle le retour est retiree par l'agent, extrait a l'appui (consigne owner 19/10) (`4ac1d5732`)
- **executeur** : RED verdict automatique d'une delegation ratee (VIDE prouve, infra INCONNU, tests touches REJETEE) (`41ac75e98`)
- **hub** : RED le compteur d'impulsions du hub classe la sonde par est_sonde (un commit n'est pas une sonde) (`5bb49f5b5`)
- **web** : RED page arbre d'evolution de la roadmap (graphe pur, troncature dite, --html par _main) (`cf51108a0`)
- **web** : RED la route /api/roadmap/arbre rend le graphe de la vue roadmap (`0430a3bc9`)
- **roadmap** : RED PUCT v2 ecarte les items en attente owner et les repondeurs occupes, en le disant (`6a651e3d7`)
- **inventaire** : RED un processus perdu pendant l'inventaire est compte illisible (`5029ba9ff`)
- **executeur** : RED un pointeur fichier::symbole ou fichier:ligne n'est pas un artefact absent (`80470d1db`)
- **acp** : RED veille de silence -- une session ACP muette est coupee tot, les signes de vie la repoussent (`54366a284`)
- **proxy** : NR tools et tool_choice traversent intacts le wrapper garde, meme message compresse (decision owner 19/10) (`1a9a2dc93`)
- **executeur** : RED emetteur de transients au tableau noir (panne/vide, dedoublonne, expire_at) + lecteur des actifs (`4276e1f9a`)
- **executeur** : RED interrupteur NOKIDO_VERDICT_AUTO coupe par le conftest (les NR ecrivaient de faux verdicts dans le registre reel) (`77867c7a9`)
- **hamilton** : RED suspendre avant d'arreter, reprise apres calme durable (observation) (`7edef853a`)
- **circadien** : RED tir par fenetre courante -- un rattrapage hors fenetre ne bloque plus la nuit (P0) (`a900a00c0`)
- **secrets** : RED7 le jeton n'atteint ni le detail persiste/emis de l'executeur ni les journaux du client ACP (`e74a6b312`)
- **circadien** : RED OfflineTrainer trouve nokido_agent sous PY314T (quarantaine au premier tir NREM3) (`1b4d8a85c`)
- **free-tier** : RED6 le routeur ecarte un 429 persistant (compteur d'echecs consecutifs au registre) (`72f12aad7`)
- **secrets** : RED7 harness -- le .result.json d'un job CLI ne porte jamais un jeton (`13828db8a`)
- **web** : RED la page arbre est servie par le portail (/roadmap/arbre) (`28969a5b9`)
- **web** : RED chaque noeud de l'arbre porte l'agent qui le travaille (taches en vol) (`4f3803685`)
- **executeur** : RED une sortie AGY SUCCESS a reponse vide n'est pas un succes (faux vert job_3e380d6a) (`f6c6c16b4`)
- **web** : RED une tuile du tableau de bord mene a l'arbre roadmap (`e9df2e7a4`)
- **ci** : RED resume lisible du gate ruff (codes comptes, fichiers) (`00bab96eb`)
- **embed** : RED les requetes directes a :8099 passent par la borne du routeur (voie longue) (`9e012e7f1`)
- **web** : RED vue /swarm/graphe agents -> taches (tasks.db, borne dite) (`3c7b597d3`)
- **essaim** : RED les transitions de tache sont publiees sur le bus (task_running, task_done) (`e01007425`)
- **essaim** : RED une trame M2M conforme est publiee sur le bus (m2m_frame) (`defbe78e2`)
- **free-tier** : RED4 registre unifie des surfaces (schema, liste blanche, drapeau --registre-unifie) (`279b3dc8a`)
- **roadmap** : RED les etats globaux CURRENT_/NEXT_ sortent du denominateur de l'arbre (decision owner) (`0c7b1c9fd`)
- **web** : RED vues roadmap/essaim lisibles et zoomables (retour owner 19/10) (`c8a190cf3`)
- **sauvegarde** : RED l'archive chiffree exporte une table ordinaire au nom voisin d'une table FTS (`e9dd3f06b`)
- **deps** : RED py7zr declare (extra sauvegarde, requirements.txt, garde de licences) (`5635f2738`)
- **web** : RED vraie hierarchie de resolution dans l'arbre roadmap + une seule couche de boutons de zoom (retours owner 19/10) (`9bbfbdf2d`)
- **roadmap** : RED l'arbre fusionne la carte des dependances (docs/roadmap_dependances.json) (`206f88e9a`)
- **essaim** : RED la reclamation d'une tache (voie AGY) publie task_running (`86bb39318`)
- **arene** : RED le merge gate observe l'arene darwinienne sans bloquer (`ce73fdb23`)
- **docker** : RED crawl4ai demarre a la demande par crawl4ai.wanted (`8a5217799`)
- **docker** : RED crawl4ai -- import reel (importorskip sautait) (`fdaf7fff3`)
- **executeur** : RED la reaffectation trace le choix hedoniste en observation (`5fcaeeba5`)
- **hamilton** : RED_1+RED_5 classe portee par l'appel (CRITIQUE admis, DIFFERABLE fail-closed) (`956cc4426`)
- **hamilton** : RED_4 reconcile_jobs signale A_SUSPENDRE le DIFFERABLE vivant sous saturation (`91b299002`)
- **racine** : cliquet -- aucun nouveau module ne derive sa racine de donnees de __file__ (app 245, tools 420) (`f9e4982e1`)
- **hamilton** : RED la fiche d'un run_job porte classe DIFFERABLE (decidee cote hub) (`07a5372a1`)
- **catalogue** : RED la matrice ecarte les couples que le census prouve morts (`94f33a5f7`)
- **essaim** : RED codemod deterministe des chemins d'erreur muets (dry-run) (`244340085`)
- **hamilton** : RED reconcile_jobs au boot du hub (derogation owner 19/10) (`01ccd8d57`)
- RED extracteur de citations LoRA, ask note/cite, portes groupees du plan, traceur d'import (`70ed5d12e`)
- RED levier des portes pondere par la priorite ; session de tracage (pas de purge) (`9443b8e79`)
- **post-commit** : RED l'echec de SKILL.md n'emporte plus les etapes suivantes (cartes, instrumentation, intent drift) (`1af356c6a`)
- **docset** : cliquet des cartes de modules derivees (plafond 73, ne fait que descendre ; artefact absent = INCONNU dit) (`73bf99ff0`)
- **lora** : RED palier 2 -- l'outil rag sert des morceaux citables, le repli BM25 note aussi (derogation owner 19/10) (`9cd426a5d`)
- **executeur** : RED une sortie CLI en panne fournisseur n'est ni un succes ni du travail non committe ; .vibe/ n'est pas du travail (`fd3423508`)
- **vibe** : RED retour a codestral-latest, invariant modele joignable au census, config perimee regeneree (decision owner 19/10) (`985df2ec4`)
- **essaim** : RED le patch du codemod doit s'appliquer avec git (LF ecrit en CRLF sous Windows) (`86eea1e2c`)
- **app** : codemod chemins d'erreur muets, lot 1 app/ (tranche 1) -- except pass/continue journalises en debug avec exc_info, comportement inchange (`c84ab0593`)
- **app** : codemod chemins d'erreur muets, lot 1 app/ (tranche 2, 342 fichiers) -- except pass/continue journalises en debug avec exc_info, comportement inchange (`f01e71f2d`)
- **active-inference** : RED une observation ne relit plus deux fois le meme etat (audit pair 19/10, analyse B) (`99de5b5e1`)
- **self-correction** : RED une panne de la recherche de lecons n'est pas un feu vert (audit pair 19/10, affirmation 2) (`5d531a960`)
- **pairs** : RED une reponse adressee au NOM d'un pair arrive a ses sessions (tache claude.ai apr_1f4408f74c3c9af4 restee unread) (`2eaca4a0c`)
- **curiosite** : RED un capteur de soi casse n'est pas « aucune lacune » (audit pair 19/10, affirmation 1) (`bfb9480c8`)
- **eval-fitness** : RED une baseline absente ou illisible n'est pas « aucune regression » (audit pair 19/10, affirmation 5) (`99eb7f103`)
- **metacognition** : RED parler d'une erreur n'est pas etre une erreur (audit pair 19/10, affirmation 3) (`5150e4453`)
- **tools** : codemod chemins d'erreur muets, lot 2 tools/ (330 fichiers suivis) -- except pass/continue journalises en debug avec exc_info, comportement inchange (`25d0cfa9b`)
- RED observes 19/10 -- essaim cloud au census (owner), pages /forge/* sans jeton (securite), journal endocrine et stabilite (audit F), verrous SQLite comptes (audit 02), DIFFERABLE sur mesure prouvee (pair_4892a3ef0987bab5), TUI [chunk:] (pair_4ab8ef90b633af3f), transient caviarde (pair_1df7144aae22bdf5), reconcile sans effet de bord (pair_0891188ab09db024) (`ce3195004`)
- **hook** : RED une decision owner en attente evoquee en prose sans AskUserQuestion est un ecart (owner 18/10, 2e recidive 19/10) (`63ba8b920`)
- **observabilite** : RED un reveil *.wanted dit qui (pid, job, test, agent, pile) et pourquoi (motif, INCONNU dit) -- owner 19/10 apres un Docker reveille sans auteur lisible (`b950e9993`)
- RED aucun test ne reveille Docker ni n'ecrit dans un registre vivant ; la provenance porte le traceparent W3C, s'inscrit au registre des intentions et au registre des logs (owner 19/10) (`4ec0c9dd0`)
- **essaim** : RED corrige -- l'essaim passe par forge_agent_proxy._PROVIDERS (pas le registre du routeur) : porteurs par hote d'API, membres provider:id_brut (`1da121b2a`)
- **regulation** : RED pression disque regulee -- capteur disque.occupation_pct sans effecteur (owner 19/10, disque 100 %) (`1a69eec84`)
- **regulation** : RED fuite de handles hors corps nommee, pente mesuree, remede audio-relancer sans console admin (owner 19/10) (`8ed68d3a4`)
- **rag** : RED meta a la demande en mode dense delegue -- le hub relisait le texte de 1,15 M chunks (46,5 Go) a chaque recharge, 7 fois le 19/10 (`7a80c8ae7`)
- **docker** : RED decision owner crawl4ai -- restart:no + memoire bornee posees au demarrage, image epinglee par empreinte (derive dite, jamais adoptee) (`cfd9ba129`)
- **web_hub** : RED page LOCALE de relecture owner du jeu de reference RAG (54 questions, verdicts filtres et fusionnes, routes wired_routes) (`60eba2f19`)
- **securite** : liste blanche des routes emettrices de credential VIDEE -- /forge/debate|graph|recon ne servent plus de jeton depuis 5fb4c1c11 ; garde strict, contre-epreuve inversee (`d72c8e395`)
- **erreurs** : un seul chemin d'erreur nomme (forge_trace_context.appeler_sans_lever) pour 2 reinitialisations de contexte et 4 log_fn de gestionnaires -- cliquet de duplication au vert (`45c759d97`)
- **regulation** : RED executif Hamilton ARME pour la RAM (decision owner 19/10) -- DIFFERABLE du plus gros jusqu'au besoin, hors corps rien, vetos, reprise apres calme, tick a chaque cycle (`277e9732a`)
- **ci** : RED la liste --impacte relative se lit contre la racine, pas le cwd du hub (`6b4c8a614`)
- **regulation** : RED aucun sampler de ressources ne demarre dans pytest (`860e06789`)
- **merge_gate** : RED reconciliation atomique et motif de refus lisible (`56c3f76f8`)
- **mutation-ratchet** : tuer 5 survivants booleen/comparaison sur les 3 surfaces critiques (OPENCODE_GPTOSS job_c67eb508) (`1ad5425fd`)
- **self_correction** : RED preflight_check_verbose dit ses pannes comme son jumeau (`9bdf9fcc4`)
- **merge_gate** : RED integrer une sauvegarde d'executeur par la porte gouvernee (`8cb9a5540`)
- **hamilton** : RED le chemin de confiance porte sa classe, ensure_service et docker ensure-daemon sont CRITIQUE (`f36c1f0f2`)
- **search_replace** : RED generer des blocs SEARCH/REPLACE verifies entre alpha et une sauvegarde d'executeur (`54ec21f60`)
- **router** : RED le routeur ecarte un slot a capacite FRAICHE epuisee, jamais sur un inconnu (`16db1c9f3`)
- **ordres_bureau** : RED un dialogue d'accord expire laisse au tray la commande que l'owner lancera (`664fe287b`)
- **ci_proof** : extra_vide hermetique -- la reconciliation du lock n'est pas son contrat (`af9f3e981`)
- **ordres_bureau** : le NR du repli tray n'ecrit plus dans le vrai journal du hub (`791088f35`)
- **regulation** : RED un organe du corps qui gonfle par rapport a sa propre baseline est detecte (`c96172d24`)
- **regulation** : marquer muet-ok trois continue deja justifies (pente handles, regulation disque) (`fa635b194`)
- **arene** : RED l'arene observe les integrations reelles (reconciliation), pas seulement merger() (`9d60e0cbd`)
- **regulation** : RED un hub qui gonfle est dit au pilote (efferent de gonflement_organe) (`b586e09c2`)
- **scorecard** : RED des NR livres dont la mesure est illisible ne font pas un ROUGE (G2) (`6386b64e5`)

### Autres
- integre(?): docs(audit): verification des affirmations du README et de ses redirections (AGY, demande owner 19/10) -- RAM 8 GB contre 11,7 Go mesures, 6 liens de langue morts, chiffres figes depuis septembre (reconcilie c7a0d735d, fichiers nommes seuls) (`beefb1549`)
- integre(?): docs(audit): enquete executeurs NON LIVRE (AGY) -- commit du superviseur court-circuite par intention d'erreur et scorecard ; travail preserve dans preserve/opencode_* ; correctif G1-G4 propose (reconcilie 20050dbda, fichiers nommes seuls) (`9e8a23883`)
- integre(?): docs(rapports): regles de gestion par organe (AGY, methode dev par couches etape 1) -- 15 organes, 41 regles executables, 28 ecrites non cablees (reconcilie d1d3a249c, fichiers nommes seuls) (`054de4d7d`)
- integre(?): docs(audit): CI 6 Go = liste --impacte illisible (cwd du hub) + sampler autostart dans pytest (OPENCODE_GPTOSS job_e38b27f7) (reconcilie 2028c8e14, fichiers nommes seuls) (`60bcd9158`)
- integre(OPENCODE_GLM): docs(audit): le routeur capte la capacite observee mais ne la lit jamais au choix du provider (p2_capacite_fournisseur_observee) (reconcilie 246846489, fichiers nommes seuls) (`f1ccaafd8`)


<!-- changelog: ab17efaae..bf45eb6af -->
## 2026-10-19 — alpha `ab17efaae..bf45eb6af` (338 commits)

### Nouveautés
- **web_hub** : Option L recablee, applyFeatureFlags + refreshAll sur /dashboard (`9679f9505`)
- **searxng** : le keeper fait tourner la secret_key sans l'afficher, --rotate-secret (GREEN) (`f6c346aaa`)
- **searxng** : moteurs a API (github, arxiv, semantic scholar) dans general, --ensure-engines-api (GREEN) (`ccb86799b`)
- **roadmap** : applicateur des verifications verse dans le depot, cloture sur preuve, PERIME gere (`60adf3f70`)
- **roadmap** : une cle du tableau noir prouve un remplacement PERIME (GREEN) (`88cb0e285`)
- **epistemique** : reevaluer mesure_seule, les verdicts du juge qualifie se mesurent avant toute promotion (GREEN) (`564849e08`)
- **epistemique** : --rejuger-supports, re-jugement qualifie des supports en mesure seule (GREEN) (`50f4c23aa`)
- **executeurs** : 4 instances OpenCode modele par defaut supplementaires (owner : multiplier) (GREEN) (`434fcc516`)
- **epistemique** : accord inter-juges sur echantillon avant toute promotion, --accord-inter-juges (GREEN) (`7cd81e011`)
- **epistemique** : second juge local7b et --juge2 pour l'accord inter-juges (GREEN) (`94193763a`)
- **regulation** : travail_differe -- la coagulation differe sa passe lourde pendant un bail actif (GREEN de cea48997d) (`a777e9b79`)
- **veille** : la veille RSS confronte ses alertes aux imports reels via forge_diff_analyzer (C_06c, decision owner 18/10) (`4e1dd4077`)
- **boucle-a** : taux de repli reussi apres refus, domaine executeurs (mesure de base 0/2) (`b9b2a2cb5`)
- **circadien** : firePhase reveille ses organes a la demande, IngestDaemon et MemoryConsolidator rallumes (GREEN de 8705890be) (`f2b8fbac9`)
- **rsi** : embed.max_workers declare reglage L1 officiel, lu strictement par embed_batch_fast (GREEN de 6c77e1878, RSI action 4) (`e50d75968`)
- **rsi** : convergence_rsi -- repetition, essais par amelioration (gain HORS bruit relu dans la trace), conversion triage->juge ; temoin C0 = 0 amelioration validee (`614e5d0b4`)
- **reconciliation** : le merge gate integre un commit d'executeur relu par ses seuls fichiers nommes, restes ecartes et dits, dry-run par defaut (decision owner 18/10) (`7972c5a69`)
- **rsi** : pont ombre etape 1 -- selection du dossier A_TRAITER le plus recurrent, jamais un dossier deja soumis (decision owner 18/10) (`e88cb5d53`)
- **executor** : palier d'executeurs par taille, reaffectation sur motif de livraison, git status refuse hors racine de worktree (`2630156af`)
- **rsi** : pont ombre en liste blanche (MUTATION_CODE_JUGEE seul) + file owner ; plan marque historique hors unmet_intention (`905401dc3`)
- **roadmap** : arbre d'evolution --arbre en liste blanche (livraison OPENCODE_NEMOTRON job_094dea4e, non commitee par l'executeur, integree et relue) (`c7e1f498e`)
- **effort** : le routeur LLM emet token_events a chaque appel reussi (GREEN de 1b8e7a4fd) (`6d0e68942`)
- **swarm** : phase REDUCE deterministe forge_swarm_reducer, branchee sur les deux sorties de run_forge_swarm (GREEN de eb780d081) (`829681aa8`)
- **veille** : rejeu cible des releases perdues C_06b-4 (GREEN de 583d3ff87) (`43bd684ba`)
- **juge** : contrat de metrique (nom, valeur, bruit, sens MIN/MAX) dans juger_gain, correction eliminatoire (GREEN de dd849efa9) (`621f9f73a`)
- **rsi** : L1 juge une dimension a minimiser -- orientation MIN/MAX par dimension, inconnue = ecart (GREEN de 0ab2bad48) (`e5f609d20`)
- **juge** : capsule d'autopsie tracable et bornee ; mesurer garde l'extrait des echecs (GREEN de f512859a7) (`a4335129b`)
- **juge** : chaque verdict de juger_module_avec_gain porte sa capsule d'autopsie (GREEN de 55c791034) (`9998e6000`)
- **mutation** : la capsule d'autopsie du juge est reinjectee au tour suivant (GREEN de e800079eb) (`ffcc42b45`)
- **merge-gate** : oracle gele + promotion sur preuve independante (GREEN de 3a4831719) (`9294bebc8`)
- **rsi** : ratio REM et decision de ralentir l'exploration ; convergence lit l'orientation (GREEN de 37baf061c) (`ed9a3b57a`)
- **coeur** : capteur d'effort LLM et adrenaline graduee TTL 180 s (GREEN de 61b996477) (`b2f8e4a65`)
- **guet** : une archive Takeout mise de cote consigne sa structure, jamais son contenu (GREEN de e23f46357) (`61dca291d`)
- **pair** : journal du consentement OAuth et etat des demandes en attente (GREEN de 28e6c3ff9) (`5bd04971e`)
- **secrets** : coffre de test isole sous pytest seul ; test_hub_n verse en suite pure (GREEN de 7a6045229) (`eb51ea95f`)
- **veille** : texte PyPI enrichi de metadonnees reelles, veille normale et rejeu (GREEN de 6877eb8bc) (`fd4f3df6a`)
- **hamilton** : GREEN classe_hamilton (liste blanche VITAL/UTILE/DIFFERABLE) et ordre_delestage (SOI seulement, motif par decision) (`1980f8c89`)
- **hamilton** : GREEN plan_hamilton en OBSERVATION journalise a chaque delestage doux (hamilton_observe), la liste figee decide seule (`9f06c9d19`)
- **inventaire** : GREEN famille protheses regroupee dans collect() et memoire refusee rendue None (UNKNOWN != 0) (`fb8fd0858`)
- **gate** : GREEN est_sonde -- pytest, git d'ecriture et Bash git ne comptent plus comme sondes d'impulsion (decision owner, reste en observer) (`4ce670728`)
- **embed** : GREEN les fragments tronques par :8099 sont inscrits avec leur id (ids du lot en contextvar), le drain passe ses ids -- voie longue etape 1 (`75dac7e43`)
- **session** : GREEN la file owner du pont ombre (file_owner_ombre, dormante) est dite au demarrage de chaque session avec ses cibles ; registre illisible = ILLISIBLE (`cf8608c18`)
- **motivation** : GREEN recompense par resultat -- plaisir moins douleur, force par repondeur et classe, ordre hedoniste ; le corps sent via reward/punish (demande owner) (`0022a37b5`)
- **motivation** : GREEN --verdict et --force au point d'entree de forge_motivation : tout CLI consigne un resultat verifie et lit la force des repondeurs (`14d7610b5`)
- **roadmap** : GREEN planificateur AlphaGo -- PUCT (item x repondeur) sur la force mesuree, duel P0/P1 de code, --plan en OBSERVATION journalise (`08dec66f0`)
- **worktree** : GREEN un recalage impossible preserve tout l'etat sur preserve/<agent>-<ts> puis repart d'alpha (decision owner : jamais perdu) (`63fd216d3`)
- **scorecard** : GREEN juge du diff livre (pose par l'owner) + l'executeur refuse de committer un diff REJECTED ; Vibe passe sur mistral-medium-latest (`2db0d57de`)
- **tray** : GREEN un agent retire une commande du tray sur le retour colle par l'owner (extrait scanne, fail-closed), sinon refus comme avant (`6fa2936f7`)
- **web** : GREEN arbre d'evolution de la roadmap sur graph_viz (vue roadmap, --html autonome) (`01a5e6b4a`)
- **web** : GREEN route /api/roadmap/arbre pour la vue roadmap de graph_viz (wired_routes, app.py intact) (`59298b843`)
- **roadmap** : GREEN PUCT v2 ecarte les items en attente owner et les repondeurs en vol (dit attente_owner, occupes) (`061ebbc2a`)
- **executeur** : GREEN verdict automatique d'une delegation ratee + pointeur fichier::symbole juge sur le fichier (`bd1665c2b`)
- **acp** : GREEN veille de silence -- session OpenCode muette 300 s coupee (SilenceACP, TimeoutError) (`9f0a75b3b`)
- **executeur** : GREEN emetteur de transients (panne/vide) au tableau noir + interrupteur NOKIDO_VERDICT_AUTO coupe dans les NR (`340988789`)
- **hamilton** : GREEN pause avant arret et reprise apres calme durable, journalises en observation (`7d4238311`)
- **free-tier** : GREEN RED6 compteur d'echecs consecutifs et eviction du 429 persistant (seuil 3, 6 h) (`9dd4f4706`)
- **web** : GREEN page /roadmap/arbre servie par le portail (graph_viz vue roadmap) (`388e2b489`)
- **web** : GREEN agent porteur par noeud de l'arbre roadmap ; test_dashboard_html independant de l'etat vivant de la tuile graph (`cc6d9ef96`)
- **web** : GREEN tuile « Arbre roadmap » du tableau de bord vers /roadmap/arbre (derogation owner) (`d137e8b8d`)
- **ci** : GREEN resume lisible du gate ruff (codes comptes, fichiers) apres le gate (`ba96db66e`)
- **web** : GREEN vue /swarm/graphe agents -> taches (tasks.db, lecture seule, borne dite) sur le gabarit vis-network (`10b7cf1dd`)
- **essaim** : GREEN l'executeur publie task_running / task_done sur le bus (miroir reflexion.jsonl) ; coupe dans les NR (`090f4fb1d`)
- **essaim** : GREEN une trame M2M conforme est publiee sur le bus (m2m_frame) ; coupe dans les NR (`dacadf16d`)
- **free-tier** : GREEN RED4 registre unifie des surfaces (--registre-unifie, liste blanche, None si non mesure) (`6c21868a0`)
- **roadmap** : GREEN CURRENT_/NEXT_ hors du denominateur de l'arbre, nommes dans etats_globaux_exclus (decision owner) (`bbf44177d`)
- **sauvegarde** : integrer l'archive chiffree en flux (archive-flux / archive-verifier / archive-restaurer) depuis preserve/opencode_gptoss (`1f4ba7d2e`)
- **web** : GREEN arbre roadmap = hierarchie de resolution (citations -> aretes debloque, sans cycle) + une seule couche de boutons de zoom (`6aa2caf9a`)
- **roadmap** : GREEN l'arbre fusionne la carte des dependances docs/roadmap_dependances.json (inconnues ecartees et comptees) (`b143ff555`)
- **essaim** : GREEN la reclamation publie task_running (voie AGY) (`8da804a32`)
- **arene** : GREEN le merge gate journalise l'avis de l'arene en observation (jamais bloquant) (`312aa797c`)
- **docker** : GREEN crawl4ai.wanted -- le keeper demarre le conteneur existant a la demande, l'outil de crawl le reclame (`4140c9833`)
- **executeur** : GREEN la reaffectation trace le choix hedoniste (observation, decision inchangee) (`f77cb750f`)
- **hamilton** : GREEN_1+5 spawn_as_sandbox porte la classe (CRITIQUE hors gate, DIFFERABLE refuse sans mesure, INCONNU=NORMAL) (`891f312ef`)
- **hamilton** : GREEN_4 reconcile_jobs signale A_SUSPENDRE le DIFFERABLE survivant (jamais de kill) (`faa2b5b5a`)
- **hamilton** : GREEN la fiche d'un run_job porte classe DIFFERABLE (reconcile_jobs la lit) (`d8a537b9c`)
- **catalogue** : GREEN voies_joignables ecarte et nomme les couples que le census prouve morts (`73dcbf945`)
- **essaim** : GREEN codemod deterministe des chemins muets -- propose un patch, n'ecrit jamais la source (`f8706cde0`)
- **hamilton** : GREEN reconcile_jobs au boot du hub, en fond (derogation owner 19/10) (`f51fb4cbc`)
- GREEN citations LoRA (ask note et marque les morceaux cites), portes groupees par levier dans plan_puct, traceur d'import --trace-import (`cb5290873`)
- GREEN levier des portes pondere par _POIDS_PRIORITE ; session de tracage commune aux workers, lire_derniere_session (`defaadab2`)
- **lora** : GREEN palier 2 -- l'outil rag marque [chunk:id], pied [rag_recherche:rid], le repli BM25 note aussi (derogation owner 19/10) (`fdb5ea7be`)
- **vibe** : GREEN retour a codestral-latest ; invariant bloquant modele hors quota au census (reaffectation nommee) ; config perimee de l'executeur regeneree (`d395a27ee`)
- **observabilite** : GREEN provenance des reveils (table provenances, qui_a_reveille, --qui) + journal date des secretions et stabilite() (audit F, observation) au point de passage emit_signal (`acf8e4035`)
- **observabilite** : GREEN write_retry compte reprises et abandons sur verrou par producteur (audit 02, base dediee) ; NR du 19/10 declares dans PURE_TESTS (`01106d8d4`)
- **regulation** : GREEN la pression disque se regule -- executif Hamilton par debit d'E/S, fenetre de saturation, pause avant arret, reprise apres calme (owner 19/10, disque 100 %) (`2ada517d9`)
- **regulation** : GREEN ordre bureau audio-relancer (tray + UAC) et remedes hors corps proposes (audiodg -> audio-relancer, NEED_HUMAN_APPROVAL) (`2b36b46a3`)
- **regulation** : GREEN fuites de handles hors corps -- pente mesuree sur fenetre (absente, jamais 0), fuyards nommes, remede propose une fois par 6 h (owner 19/10) (`37861343e`)
- **docker** : GREEN decision owner crawl4ai -- docker update --restart=no + memoire bornee (NOKIDO_CRAWL4AI_MEM, 3g) au demarrage a la demande, image epinglee par empreinte (derive dite) (`bf45eb6af`)

### Corrections
- **hook** : post-commit replie son journal sur sandbox/logs au lieu d'abandonner en silence (GREEN) (`f7ee3c8e6`)
- **ci** : archi-lint juge la mesure deportee sous compte owner, fin de l'anergie (GREEN) (`85e3630d7`)
- **semgrep** : regle no-anthropic-api-direct analysable (from anthropic import \$X) (`09a20f48a`)
- **archi-lint** : meme perimetre que golden-rules, _attic exclu (GREEN) (`8dd19568c`)
- **memoire** : le bloc proprioceptif date chaque ligne du bilan (GREEN) (`6f6dfec3b`)
- **whoami** : un service desactive par politique et arrete n'est plus degrade (GREEN, derogation owner) (`b5e14f086`)
- **routeur** : les veilles au pluriel et les depots GitHub trouvent leur skill et leur outil (GREEN) (`66694b52d`)
- **epistemique** : le rejugement mesure vise tous les verdicts du juge local (GREEN) (`41c79d25d`)
- **deps** : tokenizers 0.23.0, la version exigee par transformers 5.10.1 (GREEN) (`23ae4a48a`)
- **roadmap** : rapport de lot absent au commit = rc 2 dit, plus de JSONDecodeError (`81d3d4d38`)
- **test** : test_espace_illisible ne depend plus d'une sonde systeme reelle (integre 9aac407b0 de WORKER_CODE) (`fe63640af`)
- **rsi** : une reference de mesure vide interdit l'acte L1, abstention sans frein (GREEN de 611f0d676) (`e53e8955a`)
- **epistemique** : une paire de meme source est ecartee avant le juge et comptee (GREEN de bcb9df878) (`d1d4adbd0`)
- **guet** : le bilan JSON de l'ingestion GitHub (inserted) est lu, 0 = VIDE (`e87ba4105`)
- **rsi** : SURVIT != AMELIORE en L1 -- un reglage sans gain hors bruit est defait et prouve, sans frein (audit 18/10, decision owner) (`488896fc8`)
- **executeur** : Codex, Vibe et OpenCode excluent du commit les fichiers sales d'avant la tache (90bc00bee en balayait 6) (`bcc388fbf`)
- **rsi** : l'oscillateur L1 lit les verdicts passes et sature un reglage sans gain des deux cotes (audit 18/10) (`224d1e07d`)
- **boucles** : _llamacpp_chat sonde :8080 a 1 s (cache 60 s) et se replie sur Ollama :11434 au lieu d'attendre 30 s (audit 18/10) (`c2a472a82`)
- **juge** : ledger horodate, cause des REFUSE renseignee, banc etiquete qualification et exclu des taux avec l'historique (audit 18/10) (`626dabd20`)
- **cli-route** : un CLI route ET autonome est isole en worktree par defaut, off explicite respecte (audit 18/10, decision owner) (`51dcf7d30`)
- **ctl** : wake appelle POST /supervisor/service/start/<nom>, la route /wake n'existe pas (integre cafdbae37 de NEMOTRON) (`93f3c5fac`)
- **reconciliation** : sortie pytest lue avec errors=replace (signale par le gate firehose) (`4a08c46af`)
- **rsi** : le pont ombre ne retient un dossier que si son DERNIER reexamen est A_TRAITER (510f1aa5307f etait passe INDETERMINE) (`c4606ff85`)
- **consolidator** : amorce de la racine du depot (GREEN de 2d8f279dc) -- NokidoMemoryConsolidator ne crashe plus au lancement par chemin (`abb5e3f88`)
- **veille** : anti-doublon du rejeu dans rag_chunks_fts, par en-tete propre et par genre (temoins positifs reels) (`314b2e12e`)
- **veille** : l'anti-doublon du rejeu reconnait l'en-tete encode des tags a caracteres speciaux (langchain-core%3D%3D1.6.3) (`cf3244619`)
- **executor** : le travail d'une session OpenCode en echec est preserve sur la branche agent, marque INACHEVE (GREEN de 429b931f8) (`8141a16bc`)
- **effort** : call_cascade emet aussi token_events (GREEN du NR structurel) (`ce9af8950`)
- **rss-watch** : entree absente de la derniere passe = PERIMEE, jamais lue comme courante (GREEN de 4c19f61ff) (`1165cd211`)
- **intentions** : GREEN declare_wanted lit SANDBOX_INTENTIONS a chaque appel, les NR n'ecrivent plus dans le vrai sandbox (audit RAM) (`2ee65b530`)
- **lanceurs** : GREEN le demarrage ne reveille plus NokidoLlamaNative (~7 Go a chaque relance depuis le 15/10) ; appels au superviseur nommes NOKIDO_START/STOP (`d5821d3a3`)
- **keeper** : GREEN l'arret du drain n'est plus redemande sur le battement du processus deja arrete (471 ordres/5 min), un refus est retente (`758478257`)
- **gate** : GREEN le test de rafale redirige NOKIDO_GATE_JOURNAL, le journal reel ne mesure plus la suite de tests (`e6c365dbf`)
- **evolution** : GREEN le detecteur d'ecarts doc/code borne les noms de module -- plus de faux positifs test_ et .pyc dans la file owner (`087dd9148`)
- **embed** : journaliser l'erreur de lecture du secret MODAL_ENDPOINT_ENV (`a9f2bf782`)
- **gate** : GREEN le conseil subprocess dit sa condition -- permis sous le compte bac a sable (parite shell), refuse seulement hors (`be464d877`)
- **motivation** : expliciter les chemins d'erreur muets via logger.debug et muet-ok (`6e6cc8cd3`)
- **roadmap** : GREEN --plan ecrit son arbre dans sandbox/workspace (docs/ refuse au compte bac a sable) (`9f5c61092`)
- **executeur** : reaffectation d'un agent delegue jamais vers AGY, Vibe sans lecture de skills, _reaffecter tolere une tache sans agent (`04f379eab`)
- **executeur** : GREEN une delegation OpenCode refusee faute de jeton est reaffectee au palier ecrit, plus close en silence (`2e4c121f8`)
- **hook** : expliciter les exceptions muettes du capability-gate et tracer les etats perdus sur stderr (`087375355`)
- **hook** : marqueurs muet-ok sur la ligne except (forme lue par le gate de recidive), nudges du gate marques (`192354ea8`)
- **roadmap** : marquer muet-ok les deux replis du keeper (livraison Mistral ead32585b rejetee : indentation cassee) (`2277bc128`)
- **hub** : GREEN le compteur d'impulsions classe la sonde par est_sonde, comme le hook (derogation owner 18/10) (`0fec25ac6`)
- **inventaire** : GREEN un processus perdu pendant l'inventaire est compte illisible, jamais saute (`4c9aafcee`)
- **circadien** : GREEN tir par fenetre courante (doitTirer) -- un rattrapage hors fenetre ne bloque plus la nuit (P0) (`31999b686`)
- **secrets** : GREEN RED7 -- detail de delegation et journaux ACP caviardes par le redacteur existant (forge_log_redact) (`b38032ffa`)
- **circadien** : GREEN OfflineTrainer pose la racine du depot (nokido_agent) sous PY314T (`9e0ae9e0e`)
- **secrets** : GREEN RED7 harness -- output/screen/error caviardes avant le .result.json (`07fba211a`)
- **executeur** : GREEN lire_sortie_agy -- SUCCESS a reponse vide = echec nommant les refus du bac (faux vert job_3e380d6a) (`6775afd9d`)
- **embed** : GREEN requetes directes a :8099 bornees par le routeur (epistemic_veille, recherche dense du registre ; derogation owner) (`7c2498e1f`)
- **web** : GREEN vues roadmap/essaim lisibles et zoomables (zoom branche partout, forces figees, boites, clic-zoom, recherche) (`00b1f9dbd`)
- **sauvegarde** : GREEN seules les tables d'ombre FTS sont ecartees de l'archive chiffree (`fa0aba3a8`)
- **deps** : GREEN py7zr declare (extra sauvegarde, requirements.txt 1.1.4) + manifestes rescelles (`97078dfc8`)
- **trace_import** : les lignes illisibles ecartees sont comptees et dites (`60cacec5e`)
- **post-commit** : GREEN l'etape SKILL.md est non bloquante -- les cartes de modules se regenerent a nouveau au commit (`1567769ee`)
- **executeur** : GREEN une panne fournisseur en tete de sortie CLI n'est plus un succes, le motif la nomme ; .vibe/ et la config d'agent ne comptent plus comme travail (`4ed8e1c68`)
- **essaim** : GREEN le patch du codemod s'ecrit en LF et preserve les CRLF reels -- git apply l'accepte (`fc3623ca4`)
- **self-correction** : GREEN preflight_check dit [PREFLIGHT ILLISIBLE] quand FTS5 et LIKE sont en panne ; chaque niveau note sa panne (`07889a06a`)
- **pairs** : GREEN lire_reponses releve aussi PAIR:<nom du pair> (registre OAuth), jamais la boite d'un autre pair (`4e7d43d7a`)
- **curiosite** : GREEN capteur de soi casse = lacune capteur_illisible (priorite 9, sans gabarit de veille) (`8131ddeae`)
- **eval-fitness** : GREEN baseline qualifiee -- ABSENTE/ILLISIBLE = regressions None, illisible GELEE, disparus nommes, peremption 14 j (`d4a56303a`)
- **metacognition** : GREEN motifs erreur/aucun resultat ancres en tete de reponse (mention != echec) ; NR declares en CI (`c7823e04e`)
- **hook** : GREEN garde decision owner en prose dans le hook Stop -- OBSERVATION (journal sandbox/hooks/stop_decision_owner_prose.jsonl), bloquant seulement sous NOKIDO_GARDE_DECISION_PROSE=bloquant (decision owner 19/10) (`a5593f6d0`)
- **observabilite** : GREEN isolation harnais des reveils et registres (drapeaux Docker/crawl4ai, couplage, timecode) ; provenance + traceparent inscrite au registre des intentions ; emissions_journal et provenances au registre des logs (purge 14 j / 90 j) (`476fb31fb`)
- **securite** : GREEN /forge/debate, /forge/graph, /forge/recon ne servent plus aucun jeton (route anonyme) ; les pages le demandent une fois par onglet (sessionStorage) -- decision owner 19/10, releve claude.ai ; rotation FORGE_TOKEN_CLAUDE a suivre (`5fb4c1c11`)
- GREEN TUI lit la forme [chunk:] + pied [rag_recherche:] (pair_4ab8ef90b633af3f) ; transient caviarde et panne en tete seulement (VIDE ne se masque plus derriere un 429 cite) (pair_1df7144aae22bdf5) (`656e8320a`)
- **hamilton** : GREEN reconcile sans effet de bord (etat_ressources sans eviction ni journal, incidents au boot remontes) (pair_0891188ab09db024) ; DIFFERABLE refuse sur mesure non prouvee, liste blanche ram_pct/ram_total (pair_4892a3ef0987bab5) (`c264ca8e4`)
- **regulation** : GREEN le resume d'attribution nomme les detenteurs de handles avant la coupe du journal (audiodg 690705 etait coupe) (`56b6cd3fa`)
- **regulation** : chemins d'erreur du total disque marques muet-ok -- leur illisibilite est dite par le verdict ILLISIBLE (`f0791c424`)
- **restore** : forge_restore_from_head reecrit EN PLACE depuis HEAD quand le checkout est refuse (unlink) -- l'outil echouait sur le cas meme qu'il devait contourner (`90a5cedd4`)
- **rag** : GREEN meta a la demande en mode dense delegue -- le cache ne relit plus le texte de 1,15 M chunks (46,5 Go) a chaque recharge ; source/domaine/texte des seuls candidats lus par cle (owner 19/10, disque 100 %) (`449ef9c8c`)

### Performance
- **introspect** : un git grep par symbole pour callers+definitions, rg absent sonde une fois (GREEN) (`aa72c5f62`)
- **introspect** : les mots candidats prefiltres en un seul git grep (GREEN) (`ebbe6e927`)
- **callgraph** : index persistant entre processus (integre 332030813 de NEMOTRON, GREEN de c8072bbe9) (`de5b42186`)
- **panorama** : cache d'imports persistant entre processus (integre 85cc404d9 de NEMOTRON, GREEN de 9356d4517) -- introspect a froid 13,65 s -> 2,0 s avec l'index callgraph (`a6283ba55`)
- **active-inference** : GREEN signal_z recoit la prediction deja lue -- une connexion SQLite de moins par observation, resultat identique (`ded7d1a04`)

### Documentation
- **skill** : veille-rapide nomme forge_ingest_github_repo pour un depot GitHub (`f0247159f`)
- **veille** : economie de tokens des CLI payants, mesure AB-RESULTS et ecarts Nokido (`757a66fed`)
- **methode** : protocole de mesure des methodes de dev par couche (seuils couches 2-3 proposes a l'owner) (`d9e81e836`)
- **specs** : supervisor_phase8_plan marque plan historique (decision owner 18/10) (`09332be40`)
- **rapports** : enquete lecture seule ponts web ChatGPT/Gemini 20261018 (livree par OPENCODE_NEMOTRON, job_e2552d1b) (`55ec0a688`)
- **roadmap** : forge_gitgrasp non construit, gele au 18/10 (decision owner, instruction des ecarts doc/code) (`926b29005`)
- **benchmarks** : protocole A/B harness lift a 3 colonnes, metriques et seuils fixes avant mesure (`ced90e975`)
- **rapports** : matrice de capacites -- skills de Mistral Vibe NATIF, APPEL_PROUVE (31 skill.read dates du 18/10) (`6b951fe63`)
- **benchmarks** : tirage rejouable des 30 taches A/B (graine 20261019, pools prouves a la source, ecarts dits) (`b613015f5`)
- **roadmap** : carte des dependances (25 aretes proposees par AGY job_3bb4a252, relues) (`86816c5d2`)
- **methode** : golden dataset couche 3 (54 q, 8 domaines) construit par AGY 47d8546b2 -- sources verifiees par id ; relecture owner en attente (`1df4c9876`)
- **readme** : 17 extras (sauvegarde/py7zr ajoute le 19/10) -- gate capacites README vs code realigne (`6330c98d7`)
- **audit** : rapports AGY verifies -- RCA lecture disque du hub au boot (rag-dense-prewarm) et audit E routage demande vs servi (`71ff63262`)
- **readme** : RAM et disque mesures -- 24 GB recommandes (~12 GB prives mesures pour l'organisme complet), ~50 GB de disque (RAG ~47 GB) au lieu de 8 GB / 2 GB (owner 19/10) (`17016c93e`)

### Maintenance
- **nr** : archi-lint juge la mesure deportee sous compte owner (RED) (`251bb399c`)
- **nr** : le hook post-commit ne s'abandonne plus en silence sur journal refuse (RED) (`2e139d3c0`)
- **hub** : test_hub_l suit les cartes reelles ; feature_ctf/tui geles ; 1re mesure archi-lint owner (`c1ba20bfd`)
- **nr** : archi-lint exclut _attic comme golden-rules (RED) (`1c907ed55`)
- **nr** : le bloc proprioceptif date chaque ligne du bilan (RED) (`0408a5956`)
- **whoami** : un service desactive par politique et arrete n'est pas degrade (RED) (`7c08b81e7`)
- **nr** : introspect, un git grep par symbole et rg absent sonde une fois (RED) (`e54488fd5`)
- **nr** : le routeur d'intention attrape les phrases owner ratees le 18/10 (RED) (`ab9ca4a01`)
- **nr** : introspect prefiltre les mots candidats en un seul git grep (RED) (`7e7ffa7e8`)
- **nr** : rotation de la secret_key SearXNG par le keeper (RED) (`101305bc7`)
- **nr** : SearXNG porte des moteurs a API dans general (RED) (`bc119b8c3`)
- **nr** : une cle du tableau noir prouve un remplacement PERIME (RED) (`1f10c47c4`)
- **epistemique** : le rejugement mesure sans promouvoir ni fermer (RED) (`38305f4c9`)
- **epistemique** : rejuger les supports en mesure seule (RED) (`389779546`)
- **epistemique** : le rejugement vise tous les verdicts du juge local (RED) (`057411008`)
- **executeurs** : au moins 4 instances OpenCode par defaut, chacune son service (RED) (`98cab7016`)
- **deps** : le lock respecte la contrainte de transformers sur tokenizers (RED) (`b7d156003`)
- **epistemique** : accord inter-juges sur echantillon avant promotion (RED) (`5a5d68347`)
- **epistemique** : second juge local plus grand, cerebras muet 10/10 (RED) (`d187c287e`)
- **red** : le circadien reveille ses organes a la demande (decision owner 18/10) (`8705890be`)
- **red** : le juge epistemique n'est jamais appele sur deux assertions de la meme source (`bcb9df878`)
- **nr** : la CI de reference prend son bail sous CI_REFERENCE, jamais SERVICES (`2c2ef7197`)
- **red** : une reference de mesure vide interdit l'acte L1 (cause de l'arret RSI du 15/10) (`611f0d676`)
- **red** : la coagulation differe sa passe lourde pendant un bail prioritaire actif (travail_differe) (`cea48997d`)
- **nr** : cliquet des ecrivains nus du RAG (app 40, tools 73), decision owner C_06 (`eb4f52c9f`)
- **red** : une tache non livree est reaffectee par le corps (_motif_reaffectation_apres -> _reaffecter) (`931881aea`)
- **red** : le cache d'imports du panorama survit au processus (cout a froid d'introspect 13,6 s, profil 18/10) (`9356d4517`)
- **red** : l'index callers/definitions survit au processus (_persister_index, cout a froid 6,9 s) (`c8072bbe9`)
- **coagulation** : repli muet de travail_differe marque avec sa raison (`ab9a37378`)
- **red** : embed.max_workers declare en reglage L1, lu strictement par le chemin reel (RSI action 4, decision owner) (`6c77e1878`)
- **red** : lot 1 de migration des ecrivains RAG nus de app/ (4 modules, 8 instructions) (`a98d010b5`)
- **ci** : declare les NR circadien, exclusion du commit executeur et index callgraph (`58dd9b04a`)
- **red** : palier d'executeurs par taille et capacite d'ecriture (decision owner 18/10) (`d6ed0538b`)
- **rag** : lot 1 des ecrivains nus de app/ passe par write_retry/open_writer, cliquet app 40 -> 32 (integre c4f627a9f de GPTOSS, GREEN de a98d010b5) (`94ce5f320`)
- **rsi** : RED pont ombre en liste blanche machine + file owner ; plan historique hors intention (`ffdf99a51`)
- **ci** : declare 17 NR du 18/10 (executeur, RSI L1, pont ombre, plan historique, integration) (`32668a769`)
- **ci** : isole test_router_dt_dimension_modele (crash natif pyarrow a l'import tardif, 2e occurrence 18/10) (`2043245d3`)
- **hub_web** : aligne sur la page actuelle (decision owner 18/10) et verse dans la suite pure (`c75b33b04`)
- **rag** : lot 2 des ecrivains nus de app/ passe par write_retry/open_writer (livraison OPENCODE_GPTOSS 38e25d514, relue) (`038095812`)
- **effort** : RED le routeur LLM emet token_events a chaque appel reussi (recepteur sans emetteur, 0 ligne mesuree) (`1b8e7a4fd`)
- **amorce** : RED tout service actif lance par chemin amorce la racine (liste DERIVEE de services.toml) (`2d8f279dc`)
- **swarm** : RED phase REDUCE deterministe (forge_swarm_reducer, decision owner 18/10) (`eb780d081`)
- **anatomie** : forge_roadmap_verif_appliquer declare l'organe du keeper (census : 0 module non classe) (`631c2e878`)
- **veille** : RED rejeu des releases perdues C_06b-4 (anti-doublon par phrase FTS, illisible = refus, dry-run sans ecriture) (`583d3ff87`)
- **juge** : RED contrat de metrique (valeur, bruit, sens MIN/MAX), correction eliminatoire -- chantier 1 du takehome (`dd849efa9`)
- **rsi** : RED L1 juge une dimension a minimiser (orientation MIN/MAX, inconnue = ecart) (`0ab2bad48`)
- **juge** : RED capsule d'autopsie tracable et bornee, extrait des echecs garde par mesurer (takehome chantier 2) (`f512859a7`)
- **juge** : RED chaque sortie de juger_module_avec_gain porte sa capsule (MEURT compris) (`55c791034`)
- **mutation** : RED la capsule d'autopsie est reinjectee au tour suivant de MutationCycle (`e800079eb`)
- **merge-gate** : RED oracle gele -- worktree isole au SHA, tests proteges, verdicts PASS/FAIL/INVALID/UNKNOWN, promotion = correction + gain (takehome chantier 5) (`3a4831719`)
- **executor** : RED le travail d'une session en echec est preserve (commit INACHEVE sur la branche agent) (`429b931f8`)
- **rsi** : RED ratio REM (gains valides / jetons + CPU), inconnu != 0, ralentir sur 3 fenetres connues ; convergence lit l'orientation (`37baf061c`)
- **coeur** : RED capteur d'effort LLM relatif a la mediane 24 h et adrenaline graduee TTL 180 s (`61b996477`)
- **guet** : RED une archive Takeout mise de cote consigne sa structure (jamais son contenu) (`e23f46357`)
- **pair** : RED journal du consentement OAuth et etat des demandes (decision owner 18/10) (`28e6c3ff9`)
- **effort** : RED chaque site litellm.completion du routeur emet l'effort (call_cascade ne le faisait pas : 0 ligne au temoin reel) (`8c7defa91`)
- **ci** : test_hub_l verse en suite pure (vert 14/14 depuis l'Option L 9679f9505), retire d'ISOLES_EN_REPARATION (`7fd69737b`)
- **ci** : test_embarque_dans_le_dist charge forge_dist_publish par fichier (dependait de l'ordre, rouge joue seul) (`7e510fe45`)
- **secrets** : RED coffre de test isole, servi seulement sous pytest et en dossier temporaire (decision owner) (`7a6045229`)
- **veille** : RED texte PyPI enrichi de metadonnees reelles (resume d'une ligne < 80 car. rejete par l'ingestion) (`6877eb8bc`)
- **rss-watch** : RED une entree absente de la derniere passe est PERIMEE, jamais lue comme courante (audit RAM) (`4c19f61ff`)
- **intentions** : RED les drapeaux *.wanted des NR ne touchent plus le vrai sandbox (audit RAM) (`a4f94a577`)
- **hamilton** : RED classement des services par liste blanche et delestage sous pression SOI seulement (audit RAM) (`5a5b90a30`)
- **hamilton** : RED plan Hamilton en observation greffe sur le delestage doux, comportement inchange (audit RAM) (`fe2f39502`)
- **inventaire** : RED famille protheses (wsl, docker, ollama, llama, lmstudio) et memoire illisible rendue None, pas 0 (audit RAM) (`79b6f65e2`)
- **lanceurs** : RED appels au superviseur nommes et plus d'activation de LlamaNative au demarrage (audit RAM, enquete AGY) (`874562877`)
- **keeper** : RED plus de rafale d'ordres d'arret du drain sur le battement d'un processus mort (471 ordres, enquete AGY) (`616a76025`)
- **gate** : RED les tests du garde d'impulsion n'ecrivent plus dans le vrai journal de mesure du bruit (`f03d99d3c`)
- **gate** : RED les actes (pytest, git d'ecriture, Bash git) ne comptent plus comme sondes d'impulsion (decision owner) (`a4652603b`)
- **embed** : RED inscrire les fragments tronques pour le vecteur avec leur id, la ou :8099 tronque (voie longue etape 1) (`e6472a003`)
- **executeur** : RED une tache de code d'un agent delegue n'est jamais reaffectee a AGY (1edb516b8 rejete) (`a150bfcb9`)
- **session** : RED la file owner du pont ombre est dite au demarrage de chaque session (p1_auto_amelioration) (`ae3ac5e41`)
- **motivation** : RED recompense par resultat -- plaisir moins douleur, force mesuree par repondeur et classe, gratuit avant payant (demande owner) (`0efafba70`)
- **motivation** : RED --verdict et --force traversent le point d'entree reel (tout CLI consigne et lit la force) (`6842e5365`)
- **evolution** : RED le detecteur d'ecarts doc/code borne les noms de module (faux positifs test_ et .pyc) (`6bbabe419`)
- **gate** : RED le conseil 'action=python INTERDIT subprocess' est faux sous le compte bac a sable (mesure 18/10) (`e76f23adc`)
- **executeur** : RED Vibe autonome ne lit plus les skills (62 appels skill/read_file, 0 sur le fichier vise, 18/10) (`25b8a49f8`)
- **embed** : corps commun _reglage_l1_entier pour embed.batch_size et embed.max_workers -- repare le cliquet clones (e50d75968) (`0a095b356`)
- **roadmap** : RED planificateur AlphaGo (PUCT item x repondeur) en observation, duel P0/P1 de code (decisions owner) (`d2ac53bdc`)
- **roadmap** : RED --plan sans arbre fourni ecrit son arbre dans le sandbox, pas dans docs/ (PermissionError mesure) (`b41eadbda`)
- **identites** : declarer OPENCODE_DEFAUT2-5 a l'identique d'OPENCODE_GLM (accord owner jetons 18/10) (`37e4878a1`)
- **executeur** : RED une delegation OpenCode refusee faute de jeton est reaffectee, pas perdue (4 taches perdues le 19/10) (`d03d63271`)
- **worktree** : RED un worktree bloque est preserve sur preserve/<agent>-<ts> puis repart d'alpha (decision owner : jamais perdu) (`584668a6d`)
- **scorecard** : RED le scorecard juge le diff livre et un diff casse n'est jamais committe (decision owner, ead32585b) (`ca77e190c`)
- **tray** : RED une commande dont l'owner a colle le retour est retiree par l'agent, extrait a l'appui (consigne owner 19/10) (`4ac1d5732`)
- **executeur** : RED verdict automatique d'une delegation ratee (VIDE prouve, infra INCONNU, tests touches REJETEE) (`41ac75e98`)
- **hub** : RED le compteur d'impulsions du hub classe la sonde par est_sonde (un commit n'est pas une sonde) (`5bb49f5b5`)
- **web** : RED page arbre d'evolution de la roadmap (graphe pur, troncature dite, --html par _main) (`cf51108a0`)
- **web** : RED la route /api/roadmap/arbre rend le graphe de la vue roadmap (`0430a3bc9`)
- **roadmap** : RED PUCT v2 ecarte les items en attente owner et les repondeurs occupes, en le disant (`6a651e3d7`)
- **inventaire** : RED un processus perdu pendant l'inventaire est compte illisible (`5029ba9ff`)
- **executeur** : RED un pointeur fichier::symbole ou fichier:ligne n'est pas un artefact absent (`80470d1db`)
- **acp** : RED veille de silence -- une session ACP muette est coupee tot, les signes de vie la repoussent (`54366a284`)
- **proxy** : NR tools et tool_choice traversent intacts le wrapper garde, meme message compresse (decision owner 19/10) (`1a9a2dc93`)
- **executeur** : RED emetteur de transients au tableau noir (panne/vide, dedoublonne, expire_at) + lecteur des actifs (`4276e1f9a`)
- **executeur** : RED interrupteur NOKIDO_VERDICT_AUTO coupe par le conftest (les NR ecrivaient de faux verdicts dans le registre reel) (`77867c7a9`)
- **hamilton** : RED suspendre avant d'arreter, reprise apres calme durable (observation) (`7edef853a`)
- **circadien** : RED tir par fenetre courante -- un rattrapage hors fenetre ne bloque plus la nuit (P0) (`a900a00c0`)
- **secrets** : RED7 le jeton n'atteint ni le detail persiste/emis de l'executeur ni les journaux du client ACP (`e74a6b312`)
- **circadien** : RED OfflineTrainer trouve nokido_agent sous PY314T (quarantaine au premier tir NREM3) (`1b4d8a85c`)
- **free-tier** : RED6 le routeur ecarte un 429 persistant (compteur d'echecs consecutifs au registre) (`72f12aad7`)
- **secrets** : RED7 harness -- le .result.json d'un job CLI ne porte jamais un jeton (`13828db8a`)
- **web** : RED la page arbre est servie par le portail (/roadmap/arbre) (`28969a5b9`)
- **web** : RED chaque noeud de l'arbre porte l'agent qui le travaille (taches en vol) (`4f3803685`)
- **executeur** : RED une sortie AGY SUCCESS a reponse vide n'est pas un succes (faux vert job_3e380d6a) (`f6c6c16b4`)
- **web** : RED une tuile du tableau de bord mene a l'arbre roadmap (`e9df2e7a4`)
- **ci** : RED resume lisible du gate ruff (codes comptes, fichiers) (`00bab96eb`)
- **embed** : RED les requetes directes a :8099 passent par la borne du routeur (voie longue) (`9e012e7f1`)
- **web** : RED vue /swarm/graphe agents -> taches (tasks.db, borne dite) (`3c7b597d3`)
- **essaim** : RED les transitions de tache sont publiees sur le bus (task_running, task_done) (`e01007425`)
- **essaim** : RED une trame M2M conforme est publiee sur le bus (m2m_frame) (`defbe78e2`)
- **free-tier** : RED4 registre unifie des surfaces (schema, liste blanche, drapeau --registre-unifie) (`279b3dc8a`)
- **roadmap** : RED les etats globaux CURRENT_/NEXT_ sortent du denominateur de l'arbre (decision owner) (`0c7b1c9fd`)
- **web** : RED vues roadmap/essaim lisibles et zoomables (retour owner 19/10) (`c8a190cf3`)
- **sauvegarde** : RED l'archive chiffree exporte une table ordinaire au nom voisin d'une table FTS (`e9dd3f06b`)
- **deps** : RED py7zr declare (extra sauvegarde, requirements.txt, garde de licences) (`5635f2738`)
- **web** : RED vraie hierarchie de resolution dans l'arbre roadmap + une seule couche de boutons de zoom (retours owner 19/10) (`9bbfbdf2d`)
- **roadmap** : RED l'arbre fusionne la carte des dependances (docs/roadmap_dependances.json) (`206f88e9a`)
- **essaim** : RED la reclamation d'une tache (voie AGY) publie task_running (`86bb39318`)
- **arene** : RED le merge gate observe l'arene darwinienne sans bloquer (`ce73fdb23`)
- **docker** : RED crawl4ai demarre a la demande par crawl4ai.wanted (`8a5217799`)
- **docker** : RED crawl4ai -- import reel (importorskip sautait) (`fdaf7fff3`)
- **executeur** : RED la reaffectation trace le choix hedoniste en observation (`5fcaeeba5`)
- **hamilton** : RED_1+RED_5 classe portee par l'appel (CRITIQUE admis, DIFFERABLE fail-closed) (`956cc4426`)
- **hamilton** : RED_4 reconcile_jobs signale A_SUSPENDRE le DIFFERABLE vivant sous saturation (`91b299002`)
- **racine** : cliquet -- aucun nouveau module ne derive sa racine de donnees de __file__ (app 245, tools 420) (`f9e4982e1`)
- **hamilton** : RED la fiche d'un run_job porte classe DIFFERABLE (decidee cote hub) (`07a5372a1`)
- **catalogue** : RED la matrice ecarte les couples que le census prouve morts (`94f33a5f7`)
- **essaim** : RED codemod deterministe des chemins d'erreur muets (dry-run) (`244340085`)
- **hamilton** : RED reconcile_jobs au boot du hub (derogation owner 19/10) (`01ccd8d57`)
- RED extracteur de citations LoRA, ask note/cite, portes groupees du plan, traceur d'import (`70ed5d12e`)
- RED levier des portes pondere par la priorite ; session de tracage (pas de purge) (`9443b8e79`)
- **post-commit** : RED l'echec de SKILL.md n'emporte plus les etapes suivantes (cartes, instrumentation, intent drift) (`1af356c6a`)
- **docset** : cliquet des cartes de modules derivees (plafond 73, ne fait que descendre ; artefact absent = INCONNU dit) (`73bf99ff0`)
- **lora** : RED palier 2 -- l'outil rag sert des morceaux citables, le repli BM25 note aussi (derogation owner 19/10) (`9cd426a5d`)
- **executeur** : RED une sortie CLI en panne fournisseur n'est ni un succes ni du travail non committe ; .vibe/ n'est pas du travail (`fd3423508`)
- **vibe** : RED retour a codestral-latest, invariant modele joignable au census, config perimee regeneree (decision owner 19/10) (`985df2ec4`)
- **essaim** : RED le patch du codemod doit s'appliquer avec git (LF ecrit en CRLF sous Windows) (`86eea1e2c`)
- **app** : codemod chemins d'erreur muets, lot 1 app/ (tranche 1) -- except pass/continue journalises en debug avec exc_info, comportement inchange (`c84ab0593`)
- **app** : codemod chemins d'erreur muets, lot 1 app/ (tranche 2, 342 fichiers) -- except pass/continue journalises en debug avec exc_info, comportement inchange (`f01e71f2d`)
- **active-inference** : RED une observation ne relit plus deux fois le meme etat (audit pair 19/10, analyse B) (`99de5b5e1`)
- **self-correction** : RED une panne de la recherche de lecons n'est pas un feu vert (audit pair 19/10, affirmation 2) (`5d531a960`)
- **pairs** : RED une reponse adressee au NOM d'un pair arrive a ses sessions (tache claude.ai apr_1f4408f74c3c9af4 restee unread) (`2eaca4a0c`)
- **curiosite** : RED un capteur de soi casse n'est pas « aucune lacune » (audit pair 19/10, affirmation 1) (`bfb9480c8`)
- **eval-fitness** : RED une baseline absente ou illisible n'est pas « aucune regression » (audit pair 19/10, affirmation 5) (`99eb7f103`)
- **metacognition** : RED parler d'une erreur n'est pas etre une erreur (audit pair 19/10, affirmation 3) (`5150e4453`)
- **tools** : codemod chemins d'erreur muets, lot 2 tools/ (330 fichiers suivis) -- except pass/continue journalises en debug avec exc_info, comportement inchange (`25d0cfa9b`)
- RED observes 19/10 -- essaim cloud au census (owner), pages /forge/* sans jeton (securite), journal endocrine et stabilite (audit F), verrous SQLite comptes (audit 02), DIFFERABLE sur mesure prouvee (pair_4892a3ef0987bab5), TUI [chunk:] (pair_4ab8ef90b633af3f), transient caviarde (pair_1df7144aae22bdf5), reconcile sans effet de bord (pair_0891188ab09db024) (`ce3195004`)
- **hook** : RED une decision owner en attente evoquee en prose sans AskUserQuestion est un ecart (owner 18/10, 2e recidive 19/10) (`63ba8b920`)
- **observabilite** : RED un reveil *.wanted dit qui (pid, job, test, agent, pile) et pourquoi (motif, INCONNU dit) -- owner 19/10 apres un Docker reveille sans auteur lisible (`b950e9993`)
- RED aucun test ne reveille Docker ni n'ecrit dans un registre vivant ; la provenance porte le traceparent W3C, s'inscrit au registre des intentions et au registre des logs (owner 19/10) (`4ec0c9dd0`)
- **essaim** : RED corrige -- l'essaim passe par forge_agent_proxy._PROVIDERS (pas le registre du routeur) : porteurs par hote d'API, membres provider:id_brut (`1da121b2a`)
- **regulation** : RED pression disque regulee -- capteur disque.occupation_pct sans effecteur (owner 19/10, disque 100 %) (`1a69eec84`)
- **regulation** : RED fuite de handles hors corps nommee, pente mesuree, remede audio-relancer sans console admin (owner 19/10) (`8ed68d3a4`)
- **rag** : RED meta a la demande en mode dense delegue -- le hub relisait le texte de 1,15 M chunks (46,5 Go) a chaque recharge, 7 fois le 19/10 (`7a80c8ae7`)
- **docker** : RED decision owner crawl4ai -- restart:no + memoire bornee posees au demarrage, image epinglee par empreinte (derive dite, jamais adoptee) (`cfd9ba129`)

### Autres
- integre(?): docs(audit): verification des affirmations du README et de ses redirections (AGY, demande owner 19/10) -- RAM 8 GB contre 11,7 Go mesures, 6 liens de langue morts, chiffres figes depuis septembre (reconcilie c7a0d735d, fichiers nommes seuls) (`beefb1549`)
- integre(?): docs(audit): enquete executeurs NON LIVRE (AGY) -- commit du superviseur court-circuite par intention d'erreur et scorecard ; travail preserve dans preserve/opencode_* ; correctif G1-G4 propose (reconcilie 20050dbda, fichiers nommes seuls) (`9e8a23883`)
- integre(?): docs(rapports): regles de gestion par organe (AGY, methode dev par couches etape 1) -- 15 organes, 41 regles executables, 28 ecrites non cablees (reconcilie d1d3a249c, fichiers nommes seuls) (`054de4d7d`)


<!-- changelog: 15a03b28d..52a30b92a -->
## 2026-10-18 — alpha `15a03b28d..52a30b92a` (35 commits)

### Nouveautés
- **tdd** : banc RED retroactif (rouge sur HEAD, vert sur l'arbre) + NR en suite pure (`d74fd5501`)
- **ci** : suite pure portable sur runner heberge du depot public (P1 14/10) (`2c5ffc221`)
- **conv** : guet unique des exports officiels de conversations (Claude, ChatGPT, Grok) (`70cf1619e`)
- **epistemique** : re-jugement qualifie en base separee, verdict effectif (decision owner option A) (`9b6419fa6`)

### Corrections
- **conv** : hash sha256 et dedup de contenu a l'insertion (cause racine des doublons) (`e16af4302`)
- **dist** : generiser tailnet et DDNS de l'owner (P1 dist sans IP) (`5a356cec5`)
- **dist** : la defense residuelle voit les fichiers non UTF-8 et ceux a octet NUL, plus de chemin muet (`e13cd9083`)
- **reseau** : hote de la VM et Ollama distant lus en config locale, plus en dur (`87f8d66bb`)
- **reseau** : nokido_netmap lit les IP LAN de l'owner en config locale (P1 dist sans IP) (`dadc7d45d`)
- **ci** : un bloc isole hors PURE_TESTS ne tourne nulle part -- 5 verses, 5 rouges nommes (`eab832957`)
- **veille** : le guetteur de tache lit le pouls de l'executeur (P2 17/10) (`972dd3e7e`)
- **ci** : le pre-controle dit qu'un temoin pip-audit non versionne echappera a la reference (`b54066821`)
- **profiler** : compter a part les resultats VIDES rendus apres plus de 60 s et comptes ok (`dce7d862d`)
- **identites** : POST_COMMIT au ring 3, l'indexation RAG des commits passe le gate (GREEN) (`d87a1a595`)

### Performance
- **introspect** : grep natif git grep et cache d'imports par mtime (passe d'efficacite) (`4b12c1cbb`)
- **introspect** : callers/definitions servis par un index par fichier en cache (`56d0158a4`)

### Maintenance
- **tdd** : marquer muet-ok le nettoyage de l'amorce RED (`1bf2b5789`)
- **dist** : RED tailnet et DDNS de l'owner generises (P1 dist sans IP) (`05af5f24f`)
- **reseau** : RED outillage reseau owner lu depuis la config (P1 dist sans IP) (`7a2f05662`)
- **epistemique** : RED re-jugement qualifie en base separee (decision owner 17/10 option A) (`3e2c8c717`)
- **dist** : RED un fichier non UTF-8 ne passe plus la defense residuelle en silence (`1bb95e764`)
- **veille** : RED le guetteur de tache lit le pouls de l'executeur (P2 17/10) (`adb131fbc`)
- **veille** : compter les lignes de pouls par leur libelle (l'id de la tache de test contient « pouls ») (`98058843e`)
- **ci** : RED le pre-controle dit qu'un temoin pip-audit non versionne echappera a la reference (`a35654cef`)
- **introspect** : RED ne plus relire ni re-parser tout le depot a chaque appel (passe d'efficacite) (`c820f4985`)
- **epistemique** : marquer muet-ok le WAL indisponible sur base en memoire (2 sites) (`f25a4a6e6`)
- **introspect** : RED callers/definitions servis par un index en cache, resultats identiques (`feee332a4`)
- **hub** : test_hub_csp suit la CSP reelle (offline souverain) et rejoint la suite pure ; NR profileur declare (`eb0bff7e2`)
- **hub** : test_hub_o suit les modules reels du launcher (recon retire le 03/05) et rejoint la suite pure (`9bf98d1ef`)
- **ci** : test_hub_o verse en suite pure ; raisons mesurees des 3 blocs encore en reparation (`e9182b17d`)
- **hub** : test_hub_l vise /dashboard et les modules reels ; ses 3 rouges restants nomment une fonction perdue (Option L) (`f89270485`)
- **hub** : test_hub_n suit le module reel graph (recon retire) ; le rouge restant est le jeton du coffre prioritaire (`e4474ceb5`)
- **nr** : POST_COMMIT doit indexer au ring 3 sans relever SERVICES (RED) (`c44fe6ea1`)
- **conv** : decoupage et empreinte partages dans forge_utils (cliquet clones du pre-controle) (`52a30b92a`)

### Autres
- revert(profiler): retirer le compte « vides lents » -- result_bytes n'est jamais mesure (`5c0bb00d4`)

<!-- changelog: aa2452c33..d66f42af1 -->
## 2026-10-17 — alpha `aa2452c33..d66f42af1` (8 commits)

### Nouveautés
- **executeur** : repli_modele sur quota epuise ; NEMOTRON openrouter puis modele par defaut (`6e3c8be5a`)
- **dependabot** : alerte locale des PR Dependabot pretes au demarrage de session (`1d427eeca`)
- **executeur** : repli aussi sur delai ACP depasse ; GLM zai puis modele par defaut (`d66f42af1`)

### Maintenance
- **deps** : bump pyo3 (#24) (`7661a3220`)
- **nr** : NR independants de la machine et de la configuration vivante (`20259bb48`)
- **nr** : RED -- quota gratuit epuise, repli sur le modele par defaut dans la meme delegation (`a5fc34cfa`)
- **nr** : RED -- un delai ACP depasse bascule aussi sur le repli (`d2165734f`)

### Autres
- config(opencode): GPTOSS sur le modele par defaut d'OpenCode (groq gpt-oss bloque l'ACP) (`a0a9c7a30`)

<!-- changelog: f1c797271..9c3b4b3ce -->
## 2026-10-17 — alpha `f1c797271..9c3b4b3ce` (7 commits)

### Nouveautés
- **executeur** : tache [local] -- Ollama en loopback, fournisseurs fermes, 0 jeton cloud (`5c4bf3dc1`)

### Corrections
- **worktree** : desindexer le seul marqueur avant le rebase sur alpha (`751c4b8f8`)
- **executeur** : lire la cle zai sous ZAI_API_KEY puis ZHIPU_API_KEY (`9c3b4b3ce`)

### Maintenance
- **nr** : RED -- une tache [local] tourne sur Ollama sans aucun repli cloud (`068df8e93`)
- **nr** : declarer dans PURE_TESTS le NR de la tache [local] (`fe0287821`)
- **nr** : RED -- un marqueur .nokido.agent indexe ne bloque pas le retour sur alpha (`bc5331e53`)
- **nr** : RED -- la cle zai se lit au coffre sous ZAI_API_KEY, nom canonique Nokido (`326d00d7e`)

<!-- changelog: 86cca5fd0..4f24df773 -->
## 2026-10-17 — alpha `86cca5fd0..4f24df773` (3 commits)

### Nouveautés
- **gate** : exception d'essai aux sous-agents Claude -- armee par l'owner, bornee, econome, mesuree (`2d70b48ac`)

### Maintenance
- **nr** : RED -- exception d'ESSAI aux sous-agents Claude, armee par l'owner, bornee et mesuree (`212a3daa8`)
- **nr** : declarer dans PURE_TESTS le NR de l'essai des sous-agents (`4f24df773`)

<!-- changelog: 8a10f34da..c11d287fe -->
## 2026-10-17 — alpha `8a10f34da..c11d287fe` (7 commits)

### Nouveautés
- **executeur** : OpenCode recoit la seule cle de son fournisseur ; l'effort Codex suit la taille de la tache (`b16daeb76`)
- **pairs** : lire_vivant -- les pairs web lisent les fichiers SUIVIS d'alpha, ring <= 2, hors exclusions (`b436276bf`)

### Corrections
- **guetteur** : --task lit progress_at avant de crier FIGEE (STALE n'est pas DEAD) (`e52db5312`)
- **executeur** : 1er battement de delegation SYNCHRONE, avant de rendre la main (`c11d287fe`)

### Maintenance
- **nr** : RED -- cle du seul fournisseur OpenCode, effort Codex par taille, lire_vivant des pairs, guetteur lit progress_at (`c40b05593`)
- **nr** : declarer dans PURE_TESTS les 4 NR du 17/10 soir (cle fournisseur, effort Codex, lire_vivant, guetteur) (`9f9f60cc6`)
- **nr** : RED -- le pouls de delegation existe des l'entree, meme sous un bail de mission lent (`5e0cfbf88`)

<!-- changelog: 4048d8ff6..f17c3e4f3 -->
## 2026-10-17 — alpha `4048d8ff6..f17c3e4f3` (2 commits)

### Corrections
- **capture** : le spool redige le tour (redacteur existant) et tourne au-dela d'une borne (`e0077c38a`)
- **nr** : le cliquet des pouls ne compte plus un job JSON ecrit dans sa fonction (diagnostic corrige, plafond inchange) (`f17c3e4f3`)

<!-- changelog: 03e544a99..1c5135bae -->
## 2026-10-17 — alpha `03e544a99..1c5135bae` (46 commits)

### Nouveautés
- **gardes** : les compteurs de la phase 2 se clent par identite prouvee, en observation d'abord (`a4cc8da37`)
- **acp** : opencode pilotable par ACP, env par instance (`6eed9451f`)
- **pairs** : annexes de capsule par pointeur, paginees, selon le ring (aucun ring de pair persistant dans le registre, ring None -> refus INCONNU) (`ffb04980d`)
- **pairs** : politique de ring des pairs (decision owner) + RED de son application (`3f5d2283c`)
- **executeur** : instances OpenCode multi-modeles pilotees par ACP (`8d1a03931`)
- **veille** : changelogs des composants par flux natifs (`11f6a5c18`)
- **opencode** : trois instances autonomes ring 1 -- identites et services (GO owner) (`0073ad4ff`)
- **executeur** : le repli lit la suspension declaree au registre et saute l'executeur suspendu (MISTRAL) (`5390ce6f4`)
- **pairs** : ring des pairs lu dans la politique (config/pairs_rings.json), annexes en relecture seulement (`92f20be79`)
- **git-gate** : le pre-commit bloque fichiers transitoires, verrous orphelins et marqueur de worktree (`cb3b16eee`)

### Corrections
- **free-tier** : le registre hors du depot s'affiche en chemin complet au lieu de lever ValueError (`f29ede1e4`)
- **worktree** : git en core.longpaths, le rebase ne meurt plus sous un chemin profond (`f2cf7daf8`)
- **whoami** : une mesure datee du futur n'est jamais un vivant (`6b52aea05`)
- **executeur** : juger les tests renommes et refuser les artefacts preexistants non modifies (`312c06a00`)
- **lanceur** : seule une session du compte owner est retenue, l'autre compte et l'illisible sont ecartes et nommes (`864b7d01d`)
- **worktree** : signalement explicite d'echec d'ecriture du marqueur d'identite (`29bc392f7`)
- **executeur** : un workdir tenu reporte la tache, borne puis reaffecte (`a72ea3e87`)
- **executeur** : Vibe en mode programmatique, borne du harness depuis le demarrage (`6e688cb7f`)
- **rapports** : corriger niveaux de preuve et contradictions matrice capacites 20261017 (`65b281acf`)
- **executeur** : instance OpenCode sous son propre jeton, config et refus du shell appliques (`3a8113d84`)
- **executeur** : reclamer par le sujet (RFC 7519 sub / 8693 act), liste blanche du generique, claim atomique (`b202705bd`)
- **executeur** : OpenCode -- modele en modelId (contrat ACP reel), relance multi-tour bornee, parseur d'intention unique (`634828d6b`)
- **veille** : couture publier_fn, les NR ne publient plus au vrai tableau noir (`1eb2fd459`)
- **executeur** : une delegation longue signale sa progression (bail de mission), reclaim ne la reprend plus en vol (`6f2f43f62`)
- **opencode** : choisir un modele disponible via derniere_session, sinon dire les disponibles (`f35d468bb`)
- **executeur** : une delegation longue declare son travail au superviseur (_battement_delegation) (`6da70b18e`)
- **executeur** : le marqueur de worktree .nokido.agent n'est jamais committe comme livraison (`1d46cddb5`)

### Documentation
- **rapports** : matrice mesuree capacite x CLI 90 cases (`3915d2693`)

### Maintenance
- **nr** : RED de la revue Codex (lanceur, juge, spool) -- specification des branches deleguees (`cd235cf7a`)
- **nr** : declarer le NR du marqueur d'identite de worktree dans PURE_TESTS (`e34c9ae05`)
- **nr** : RED -- un workdir AGY tenu reporte la tache au lieu de la clore en echec (`f5056bb7a`)
- **nr** : RED -- borne du harness depuis le demarrage, Vibe en mode programmatique (`e25440612`)
- **nr** : RED -- une capsule de pair porte des pointeurs vers ses annexes, lues par pages selon le ring (`e2f53c050`)
- **nr** : le NR du job harness Vibe suit le contrat --prompt-file ; trois NR declares dans PURE_TESTS (`9284d42ad`)
- **nr** : RED -- une delegation longue signale sa progression, reclaim_expired ne la reprend pas en plein vol (`d7bc9ff73`)
- **nr** : le test du juge OpenCode annule ses doublures avant d'eprouver le vrai juge (`5813f43c1`)
- **nr** : declarer les NR OpenCode (instances, ACP), changelogs par flux natifs et annexes de capsule (`5aaa4b2be`)
- **nr** : RED -- les NR de veille publiaient au VRAI tableau noir (15 faits fabriques) (`9ab6150b5`)
- **nr** : RED -- une tache se reclame par le sujet prouve (RFC 7519 sub / 8693 act), pas par qui la voit (`e6bd7d665`)
- **nr** : RED -- OpenCode : modele au contrat reel ACP (modelId), relance d'une instance qui s'arrete en route (`cbb3021ae`)
- **nr** : RED -- une suspension decidee se cable : le repli ne choisit jamais un executeur suspendu (`c4ea863e0`)
- **nr** : RED -- OpenCode choisit un modele DISPONIBLE (session/new), ne devine pas (`67f20bb47`)
- **nr** : RED -- une delegation longue declare son travail au superviseur, qui ne la tue plus a 60 min (`58a2dd23e`)
- **nr** : declarer 7 NR du substrat d'orchestration dans PURE_TESTS (`6fead9d7b`)
- **nr** : RED -- le pre-commit bloque fichiers transitoires, verrous orphelins et marqueur de worktree (`17e128bfe`)
- **nr** : declarer les NR du marqueur de worktree et du garde pre-commit R7 dans PURE_TESTS (`1c5135bae`)

<!-- changelog: 32e2412a5..03e544a99 -->
## 2026-10-17 — alpha `32e2412a5..03e544a99` (60 commits)

### Nouveautés
- **bail** : la CI de reference demande le bail de priorite sous son identite propre CI_REFERENCE (`3286ed2b2`)
- **services** : armer NokidoTaskExecutorMistral (GO owner 16/10, worktree agent/mistral cree) (`e1a19ea7d`)
- **vibe** : authentifie au hub MCP sous VIBE_HEADLESS, jeton injecte au lancement par le harness (`a503318ac`)
- **vibe** : lanceur owner nokido_vibe et serveur MCP du hub dans la config utilisateur, sans jeton (`5fb61f449`)
- **providers** : la sonde dit le support des outils et les limites de la completion, sans appels colles (`f0c6a0c30`)
- **providers** : le recensement dit declares bruts, utiles et les modeles ecartes par le filtre (`4cdd2f05c`)
- **vibe** : l'executeur autonome travaille sur Codestral par notre cle (forme b) (`d5abb315b`)
- **free-tier** : les verdicts --cible sont GARDES au registre, la passe complete ne les jette plus (`2d7b95692`)
- **routeur** : chaine_active n'offre plus un slot dont tous les modeles sont PROUVES morts (`a8ff94eee`)
- **executeur** : une tache n'est plus bloquee par un CLI absent, un quota epuise ou un worktree perime (`e79fc9d65`)
- **gardes-hub** : le disjoncteur reconnait une lecture de code faite par run (phase 2, brique A) (`1c069568d`)
- **gardes-hub** : gate cognitif par domaine et lecture via run comptee dans le dispatch (phase 2, briques B et C) (`0198f1f20`)
- **gardes-hub** : l'impulsion est comptee par le hub, par identite, pour tous les clients MCP (phase 2, brique E) (`30268e259`)
- **veille** : la veille des composants a un declencheur nocturne et couvre Vibe et OpenCode (`0784263fc`)
- **registre** : aucune demande owner ne se perd, toutes surfaces confondues (`c3460f004`)

### Corrections
- **tray** : les commandes a taper se lisent au journal local, jamais caviardees, pretes pour PowerShell (`ecf290d02`)
- **ci** : le journal du bail dit son mode reel (ARME, OBSERVATION ou INCONNU) (`823fe5909`)
- **hub** : serverInfo Nokido-Hub (derogation owner 16/10) (`3433b0b05`)
- **vibe** : --vibe refuse une URL MCP deja prise et nomme l'entree occupante (`d14b58c48`)
- **providers** : recenseur --cible et cache Artificial Analysis qui ne jette plus la reponse (`ccd957018`)
- **providers** : le quota OpenRouter dit le palier gratuit et le debit exposes par /key (`2ce830a97`)
- **providers** : un modele de raisonnement qui repond est joignable (le recenseur le lisait muet) (`0d857ce12`)
- **provision** : plus aucune empreinte de jeton affichee ; --vibe suit VIBE_HOME (`3092adcaf`)
- **aa** : API en erreur ou sans cle -> repli sur le cache perime, dit ; NR jeton jamais journalise (`88632feee`)
- **superviseur** : le reveil RAM ne leve plus un sommeil VOULU (bail de priorite) avant son echeance (`1704ad3bc`)
- **cycle-de-vie** : manage_forge_lifecycle presente le jeton du coffre au superviseur (START/RESTART en 401) (`70fd3d571`)
- **anti-dup** : le depart d'alpha passe par forge_worktree.sync ; sync n'abandonne plus un rebase en plein conflit (`156d6c4f6`)
- **supervisor** : journaliser les refus d'authentification sur les mutations (`e3e93355c`)
- **superviseur** : le nom d'agent declare ne peut pas forger une ligne du journal des refus (revue d'integration) (`db0d2ad8d`)
- **vibe** : Vibe autonome n'a plus de shell natif, il execute par le hub (fermeture MCP-only) (`4b5becbf4`)
- **gardes-hub** : trois contournements confirmes par la revue adverse de Codex ; la trace de consultation ne perd plus de mise a jour (`e8d601252`)
- **vibe** : Vibe autonome approuve ses outils MCP sans aucun shell natif (1re tache NON LIVREE) (`887dd050d`)
- **registre** : l'echec d'acces a la base de capture est dit, plus avale (`d1852f979`)
- **registre** : les tours captures au JSON illisible sont comptes et annonces (`6f2ee24d7`)
- **anatomie** : tools/nokido_vibe.py declare son organe (interface, lanceur owner de Vibe) (`16e5a9529`)
- **executeur** : le juge lit le CONTENU livre -- livraison vide, fichiers pre-poses, tests existants touches (R3) (`7e70e44b2`)
- **lanceur** : le lanceur interactif cherche une session QUI A un jeton (R6) (`d88a071f7`)
- **capture** : un tour refuse par la base va au spool, et le registre le relit (R1, zero perte) (`bf549ac16`)
- **payload** : regle d'or tools -- un payload d'agent sans outils est refuse, le format OpenAI est valide (`1fe0d3c27`)
- **whoami** : seuls les providers PROUVES vivants sont annonces, les ecartes sont dits (R5, derogation owner) (`4b55faa6f`)
- **superviseur** : une quarantaine levee reprogramme la relance d'un service attendu, et le dit (R6) (`c3931b36a`)

### Maintenance
- RED la CI de reference joue ses etages sous bail de priorite, identite CI_REFERENCE (Claude) (`14c0bbb6c`)
- declarer le NR CI de reference sous bail (`1724829da`)
- **hooks** : figer le cablage des hooks valide le 16/10 (capture owner) (`ab520677a`)
- RED une commande owner arrive intacte et prete pour PowerShell (Claude) (`f75c5ff47`)
- declarer le NR commande owner intacte (`e56f48192`)
- RED Vibe parle au hub MCP sous son identite propre, sans jeton sur disque (Claude) (`78b7fd493`)
- declarer le NR Vibe authentifie au MCP (`73ca4c2fb`)
- RED lanceur owner de Vibe authentifie au hub sous VIBE_CLI (Claude) (`f393f20dd`)
- declarer le NR du lanceur vibe-nokido (`c17da23c0`)
- RED le hub se presente aux clients MCP sous le nom Nokido (Claude) (`0e5556f9d`)
- declarer le NR du nom du hub (`8a89638dd`)
- **vibe** : profil versionne -- serveur MCP nokido sous VIBE_CLI remplace l'entree laforge (geste owner) (`9f40b5566`)
- RED recenseur cible et cache Artificial Analysis non inscriptible (Claude) (`52365cae6`)
- declarer les NR du recenseur cible et du cache AA (`06a2f7ddc`)
- **routeur** : abstention sur date de verdict illisible marquee muet-ok (gate recidive) (`c4e0fc0fb`)
- **nr** : le NR de la lane vise le code vivant ; tests morts de l'ancien hub geles avec leur raison (`0a5a64200`)
- **gardes-hub** : marquer muet-ok les ecritures de journal des gardes ; README opencode aligne sur le registre (`011b307a8`)
- **registre** : le repli voulu de _instant est marque muet-ok (`bab04b463`)
- **repli** : le localisateur structurel suit l'acquisition du jeton par _session_avec_jeton (`03e544a99`)

<!-- changelog: c781664df..40f282e15 -->
## 2026-10-16 — alpha `c781664df..40f282e15` (8 commits)

### Nouveautés
- **executor** : plancher, aiguillage et service dedie pour Mistral Vibe (`0d3cefc4c`)

### Corrections
- **tests** : la doublure de la passe de nuit suit le vrai contrat consolider(limit, juge) (`003a00949`)
- **jobs** : une seule admission dans l'organe qui lance, pour les deux voies (`d27d9273f`)
- **registry** : retablir le marqueur LANE DEDUITE (2026-08-29) apres le deplacement du garde (`40f282e15`)

### Maintenance
- RED executeur Vibe partie 3 -- plancher, aiguillage dedie, service (Claude) (`624e9c805`)
- RED une seule admission pour MCP run_job et POST /admin/run_job (Claude) (`e0c718028`)
- **executor** : un seul aiguillage des agents dedies par _delegation_pour et _capacite_pour (`a1dc08179`)
- declarer les NR Vibe partie 3 et admission deux voies (`806859865`)

<!-- changelog: c2dc4b854..7bd5dbfca -->
## 2026-10-16 — alpha `c2dc4b854..7bd5dbfca` (54 commits)

### Nouveautés
- **epistemique** : un juge d'assertions qualifie par le routeur ; backend inconnu refuse (`a96277628`)
- **gate** : disjoncteur impulsion et anti-polling dans hook_capability_gate (`35c2fa7e7`)
- **gate** : journaliser les refus d'impulsion et d'anti-polling dans NOKIDO_GATE_JOURNAL (`1a8b46ccc`)
- **executor** : helpers de capacite et arguments pour Mistral Vibe (`bb99804c7`)
- **executor** : harness et delegation pour Mistral Vibe (`f7e41c16a`)
- **epistemic** : juge qualifie routeur pour la consolidation de nuit et option --juge (`f15c6d62a`)

### Corrections
- **golden** : la regle des secrets d'environnement cesse de crier a faux (`98ebb7fc7`)
- **secu** : le jeton du hub se lit au coffre d'abord (lot A, 7 scripts) (`69848f4dd`)
- **secu** : les proxies MCP et OpenAI lisent le jeton du hub au coffre d'abord (lot B) (`8c40007ff`)
- **veille** : une veille de pages web refuse de demarrer sans navigateur (Poka-Yoke) (`457c5f71c`)
- **executeur** : AGY ecrit sans commande, l'executeur committe ce que la tache a produit (`daaaa4f8d`)
- **secu** : relais Gemini, sondes py314t et freetier lisent le jeton du hub au coffre d'abord (lot C) (`a38a6c9b2`)
- **keeper** : les processus illisibles sont comptes et dits, plus retires du compte en silence (`587bab664`)
- **scorecard** : un juge de code muet rend NON NOTE, jamais 0.5 (`fb4b933e8`)
- **executeur** : un pointeur de tableau noir n'est plus juge comme un fichier absent (`1bdf013bf`)
- **keeper** : les 4 derniers sites muets disent, s'abstiennent ou portent leur raison (`b40ff1c0d`)
- **secu** : lanceur GOAP et proxy Ollama cloud au coffre d'abord ; un chemin de cle TLS n'est pas un secret (lot D) (`ecb644f0f`)
- **secu** : les cles fournisseurs se lisent au coffre d'abord (lot 1) (`3003cb6ec`)
- **secu** : une cle geree et morte fait sauter le fournisseur, jamais un repli env (`e9905496b`)
- **amorce** : forge_execute_loop et forge_ui_generator amorcent sys.path avant nokido_agent (`1676c6fec`)
- **secu** : call_groq ne re-sert plus l'env apres le verdict de la rotation (`0ea10c8a5`)
- **muet** : les replis coffre -> env du lot 1 disent le type d'echec au lieu de l'avaler (`c18394b83`)
- **golden** : ecrire un secret dans l'env n'est pas le lire (`068770e74`)
- **secu** : le demon multi-LLM lit le jeton du hub au coffre a l'appel (`5d5376f38`)
- **phenom** : le flux phenomenologique ne fabrique plus de faux calme et bat de nouveau (`9e906ba9f`)
- **governed_edit** : un bloc final coupe avant sa fermeture fait echouer l'edition (`9e5f56697`)
- **identite** : tuer exige une propriete prouvee, jamais un port tenu ni une sous-chaine (`874b08c50`)
- **golden** : un alias d'import de get_secret compte comme le coffre (`ff2579338`)
- **secu** : les derniers lecteurs de secrets lisent le coffre d'abord (hub, nokido, migration DB, registre) (`6b82355ea`)
- **identite** : Mistral Vibe et OpenCode en ring 1 sur la partie CLI (decision owner 16/10) (`d53a8d9f9`)

### Maintenance
- **golden** : regel du socle -- le gel ne fait que descendre (37 -> 32 fichiers) (`3bd121865`)
- **golden** : regel du socle apres le lot A securite (32 -> 25 fichiers) (`7a6e25509`)
- **golden** : regel du socle apres les lots B et C securite (25 -> 19 fichiers) (`f06b27145`)
- **ci** : declarer le NR du juge de code livre par AGY (fb4b933e8) (`0dd501ee1`)
- **golden** : regel du socle apres le lot D securite (19 -> 15 fichiers) (`b9d4d637a`)
- **lint** : retire l'import os devenu inutile (lot A, jeton au coffre) (`643110a53`)
- **golden** : regel du socle apres le lot 1 -- 6 fichiers sortent, 0 ajout (`5c5f22ee5`)
- **golden** : regel du socle -- 2 ecritures d'env sortent du gel (25 -> 23 ERROR) (`fa814bb08`)
- **golden** : regel du socle -- multi_llm_daemon sort du gel (23 -> 22 ERROR) (`f6b62e1ab`)
- **world_model** : le hub s'appelle NokidoMCP depuis le renommage (`28b74d201`)
- **gate** : RED du disjoncteur d'impulsion et de l'anti-polling (Claude) (`aafc2782f`)
- **gate** : declarer le NR du disjoncteur d'impulsion ; subprocess du test en errors=replace (`681c1879a`)
- **golden** : regel du socle -- hub, nokido, migration DB et registre sortent du gel (22 -> 13 ERROR) (`2d0652cd0`)
- **test** : RED executeur Mistral Vibe + journal d'observation du garde (Claude) (`5329545a3`)
- **ci** : declarer les NR du journal du garde et de l'executeur Vibe (integration AGY certifiee) (`0a20273ab`)
- **gate** : un seul helper de chemin pour l'etat et le journal du garde (`bf3e70e29`)
- **test** : deux NR rouges de la CI bf3e70e29 corriges (ordre d'import, chemin router_call inscrit) (`3c6b0b257`)
- **test** : RED executeur Vibe partie 2 et passe de nuit au juge routeur (Claude) (`63f991695`, `06c05c41d`)
- **ci** : declarer les NR de Vibe partie 2 et du juge de nuit (2e integration AGY certifiee) (`7bd5dbfca`)

<!-- changelog: 9dadf3e3b..8abee7a74 -->
## 2026-10-16 — alpha `9dadf3e3b..8abee7a74` (11 commits)

### Nouveautés
- **kpi** : mesurer le premier passage de la CI de reference et les RED cites (`a48753edd`)

### Corrections
- **webhub** : postal dit quand le registre live des agents est indisponible (`9d9b41180`)
- **gemini** : la synchro des modeles n'impose plus de GEMINI_MODEL global (`f9ec263b4`)
- **keeper** : l'activite de l'embedder se juge sur une fenetre, pas a l'instant du tick (`faa7470fc`)
- **keeper** : sous pression RAM, un pilier qui decode sur la fenetre n'est pas idle (`902883a75`)
- **supervisor** : les ordres d'un organe au superviseur portent son nom (`14591511c`)
- **rag_truth** : superseder ferme enfin l'assertion (op(conn) de write_retry) (`99d5d7e1b`)
- **tray** : le mode DEV arme se lit meme quand le jeton est protege (`f27b691e1`)
- **tray** : une relance de stack recharge le code d'un tray perime (`5a59ad3a4`)
- **epistemique** : un juge non qualifie ne ferme plus d'assertion (`8abee7a74`)

### Tests
- **ci** : le cliquet de la suite pure refuse un test declare et absent du disque (`1a210b66f`)

<!-- changelog: 67dd185da..c2c8ef6e8 -->
## 2026-10-16 — alpha `67dd185da..c2c8ef6e8` (17 commits)

### Nouveautés
- **release** : --pack-seul construit le pack CANDIDAT de la repetition (`cf8a8c169`)
- **tray** : armer le mode DEV depuis le tray (console administrateur, UAC) (`50c356240`)
- **tdd** : garde « rouge d'abord » -- registre des rouges et avertissement de governed_edit (`86163b64e`)
- **tray** : commandes a taper deposees par le hub, copiees par le tray (option a) (`f8f3e61d6`)

### Corrections
- **codex** : commit possible depuis le worktree (dossiers git ouverts au strict) (`175a3edee`)
- **ssot** : le jalon courant est le plus recent des credibles ; un NEXT clos sort (`5a4a85815`)
- **codex** : Codex ecrit, l'executeur committe (bac a sable conserve) (`f7c47b8f0`)
- **memoire** : RESOLU/RETRACTE se lisent en tete, comme au SSoT (`0512ada69`)
- **embed** : un backend d'un autre espace vectoriel n'ecrit jamais sans politique qui le nomme (`f0412f231`)
- **gemini** : les connecteur et proxy MCP ne lisent plus le GEMINI_MODEL global (`553ee69c6`)

### Maintenance
- **codex** : subprocess du NR en utf-8 avec errors=replace (gate firehose) (`f3000940c`)
- **installation** : l'organisme complet est teste sur macOS aussi (`2276dc8b1`)
- **installation** : la repetition teste le pack CANDIDAT de la release brouillon (`753c3b27d`)
- **release** : publier le brouillon qui porte le pack essaye ; tester les livrables publies sur 3 OS (`339f08417`)
- **tdd** : les deux lectures silencieuses du registre des rouges disent pourquoi (muet-ok) (`a168a22ec`)
- **ordres** : la ligne illisible du journal des commandes dit pourquoi elle est ignoree (muet-ok) (`a6242959c`)
- **veille** : ajouter le depot Authkestra a la veille par depot (`c2c8ef6e8`)

<!-- changelog: c606eefd2..9ff94eeaf -->
## 2026-10-16 — alpha `c606eefd2..9ff94eeaf` (12 commits)

### Nouveautés
- **executeur** : Codex en M2M autonome, 3 taches/jour, par le harness -- service coupe par defaut (`8aada5a44`)
- **services** : NokidoTaskExecutorCodex arme -- worktree nokido_worktrees/codex cree (`2afb99fa9`)

### Corrections
- **dist** : miroirs-publics lit les espaces de noms dans des secrets -- la generisation les reecrivait (`77f6abedb`)
- **publication** : une release miroir perimee est mise a jour -- ALIGNE veut dire identique (`803de4032`)
- **pack** : le pack natif s'importe avec l'importeur livre -- la release le relit avant de partir (`4be0c52f5`)
- **superviseur** : le delestage RAM epargne un service dont l'intention est fraiche, hors critique (`8cb8e5ebb`)
- **executeur** : un resultat M2M non emis a la cloture d'une delegation est DIT (`ee6292fb7`)
- **securite** : mcp 1.28.1 -> 1.30.0 -- GHSA-84m7-p3x7-pcfv / CVE-2026-59951 (`1bd27ed9a`)
- **memoire** : tracemalloc SUR DEMANDE -- le hub Windows vivait en permanence sous trace depuis 72acf25c9 (`9ff94eeaf`)

### Documentation
- **manifesto** : traduction anglaise docs/i18n/MANIFESTO.en.md -- le francais reste canonique (`95db59e21`)

### Maintenance
- runners Ubuntu epingles ubuntu-24.04 -- ubuntu-latest migre vers 26 le 19/10 (`067548967`)
- **release** : PyPI depend d'un audit pip-audit FRAIS des manifestes livres, au tag (`842f3c514`)

<!-- changelog: 9d11208bd..38910c6b6 -->
## 2026-10-15 — alpha `9d11208bd..38910c6b6` (15 commits)

### Nouveautés
- **release** : la release construit le Knowledge Pack NATIF (`d9d33d639`)
- **stats** : statistique publique GLOBALE -- installations PyPI reelles, nos CI deduites, robots exclus (`09237f6f5`)

### Corrections
- **pack** : le pack natif reprend les lots non vectorises -- les essentiels de la racine etaient perdus en tete (`a2cbf9f18`)
- **m2m** : l'accuse de notify rend l'identifiant du message et son destinataire reel (`d57f1916b`)
- **pack** : reprises qui couvrent une vraie coupure de l'embedder, et refus d'un pack troue (`bac86c65f`)
- **pack** : le pack natif DECLARE son besoin de l'embedder -- le keeper l'arretait en plein travail (`84086ebeb`)
- **test** : la premiere collecte disque est isolee de l'amorcage du module -- rouge de la CI de reference 2dfc7bea1 (`6bf765266`)
- **edge** : un refus rendu avant lecture du corps arrive toujours au client -- RST Windows (CI de reference 1ec53f29e) (`38910c6b6`)

### Performance
- **pack** : le pack natif lit le dist en un seul git cat-file --batch au lieu de 6 089 git show (`129faaff2`)

### Documentation
- **debat** : voix finale de Codex (ring 1, verbatim verifie) + preuves de branchement de deux UNKNOWN (`126a8c359`)
- **debat** : decisions owner A-D -- boucle nociceptive et metabolique d'abord, cerveau bicameral (`0f8266aa9`)
- **debat** : cartographie de la nociception -- 64 emetteurs, 12 recepteurs par sous-chaine, aucune boucle (`7134e3f51`)
- **debat** : critique du plan « vert » de Codex -- circadien mesure (6 phases, 6 tirees), risques d'activation (`a7ec07022`)
- **readme** : ligne circadienne mesuree -- 6 phases tirent, 6 de leurs 8 cibles desactivees par decision (`5aa1c4387`)

### Maintenance
- **release** : 0.20.12 (`c5e8ab973`)

<!-- changelog: 462b1c78c..6a85dbd39 -->
## 2026-10-15 — alpha `462b1c78c..6a85dbd39` (14 commits)

### Corrections
- **gate** : le compte d'execution se DECLARE dans le script et se VERIFIE a l'appel, relais compris -- mur, pas rappel (`afecf5e72`)
- **gate** : aucune charge de l'agent pendant une CI de reference -- temoin pose par la CI, mur dans le gate (`840edb385`)
- trois defauts trouves par la revue d'AGY -- ordres illisibles, meta de presence perimee, essentiel absent du dist (`039dd4e72`)
- **swarm** : le participant litellm attend l'ask asynchrone -- une coroutine rendue comme reponse perdait la session (`a564c5880`)
- **swarm** : une chaine d'erreur n'est jamais une reponse reussie -- faux vert de la surface swarm (`3983fc110`)
- **identite** : Codex en ring 1 -- le principe owner « clients a equivalence » (26/07) l'avait oublie (`9fdfbe8f2`)
- **hub,sondes** : provenance d'un agent MESUREE par le hub ; sonde commune lit tous les formats de catalogue (`4e641035b`)
- **guet** : un client qui attend un serveur n'est plus dit FIGE ; le guet lit les resumes pytest (`43c0e40d3`)

### Documentation
- **rules** : le compte se declare dans le script -- ligne de la table des capacites (miroir lisible du gate afecf5e72) (`68b7b807c`)
- **debat** : anatomie du corps -- diagnostic Codex (verbatim) et point de vue Claude, dossier du debat M2M (`e815aa564`)
- **debat** : voix du swarm sur l'anatomie du corps (4 reponses reelles sur 9) + piege AGY sous sandbox (`bb86bf29f`)
- **debat** : anatomie du corps -- voix d'AGY (verbatim), synthese, reponse a Codex sur la visibilite du live (`a9e956595`)
- **identite** : Codex ring 1 aussi dans les TEXTES -- il se croyait ring 2 en lisant ses instructions (`6a85dbd39`)

### Maintenance
- **anatomie** : carte du corps regeneree -- 21 modules apparus depuis le 28/09 (1 083 -> 1 104) (`f4ef37613`)

<!-- changelog: 681e223e2..462b1c78c -->
## 2026-10-15 — alpha `681e223e2..462b1c78c` (10 commits)

### Nouveautés
- **ci** : gate « preuve formelle (Lean, formel/) » non bloquant ; le juge trouve la chaine depuis un worktree (`603e1bd45`)
- **banc** : pont Promptfoo -> Nokido -- Promptfoo compare les voies de la matrice, les cles restent au coffre (`0dc5235d1`)
- **tray** : le tray montre le corps REEL -- mode DEV et autorite, agents vivants avec leur provenance, ordres recents (`9cee5cf3b`)
- **pack** : pack NATIF -- l'arbre publie lui-meme, bge-m3 local seul ; un fichier essentiel absent refuse le pack (`308e7fbf4`)

### Corrections
- **livraison** : une date naive de tasks.db est ambigue -- l'integrite de livraison n'accuse plus a 2 h pres (`c6d937a1b`)
- **banc** : une erreur de TRANSPORT n'est jamais une tache « sauvee par l'equipe » -- hors mesure, comptee et dite (`c9a7b797e`)
- **chaines** : STALE != DEAD -- un noeud lent mais vivant n'est plus relance en double ; seule une mort PROUVEE relance (`923c849dd`)
- **banc** : un quota JOURNALIER epuise arrete le run HumanEval et le dit -- plus 60 taches x 14 s de llm_error certaines (`462b1c78c`)

### Documentation
- **skills** : forge-veille-rapide -- jamais `WHERE chunk_id = ?` sur rag_fts (plein scan sous verrou d'ecriture) (`57f6ccc89`)

### Maintenance
- **fournisseurs** : l'appel d'outil de la matrice passe par la vraie sonde forge_tool_call_probe (`00a6192f9`)


<!-- changelog: ee0dd2b72..7234d74ae -->
## 2026-10-15 — alpha `ee0dd2b72..7234d74ae` (28 commits)

### Nouveautés
- **clients/gemini_web** : client Tampermonkey pour le connecteur des pairs Nokido (`27e8590e8`)
- **proprioception** : les constantes du corps exposees au MCP en lecture seule (`6457abd98`)
- **fournisseurs** : la matrice mesure la COMPETENCE des couples joignables, pas seulement leur acces (`e74c14e52`)
- **fournisseurs** : la competence se mesure aussi pour les CLI, par le chemin reel du routeur (`19ba644af`)
- **formel** : pilote Lean 4 — modeles d'invariants harness contract et replay durable (`713d30c9c`)
- **preuve** : Nokido porte Lean -- provisionne dans runtime/, juge deterministe, boucle de preuve routee (`13f738bd0`)

### Corrections
- **secrets** : la clef ArtificialAnalysis se lit au coffre d'abord (`9b723c00b`)
- **fournisseurs** : le modele Gemini vient de l'appelant, un GEMINI_MODEL global ne l'ecrase plus (`0878b2f60`)
- **veille** : le verdict d'un job se recalcule quand sa chaine termine (`ff771e1b7`)
- **clients/gemini_web** : controle d'origine a l'execution et suppression verificateur PKCE (`4b4e4a3d8`)
- **fournisseurs** : un couple joignable a 16 tokens mais refuse a l'usage est reclasse (402 -> SANS_SOLDE) (`d1d3492b1`)
- **gemini_bridge** : le modele depend de l'appelant avec defaut flash-lite sur cle API (`d62dd6812`)
- **litellm_connector** : le modele depend de l'appelant avec defaut flash-lite sur cle API (`df1ba1de0`)
- **gemini_poll_daemon** : le modele depend de l'appelant avec defaut flash-lite sur cle API (`e20aea9b3`)
- **after_model_hook** : resolution du modele selon l'appelant pour le quota tracking (`9f61e562d`)

### Documentation
- **clients/gemini_web** : rapport d'integration et diffs serveur proposes (`1103e3869`)
- **clients/gemini_web** : levee des reserves rapport -- CORS a mesurer, secrets au coffre et ecart serveur (`aaef56c4c`)
- **clients/gemini_web** : secret d'appariement saisi masque ; NR du client dans PURE_TESTS (`915ef8abf`)
- **audit** : tableau d'audit des 6 lecteurs de GEMINI_MODEL (`7d3e66905`)
- **wiki** : 20-Modules-Reference regeneree (gate wiki PERIME au pre-controle de fa3834153) (`600e19487`)
- **formel** : rapport du pilote Lean 4 — build lake, axiomes, conformite et couts (`ec952b3cb`)
- **wiki** : 20-Modules-Reference regeneree (modules Lean : provision, verify, prove) (`7234d74ae`)

### Maintenance
- **clients/gemini_web** : NR de verification statique du client Gemini Web (`938dbbcae`)
- **clients/gemini_web** : NR controle d'origine et nettoyage verificateur PKCE (`585ecdcd2`)
- **ci** : NR des lecteurs GEMINI_MODEL corriges par AGY declares dans PURE_TESTS (`7260f41ce`)
- **nr** : conformite Python aux theoremes Lean 4 harness et replay durable (`e8b18f222`)
- **nr** : la garde UI patche l'instance VIVANTE de web_hub.auth -- robuste a tout purgeur de sys.modules (`e0b662b99`)

<!-- changelog: 1264a8fc3..5a0520e5e -->
## 2026-10-15 — alpha `1264a8fc3..5a0520e5e` (52 commits)

### Nouveautés
- **rsi** : reglage L1 embed.batch_size — consommateur reel et mesure locale stricte (`711213a2b`)
- **rsi** : le producteur d'auto-amelioration annonce l'issue de chaque cycle (`b3870cf82`)
- **rsi** : une seule cle fichier arme les deux portes de l'evolution, le frein gagne toujours (`58a07218d`)
- **rsi** : plafonds codes et reprise des actes interrompus de l'auto-amelioration (`5ada746ab`)
- **rsi** : declaration L1 embed.batch_size et producteur de calibration l1_calibration (`750e67580`)
- **rsi** : la cle d'armement porte une portee -- `l1` n'ouvre que les reglages L1, jamais le code (`ea54639af`)
- **membrane** : l'ouie de la quarantaine -- chaque depot de pair est entendu, trie, memorise, signale (`645711afc`)
- **fournisseurs** : gpt4o_github retire partout ou il routait ; un swarm ne joint que les joignables (`7ff24501f`)
- **rsi** : la mesure L1 se parametre par workers et taille de lot (preparation embed.max_workers) (`8e15d3203`)
- **rsi** : porte du juge -- entre la variable et la cle, la portee la plus restrictive gagne (`30d50d133`)
- **rsi** : un acte L1 rend son service non evincable jusqu'au verdict ; hooks en UTF-8 (`cd955e823`)
- **soif** : effecteur d'enquete -- une douleur chronique devient une enquete bornee, desarmee (`81296c386`)
- **soif** : consolidation epistemique de nuit en job detache, modele decharge apres le lot (`f3da764d4`)
- **fournisseurs** : zAI -- slot gratuit glm-4.5-flash ; la clef valide sans solde n'est plus appelee (`a5723df51`)
- **fournisseurs** : Mistral -- slot du palier de l'abonnement (nemo) ; large en direct hors palier (`0131867dc`)
- **fournisseurs** : matrice modele x fournisseur mesuree, et bascule de la meme famille (`ab6e37bb9`)
- **fitness** : banc collectif -- un agent seul contre l'equipe, sur les memes taches (`1056115d0`)
- **rsi** : l'applicateur suit la portee la plus restrictive ; les reflexes RAM par liste blanche (`0ab0bab45`)

### Corrections
- **tests** : la cle et le frein reels de l'owner n'arment ni ne freinent plus un NR (`98bd8784b`)
- **sens** : un hub LENT n'est pas un hub TOMBE -- trois etats, le pouls departage (`dc9bfabb7`)
- **web** : une recherche qui n'a pas pu se faire n'est pas « aucun resultat » (`c3404114d`)
- **rsi** : un acte CONSERVE n'est plus lu « orphelin » -- l'identifiant vit dans `application` (`7f52289ee`)
- **sens** : sans pouls date, le battement lu par le superviseur fait foi (`b3749cc5f`)
- **veille** : le digest caviarde sa matiere avant l'envoi cloud -- le pare-feu refusait chaque lot (`02785ac96`)
- **catalogue** : un /models PUBLIC ne prouve pas une cle, et ne la rearme plus (`ac509ce83`)
- audit ChatGPT web du 15/10 -- reveil LLM, 413, modele servi, manifeste, FTS de veille (`5426de057`)
- **skills** : rings des CLI lus au registre vivant ; forge-core se dit archive (`dfcdcb2a7`)
- **remediation** : la dette d'orphelins se mesure a nouveau par l'inventaire du faucheur (`dfa36058c`)
- **workflow** : audit ChatGPT -- chainage pipeline, verdicts GOAP stricts, plan_route raccorde (par AGY) (`3e5289dcd`)
- **workflow** : reprise durable -- une activity rappelee avec d'autres entrees ne rejoue plus en silence (`2fbd152a6`)
- **capacites** : l'instrument de forme ne prend plus une etiquette de journal pour un objet JSON (`523da5c4f`)
- **registre** : blocs critiques du 15/10 -- max_steps applique, web_search honnete, rag index lexical (`6e916f4a2`)
- **worktrees** : purge des preuves SANS PERTE, dans toutes les racines ou on les cree (`871f892e1`)
- **fournisseurs** : SambaNova -- clef renouvelee au coffre, compte sans moyen de paiement (402) (`f42ad09b8`)
- **nr** : deux NR rouges de la CI de reference du 15/10 sur 71fe6de55 (`901d883ba`)
- **runas** : les sorties du lanceur en UTF-8 -- le journal de l'executeur AGY lisait « t?che » (`4a513cd62`)
- **secrets** : un secret relu identique au coffre n'a plus de ligne en clair dans Nokido.env (`ba8b2155c`)
- **veille** : une reponse VIDE du modele local fait passer au fournisseur suivant (`40023b319`)
- **secrets** : retrait du clair -- repli EN PLACE quand la creation du voisin temporaire est refusee (`5e8a7aaea`)
- **gate** : importer Optional, utilise au niveau module par Action.plan (`184a674ad`)
- **skills** : le ring de claude se lit au registre des identites, comme les autres CLI (`c2c6013f2`)
- **workflow** : `submit` devient `ecrire_plan` -- il ecrit le plan, il ne lance rien (`813021211`)
- **gate** : plan_route appelle ecrire_plan -- le DEPORT ecrit le plan, le hub le lance (`cc3ac38b0`)

### Performance
- **ci** : reference en un etage et reprise du cliquet de mutation par surface (`661776193`)

### Documentation
- **rsi** : la description du motif proposal_applier nomme la cle d'armement et le frein (`7f72ea851`)
- **regles** : la regle du worktree dedie sans l'anecdote du 06/09 (`e3782d1e9`)
- **wiki** : 20-Modules-Reference regeneree (gate wiki date PERIME au pre-controle du 15/10) (`71b8e2dfa`)
- **wiki** : 20-Modules-Reference regeneree (gate wiki PERIME au pre-controle de 8acdf787a) (`5a0520e5e`)

### Maintenance
- **rsi** : une seule lecture de l'identifiant d'application (debat tour 3, Q2) (`edf81124d`)
- **nr** : sortie git du NR des worktrees decodee avec errors="replace" (`25d349f04`)
- **ci** : declarer les NR du lot du 15/10 apres-midi dans PURE_TESTS (`bc417374c`)
- **secrets** : le saut d'une ligne non UTF-8 a la migration est dit voulu (muet-ok) (`a638858fe`)

<!-- changelog: 7c2687808..a9acdf8d3 -->
## 2026-10-15 — alpha `7c2687808..a9acdf8d3` (27 commits)

### Nouveautés
- **skills** : rappel au moment, descriptions « A utiliser quand », retraits declares (`077544827`)
- **skills** : Codex et .agents/skills du depot servis par forge_skill_sync (GO owner) (`acb66f134`)

### Corrections
- **skills** : errors= sur subprocess texte, retours silencieux justifies (gate) (`bf5ededdd`)
- **skills** : manifeste illisible garde et dit, plus d'historique de rollback efface (`0a6eb0e14`)
- **skills** : un nom de skill cite ne declenche plus son rappel ; hook inbox en UTF-8 (`76dd8b3bd`)
- **skills** : --prune ne touche plus une skill externe (smithery-ai-cli, jonction owner) (`fcbc8b40f`)
- **m2m** : une demande de travail a AGY atteint l'executeur agy, plus de reponse qui promet (`8f5349b50`)
- **m2m** : session AGY interactive ouverte, le travail part quand meme a l'executeur (`26a2668c8`)
- **m2m** : le relais du debat anti-regression ne se relance plus sur un courrier hors sujet (`2d301289e`)
- **secrets** : forge_provision_clients n'ecrit plus les jetons de tous les agents en clair en mode cible (`33beca452`)
- **harness** : un job du NokidoHarnessWorker peut fixer le repertoire de l'agent (cwd) (`4568e860f`)
- **secrets** : la rotation des jetons realigne les variables HKCU existantes (`8bab79259`)
- **mcp** : l'outil memory suit les schemas reels et ne replie plus sur un LIKE plein-texte (`a9acdf8d3`)

### Documentation
- **skills** : noms alignes sur les dossiers, forge-route et veille-rapide decrites par leur intention (`2c8a6632a`)
- **skills** : 10 skills reecrites sur leur intention d'origine (debat AGY + swarm + Gemini web) (`5c90e8952`)
- **skills** : skill forge-m2m-agy + veille-approfondie sans ses copies fusionnees (`1a3c51066`)
- **skills** : descriptions <= 350 car., forge-hub et regles d'or reparees, cliquet des frontmatters (`c789309fc`)
- **skills** : forge-memory-ssot et forge-immunity-opsec, les deux skills manquantes (`8012ab8af`)
- **skills** : familles de skills, garde Smithery, pont netcfg committe (`cea7cedab`)
- **skills** : corrections de l'audit Codex sur le code vivant + forge-code-governance (`d7884d238`)
- **skills** : second avis Codex (MCP du hub) — recette RAG, outil memory en panne, sources (`b9a008c92`)
- **skills** : forge-database-state, la skill « bases et etat » demandee par Codex, AGY et Gemini (`4ccc9385b`)

### Maintenance
- **skills** : .agents/skills resynchronise depuis docs/skills par forge_skill_sync (ring 2) (`fa42d17a5`)
- **skills** : .agents/skills resynchronise apres la remise en service des 8 skills (`aa7b32315`)
- **secrets** : absence attendue d'une variable HKCU annotee muet-ok (gate recidive) (`d3d59e582`)
- **skills** : .agents/skills resynchronise par forge_skill_sync --apply owner (5 nouvelles skills, descriptions <= 350) (`9a2e6792a`)

### Autres
- revert(skills): 8 skills retirees sans lecture de leur contenu remises en service (owner) (`b8fb7ca3e`)

<!-- changelog: dcd090954..7b56addbe -->
## 2026-10-14 — alpha `dcd090954..7b56addbe` (2 commits)

### Corrections
- **ci** : trace des plantages natifs, pre-push sans user-site, delai de nr_instables (`90ba1573e`)

### Maintenance
- **deps** : locks re-figes apres quarantaine des 14 dist-info orphelins (`7b56addbe`)

<!-- changelog: 973191f54..8ee44666b -->
## 2026-10-14 — alpha `973191f54..8ee44666b` (2 commits)

### Corrections
- **ci** : contrat de preuve independant de l'emplacement, ecarts au lock dans la preuve (`816fd1090`)
- **tests** : eviction et garde UI hermetiques (rouges sur le runner en turbo) (`8ee44666b`)

<!-- changelog: d46eda48b..6975b2b36 -->
## 2026-10-14 — alpha `d46eda48b..6975b2b36` (1 commit)

### Corrections
- **ci** : basetemp court en turbo, xdist ajoutait popen-gwN au-dela de la limite de chemin (`6975b2b36`)

<!-- changelog: eed4c61db..d46eda48b -->
## 2026-10-14 — alpha `eed4c61db..d46eda48b` (17 commits)

### Nouveautés
- **dist** : chaque version publiee part aussi vers Codeberg, GitLab, SourceForge et le Space HF (`c3180fb85`)
- **deps** : verdict automatique des PR Dependabot, la fusion reste humaine (`f0d212ff5`)
- **ci** : le runner reprend la preuve de la suite pure capturee par la CI de reference (option A) (`0068c148a`)
- **ci** : turbo explicite sur la reference et le runner, workers choisis sur la RAM libre (`d46eda48b`)

### Corrections
- **rescue** : le hook Stop ne s'ecrit plus a lui-meme et ne resume plus a chaque tour (`e6b0101b3`)
- **portail** : un 403 sans session verifiee est nomme au lieu d'etre affiche en erreur brute (`bdc3578c4`)
- **dist** : retablit miroirs-publics dans WORKFLOWS_DIST, annule par accident dans bdc3578c4 (`52257cdb1`)
- **miroirs** : main + tags seulement, sans forcer -- la branche jetable essai/** etait refusee partout (`dc5692442`)
- **miroirs** : --integration-forges importe l'egress quel que soit l'ordre des appels (`ef2f22dd8`)
- **miroirs** : le workflow suit la FIN de la release, commit README du bot compris (`3cc345942`)
- **ci** : le runner purge enfin sa propre racine de worktrees de preuve (`ea1a36f80`)
- **ci** : le turbo passe la liste aux workers xdist (collecte quadratique) (`0734934fc`)
- **ci** : runner sans user-site de l'owner sur gates et pytest-pur (preuve DIVERGENT) (`8eedd5819`)
- **nr** : le cliquet des pouls ne compte plus une ancre nommee en clair (`3813155ee`)
- **nr** : test_hub_auth rend les modules app.web_hub qu'il purge (echec d'ordre en turbo) (`287a2daa6`)

### Maintenance
- **rescue** : le chemin reel du hook decode sa sortie avec errors=replace (`6116bfb98`)
- **dist** : la configuration Dependabot ne part plus dans le depot public (`70496506c`)

<!-- changelog: 4c57b5c17..72acf25c9 -->
## 2026-10-14 — alpha `4c57b5c17..72acf25c9` (6 commits)

### Nouveautés
- **conv** : digestion des sessions Claude, seule la moelle entre au RAG (`40f7b90c5`)
- **conv** : digestion incrementale toutes les 15 min, autoregulee (`83d081c2a`)

### Corrections
- **conv** : la porte dit un fichier de job illisible au lieu de le taire (`f752a875c`)
- **coffre** : hors Windows et hors root, repli sur un fichier 0600 de l'utilisateur quand le trousseau refuse (`549b85d54`)
- **coffre** : les routes du coffre du hub evaluent enfin la delegation WEBHUB -> OWNER_PORTAIL (`6023c2b9c`)
- **memoire** : le gardien lit la RSS courante en bonnes unites -- le hub macOS ne vit plus sous tracemalloc (`72acf25c9`)

<!-- changelog: 6a667c2ee..539b2ee7e -->
## 2026-10-14 — alpha `6a667c2ee..539b2ee7e` (16 commits)

### Nouveautés
- **doctor** : dire ou vivent les donnees et avertir d'une installation anterieure (`e9ba8de3d`)

### Corrections
- **vitrine** : les liens externes s'ouvrent hors du cadre Hugging Face (`52408eba3`)
- **veille** : un job se clot a la fin de son etape store (`23346ecd1`)
- **depot** : aucun ecrivain d'execution ne reecrit un fichier suivi (`7e9fb410f`)
- **gardes** : 10 chemins d'erreur muets du post-commit et de la campagne UI (`996b1ebdb`)
- **gardes** : README de veille illisible distingue d'un README absent ; deux silences nommes (`127cf924a`)
- **hub,portail** : 24 erreurs muettes dites ; la part locale illisible n'est plus affichee 100 % (`9a39036ba`)
- **elicitation** : patch H3 aligne sur le marqueur muet-ok du hub (`7e3ad54ae`)
- **session** : deux silences du demarrage dits (vus non memorises, resume illisible) (`b3409d748`)
- **publication** : le workflow Forgejo au faux vert ne part plus au public (`bbf0dabfd`)
- **hook-stop** : la raison du blocage traverse le tube intacte (`37046c771`)
- **cles** : une revocation ne se perd plus sous ecrivains concurrents (`539b2ee7e`)

### Documentation
- **wiki** : reference des modules regeneree (2 460 modules) (`3fdc91b9d`)
- **prompts** : audit 2.1.296 - recit, compteurs figes et majuscules retires (`540f87d12`)

### Maintenance
- **ui** : campagne isolee du vrai registre, doublure a jour, inscrite en suite pure (`68af80e85`)
- **audit** : temoin pip-audit du 13/10 versionne pour la CI de reference (`9b57957b1`)

<!-- changelog: 83035a38b..6a667c2ee -->
## 2026-10-13 — alpha `83035a38b..6a667c2ee` (19 commits)

### Nouveautés
- **publication** : integration des forges miroirs, fiche et wiki rejouables (`cdb8139ee`)
- **publication** : miroirs durcis, surface fermee et main/tags proteges (`d1e48738b`)
- **publication** : releases et vitrine alignees sur GitHub, CI de verification du miroir GitLab (`6fd256b35`)
- **publication** : tickets des miroirs renvoyes vers GitHub, CI GitLab active et durcie (`da47afd84`)
- **miroirs** : meme logo que l'organisation GitHub sur GitLab et Codeberg, pose si absent puis relu (`92a4b1dd8`)
- **portail** : relais du coffre pour l'owner, par delegation de WEBHUB (`56c45f90b`)
- **donnees** : racine des donnees hors site-packages une fois installe (`9ef464b62`)
- **donnees** : installe, les dossiers de donnees redirigent hors de site-packages (`a59212047`)
- **hooks** : un tour ne se termine plus sur une attente passive (`1d0699751`)

### Corrections
- **installeur** : semer EDITOR depuis le registre (--from-registre) (`21e1f907b`)
- **wheel** : embarquer les sources du dispatcher Go, jamais son binaire (`ca3e85314`)
- **acceptance** : arreter l'arbre de services sans psutil sur le banc (`d534b0541`)
- **acceptance** : sorties decodees en errors=replace, except nomme (`32f2b0b82`)
- **hub** : plus aucune police chargee depuis Google sur les pages de :8766 (`c8a859e02`)
- **web_hub** : le resume de veille montre les veilles qui ont ingere (`0dd412cfb`)
- **auth** : sans maitre, un jeton d'agent prouve garde son ring (`b3d34af7a`)
- **hooks** : except nomme, sortie decodee en errors=replace (`6a667c2ee`)

### Documentation
- **installation** : ou vivent les donnees, et la desinstallation propre (`eac35faea`)

### Maintenance
- **ci** : NR du relais owner en suite pure ; semeur dit un ring illisible (`90587d553`)

<!-- changelog: 250abac55..84a51e233 -->
## 2026-10-13 — alpha `250abac55..84a51e233` (20 commits)

### Nouveautés
- **publication** : miroirs du depot PUBLIC et vitrine Hugging Face statique (`2cd3ebb2a`)
- **installation** : parcours du README depuis PyPI mesure de bout en bout (`58c31c623`)
- **installeur** : nokido-composants pose modeles et Knowledge Pack (`c41c24c19`)
- **installeur** : deno epingle et pose par nokido-composants (`f3b347f31`)
- **installeur** : jeton du premier client seme, presente par le CLI nokido (`8ec621baa`)
- **readme** : le bloc pip annonce le parcours complet des la version qui le sert (`dab8e45af`)

### Corrections
- **coffre** : le migrateur reconnait les secrets en _PASSKEY, _PASSPHRASE et _API (`dfd9e7d45`)
- **coffre** : ARTIFICIALANALYSIS.AI et CONTROL_PLANE_TUNNEL_ID designees secrets par l'owner (`0f8befa81`)
- **publication** : git tolerant au binaire, arbre illisible dit au lieu d'avale (`23748aeff`)
- **paquet** : les epinglages distribution/ partent dans la wheel (`c1e1dabfe`)
- **paquet** : schema et seeds de la base dans la wheel, sans identite des auteurs (`668fa8f27`)
- **cli** : sept chemins muets du CLI nokido resserres ou dits (`091dd088b`)
- **base** : le premier amorcage pose access_switches vide, plus de refus total (`043b818ed`)
- **cli** : nokido hub lit les reponses MCP en flux SSE (`4f55fb490`)

### Documentation
- **readme** : premier usage = le chemin mesure, plus un ask anonyme refuse (`84a51e233`)

### Maintenance
- **installation** : premiere requete reussie sans cle ni jeton, mesuree (`16ee09f37`)
- **installation** : saut voulu d'un bloc SSE non JSON marque muet-ok (`2c971fc00`)
- **installation** : le parcours paquet mesure par defaut la wheel du snapshot teste (`569035421`)
- **release** : 0.20.11 (`1aa4b8106`)
- **installation** : l'acces anonyme a rag se mesure, il ne se juge pas (`7db8b4138`)

<!-- changelog: 81cbc1766..ae076e4e1 -->
## 2026-10-13 — alpha `81cbc1766..ae076e4e1` (1 commit)

### Maintenance
- **cliquet** : imports morts -- le lien repare forge_mixin_ui -> forge_orchestrator.SessionContext sort du socle (CI 38438500048 rouge 1/14092) (`ae076e4e1`)

<!-- changelog: 66df7a2c6..cc5e6935e -->
## 2026-10-13 — alpha `66df7a2c6..cc5e6935e` (26 commits)

### Nouveautés
- **session** : osmoregulation de SessionContext -- digestion avant eviction, zero perte (travail AGY integre) (`15a6b37e9`)
- **conv_indexer** : toute la surface cognitive -- Gemini .jsonl de tous les projets, Codex au format reel (lot L1, travail AGY integre) (`d104e2295`)
- **conv_indexer** : tache nocturne versionnee (XML du depot) et trace datee de chaque passage (`6e7ac70de`)
- **rsi** : l'ecrivain de contournement du juge est GELE (debat swarm, Q2) (`870767495`)
- **rsi** : held-out disjoint et deterministe dans le juge de mutation (debat swarm, Q1) (`df1f857cf`)
- **pouls** : le pouls HTTP suit le rythme du coeur au lieu de sa propre montre (`b45b1032b`)

### Corrections
- **blackboard** : les zones de gouvernance ne sont plus elaguees par le TTL (roadmap effacee par l'age) (`1d2232cbc`)
- **bureau** : les icones START, Restart et STOP lancent la stack par le Control Panel, donc avec le tray (`133d918ac`)
- **bureau** : une seule icone Nokido lance la stack et le tray (`a52cead28`)
- **bureau** : pause de fin du lanceur sans console qualifiee (gate recidive) (`318c6a8d8`)
- **recidive** : conv_indexer et warmup_rag disent ce qu'ils ecartent (11 sites muets) (`ec12301ea`)
- **recidive** : idiome get_running_loop de warmup_rag qualifie muet-ok (`3c50b5de3`)
- **conv_indexer** : couverture() dit ILLISIBLE au lieu de n=0 quand le compte ne peut pas lister la racine (`9061c440c`)
- **traces** : la cause d'un echec fournisseur atteint la trace (ERR:402, ERR:403, ERR:429, ERR:timeout) (`11a744fbd`)
- **recidive** : forge_network_logger -- deux except nus restreints au cas attendu (client SSE deja retire) (`f547ceb16`)
- **proxy** : une surcharge de modele dans ask() ne fuit plus vers un appel concurrent (`32d0e01f9`)
- **tests** : quatre tests rouges hors CI repares et inscrits (lot L5, travail AGY integre) (`015636fcd`)
- **recidive** : juge -- lignes illisibles du ledger comptees ; tableau de bord expose rejets held-out et illisibles (`71712b94b`)
- **pouls** : un fil de pouls de test ne survit plus a son test (organes fantomes temoin_* vus par le corps) (`e858d4d06`)
- **recidive** : forge_heartbeat -- pouls non ecrit, stats RAG et taskkill d'agent en derive dits ; repli mmap qualifie (`cc5e6935e`)

### Documentation
- **chantier** : cloture des roadmaps -- inventaire de toutes les sources, regle de cloture, lots Claude/AGY (`159fee64f`)
- **chantier** : lot L9 -- fiabiliser l'auto-amelioration recursive, en tete (etat mesure, criteres) (`b06025ad5`)
- **chantier** : L9 -- mesure corrigee, tous les candidats sont tries ; le trou est l'absence d'effecteur pour 2 traitements sur 4 (`1d8728f1c`)
- **chantier** : L9 -- verdicts du swarm, faits du 13/10, revue externe confrontee au code (deltas seulement) (`bd5c3102c`)
- **chantier** : L9 -- proposition chiffree du premier reglage L1 (embed.batch_size, decision owner) (`4126dfe51`)

### Maintenance
- **oplog** : NR des tests retires rendu hermetique (CI 38417635404 rouge) (`7d25c4657`)

<!-- changelog: 50807e187..6137f9fcd -->
## 2026-10-13 — alpha `50807e187..6137f9fcd` (8 commits)

### Corrections
- **egress,tests** : exception d'entropie epinglee par valeur ; test leptine reisole sur la base M2M (`55181dc15`)
- **qualite** : pylint ignore l'alias runtime nokido_agent (E0401 systematique sur l'import canonique) (`fc308f202`)
- **regulation** : un reveil vers :5557, retire par politique, n'est plus crie comme une panne (`4f21a0fc4`)
- **oplog** : un test retire par un commit connu sort de l'alerte 'cite mais absent' (`f74b13834`)
- **docs** : le gate des chemins ne tronque plus les extensions et classe RUNTIME les fichiers crees a l'execution (`e77b01721`)
- **gates** : cliquet de capacites sans faux BLOCK, wiki 20 regenere, doctrine bounded_queue corrigee, test post-commit realigne (`75d556f76`)
- **recidive** : chemins d'erreur muets traites dans curiosity, diagnostic, egress et oplog (20 sites) (`a6cb5242c`)
- **recidive** : 46 chemins d'erreur muets du gestionnaire de ressources traites ; 2 tests morts hors CI repares (`6137f9fcd`)

<!-- changelog: 2f08e7f64..e07430d65 -->
## 2026-10-13 — alpha `2f08e7f64..e07430d65` (28 commits)

### Nouveautés
- **observabilite** : sonde passive du chemin chaud derriere interrupteur (`58fd8b59d`)
- **stats** : statistique publique produite par une Action du depot public (`ed3e60c18`)
- **observabilite** : la sonde lit la vraie file du hub, le pool to_thread (`7b5e0cb6c`)

### Corrections
- **ci** : lock du runtime re-fige, doublons dist-info tranches par le RECORD (`5f1eae45a`)
- **veille** : la matiere retenue n'est plus tronquee (OpenAlex, arXiv, GitHub) (`fb263163a`)
- **jobs** : job_status rend la fin du .err, le guet nomme le motif (`39e37c8e9`)
- **veille** : verify_kw ne rend plus la meme requete trois fois (`1b95da276`)
- **veille** : moteurs a CAPTCHA ecartes, GitHub et URL du theme dans la chaine (`50abfb8a2`)
- **docker** : le keeper repare l'integration WSL cassee apres mise a jour (`abb7f4c1c`)
- **veille** : les cibles donnees dans le theme passent d'abord dans refine (`30b667338`)
- **agy** : une fusion n'est pas du travail produit, et sans commit propre ce n'est pas un succes (`e37c784be`)
- **docker** : integration WSL preventive sur mise a jour, preuve positive, signal a la moelle (`96373299b`)
- **veille** : la veille automatique porte son identite RSS_WATCHER au ring 3 (`bb0f4bc6a`)
- **p1** : le gate RAM ne refuse plus sur une lecture dementie par la mesure directe (`ff41b0fee`)
- **endocrine,guet** : hormones jetees comptees et exposees ; guet mesure l'arbre du job avant de dire FIGE (`8c9832c28`)
- **autoregulation** : gardes RAM sur plancher 60 s, pas sur un instant ; bord >= 95 % decide a l'instant (`aacbc6e2f`)
- **soif** : generation des themes de corpus avec repli local quand Cerebras tombe (`78a6b4ea2`)
- **hub** : whoami ne gele plus la boucle du hub (corps en to_thread, comptes par domaine en cache) (`6595e8bf7`)
- **diagnostic** : un ROOT sous-dossier d'un autre depot rend le perimetre versionne ILLISIBLE, pas vide (`12eeaf313`)

### Documentation
- **chantier** : viabilite de la cellule, criteres et repartition Claude/AGY (`c3d9e728b`)
- **chantier** : ecrire dans le worktree, Nokido.py gele par l'owner (`dd219f1bb`)
- **veilles** : fiches V8 (AGC priorite, reprise par phases) et V9 (MARI portes temporelles) d'AGY, corrigees en revue ; hormones: dernieres pertes muettes dites (`4bd8dbac4`)

### Maintenance
- **essai** : gates + suite pure sur runner Windows GitHub-hosted, branche essai/ci-hosted (`ad44eb369`)
- **essai** : prefixe ci-hosted/**, lock en --no-deps, echec d'installation qui sort en rouge (`5bcae206a`)
- **ci** : inscrire les NR du lot dans PURE_TESTS (`35fead2b3`)
- **docker** : le keeper dit pourquoi ses trois nouveaux except se taisent (`bc2b87512`)
- **docker** : annoter le dernier except voulu du keeper (`d7722b3fe`)
- **diagnostic** : subprocess du NR en errors=replace (gate firehose) (`e07430d65`)

<!-- changelog: c170e7d0a..ebbbf9b31 -->
## 2026-10-13 — alpha `c170e7d0a..ebbbf9b31` (3 commits)

### Corrections
- **ci** : les 3 NR du 13/10 entrent dans la suite pure (`abf685e89`)
- **diagnostic** : un import mort dans un fichier non versionne n'est plus une douleur du corps (`f7983e1ea`)
- **diagnostic** : git ls-files en mode texte avec errors=replace (`ebbbf9b31`)

<!-- changelog: 8a033f6cd..e9dcd8b86 -->
## 2026-10-13 — alpha `8a033f6cd..e9dcd8b86` (3 commits)

### Nouveautés
- **audit** : pip-audit de TOUS les envs du poste (--tous-les-envs) (`9a190ad2c`)

### Corrections
- **enricher** : lire les PDF sans PyPDF2, et dire quand aucune bibliotheque n'existe (`4ac8ef306`)
- **audit-prompts** : le rappel ne pretend plus que le changelog ingere couvre la version vue (`e9dcd8b86`)

<!-- changelog: 726896c7f..df8ff12cb -->
## 2026-10-12 — alpha `726896c7f..df8ff12cb` (10 commits)

### Corrections
- **outil** : forge_deno_check dit ILLISIBLE et le remede quand deno lui est refuse (`4bb514446`)
- **outil** : forge_deno_check -- le repli par processus dit son echec au lieu de l'avaler (`9172cd472`)
- **superviseur** : parseur TOML deno.land/std 0.224.0 -> jsr:@std/toml 1.0.11 (GHSA-crjp-8r9q-2j9r) (`8f86f46bd`)
- **outil** : forge_deno_check -- cache deno inscriptible par le compte qui verifie (`5b83d44df`)
- **securite** : cache disque de dspy coupe (diskcache sans correctif) ; import dspy hors ligne non fatal (`dcd3369eb`)
- **outil** : forge_archi_lint trouve semgrep dans son environnement isole (uv tool) (`24746c709`)

### Maintenance
- **dspy** : silence volontaire du deballage d'enveloppe motive (muet-ok) (`46e3dd6d9`)
- **suite pure** : les NR dspy cache disque et deno_check y entrent (zero service externe) (`364077d13`)
- **archi_lint** : saut d'un candidat semgrep absent motive (muet-ok) (`d11cf621c`)
- **compat** : routeurs inclus de fastapi 0.143 et relecture py7zr 1.x (`df8ff12cb`)

<!-- changelog: aae969a44..3a82b2405 -->
## 2026-10-12 — alpha `aae969a44..3a82b2405` (1 commit)

### Corrections
- **deps** : torch 2.11.0 -> 2.13.0 (GHSA-rrmf-rvhw-rf47) ; planchers et lock de retour arriere (`3a82b2405`)

<!-- changelog: bfd9c21d2..8d1f01e3a -->
## 2026-10-12 — alpha `bfd9c21d2..8d1f01e3a` (2 commits)

### Corrections
- **deps** : mcp 1.27.2 -> 1.28.1 -- alerte Dependabot #282 (Host/Origin WebSocket) (`b52a81015`)
- **mesure** : le hub mort entre deux etapes dit son code de sortie ; deux dettes de nom (`8d1f01e3a`)

<!-- changelog: 0839ae042..4c6eaf5cd -->
## 2026-10-11 — alpha `0839ae042..4c6eaf5cd` (3 commits)

### Nouveautés
- **netcfg** : NetcfgMCP et NetcfgUI sur les paquets PyPI -- plus de depot voisin (`74e152c32`)

### Corrections
- **deps** : uvicorn 0.46.0 -- requirements-organisme etait non resoluble (mcp exige uvicorn>=0.31.1) (`5e9a3afdc`)
- **regulation** : le sommeil RAM du gestionnaire de ressources respecte neverSleep (`4c6eaf5cd`)

<!-- changelog: e0e228797..848233a75 -->
## 2026-10-11 — alpha `e0e228797..848233a75` (4 commits)

### Corrections
- **robustesse** : trois chemins muets disent ce qu'ils ecartent (`3ab641c52`)
- **installation** : mesure 5 -- SDK mcp declare, HOME de root, lanceurs delegants suivis (`848233a75`)

### Documentation
- **portabilite** : rendre leur texte a 22 docstrings abimees par l'ancien portabiliseur (`4f6e2d76f`)
- **wiki** : retirer les fichiers qui n'ont jamais existe, pointer les vrais modules (`563c98313`)

<!-- changelog: 7a34871d2..231f88cd3 -->
## 2026-10-09 — alpha `7a34871d2..231f88cd3` (8 commits)

### Nouveautés
- **installation** : Caddy et Ollama epingles, executables .exe portables (`95961e770`)
- **installation** : amorcage du coffre d'une machine neuve sous SYSTEM (`0b1a6b758`)
- **installation** : installeur produit des composants epingles, dispatcher Go, tunnel propre au poste (`63b8d80cf`)
- **installation** : runAs sous Linux et macOS -- comptes dedies, coffre root, superviseur root (`aa074460b`)

### Corrections
- **installation** : base RAG de netcfg par variable, sorties systemd/launchd decodees sans crash (`4721ba2f1`)

### Documentation
- **wiki** : page de reference des modules regeneree (2457 modules, 655 sans docstring) (`231f88cd3`)

### Maintenance
- **nr** : plafond propre a la sonde TUI reelle (budget 40 s > 30 s de la suite) (`b01d91db5`)
- **cliquet** : plafond docstring abaisse 656 -> 655 (gain grave) (`58b0b4656`)

<!-- changelog: ecfa26709..9fb00aa9e -->
## 2026-10-09 — alpha `ecfa26709..9fb00aa9e` (2 commits)

### Nouveautés
- **installation** : organisme complet sur machine neuve -- dependances, base, Qdrant epingle (`e61dbf03b`)
- **installation** : comptes runAs crees par l'installeur, superviseur en tache SYSTEM (`9fb00aa9e`)

<!-- changelog: 7fe6d52e7..4418d11bc -->
## 2026-10-08 — alpha `7fe6d52e7..4418d11bc` (1 commit)

### Corrections
- **superviseur** : les services runAs, AGY et le runner CI demarrent (ou se taisent a raison) sur une machine neuve (`4418d11bc`)

<!-- changelog: 8b8113840..6c7e880b6 -->
## 2026-10-08 — alpha `8b8113840..6c7e880b6` (1 commit)

### Corrections
- **superviseur** : l'organisme complet trouve ses chemins sur une machine neuve -- vars machine, deno verifie, llama.cpp macOS (`6c7e880b6`)

<!-- changelog: 03903060a..0787a3b0d -->
## 2026-10-08 — alpha `03903060a..0787a3b0d` (2 commits)

### Nouveautés
- **dist** : mesure de l'organisme COMPLET sur machine vierge -- Windows, Linux, macOS (`1fc4da412`)

### Corrections
- **dist** : l'arret incomplet des services de la mesure organisme se dit (`0787a3b0d`)

<!-- changelog: 0e8d772c6..9ff0cd12e -->
## 2026-10-08 — alpha `0e8d772c6..9ff0cd12e` (1 commit)

### Maintenance
- **release** : 0.20.10 (`9ff0cd12e`)

<!-- changelog: 30f9613f7..ca64e9a34 -->
## 2026-10-08 — alpha `30f9613f7..ca64e9a34` (1 commit)

### Corrections
- **embed** : :8099 n'est plus ecarte pour un texte long -- limite apprise de l'embedder, lot 1024 mesure (`ca64e9a34`)

<!-- changelog: 65f6b0f93..6d3512c99 -->
## 2026-10-07 — alpha `65f6b0f93..6d3512c99` (1 commit)

### Corrections
- **rag** : l'import ecrase son entree rag_fts par purger_fts, jamais par une purge qui balaie l'index (`6d3512c99`)

<!-- changelog: c91ec2527..68bf7d241 -->
## 2026-10-07 — alpha `c91ec2527..68bf7d241` (2 commits)

### Corrections
- **rag** : la recherche lexicale du hub ne plante plus sur une question, et le pack alimente rag_fts (`8aae63924`)
- **dist** : quatrieme passe du test d'installation -- Deno sous PowerShell, recherche de soi-meme (`68bf7d241`)

<!-- changelog: 663d0452d..28add6024 -->
## 2026-10-07 — alpha `663d0452d..28add6024` (3 commits)

### Nouveautés
- **doctor** : liens d'installation epingles et modeles suggeres selon la machine (llama.cpp, Ollama, LM Studio) (`243feedd4`)

### Corrections
- **install** : l'amorcage cree la base et son schema sur machine vierge (`5d5569c39`)
- **doctor** : llama-server et Deno trouves la ou l'installation les pose ; troisieme passe du test (`28add6024`)

<!-- changelog: 0c17e2786..2df9d9074 -->
## 2026-10-07 — alpha `0c17e2786..2df9d9074` (2 commits)

### Nouveautés
- **doctor** : profil d'installation -- dev (defaut) ne bloque que sur Python, Git, Deno, llama-server et bge-m3 (`4ce5ecea7`)

### Corrections
- **dist** : deuxieme passe du test d'installation -- chemin documente, doctor final, journaux sous Windows (`2df9d9074`)

<!-- changelog: e3c63ebe3..19e7520d9 -->
## 2026-10-07 — alpha `e3c63ebe3..19e7520d9` (1 commit)

### Corrections
- **nr** : le snapshot du dist embarque chaque workflow de WORKFLOWS_DIST depuis le SHA promu (`19e7520d9`)

<!-- changelog: 753693199..f399013ae -->
## 2026-10-07 — alpha `753693199..f399013ae` (1 commit)

### Nouveautés
- **dist** : repetition generale -- le test d'installation se lance sur une branche essai/** du depot public (`f399013ae`)

<!-- changelog: 750b39314..f47cd57e4 -->
## 2026-10-07 — alpha `750b39314..f47cd57e4` (7 commits)

### Nouveautés
- **dist** : le wiki GitHub du depot public se reconstruit a chaque promotion (`3e4764b49`)
- **dist** : Knowledge Pack essentiel -- fragments prouves publics ; bge-m3, reranker et llama.cpp epingles (`aa6b7472e`)
- **dist** : acceptation de l'installation complete sur runners GitHub vierges (`f47cd57e4`)

### Corrections
- **deps** : paramiko 5.0.0, netmiko 4.8.0, GitPython 3.2.0 (`badb3daae`)
- **dist** : la release refuse le pack RAG non filtre (`ff0f31bd6`)

### Documentation
- **produit** : offre 1 -- le hub d'agents pour developpeurs (`731078ca1`)
- **wiki** : accueil aligne sur le positionnement du README (`d55911d60`)

<!-- changelog: bc0f4d8b5..47a99f2b9 -->
## 2026-10-06 — alpha `bc0f4d8b5..47a99f2b9` (1 commit)

### Corrections
- **nr** : plafond 300 s pour le test aux deux pytest imbriques (`47a99f2b9`)

<!-- changelog: cca1008e0..c3038d1a5 -->
## 2026-10-06 — alpha `cca1008e0..c3038d1a5` (1 commit)

### Corrections
- **dist** : manifestes rescelles apres la montee de requirements.txt (`c3038d1a5`)

<!-- changelog: 7003e2e7d..bb8cb79ea -->
## 2026-10-06 — alpha `7003e2e7d..bb8cb79ea` (1 commit)

### Maintenance
- **ci** : environnement certifie et audit archives apres la montee de securite (`bb8cb79ea`)

<!-- changelog: bc1c517c5..af8eb6581 -->
## 2026-10-06 — alpha `bc1c517c5..af8eb6581` (1 commit)

### Corrections
- **nr** : le statut alpha reste DIT sans exiger la phrase qui niait pip (`af8eb6581`)

<!-- changelog: 741c65341..ae79058e8 -->
## 2026-10-06 — alpha `741c65341..ae79058e8` (8 commits)

### Nouveautés
- **regulation** : bail de priorite -- la tache prioritaire prend le dessus et rend ce qu'elle a pris (`b5dd8db69`)

### Corrections
- **nr** : timeout 120 s sur le NR du controleur de mutation (pytest imbrique) (`e3c5570ea`)
- **pair** : chaque capsule porte sa regle de depot -- travail sur nokido-private, jamais le public (`eb55e50e5`)
- **deps** : pypdf 6.19.0 et GitPython 3.1.62 (avis hauts du depot public) (`ac8a10910`)
- **readme** : le README ne nie plus pip quand PyPI sert, et la contradiction bloque la promotion (`403851d03`)
- **regulation** : le bail en observation s'ouvre a tout organe authentifie (`9dad8c77c`)

### Performance
- **tests** : l'isolation des organes ne cree plus un repertoire temporaire par test (`b58f8faca`)

### Maintenance
- **release** : 0.20.9 (`ae79058e8`)

<!-- changelog: f85c19b03..151a1c3e7 -->
## 2026-10-02 — alpha `f85c19b03..151a1c3e7` (3 commits)

### Corrections
- **nr** : le NR du frein auto ne sonde plus le vrai depot ni n'ecrit l'op-log reel (`cf024c8c6`)

### Maintenance
- **release** : chemin PyPI rouvert -- le tag du dist publie TestPyPI, puis PyPI (`a9af5178d`)
- **release** : 0.20.8 (`151a1c3e7`)

<!-- changelog: 479480200..cb5c5c906 -->
## 2026-10-02 — alpha `479480200..cb5c5c906` (2 commits)

### Corrections
- **agy** : rev-list de l'effet observe avec `--` -- cause CI enfin dite par le rc (`16a33517c`)
- **nr** : les NR du garde de jobs suivent l'ordre sans course, et ne passent plus a vide (`cb5c5c906`)

<!-- changelog: f72ce48c1..999131679 -->
## 2026-10-02 — alpha `f72ce48c1..999131679` (10 commits)

### Corrections
- **nr** : le NR telemetry_guard ne lit plus le vrai coffre (`345515c2b`)
- **nr** : le NR anti-thrashing du worker teste le garde, plus un double import (`567a96ab6`)
- **dist** : le cartouche CI du dist vise un workflow qui existe ; NR swarm declares en CI (`999131679`)

### Documentation
- **readme** : tableau de statut au reel et traductions alignees sur le renommage (`713b6fa62`)

### Autres
- Test de non-regression pour forge_swarm_patch (`858f3279e`)
- Test de non-regression pour forge_swarm_context (`6690c98ea`)
- Test de non-regression pour forge_swarm_orchestrator (`aedc82a4c`)
- Test de non-regression pour forge_swarm_agents (`a6fa39d92`)
- Test de non-regression pour forge_swarm_debate (`9d1cea189`)
- Test de non-regression pour forge_swarm_telemetry_guard (`6d90a6322`)

<!-- changelog: 850270044..f72ce48c1 -->
## 2026-10-02 — alpha `850270044..f72ce48c1` (67 commits)

### Nouveautés
- **superviseur** : journal SANS PIPE pour les services Python (forge_logboot), 3 pilotes (`595c8381a`)
- **superviseur** : journal sans pipe etendu a 44 services Python (47 au total) (`792721c53`)
- **superviseur** : journal sans pipe pour le hub et netcfg (50 services) (`203103258`)
- **coffre** : forge_env_to_vault --alias -- neutraliser un nom generique du .env range au coffre sous son vrai nom (`332c7da2a`)
- **embed** : campagne cloud Modal puis Cloudflare (meme modele bge-m3), masquee, cause d'echec dite (`2ef3bf74f`)
- **rsi** : porte unique de l'evolution autonome -- armement owner, frein, verrou humain (`7fbba5f8c`)
- **pairs** : la quarantaine s'entretient seule -- cloture par preuve de commit, expiration des orphelins (`ae9a54df9`)
- **rsi** : premiere capacite mesuree -- retrieval dense sur un examen held-out SCELLE (`a298f7583`)
- **veille** : forge_job_watch_cli --pair -- un rendu de pair cloud reveille la boucle du client (`fbb848e17`)
- **regeneration** : mesure apres application, revert prouve, set_param L1 (rendu claude.ai relu) (`c28886962`)
- **corrigibilite** : l'etat de l'evolution autonome est visible dans le statut d'arret (`e94e9a936`)
- **soif** : lot B -- aveuglement partiel, cycle de vie des lacunes, plafond par fenetre, etalonnage gele (`9ec96173d`)
- **rsi** : frein automatique sur recul de capacite, lecteur des capacites mesurees (`b0d0df72a`)
- **dist** : manifeste de distribution versionne, validateur fail-closed dans le compositeur (`2ad2a31ee`)
- **jobs** : capteur de fin -- timed_out VRAI/FAUX/INCONNU et cause de fin par fiche (`88b059c26`)
- **rag** : journal d'usage HORS base RAG -- recherches, citations, triplets (`59e81506b`)
- **llm** : capacite OBSERVEE des fournisseurs depuis les en-tetes x-ratelimit-* (`a83dade5a`)

### Corrections
- **pair** : PYTHONUNBUFFERED pour le journal du pair MCP (`6fdcd2224`)
- **ingest** : version courante seule, agregats llms-full ecartes, lexical garde (`dd4452fa7`)
- **rag** : cliquet INSERT OR IGNORE vers rag_chunks + 3 ingesteurs migres (`03922c868`)
- **golden** : socle resserre sur 33 dettes corrigees, le non-lu n'est plus un recul (`98fca0f74`)
- **rag** : 24 ecrivains migres hors INSERT OR IGNORE nu, socle 32 -> 1 (`d6c8364a4`)
- **superviseur** : journaux de service hors pool bloquant ; ctl restart sans course (`f5f725567`)
- **hub** : dernier INSERT OR IGNORE nu vers rag_chunks migre, cliquet a 0 (`cbd864c85`)
- **logboot** : un service qui reemballe stdout ne ferme plus le tampon partage (`8b96f26cb`)
- **blackboard** : six publications vers le tableau noir echouaient depuis toujours (`a83332982`)
- **evenements** : comm_watch et presence appelaient emit, absent de forge_critical_events (`eff48d288`)
- **imports** : cliquet des imports internes morts (socle 57 -> 52) et 5 capacites rebranchees (`654a82a4c`)
- **secrets** : forge_router_gateway ne recopie plus Nokido.env dans l'environnement ; banc embedder conclu (`b7ec112e9`)
- **secrets** : un secret de Nokido.env se lit au COFFRE, jamais dans le fichier (decision owner) (`1fdbbda10`)
- **purge** : la purge M2M ne vise que le TRAITE, sur la base M2M, et seulement armee (decision owner) (`7243b0065`)
- **securite** : la couche reseau MCP est restauree, corrigee, et enfin chargee (decision owner) (`c4b3fde28`)
- **api** : pont llama.cpp, keeper, replis ollama et rapport distill reecrits (decision owner) (`a598e90b9`)
- **secrets** : le hub charge ses secrets au COFFRE, plus jamais le .env en clair (GO owner allow_critical) (`6f71e3673`)
- **purge** : le purgeur unique ne supprime que le TRAITE, defini par le postal (decision owner) (`5b6f39c75`)
- **superviseur** : les points d'entree des pairs exterieurs ne s'endorment plus (claude.ai ne pouvait plus s'inscrire) (`bd54b4dad`)
- **superviseur** : la rafale RAM deleste par cout et ne fauche plus la regulation (`d2f9ab6be`)
- **soif** : lexical classe, panne != lacune, un seul instrument, douleur escaladee sur transition (`b09d2d87c`)
- **soif** : un oeil lexical ferme n'est pas un gap (aveugle_lexical_abstention) (`75a539562`)
- **rsi** : un candidat ne se juge plus avec ses propres tests ; aucun chemin ne contourne le juge (`2bf7b96e4`)
- **embed** : le texte envoye a l'endpoint Modal est masque, rien ne part sans masqueur (`1519b85e4`)
- **rsi** : un compte de fichiers ne prouve jamais un gain ; le gain se lit dans les capacites mesurees (`d2ffaf64a`)
- **pairs** : preuve de traitement = trailer « Traite-pair: <id> », plus jamais un sha ni une mention (`2b95645c5`)
- **gardes** : bash_guard accepte Monitor forge_job_watch_cli --pair, forme toujours fermee (`ae8e33407`)
- **agy** : la delegation travaille dans le worktree d'AGY ; le resultat porte l'effet observe (`d665c8360`)
- **agy** : comptage des commits en errors=replace (gate firehose) (`9a0acc943`)
- **embed** : decodeur de vecteurs tolerant au JSON, regle unique (decision owner) (`10b0afd1b`)
- **agy** : un rendu NEED_HUMAN_APPROVAL / NEED_CLARIFY / ERR_* n'est plus transmis en OK_DONE (`4e3573a2e`)
- **agy** : un OK_DONE dont l'artefact declare n'existe pas n'est plus un succes (`3b6e00612`)
- **secrets** : un seul enrobage pour les chargeurs de demarrage (cliquet de duplication) (`3e054d33b`)
- **secrets** : GEMINI_API_KEY se lit au coffre dans les deux ponts Gemini MCP (`fc9c1ffe9`)
- **ssot** : un BLOCKER marque clos ne s'affiche plus parmi les bloqueurs (`88a93efef`)
- **agy** : la delegation principale refuse aussi un accuse de reception sans compte rendu (`eda65d022`)
- **jobs** : le garde ecrit la cause AVANT le signal de fin -- deux courses du wrapper supprimees (`1f61ca8d8`)
- **agy** : un rev-list en echec ne vaut plus « 0 commit » ; git du drain isole des GIT_* heritees (`7b364c23d`)

### Performance
- **hub** : la porte d'admission ne dort plus sur la boucle ; l'ecrivain differe reprend le verrou (`89afe899b`)
- **hub** : sortir de la boucle les gels mesures, et mesurer le pool to_thread (`e9deccaae`)
- **ingest** : llms.txt telecharge a plusieurs, ecrit seul et dans l'ordre (x4,3 mesure) (`17b872694`)
- **mcp** : importer le registre MCP ne charge plus torch (-159 Mo, -1,7 s par processus) (`17e7afbda`)

### Documentation
- **agy** : la politique fine existe ; decision owner : garder --sandbox (`7cb421b63`)

### Maintenance
- **logboot** : subprocess en mode texte avec errors=replace (avertissement du gate) (`66083d340`)
- Nokido.py (console TUI v13) GELE ; campagne d'embedding Cloudflare d'abord, Modal en relais (decisions owner) (`2d027c53c`)
- **veille** : sous-processus du garde en errors=replace (gate firehose) (`633cd083d`)
- churn auto (journal post-commit SKILL.md, horodatages backend, compteurs de routes UI) (`d7df96d03`)
- **ratchet** : plafond des modules sans docstring abaisse 879 -> 656 (decision tranchee le 02/10) (`e2ad7b561`)
- **ci** : 120 s pour le NR qui parcourt l'AST du depot entier (pypi baseline) (`3289c0fc2`)
- **release** : 0.20.7 (`f72ce48c1`)

<!-- changelog: 9180f8db5..798999b44 -->
## 2026-10-01 — alpha `9180f8db5..798999b44` (2 commits)

### Corrections
- **deps** : sentence-transformers 5.6.0, litellm 1.96.2, PyJWT 2.15.0 (`0ca4f8fff`)

### Maintenance
- **release** : 0.20.6 (`798999b44`)

<!-- changelog: fc309c0ab..dbf1ab75d -->
## 2026-10-01 — alpha `fc309c0ab..dbf1ab75d` (3 commits)

### Nouveautés
- **doctor** : nokido-doctor --vivant, ce qui bat organe par organe (`1a2a6b273`)
- **audit** : le tableau de statut prouve par le depot, le vivant par le corps (`123b4f7e0`)

### Maintenance
- **release** : 0.20.5 (`dbf1ab75d`)

<!-- changelog: 8c20fd918..95dd496af -->
## 2026-10-01 — alpha `8c20fd918..95dd496af` (5 commits)

### Nouveautés
- **audit** : le tableau de statut du README se confronte a services.toml (`1ff01415f`)
- **dist** : le bloc pip du README suit ce que PyPI sert (`95dd496af`)

### Documentation
- **readme** : tableau de statut au reel, declare a cote de la preuve (`b18b2d779`)
- **readme** : ouverture tiree du MANIFESTO, demarrage rapide en tete (`6062a6eed`)

### Maintenance
- **separation** : deporte les plans internes hors de l'atelier (`22c1c0498`)

<!-- changelog: deef0d10c..c0ffcdfae -->
## 2026-09-30 — alpha `deef0d10c..c0ffcdfae` (6 commits)

### Nouveautés
- **evolution** : arme les deux effecteurs les plus surs du tri (`4ac75719a`)

### Corrections
- **soif** : examen exteroceptif a la demande, piliers reclames ensemble (`e6eaca6a1`)
- **separation** : l'audit doc/code saute les docs deportes (export-ignore) (`c47568f15`)

### Maintenance
- **soif** : marquer muet-ok l'absence de demande manuelle (`f81318822`)
- **dist** : le promoteur vise la vitrine Nokido-labs/nokido (ex-nokido-dist) (`d88ab63c4`)
- **liveness** : le garde exige un disque PEUPLE de heartbeats declares (`c0ffcdfae`)

<!-- changelog: e30bad076..4d2d06496 -->
## 2026-09-30 — alpha `e30bad076..4d2d06496` (3 commits)

### Corrections
- **egress** : une cle owner/nom designe UN depot (vitrine vs atelier) (`e716b1af1`)
- **pont-github** : le pont lit l'atelier nokido-private, la description le nomme (`4d2d06496`)

### Maintenance
- **repos** : outils de dev sur l'atelier nokido-private, liens sur la vitrine (`bfcf49c6d`)

<!-- changelog: 35c3a011f..4607b0612 -->
## 2026-09-30 — alpha `35c3a011f..4607b0612` (4 commits)

### Nouveautés
- **release** : l'editeur se designe par la variable NOKIDO_EDITEUR, plus par un nom (`4607b0612`)

### Corrections
- **dist** : le commit du snapshot n'ecarte plus les fichiers du .gitignore (`c229fe6f2`)
- **dist** : nom de machine apres un echappement ou un souligne, SID machine generise (`b7d0f4633`)

### Maintenance
- **dist** : subprocess texte avec errors=replace dans le NR du commit force (`6537f925f`)

<!-- changelog: f891c7bea..7a4d6415a -->
## 2026-09-30 — alpha `f891c7bea..7a4d6415a` (1 commit)

### Nouveautés
- **publication** : IP_CLEARANCE, docs/ip en attente sauf liberation nominative (`7a4d6415a`)

<!-- changelog: 52ec03a79..f891c7bea -->
## 2026-09-30 — alpha `52ec03a79..f891c7bea` (1 commit)

### Nouveautés
- **publication** : dist pleinement fonctionnel, bloque seulement securite et vie privee (`f891c7bea`)

<!-- changelog: dda8ed456..52ec03a79 -->
## 2026-09-30 — alpha `dda8ed456..52ec03a79` (1 commit)

### Nouveautés
- **publication** : pseudonyme partout, garde de l'identite civile au promoteur (`52ec03a79`)

<!-- changelog: ea51b9316..dda8ed456 -->
## 2026-09-30 — alpha `ea51b9316..dda8ed456` (4 commits)

### Nouveautés
- **paquet** : wheel complete 0.20.4, sans manque ni fuite par les chemins (`3a24be590`)

### Corrections
- **dist** : le nom de machine en minuscules est generise, la defense le voit (`c8d34e209`)
- **release** : l'asset source de la release se tire de D, plus de S (`ffbe59fba`)
- **deps** : PyJWT 2.13.0 -> 2.14.0 (10 avis Dependabot, 1 critique) (`dda8ed456`)

<!-- changelog: 7028586b4..967418a6a -->
## 2026-09-30 — alpha `7028586b4..967418a6a` (2 commits)

### Nouveautés
- **release** : le dist devient l'editeur TestPyPI, en declenchement manuel (`967418a6a`)

### Maintenance
- **release** : nokido-agent 0.20.3 (`7a5f495d4`)

<!-- changelog: f72859efc..10ebf2dbe -->
## 2026-09-29 — alpha `f72859efc..10ebf2dbe` (13 commits)

### Corrections
- **goap_hub_bridge** : remplacer sys.stdout dans __main__, plus a l'import (`6155ec878`)
- **self_patcher** : remplacer sys.stdout dans __main__, plus a l'import (`563289487`)
- **paste_clean** : remplacer stdout/stderr dans __main__, plus a l'import (`0231419e1`)
- **ci** : suite pure collectee par liste, plus en ~900 arguments (`0194a53b1`)
- **handlers** : @loop merge lie save_orchestrator avant son checkpoint (`898a740b1`)

### Documentation
- **audit** : rapport stabilite de la CI -- tests a risque et cout de collecte (`5fa8b6f86`)
- **wiki** : traduction FR de 23-Orchestration-and-Workflows (`6c121f55a`)
- **generer_appui** : goap ne remplace plus sys.stdout a l'import (`46efc45f6`)
- **wiki** : page EN 23 titree « 23 — », plus « 20 — » (`dcb0287c6`)
- **wiki** : Home.fr.md liste la page 21, comme Home.md (`a45052e58`)
- **audit** : licences des modeles mesurees en local, tous providers (`10ebf2dbe`)

### Maintenance
- **ci** : timeout 120 s sur 158 fichiers de test a risque avere (`204e103e8`)

### Autres
- audit(licences): inventaire des poids cites par la config -- licences NON MESUREES (`9c485c119`)

<!-- changelog: ea3c441d0..ae22cc1c9 -->
## 2026-09-29 — alpha `ea3c441d0..ae22cc1c9` (77 commits)

### Corrections
- **securite** : l'outil anti-fuite d'export compte la phase C et ne recopie plus ce qu'il trouve (`ad67049ae`)
- **securite** : le serveur MCP HTTP refuse sans jeton et ne se laisse plus dicter l'identite (`c8333d968`)
- **docstrings** : une seule regle de lecture pour le wiki, introspect et les fiches RAG (`ae22cc1c9`)
- **at-dispatch** : HAS_IDS/HAS_SNIF lus sur le monolithe, plus par sys.modules (`f44a28bc6`)
- **handler_ci** : le journal d'erreur de @loop s'ecrit enfin (Path, datetime) (`8b2fe50d8`)
- **handler_ci** : @loop start importe enfin ImprovementOrchestrator (`cf48b5b14`)
- **dispatch_ai** : le SmartRouter recoit enfin la demande brute (_raw_demande) (`e6b61939e`)
- **legacy/skilltree** : importer asyncio, lu par la demo run_demo_cycle (`91ba67d88`)
- **at_dispatch** : importer rich.markup.escape, lu par six chemins d'erreur (`1653dee42`)
- **at_dispatch** : @ssh accepte le chemin de cle (Path importe) (`d17f32084`)
- **at_dispatch** : la reconnexion @ssh lit enfin le nom d'hote et le noyau (`83d8b7525`)
- **at_dispatch** : une reconnexion @ssh reussie ne finit plus sur une erreur (`0130bede7`)
- **at_dispatch** : importer debug_log, appele par @scan et @ids (`f560776ce`)
- **at_dispatch** : @scan transmet un moteur RAG lie a run_async (`5b015e54a`)
- **at_dispatch** : @ids ne commence plus par un NameError (HAS_IDS) (`708da2929`)
- **at_dispatch** : @ids lit son etat sur app, plus sur un self inexistant (`b94877c7b`)
- **at_dispatch** : @agentic lie son moteur avant de s'en servir (`130e9252c`)
- **at_dispatch** : @evolve lie RAG, reglages et versionnement avant usage (`483476406`)
- **at_dispatch** : @ollama status ne declare plus Ollama hors ligne a tort (`da9bd867c`)
- **at_dispatch** : @ragas lit l'etat d'Ollama sur app, plus sur self (`10f9d10ed`)
- **at_dispatch** : @services add construit et juge le service avec le bon module (`bc48e89c9`)
- **dispatch_ai** : le chemin rapide CHAT nourrit enfin le routeur predictif (`11533fc59`)
- **dispatch_ai** : une reponse multi-agents du SmartRouter ne finit plus en erreur (`ce4a92492`)
- **dispatch_ai** : la commande injectee rejoint l'historique du terminal (`a5be9861c`)
- **dispatch_ai** : une reponse avec un bloc bash ne finit plus en erreur (`7ba2f2ea0`)
- **dispatch_network** : l'etat de l'IDS se lit sur app, plus sur self (`ce6a11cd1`)
- **handler_ci** : @workflow list/cancel/logs atteignent le client Prefect (`1c0216c21`)
- **handler_ci** : @loop merge pose son checkpoint avant la fusion (`2373ab9f1`)
- **handler_rag** : @rag dev/drop/download construisent enfin leurs chemins (Path) (`8443768e4`)
- **handler_rag** : _validate_suggestion_async lit l'application qu'elle recoit (`980ac8aee`)
- **Nokido** : le wrapper _validate_suggestion_async transmet sa suggestion (`5fff9f3fe`)
- **hub_handlers** : @loop start/stop/status ne lisent plus un self inexistant (`b84ca7e77`)
- **hub_handlers** : @loop lie ses dependances avant de les utiliser (`1726b6897`)
- **hub_handlers** : @workflow hub affiche enfin le statut Hub + Core (`13b01d724`)
- **hub_handlers** : @workflow hub et @ci remote delegent avec app, pas self (`6a1127226`)
- **hub_handlers** : handle_workflow / handle_ci lient Prefect avant usage (`afda826df`)
- **forge_loop** : propagate_patch recoit ce que son corps utilise (`7d0885791`)
- **forge_loop** : apply_suggestion recoit la suggestion qu'elle applique (`ae7e1d0eb`)
- **forge_loop** : apply_suggestion lie versionnement et checkpoint avant usage (`d11905253`)
- **Nokido** : @apply atteint enfin une implementation (forge_loop.apply_suggestion) (`ec06a8be9`)
- **Nokido** : la verification de fin de @loop atteint son implementation (`e7897cf46`)
- **handler_patch** : @run affiche enfin le resultat de sa commande (escape) (`85b7d27dd`)
- **handler_patch** : classify_with_cmd classe enfin le texte qu'il recoit (`70246ecd9`)
- **handler_patch** : importer debug_log, trace de chaque decision de routage (`c3014e1b5`)
- **handler_patch** : classify_with_cmd importe l'AgentType de son appelant (`af05e2186`)
- **handlers** : le wrapper classify_with_cmd ne leve plus ImportError (`17e99d0e5`)
- **core_models** : IntentClassifier.classify_with_cmd transmet le texte recu (`2b0de931b`)
- **handlers** : le stub compose delegue a forge_compose.compose (`1a9484723`)
- **handlers** : le stub _handle_rag ne masque plus le vrai handler (`3a0d8efac`)
- **handlers** : @role lie les noms de forge_agents qu'il utilise (`bd54411a6`)
- **handlers** : importer debug_log, trace du routage et du scan (`db789c536`)
- **core_models** : PrefectManager.run_ssh_command atteint la fonction SSH (`8901b35e5`)
- **handlers** : get_remote_context atteint la fonction SSH du monolithe (`c29c33ef1`)
- **handlers** : process_user_input lie son classifieur d'intention (`c59028572`)
- **handlers** : process_user_input lie AgentType et SupervisorAnalysis (`29c3413d7`)
- **core_models** : changer de session ne leve plus NameError (unregister) (`fe7d58321`)
- **core_models** : IntentClassifier lie son predictif et sa trace (`fb68bc8ed`)
- **Nokido** : la jauge d'entropie importe ses seuils (ENTROPY_THRESHOLDS) (`8b88a976d`)
- **Nokido** : get_remote_context ne lit plus un self inexistant (`5bf673d17`)
- **agentic** : @evolve lie RAG et versionnement avant de les lire (`84b43af2e`)
- **disco** : @disco resout son proxy par forge_web, sans NameError (`d5043cdf6`)
- **mixin_ai** : lier AgentType et AGENT_META, lus a chaque bascule d'agent (`ad9678ca1`)
- **mixin_patch** : l'audit 3 agents lie son gestionnaire de memoire Ollama (`27ba368e8`)
- **mixin_patch** : apres l'audit, le focus revient au champ de saisie (`ba8617d55`)
- **mixin_patch** : les checkpoints de @loop merge et @apply lient leur orchestrateur (`0c47d9b2f`)
- **runtime** : OnnxEmbedder.load importe SentenceTransformer qu'il instancie (`599ce46b4`)
- **runtime** : OnnxGenerator lie og (onnxruntime-genai) au chargement et a la generation (`9e3c5ff14`)
- **ssh** : l'assistant de configuration SSH peut se composer (Vertical/Horizontal) (`52edb9301`)
- **ssh** : la reconnexion @ssh de forge_ssh lit le nom d'hote et le noyau (`3b733229a`)
- **ui_widgets** : les ecrans modaux peuvent se composer (Vertical importe) (`62ae2c528`)

### Documentation
- **pilote** : docstring de module pour 20 modules, redigee depuis leur code (`48bc07e3b`)
- **audit** : rapport « noms non definis » -- 531 signalements tries, 66 correctifs (`429cc61ca`)
- **audit** : noms non definis -- verifications d'execution (imports, essai de bout en bout) (`3b3be5df5`)

### Maintenance
- **nr** : helper _noms_lies -- un nom LU doit etre LIE sur son chemin (`4490415ab`)
- **nr** : helper _noms_lies -- balayage d'un module entier (`7fb6402ab`)
- **nr** : helper _noms_lies -- imports de noms introuvables (`35a972a8a`)
- **nr** : helper _noms_lies -- imports_introuvables reconnait les paquets (`2f48180c4`)

<!-- changelog: f9e438d89..b648f5e23 -->
## 2026-09-29 — alpha `f9e438d89..b648f5e23` (6 commits)

### Nouveautés
- **licences** : les 22 fichiers tiers du portail declares, epingles, licencies (`64f9e793e`)
- **licences** : le garde juge les dependances DECLAREES ; inventaire hors portail (`65e36e036`)

### Documentation
- **wiki** : reference des modules en paire EN/FR, generee (`321aa32b3`)

### Maintenance
- **nr** : conversation_log borne a 120 s, un verrou echoue en le disant (`d0a365137`)
- **nr** : borne 120 s pour les deux derniers tests a vrai git (`b092caf85`)
- **licences** : silence voulu du repli sur fichier marque muet-ok (`b648f5e23`)

<!-- changelog: 54b641efa..64cd9e692 -->
## 2026-09-29 — alpha `54b641efa..64cd9e692` (32 commits)

### Nouveautés
- **wiki** : l'aligneur renomme aussi les commandes du cutover, prouvees par pyproject (`c754feec1`)
- **qualite** : forge_docstring_masquee rend a Python les docstrings masquees par un `from __future__` (`b56fda541`)
- **livraison** : forge_changelog -- une section de CHANGELOG par push, tiree des commits (`d73a7f4ab`)
- **pairs** : `--repondre ... --texte` -- une reponse a un pair porte un compte rendu court (`3de3902a6`)
- **ordres** : hub action=demander_ordre -- accord owner par dialogue pour les pairs, Tailscale par le tray (`462676299`)
- **pairs** : les cinq accuses d'un echange -- envoye, recu, lu, repondu, reponse lue -- sur l'agent postal (`e22bf2f7a`)

### Corrections
- **wiki** : l'aligneur ne retouche jamais une page generee (`6051e6bfd`)
- **wiki** : l'empreinte du corps (L3) ne mesure plus la version de Python (`b93016ac3`)
- **qualite** : forge_docstring_masquee -- `--limite` borne les ecritures tentees, et chaque refus dit son motif (`dfde2cd81`)
- **livraison** : forge_changelog -- seul docs(changelog) s'exclut, et un refus d'ecriture est dit (`ae3eb33e3`)
- **webhub** : le journal racine ecrit hors de la boucle -- httpx gelait le portail :7400 (`2e098ff54`)
- **pairs** : la description de soumettre_tache dit la route reelle du genre 'deliberer' (`ad61cf9bf`)
- **design** : un token = une valeur -- hybride, anneau verifie et domaines alignes sur le hub (`79754b70b`)
- **design** : etape 5 -- un seul .lf-btn--danger, bandeau d'erreur au rouge de la palette, grille documentee a 248px (`56bd065cb`)
- **design** : --ease-in-out et --prov-local-tint alignes sur le hub -- socle de coherence vide (`7423b7bb7`)
- **pairs** : les renouvellements OAuth survivent au redemarrage -- persistes par leur seule empreinte (`7caf00c6e`)
- **pairs** : un pair lit ses reponses quelle que soit l'inscription OAuth qui les recoit (`d612b8a3f`)
- **anatomie** : forge_changelog declare un organe du lexique (Observabilite/Trace) (`06fef1c75`)
- **ci** : les deux regressions de la CI de reference 03dab6e22 + boite postale isolee pour TOUS les tests (`64cd9e692`)

### Documentation
- **wiki** : revue des pages > 60 j, lot 1 -- ce que le code dit, pas ce que la page croyait (`70b77c985`)
- **wiki** : revue des pages > 60 j, lot 2 -- TUI, premier lancement, knowledge pack, gouvernance (`7e167536f`)
- **wiki** : revue des pages > 60 j, lot 3 -- coffre, clients, FR condensees, SearXNG (`149f3efe6`)
- **wiki** : 25 pages relues datees du jour -- plus aucune page au-dela de 60 j (`0d1455d67`)
- **docstrings** : API ajoutee depuis le 22/09 decrite dans 38 docstrings de module (`a695e0973`)
- **wiki** : cartes L2 regenerees par l'owner apres le lot docstrings (`8f5b835dd`)
- **datation** : la note de tete des pages wiki tient en une ligne, « Mise à jour : date » (`e8177e685`)
- **wiki** : note de tete reduite a « Mise à jour : date » sur les 52 pages (`42dbd497a`)
- **docstrings** : 3 fichiers CRITIQUES demasques -- commit isole, revertable seul (`e0c6cda5a`)
- **docstrings** : 173 docstrings de module rendues a Python + cliquet anti-recidive (`67b136bb2`)
- **readme** : cartouche OpenCode (MCP HTTP) et sa ligne dans « Connect an external agent » (`0fa76dcc0`)

### Maintenance
- **nr** : borne de 120 s pour les deux clones de depot local -- ils ont tue la suite pure sous charge (`0758bc5d4`)

### Autres
- docs(readme)+feat(docs): README au reel ; datation --relue, le geste explicite de relecture (`ceb1f43d5`)

