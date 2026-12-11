# Consultation — vectoriser 705 502 chunks en BGE-M3 (1024D) sur offres cloud free tier

**Date** : 2026-11-19
**Auteur** : agent `opencode` / tache `opencode_defaut2_fe7be67356f1`
**Nature** : consultation **recherche seule**. Aucun appel d'API d'embedding, aucun contenu prive transmis, aucun code livre.
**Cible** : corpus RAG interne, 705 502 chunks de texte, modele impose `BAAI/bge-m3` (dense, 1024 dimensions, 8192 tokens, licence MIT).

---

## 0. Hypotheses de calcul (valables pour tout le rapport)

| Grandeur | Valeur | Origine |
|---|---|---|
| Chunks a vectoriser | 705 502 | consigne |
| Tokens moyens par chunk | **350** | estimation de travail, coherente avec la mesure Cloudflare connue (~27k chunks/jour) |
| Volume total a envoyer | **~247 M tokens** | 705 502 x 350 |
| Taille des vecteurs (fp32) | **2,89 Go** | 705 502 x 1024 x 4 octets |
| Taille des vecteurs (fp16) | 1,44 Go | idem / 2 |
| Modele | bge-m3, 568 M parametres, ~2,3 Go en fp32 | carte modele HF |

Tout chiffre « chunks/jour » ci-dessous est un **calcul a partir d'un quota publie**, jamais une mesure : aucune inference n'a ete lancee.

## 1. Limite de methode, a lire avant les chiffres

- L'outil `web_search` du hub m'a ete **refuse** (`GATE_DENIED: rbac:cap=web_search entite=agt_opencode_defaut2`) et le `websearch` natif renvoie **HTTP 402**. La recherche s'est donc faite par **lecture directe des pages officielles** (`webfetch`), une par une.
- Consequence : je n'ai pas de balayage large. Un prestataire dont la doc ne publie pas son quota est **UNKNOWN**, ce qui **n'est pas un NO**. Les trous sont listes en section 6.
- Aucune page n'a pu etre testee au-dela de sa documentation : les debits « chunks/s » sont des ordres de grandeur (HYPOTHESE), les quotas sont des citations (VERIFIE).

**Statut employe dans tout le document**

- `VERIFIE` : chiffre lu sur une page officielle du fournisseur, URL donnee.
- `HYPOTHESE` : calcul ou extrapolation non mesuree.
- `BLOQUANT` : empeche l'usage tel quel (confidentialite, fermeture du service, absence du modele).

---

## 2. Classement — offres **recurrentes** (le quota se renouvelle), par chunks/jour

C'est ce classement qui compte pour un flux continu (rattrapage permanent, nouveaux documents). Tri decroissant sur la capacite gratuite reellement renouvelee.

| # | Piste | chunks/jour (est.) | Quota gratuit exact | Statut | Source |
|---|---|---|---|---|---|
| 1 | **Cloudflare Workers AI** | **~26 600 /jour** | 10 000 neurons/jour ; `@cf/baai/bge-m3` = 1 075 neurons par M tokens -> 9,30 M tokens/jour ; 3 000 req/min | `VERIFIE` (quota) / `HYPOTHESE` (350 tok) | [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) · [limits](https://developers.cloudflare.com/workers-ai/platform/limits/) · [modele](https://developers.cloudflare.com/workers-ai/models/bge-m3/) |
| 2 | **Oracle Cloud Always Free** (auto-heberge) | **~0,4 a 0,9 M /jour** (24/7) | `VM.Standard.A1.Flex` 2 OCPU / 12 Go RAM + 200 Go block storage, 1 500 OCPU-h + 9 000 Go-h/mois, sans expiration | `VERIFIE` (quota) / `HYPOTHESE` (debit ARM) | [Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) |
| 3 | **Hugging Face ZeroGPU** (Space Gradio) | **~20 000 a 150 000 /jour** (5 min GPU/jour) | 5 min GPU/jour en gratuit (40 min en PRO), 2 Spaces ZeroGPU max | `VERIFIE` (quota) / `HYPOTHESE` (debit) / **`BLOQUANT` confidentialite** | [spaces-zerogpu](https://huggingface.co/docs/hub/spaces-zerogpu) |
| 4 | **GitHub Codespaces** (Free) | ~1 M une fois, etale sur 1 mois | 120 core-heures + 15 Go-mois/mois ; machine 2 coeurs -> 60 h/mois | `VERIFIE` (quota) / `HYPOTHESE` (debit CPU) | [billing](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces) |

> Rappel de reference interne : le service local `:8099` tient **56 000 chunks/heure (~1,34 M/jour)** et ferait le corpus en **~12,6 h**. Il n'est pas « free tier cloud » mais il est le concurrent a battre : aucune offre gratuite distante ne le depasse en debit *soutenu*.

## 3. Classement — offres **one-off** (capacite unique, non renouvelee), par chunks totaux

Un credit epuise ne rend rien : le melanger au tableau precedent fausserait la lecture. Tri decroissant sur la capacite totale gratuite.

| # | Piste | Capacite totale gratuite (est.) | Quota gratuit exact | Statut | Source |
|---|---|---|---|---|---|
| 1 | **OVHcloud AI Endpoints** (credit d'essai) | **~20 milliards de tokens -> corpus entier (2,5–3,5 $) en une passe** | 200 $ de credit Public Cloud, valable **1 mois**, moyen de paiement requis ; bge-m3 a 0,01 $/M tokens | `VERIFIE` | [catalogue](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/) · [free trial](https://www.ovhcloud.com/en/public-cloud/free-trial/) |
| 2 | **Kaggle** (GPU P100) | **corpus entier en ~1 h GPU** (21 M chunks possibles sur 30 h) | 30 h GPU/semaine, remise a zero hebdomadaire, P100 16 Go | `VERIFIE` (quota) / `HYPOTHESE` (debit) | [efficient-gpu-usage](https://www.kaggle.com/docs/efficient-gpu-usage) |
| 3 | **Google Colab** (T4 gratuit) | **corpus entier en ~2 h** (si GPU attribue) | 12 h de runtime max par session, **aucun quota publie**, disponibilite GPU variable | `VERIFIE` (12 h, absence de quota) / `HYPOTHESE` | [FAQ](https://research.google.com/colaboratory/faq.html) |
| 4 | **Lightning AI** (Free) | ~50 h GPU -> corpus fait largement | 1 Studio CPU gratuit, palier annonce « jusqu'a 30 credits / 50 h GPU » | `HYPOTHESE` (formulation tarifaire mouvante) | [pricing](https://lightning.ai/pricing) |
| 5 | **Paperspace** (Free GPU) | 12 h par session, non chiffre en heures | Machine GPU gratuite, arret auto a 12 h, **5 Go de stockage** seulement | `HYPOTHESE` (pas de quota d'heures publie) | [pricing](https://www.paperspace.com/pricing) |
| 6 | **SiliconFlow** | ~285 000 chunks (1 $ de credit) | 1 $ de credit offert ; bge-m3 cite dans les limites d'entree (8192 tokens), tarification bge-m3 non publiee | `HYPOTHESE` | [pricing](https://siliconflow.com/pricing) · [embeddings](https://docs.siliconflow.com/en/api-reference/embeddings/create-embeddings) |

---

## 4. Fiches detaillees

### 4.1 Cloudflare Workers AI — le meilleur quota recurrent, mais le contenu sort de l'UE

- **Quota** : 10 000 neurons/jour sur le plan Free, remis a zero chaque jour. `@cf/baai/bge-m3` consomme **1 075 neurons par million de tokens d'entree** -> **9,30 M tokens/jour** -> **~26 600 chunks/jour** a 350 tokens. Corpus complet en **~26,5 jours**.
- **Limites** : 3 000 requetes/min sur les embeddings de texte ; entree jusqu'a 8192 tokens ; l'API accepte une liste d'entrees (batch), le plafond exact par requete n'est pas chiffre sur la page du modele (`HYPOTHESE`).
- **Depassement** : sur plan Free les appels au-dela du quota sont refuses (pas de facturation). Sur plan Workers Paid, les neurons excedentaires sont factures (~0,011 $/1 000 neurons) — non teste, `HYPOTHESE`.
- **CGU / batch** : usage automate autorise, pas d'interdiction de traitement par lots ; Cloudflare annonce ne pas entrainer ses modeles sur les donnees clientes des Workers AI.
- **Confidentialite** : **point faible**. Les chunks partent vers un tiers hors UE (Etats-Unis). Pour un corpus RAG prive, c'est une fuite de contenu structuree, meme sans retention annoncee. A arbitrer par l'owner, pas par l'agent.
- **Effort** : faible. Un POST `/client/v4/accounts/{id}/ai/run/@cf/baai/bge-m3` avec un token, reponse JSON `{data:[[...1024 floats]]}`. ~40 lignes, retry sur 429.
- **Verdict** : le seul free tier **recurrent confortable** (26k/jour), a reserver a un corpus **non sensible** ou apres accord explicite sur la sortie de donnees.

### 4.2 OVHcloud AI Endpoints — le one-off le plus sur, en Europe, pour ~3 $

- **Offre** : bge-m3 servi en 1024 dimensions, 8192 tokens de sequence, batch de 25 echantillons, **0,01 $/M tokens**.
- **Gratuit** : **pas de free tier recurrent**. Le seul canal gratuit est le **credit d'essai Public Cloud de 200 $**, valable **un mois**, avec **moyen de paiement obligatoire**.
- **Cout reel du corpus** : 247 M tokens x 0,01 $/M = **2,47 $** (~2,5–3,5 $ avec les tokens reels). Le credit couvre le corpus **~80 fois**.
- **CGU / batch** : API OpenAI-compatible (`/v1/embeddings`), batch natif, usage commercial autorise.
- **Confidentialite** : hebergement **UE**, zero retention annoncee sur les AI Endpoints. C'est la meilleure combinaison « rapide + discret ».
- **Effort** : faible (meme client que tout endpoint OpenAI-compatible).
- **Verdict** : **le chemin le plus court et le plus certain** pour un run unique complet. Ce n'est pas « gratuit », c'est « couvert par un credit » — et il faut une carte bancaire.

### 4.3 Oracle Cloud Always Free — le seul vrai « gratuit pour toujours » auto-heberge

- **Quota** : `VM.Standard.A1.Flex` **2 OCPU ARM / 12 Go de RAM**, 1 500 OCPU-heures + 9 000 Go-heures par mois, 200 Go de stockage bloc, sans date d'expiration.
- **Dimensionnement** : bge-m3 en fp32 pese ~2,3 Go -> tient largement ; deux instances de 6 Go pourraient tourner en parallele.
- **Debit estime** : `HYPOTHESE`, 5 a 15 chunks/s en ONNX/int8 sur 2 coeurs ARM -> **0,4 a 0,9 M chunks/jour**, corpus en **1 a 2 jours**.
- **CGU / batch** : usage personnel et batch autorises ; **mais** les ressources Always Free sont **reclamees si CPU/reseau/memoire restent sous 20 % pendant 7 jours**. Un run intensif passe, un service au repos se fait reprendre.
- **Confidentialite** : **maximale** — les chunks ne quittent pas l'instance. C'est le seul candidat qui combine gratuit, recurrent et souverain.
- **Effort** : eleve. Provisionner l'ARM, installer Python/ONNX, gerer le build aarch64, monitorer l'idle.
- **Verdict** : la bonne cible si l'owner veut un service de vectorisation **permanent et souverain** qui remplace a terme le poste local.

### 4.4 Kaggle — le meilleur accelerateur one-off (30 h GPU/semaine)

- **Quota** : **30 h de GPU par semaine**, remises a zero chaque semaine, P100 16 Go (parfois 2xT4), quotas verifiables dans les parametres du compte.
- **Debit estime** : `HYPOTHESE`, 150 a 300 chunks/s en fp16 batch -> **corpus entier en ~1 h GPU**, soit <4 % du quota hebdomadaire.
- **CGU / batch** : notebooks + execution « Save & Run All » (commit) explicitement supportee ; datasets prives autorises ; pas de revente de compute.
- **Confidentialite** : le corpus doit etre depose en **dataset Kaggle prive** (ou monte depuis un stockage). Dataset prive = non public, mais hebergement tiers US.
- **Effort** : moyen — notebook, dataset prive, sortie des vecteurs a rapatrier (2,9 Go fp32).
- **Verdict** : **le meilleur compromis vitesse/prix** pour un run unique, si le depot du corpus en dataset prive est accepte.

### 4.5 Google Colab (gratuit) — possible, non garanti

- **Quota** : **aucun quota publie** (c'est explicite dans la FAQ), 12 h de runtime maximum, GPU attribue selon disponibilite et peut etre retire sans preavis.
- **CGU** : interdiction du SSH/remote desktop, du contournement de l'interface notebook, des workers distribues.
- **Debit estime** : `HYPOTHESE`, T4 ~100–150 chunks/s -> corpus en ~1,5–2 h.
- **Confidentialite** : le corpus transite par Google Drive ou un upload direct ; hebergement tiers.
- **Effort** : faible (notebook), mais **fiabilite faible** : une deconnexion a mi-run ne se reprend pas proprement sans checkpoint.
- **Verdict** : plan B de Kaggle. A ne pas mettre dans un pipeline automatise.

### 4.6 Hugging Face — casi-ferme en gratuit, et bloquant pour du prive

- **Inference Providers** : les comptes **gratuits n'ont aucun credit mensuel** (les 2 $/mois sont reserves a PRO) -> **pas un free tier**. Source : [pricing](https://huggingface.co/docs/inference-providers/pricing).
- **Spaces** : creer un Space Gradio/Docker **exige desormais un plan payant**, meme en CPU Basic. Un compte gratuit ne peut creer que des Spaces **ZeroGPU**.
- **ZeroGPU** : **5 min GPU/jour** en gratuit, et les Spaces ZeroGPU sont **publics par defaut** -> un corpus RAG prive y serait expose. **`BLOQUANT`**.
- **Verdict** : ecarte, malgre un debit theorique eleve sur 5 minutes.

### 4.7 Lightning AI / Paperspace / GitHub Codespaces — appoints, pas des solutions

- **Lightning AI** : 1 Studio CPU gratuit (redemarrage toutes les 4 h) et un palier GPU annonce a « jusqu'a 30 credits / 50 h GPU », T4 a 0,55 $/h. Formulation tarifaire instable -> `HYPOTHESE`. Utile pour un run unique rapide ; pas pour un flux.
- **Paperspace** : GPU gratuit avec arret auto a 12 h et **5 Go de stockage** seulement — le modele (2,3 Go) plus les entrees/sorties saturent le disque. Effort eleve pour un gain incertain.
- **GitHub Codespaces** : 120 core-heures/mois (soit **60 h sur 2 coeurs**) + 15 Go-mois. CPU seul, donc lent (~1 M chunks sur le mois) ; les CGU ne prevoyent pas le calcul intensif, zone grise. Effort eleve (devcontainer, pas de GPU).

### 4.8 SiliconFlow — credit unique de 1 $, modele non confirme

- 1 $ offert ; la doc embeddings cite bge-m3 dans les limites d'entree (8192 tokens) mais la **tarification bge-m3 n'est pas publiee** et la page pricing ne liste que des modeles Qwen3-Embedding. ~285 000 chunks si le tarif est de 0,01 $/M. `HYPOTHESE` faible.

---

## 5. Ecartes, et pourquoi

| Piste | Motif |
|---|---|
| **Modal** | exclu explicitement par l'owner (payant) |
| **DeepInfra** | sert bien `BAAI/bge-m3` (0,01 $/M, zero retention) mais **aucun free tier** — payant seulement |
| **Together AI** | catalogue embeddings **sans bge-m3** |
| **Amazon SageMaker Studio Lab** | **ferme aux nouveaux comptes** (service en fin de vie) |
| **Jina, Cohere, Voyage, Qwen3-Embedding** | autres modeles, dimensions et espaces vectoriels incompatibles : **hors perimetre** (melanger les modeles rendrait la base RAG incoherente) |
| **Nebius Token Factory** | la doc embeddings ne documente que `BAAI/bge-en-icl` (1536D) : **bge-m3 non documente** -> `UNKNOWN` |
| **Baseten, Novita, Scaleway** | credits d'essai annonces de memoire mais **non confirmes** sur leurs pages officielles dans cette session -> `UNKNOWN` |

## 6. Trous de verification (UNKNOWN n'est pas NO)

1. **AMD Developer Cloud** : la page a expire deux fois (timeout). Aucune confirmation de credit gratuit ni de bge-m3. A re-tester.
2. **Nebius** : possible via « custom weights » sur endpoint dedie, mais c'est du **GPU facture**, pas un free tier.
3. **Baseten / Novita / Scaleway** : credits d'essai non verifies.
4. **Debits GPU/CPU** : tous les chunks/s sont des ordres de grandeur. Un seul chiffre mesure existe : le service local a 56 000 chunks/h. Toute decision de delai devrait etre confirmee par un run de 100 chunks sur la cible retenue.

## 7. Recommandation

**Classement brut ≠ classement recommande.** Le corpus est prive : une offre qui exfiltre 247 M tokens de contenu interne coute plus cher qu'elle ne rapporte. Je classe donc la confidentialite au meme niveau que le debit.

| Scenario | Choix | Pourquoi |
|---|---|---|
| **Defaut (souverain, gratuit, maitrise)** | **service local `:8099`** | 56 000 chunks/h -> **12,6 h** pour le corpus, zero quota, zero fuite, aucun compte a creer. Reste le concurrent a battre. |
| **Run unique rapide, corpus accepte hors UE, compte deja la** | **OVHcloud, credit 200 $** | corpus entier pour **~3 $** couverts, **UE**, zero retention, batch 25, API OpenAI-compatible. Le plus **certain** : pas de quota a epuiser, pas de session qui coupe. Cout cache : moyen de paiement + un mois de validite. |
| **Run unique accelere sans carte bancaire** | **Kaggle (P100, 30 h/sem)** | corpus en **~1 h GPU**, dataset prive, quota large et renouvele. Cout cache : depot du corpus chez un tiers US. |
| **Flux recurrent gratuit (nouveaux documents au fil de l'eau)** | **Cloudflare Workers AI** | **~26 600 chunks/jour**, sans carte, API simple. Cout cache : sortie du contenu vers les Etats-Unis — a valider par l'owner avant tout envoi. |
| **Service souverain permanent, si `:8099` doit etre delegue** | **Oracle Cloud Always Free** | `VM.Standard.A1.Flex` 2 OCPU / 12 Go, sans expiration -> **~0,4 a 0,9 M chunks/jour**, corpus en **1 a 2 jours**. Cout cache : provisionnement ARM, build aarch64, effort eleve, ressources reclamees si inactives 7 jours. |

En resume, trois seuils se degagent : **le local `:8099` gagne toujours sur le debit soutenu et la confidentialite** ; **OVHcloud est le one-off le plus sur pour ~3 $ couverts par credit** ; **Kaggle est le seul accelérateur GPU gratuit sans carte** ; **Cloudflare est le seul quota recurrent gratuit** (~26 600 chunks/jour) mais fait sortir le corpus. Aucune offre gratuite distante ne combine a la fois quota recurrent, debit superieur au local et souverainete : ce sont des compromis, pas des equivalents.

## 8. Prochaines etapes proposees (aucune executee)

1. **Calibration** : lancer un run de 100 chunks sur la cible retenue pour remplacer les `HYPOTHESE` de debit par une mesure (le seul chiffre mesure reste `:8099` a 56 000 chunks/h).
2. **Decision confidentialite** : trancher explicitement, cote owner, si 247 M tokens de contenu interne peuvent sortir vers un tiers (Cloudflare US, Kaggle US, OVH UE). Aucun envoi ne doit avoir lieu avant cet arbitrage.
3. **Re-verification des trous** : AMD Developer Cloud (page expiree), Baseten / Novita / Scaleway (credits non confirmes), Nebius (`bge-m3` non documente) restent `UNKNOWN` et ne doivent pas etre comptes comme indisponibles.
4. **Compatibilite** : conserver strictement `BAAI/bge-m3` en 1024 dimensions pour ne pas fragmenter l'espace vectoriel existant ; tout autre modele imposerait une re-indexation complete et sort du perimetre de cette consultation.

---

**Limite finale** : ce rapport est une synthese documentaire. Il ne prouve pas qu'un service accepte un batch de 705 502 chunks dans ses CGU au-dela de ce que la page citee indique. Les statuts `VERIFIE` portent sur le **quota publie**, pas sur un test d'execution.