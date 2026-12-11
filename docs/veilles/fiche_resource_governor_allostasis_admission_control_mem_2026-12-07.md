## PATTERNS
- Ressources découpées en pools (CPU, mémoire, I/O), chacun avec un plancher réservé et un plafond.
- Une fonction classifieur scalaire, évaluée à la connexion, range chaque session dans un groupe de charge.
- Chaque groupe porte ses propres limites par requête (part de mémoire, parallélisme) et un plafond de requêtes simultanées.
- Un pool `internal` et une voie d'administration dédiée échappent à toute gouvernance pour garder l'accès en cas de saturation.
- Des vues système agrègent sessions et requêtes par groupe et par pool.
- Limites connues : rien sur plusieurs instances, peu d'effet sur les requêtes très courtes, aucun contrôle des écritures des tâches système.

## NOKIDO_EXISTING
- [OBSERVED] Nokido classe déjà les voies d'exécution en quatre valeurs NATIVE, LOCAL, DEPORT et CLOUD (source: app/forge_orchestration_gate.py:37) (code: C1 @eff4ed995d2b)
- [OBSERVED] Une Action porte agent, ring, est_steps, est_tokens et quality_need, de quoi classer une demande (source: app/forge_orchestration_gate.py:62) (code: C2 @eff4ed995d2b)
- [OBSERVED] Le ResourceManager fait un relevé non bloquant qui renvoie l'état d'Ollama et de Docker, un instantané système et un indicateur de throttle (source: app/forge_resource_manager.py:3235) (code: C3 @eff4ed995d2b)
- [OBSERVED] `_bail_precontrole` prend un bail de priorité de classe « court » avec TTL sous l'identité CI_REFERENCE et continue si la régulation ne répond pas (source: tools/ci_local.py:5368) (code: C4 @eff4ed995d2b)
- [OBSERVED] L'admission par lane lit ses seuils dans l'environnement avec un parse défensif (source: app/forge_lane_admission.py:44) (code: C5 @eff4ed995d2b)
- [OBSERVED] L'observation authz en mode SHADOW peut être coupée par un drapeau, LAFORGE_AUTHZ_SHADOW (source: app/forge_authz_shadow.py:158) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Les groupes de charge peuvent limiter les requêtes simultanées sur l'ensemble des sessions via GROUP_MAX_REQUESTS (preuve: E11, E12)
- [DECLARED] Un pool peut réserver un minimum de CPU via MIN_CPU_PERCENT et le plafonner via MAX_CPU_PERCENT (preuve: E11)
- [DECLARED] La part maximale de mémoire accordée à une requête se règle via REQUEST_MAX_MEMORY_GRANT_PERCENT, à 25 % par défaut pour le groupe default (preuve: E5)
- [DECLARED] La fonction classifieur place les sessions entrantes dans un groupe de charge, par exemple à partir de APP_NAME() (preuve: E7, E13)
- [DECLARED] La connexion d'administrateur dédiée (DAC) n'est soumise à aucun contrôle et s'exécute toujours dans le pool et le groupe internal (preuve: E42, E43)
- [DECLARED] Les requêtes très courtes peuvent ne pas occuper le CPU assez longtemps pour que les contrôles de bande passante s'appliquent (preuve: E39, E40)
## GAPS
- [UNKNOWN] Plafond de requêtes simultanées par lane, équivalent de GROUP_MAX_REQUESTS (recherche: max_concurrent_lane; GROUP_MAX_REQUESTS dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Réservation minimale de ressources par lane, et non un simple throttle global (recherche: MIN_CPU_PERCENT; reserve_min_lane dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Fonction classifieur explicite qui associe une Action à un groupe de charge (recherche: classifier_function; classer_action dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Voie d'administration jamais soumise à l'admission, équivalent du DAC et du pool internal (recherche: dedicated_admin; internal_pool dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Vue agrégée de la consommation par lane, équivalent de dm_resource_governor_workload_groups (recherche: dm_resource_governor_workload_groups; stats_par_lane dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Cible : une table statique de plafonds de requêtes simultanées par valeur de `Lane`, lue avec `_envf` (par exemple LOCAL=2, DEPORT=4, CLOUD=8), appliquée en mode SHADOW à l'admission.
- Mesure : nombre de refus simulés journalisés par lane sur 24 h de trafic réel, comparé aux refus effectifs actuels.
- Voie de secours : l'identité CI_REFERENCE de `_bail_precontrole` est exemptée du plafond, comme le DAC dans SQL Server.
- Critère : ces refus simulés existent pendant les pics observés par `check_resources` et pas hors pic, et l'admission ne coûte pas plus de 5 ms au p95.
- Interrupteur sur le modèle de `LAFORGE_AUTHZ_SHADOW`, coupable sans redéploiement.

## NR
- Test : un env de plafond malformé retombe sur la valeur par défaut, sans ValueError à l'import (même schéma que `_envf`).
- Test : en mode SHADOW, aucune Action n'est refusée réellement, seul le journal augmente.
- Test : le bail CI_REFERENCE passe toujours, même quand le plafond de la lane est atteint.
- Test : une régulation qui ne répond pas laisse passer la demande, sans blocage (même invariant que `_bail_precontrole`).

## DECISION
valeur: EXPERIENCE
- Source : wj_44c17cb2ce (docs SQL Server Resource Governor). Motif retenu : plafond de concurrence par groupe, classifieur explicite et voie d'administration exemptée.
- Les manques listés dans GAPS restent UNKNOWN tant que les recherches n'ont pas été lancées. Lancer l'expérience en SHADOW avant tout passage en mode actif.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme de rétroaction de l'allostasie appliqué à un resource governor sous pression mémoire en 2026 ?
- [PARTIELLE] Quelles sont les conditions exactes de déclenchement d'un contrôle d'admission par slot avec hystérésis sur station de travail locale ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les limites opérationnelles des boucles d'autoscaling local face à des pics de charge non linéaires ?
- [NON_COUVERTE] Quel est le coût en cycles CPU et en latence induit par la surveillance continue de la pression mémoire (memory pressure) ?
- [NON_COUVERTE] Comment l'orchestration des services locaux se compare-t-elle aux modèles cloud centralisés en termes de déterminisme et de surcoût ?
- [NON_COUVERTE] Quelle est l'application concrète de ces politiques d'allostasie pour garantir la souveraineté d'un contrôleur IA local-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 6/6, hors sujet 0 ; lacunes 0/5 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:01:42.471713+00:00

> Couverture de la matiere : PARTIAL -- 9/43 fragments cites, 42/43 montres en entier au modele ; non cites : E1, E2, E3, E4, E6, E8, E9, E10, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E41 ; tronques : E43
