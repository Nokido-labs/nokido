"""NR 13/12 -- owner : « l'intention devrait etre affichee plutot que la requete ».

Une negociation du pare-feu d'intention deposee au tray affichait `<agent> : <outil> <arguments JSON>` : 5 fois le
13/12 (POST_COMMIT, reindexation RAG d'un morceau de code), l'owner a du demander a l'agent ce que c'etait. Et
l'elicitation intitulait « intention » l'identifiant de requete (req_XXXX). Attendu : l'INTENTION d'abord
(`explanation` de l'appel, sinon intention derivee pour un appelant interne connu, sinon « non declaree », dit),
puis le motif du blocage, la requete brute en dernier. Le CONTENU approuve (empreinte de l'accord) ne change pas.
Les exemples sont NEUTRES a dessein : un motif destructif ecrit ici ferait bloquer l'ecriture du test lui-meme.
"""
from __future__ import annotations

from nokido_agent.app import forge_mcp_registry as M

IC = {"status": "requires_negotiation", "categorie": "DESTRUCTIVE", "famille": "exemple",
      "intent_id": "req_ABC123", "ai_justification": "repli lexical : motif MOTIF_EXEMPLE reconnu"}


def test_l_explanation_de_l_appel_vient_en_tete():
    t = M._texte_negociation("AGENT_X", "run", {"action": "shell", "code": "echo bonjour",
                                                "explanation": "dire bonjour"}, IC)
    assert t.startswith("INTENTION : dire bonjour"), t
    assert t.index("BLOQUE CAR") < t.index("REQUETE") and "MOTIF_EXEMPLE" in t, t


def test_post_commit_rag_index_derive_son_intention():
    args = {"action": "index", "task_id": "git_app_forge_tool_forger_py_p2",
            "result": "FILE: app/forge_tool_forger.py\n" + "x = 1\n" * 300}
    t = M._texte_negociation("POST_COMMIT", "rag", args, IC)
    assert t.startswith("INTENTION : reindexer"), t
    assert "app/forge_tool_forger.py" in t and "RAG local" in t and "p2" in t, t


def test_sans_explanation_l_intention_est_dite_non_declaree():
    t = M._texte_negociation("AGENT_Y", "run", {"action": "shell", "code": "echo bonjour"}, IC)
    assert t.startswith("INTENTION : non declaree"), t
# Le cablage du depot tray est observe par COMPORTEMENT dans test_negociation_par_elicitation_nr.py
# (test_le_depot_tray_affiche_l_intention_avant_la_requete) : un test qui lit le source est refuse (CI-HERM-SOURCE-002).
