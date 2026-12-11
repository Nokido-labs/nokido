"""NR: classification des 19 libelles de boutons inconnus de la campagne UI (23/11)."""
from __future__ import annotations

import pytest

from tools.forge_ui_campaign import _classify_btn


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        # /maison : sollicite un appareil (ADB/batterie)
        ("🔋 Batterie", "hors_perimetre"),
        # /llm_dashboard (app/web_hub/static/providers.js:140) : DELETE /api/providers/<name>/key
        ("Retirer", "destructive"),
        # /rbac/ : creation d'une entree RBAC cote serveur
        ("Créer", "destructive"),
        # /design/ui_kits/hub/index.html : gestionnaire NON cite par la livraison du 23/11, introuvable a la
        # contre-verification -> reste INCONNU (jamais range sur l'apparence de son libelle).
        ("Personnaliser", "unknown"),
        ("Thème", "unknown"),
        ("Composer", "unknown"),
        ("Masquer", "unknown"),
        # /design/ui_kits/hub/index.html#souverainete : changement de mode routage serveur
        ("Tout local", "destructive"),
        ("Local d'abord", "destructive"),
        ("Équilibre", "destructive"),
        ("Vitesse", "destructive"),
        ("Cloud", "destructive"),
        # @8766/forge/graph : gestionnaire non cite -> INCONNU tant qu'il n'est pas lu
        ("+", "unknown"),
        ("-", "unknown"),
        ("⛶", "unknown"),
        # @8766/forge/network (tools/nokido_hub.py:1931,1957,2004) : closePay, loadDialog, loadLogs
        ("x", "safe"),
        ("Historique", "safe"),
        ("Charger", "safe"),
        # @8766/gui/sidebar (app/web_hub/sidebar.html:77 send() -> POST /mcp ; :81 doIngest() -> POST /api/ingest) :
        # la livraison les disait « etat local UI » -- FAUX, le clic aurait envoye un message et lance une ingestion.
        ("▶", "destructive"),
        ("⚡", "destructive"),
        # Garde de la table exacte : "x" ne doit pas matcher "Exécuter tool_scope"
        ("Exécuter tool_scope", "destructive"),
    ],
)
def test_boutons_inconnus_classes_par_effet(label: str, expected: str) -> None:
    assert _classify_btn(label) == expected
