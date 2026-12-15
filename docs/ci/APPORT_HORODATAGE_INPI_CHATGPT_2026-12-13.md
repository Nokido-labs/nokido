# Apport ChatGPT Deep Research — horodatage qualifié, INPI, invariant certifiant (13/12)

Source : rapport collé par l'owner le 13/12 (ChatGPT Deep Research), « note ça pour plus tard ». Entrée de
PRV-TSA (`SPEC_PROVENANCE_BOUT_EN_BOUT_2026-12-13.md` §3 bis), codée APRÈS PRV-001. Rien ici n'est vérifié par
Nokido : chaque ligne porte son statut. Les sources citées par le rapport n'avaient pas de lien.

## Retenu pour la conception (cohérent avec la spec)

| Point | Apport | Statut |
|---|---|---|
| Norme | RFC 3161 (profil ETSI), on envoie le SHA-256, la TSA renvoie un jeton signé (hash, algo, date UTC, politique) | conforme à la norme, déjà dans PRV-TSA-001 |
| Qualifié vs non qualifié | seule une TSA de la liste de confiance UE donne la présomption (eIDAS art. 41 §2 : exactitude de la date, intégrité) | à vérifier sur le texte de l'art. 41 |
| Endpoints non qualifiés | DigiCert, GlobalSign (RFC 3161 public, gratuit) ; OpenTimestamps (ancrage Bitcoin, gratuit) | utiles pour NR et repli, aucune présomption eIDAS |
| Architecture | e-Soleau initial + horodatage qualifié par version + signature PRV-001 + chaîne git | = PRV-001 + PRV-TSA déjà écrits |
| Outillage | `openssl ts` (requête/vérification RFC 3161) | à mesurer sur la machine |
| Archivage | conserver jeton + certificat TSA + chaîne ; revérifier périodiquement (CRL/OCSP) | à ajouter : PRV-TSA-004 (conservation, revérification) |

## À VÉRIFIER avant toute décision (affirmations non sourcées ou douteuses)

- « force probante comparable à une signature manuscrite » : formule de l'art. 25 (signature QUALIFIÉE), pas de l'art. 41 ; l'art. 41 dit présomption d'exactitude et d'intégrité.
- Prestataires FR cités (Certigna, Certinomis, Evidency) : statut qualifié POUR L'HORODATAGE à lire sur la liste de confiance UE (EU Trust List), pas sur leur site.
- Tarifs : Certigna 36 € HT / 100 jetons / 1 an ; Evidency dès 500 € HT/mois ; e-Soleau 15 € / 50 Mo (+10 € / 50 Mo), 5 ans ; entiercement dès 100 €. Aucun lien : à relire chez chaque prestataire et sur inpi.fr.
- « certificat TSA valable ~15 mois » (DigiCert) : à vérifier ; ce qui compte est la revérification à long terme (horodatage d'archivage), pas la durée du certificat.
- « Git supporte SHA-256 » : vrai en format d'objet `sha256` expérimental, NON convertible pour un dépôt existant ; PRV-TSA-003 garde donc une empreinte SHA-256 de l'arbre À CÔTÉ du SHA-1.
- Signature GPG proposée par le rapport : Nokido signe déjà en ES256 (identité HUB, PRV-001) ; ne pas ajouter une seconde chaîne de signature.

## Questions owner ouvertes (inchangées)

1. Le dépôt INPI existant contient-il un SHA git, ou seulement des fichiers ? (détermine PRV-TSA-002)
2. Prestataire qualifié retenu et budget (volume ≈ nombre de CI certifiantes par an).
3. Conservation des jetons : dans le dépôt, ou dans un coffre d'archivage distinct.
