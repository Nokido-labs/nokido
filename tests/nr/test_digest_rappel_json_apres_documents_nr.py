"""NR 04/12 : la consigne de format doit SUIVRE les documents.

Mesure (job_4bd61c65c281, digestion intégrale doc n8n, lots de 9 000 car.) : 2 lots sur 2 en « pas de JSON dans la
réponse groq » — le modèle répondait en prose markdown. La seule consigne JSON du gabarit précédait ORGANES,
ROADMAP et DOCUMENTS : noyée sous la matière tierce. Le rappel final la remet là où le modèle commence à écrire."""
from nokido_agent.app import forge_veille_digest as D


def test_rappel_json_apres_les_documents():
    p = D._PROMPT.format(organs="O", roadmap="R", docs="CORPS_DU_DOCUMENT")
    fin = p[p.index("CORPS_DU_DOCUMENT") + len("CORPS_DU_DOCUMENT"):]
    assert '"suggestions"' in fin and "JSON" in fin, fin
