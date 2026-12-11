"""NR 07/12 (owner « tu es en capacite de repondre ? ») : run action=moltbook operation=preparer_commentaire refusait
`parent_id` (« argument(s) hors liste blanche : parent_id ») -- par le hub, une reponse a un commentaire tiers partait
en commentaire de PREMIER NIVEAU (meme trou que rediger avant 6ae28f28a). Le hub accepte et TRANSMET parent_id ; une
valeur malformee est refusee (identifiant Moltbook = UUID)."""
import inspect

from nokido_agent.app import forge_mcp_registry as R
from nokido_agent.app.forge_mcp_registry import ToolRegistry

_PID = "0d479ebd-2268-4f55-8373-1848ced78e46"


def test_preparer_commentaire_accepte_parent_id():
    val, err = ToolRegistry._valider_args_moltbook(
        {"action": "moltbook", "operation": "preparer_commentaire", "post_id": "2bd863b1-ac46-453f-bd0c-db6645b61ec7",
         "contenu": "@x merci", "parent_id": _PID}, 1)
    assert err is None and val["parent_id"] == _PID, (val, err)


def test_parent_id_malforme_refuse():
    _, err = ToolRegistry._valider_args_moltbook(
        {"action": "moltbook", "operation": "preparer_commentaire", "post_id": "p", "contenu": "c",
         "parent_id": "../../etc"}, 1)
    assert err and "parent_id" in err, err


def test_le_hub_transmet_parent_id_a_preparer():
    assert "parent_id=val.get(\"parent_id\")" in inspect.getsource(R), "parent_id non transmis a forge_moltbook.preparer"
