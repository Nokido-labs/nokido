"""REL-PR-001/002/003/004 (matrice CI/CD, décision owner 18/12 « spec puis code »).

- Politique `config/release_par_pr.json`, relue à CHAQUE appel : absente = inactive (défaut de la spec) ;
  illisible ou invalide = refus, jamais prise pour inactive ; active sans contrôles nommés, ou avec une autre
  fusion que `merge`, = refus avant tout appel réseau.
- `publier_release_main`, point UNIQUE des chemins de release : inactive => publication directe inchangée ;
  active => aucune publication directe sur `main`, action hub `bot_publier_par_pr` ; `FUSIONNE` => tag sur le
  commit de FUSION ; `EN_ATTENTE_CONTROLES` => release PENDANTE, sans tag, état persisté.
- Réponse du hub non prouvée (fusion sans `merged is True` ni `sha_merge`, verdict inconnu) = refus.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import app.forge_github_app as fga

_DIRECT = {"ok": True, "action": "bot_publier_arbre", "oid_final": "a" * 40, "lots": 1, "verdict": True, "verified": True}
_ATTENTE = {
    "ok": True,
    "action": "bot_publier_par_pr",
    "merged": False,
    "verdict": "EN_ATTENTE_CONTROLES",
    "pr_number": 7,
    "pr_url": "https://github.com/Nokido-labs/nokido/pull/7",
    "branche_pr": "bot/pr-main-bbbbbbbb",
    "oid_final": "c" * 40,
    "merge_method": "merge",
}
_FUSION = dict(_ATTENTE, merged=True, verdict="FUSIONNE", sha_merge="d" * 40)


class _Hub:
    def __init__(self, reponses: dict[str, dict[str, Any]]) -> None:
        self.reponses = reponses
        self.appels: list[dict[str, Any]] = []

    def appel_outil(self, outil: str, args: dict[str, Any]) -> dict[str, Any]:
        self.appels.append(args)
        return {"result": self.reponses[args["action"]]}


def _pol(tmp_path: Path, **kw: Any) -> Path:
    p = tmp_path / "release_par_pr.json"
    p.write_text(json.dumps(kw), encoding="utf-8")
    return p


def _publier(hub: _Hub, politique: Path, journal: Path) -> dict[str, Any]:
    return fga.publier_release_main(
        "Nokido-labs/nokido", "C:/faux_dist", "b" * 40, "m", role="publieur",
        hub_client=hub, politique_path=politique, journal=journal,
    )


# --- Politique (REL-PR-001/002) -----------------------------------------------------------------


def test_politique_absente_inactive_nr(tmp_path: Path) -> None:
    assert fga.politique_release_par_pr(tmp_path / "absente.json")["actif"] is False


@pytest.mark.parametrize("contenu", ["{pas du json", "[]", json.dumps({"actif": "oui", "controles_requis": ["ci"]})])
def test_politique_illisible_ou_invalide_refusee_nr(tmp_path: Path, contenu: str) -> None:
    p = tmp_path / "p.json"
    p.write_text(contenu, encoding="utf-8")
    with pytest.raises(fga.GitHubAppError):
        fga.politique_release_par_pr(p)


@pytest.mark.parametrize("controles", ["ABSENT", [], ["", "  "], "ci"])
def test_politique_active_sans_controles_nommes_refusee_nr(tmp_path: Path, controles: Any) -> None:
    kw: dict[str, Any] = {"actif": True}
    if controles != "ABSENT":
        kw["controles_requis"] = controles
    with pytest.raises(fga.GitHubAppError):
        fga.politique_release_par_pr(_pol(tmp_path, **kw))


@pytest.mark.parametrize("methode", ["squash", "rebase"])
def test_politique_fusion_autre_que_merge_refusee_nr(tmp_path: Path, methode: str) -> None:
    with pytest.raises(fga.GitHubAppError):
        fga.politique_release_par_pr(_pol(tmp_path, actif=True, controles_requis=["ci"], merge_method=methode))


# --- Publication commune (REL-PR-001/003/004) ------------------------------------------------------


# --- REL-PR-004 : l'état pendant est RELU depuis le journal (aucun état en mémoire : un appel = un redémarrage) ---

_FUSION = {**_ATTENTE, "merged": True, "verdict": "FUSIONNE", "sha_merge": "d" * 40}


def _actif(tmp_path: Path) -> Path:
    return _pol(tmp_path, actif=True, controles_requis=["ci"])


def _publier_sha(hub: _Hub, politique: Path, journal: Path, sha: str) -> dict[str, Any]:
    return fga.publier_release_main(
        "Nokido-labs/nokido", "C:/faux_dist", sha, "m", role="publieur",
        hub_client=hub, politique_path=politique, journal=journal,
    )


def test_rel_pr_004_pendante_relue_autre_sha_refusee(tmp_path: Path) -> None:
    hub, pol, j = _Hub({"bot_publier_par_pr": _ATTENTE}), _actif(tmp_path), tmp_path / "j.jsonl"
    assert _publier(hub, pol, j)["etat"] == "PENDANTE"
    with pytest.raises(fga.GitHubAppError, match="REL-PR-004"):
        _publier_sha(hub, pol, j, "c" * 40)
    assert len(hub.appels) == 1


def test_rel_pr_004_pendante_meme_sha_reprise_jusqu_a_fusion(tmp_path: Path) -> None:
    hub, pol, j = _Hub({"bot_publier_par_pr": _ATTENTE}), _actif(tmp_path), tmp_path / "j.jsonl"
    _publier(hub, pol, j)
    hub.reponses["bot_publier_par_pr"] = _FUSION
    assert _publier(hub, pol, j)["etat"] == "PUBLIE"
    assert _publier_sha(hub, pol, j, "c" * 40)  # PUBLIE clot l'attente : une nouvelle release passe
    assert len(hub.appels) == 3


def test_rel_pr_004_pendante_bloque_le_mode_direct(tmp_path: Path) -> None:
    hub = _Hub({"bot_publier_par_pr": _ATTENTE, "bot_publier_arbre": _DIRECT})
    j = tmp_path / "j.jsonl"
    _publier(hub, _actif(tmp_path), j)
    with pytest.raises(fga.GitHubAppError, match="REL-PR-004"):
        _publier(hub, _pol(tmp_path, actif=False), j)
    assert [a["action"] for a in hub.appels] == ["bot_publier_par_pr"]


def test_rel_pr_004_abandon_explicite_debloque(tmp_path: Path) -> None:
    hub, pol, j = _Hub({"bot_publier_par_pr": _ATTENTE}), _actif(tmp_path), tmp_path / "j.jsonl"
    _publier(hub, pol, j)
    with pytest.raises(fga.GitHubAppError):
        fga.abandonner_release_pendante("Nokido-labs/nokido", "c" * 40, "mauvais sha", journal=j)
    fga.abandonner_release_pendante("Nokido-labs/nokido", "b" * 40, "PR fermee a la main", journal=j)
    assert fga.release_pendante("Nokido-labs/nokido", journal=j) is None
    assert _publier_sha(hub, pol, j, "c" * 40)["etat"] == "PENDANTE"


def test_rel_pr_004_journal_illisible_refuse(tmp_path: Path) -> None:
    j = tmp_path / "j.jsonl"
    j.write_text("pas du json\n", encoding="utf-8")
    hub = _Hub({"bot_publier_par_pr": _ATTENTE})
    with pytest.raises(fga.GitHubAppError, match="REL-PR-004"):
        _publier(hub, _actif(tmp_path), j)
    assert hub.appels == []


def test_rel_pr_004_autre_depot_non_bloque(tmp_path: Path) -> None:
    hub, pol, j = _Hub({"bot_publier_par_pr": _ATTENTE}), _actif(tmp_path), tmp_path / "j.jsonl"
    _publier(hub, pol, j)
    assert fga.release_pendante("Nokido-labs/autre", journal=j) is None
    assert fga.release_pendante("Nokido-labs/nokido", journal=j)["sha_local"] == "b" * 40


def test_inactive_publication_directe_inchangee_nr(tmp_path: Path) -> None:
    hub = _Hub({"bot_publier_arbre": _DIRECT})
    res = _publier(hub, _pol(tmp_path, actif=False), tmp_path / "j.jsonl")
    assert [a["action"] for a in hub.appels] == ["bot_publier_arbre"]
    assert hub.appels[0]["branche"] == "main"
    assert res["mode"] == "direct" and res["etat"] == "PUBLIE" and res["oid_tag"] == "a" * 40


def test_active_aucune_publication_directe_et_tag_sur_la_fusion_nr(tmp_path: Path) -> None:
    j = tmp_path / "j.jsonl"
    hub = _Hub({"bot_publier_par_pr": _FUSION})
    res = _publier(hub, _pol(tmp_path, actif=True, controles_requis=["ci"]), j)
    assert [a["action"] for a in hub.appels] == ["bot_publier_par_pr"]
    appel = hub.appels[0]
    assert appel["branche"] == "main" and appel["controles_requis"] == ["ci"] and appel["merge_method"] == "merge"
    assert res["mode"] == "pr" and res["etat"] == "PUBLIE"
    assert res["oid_tag"] == "d" * 40  # REL-PR-003 : commit de FUSION, jamais oid_final de bot/pr-
    assert json.loads(j.read_text(encoding="utf-8").splitlines()[-1])["etat"] == "PUBLIE"


def test_active_en_attente_pendante_sans_tag_et_persistee_nr(tmp_path: Path) -> None:
    j = tmp_path / "j.jsonl"
    hub = _Hub({"bot_publier_par_pr": _ATTENTE})
    res = _publier(hub, _pol(tmp_path, actif=True, controles_requis=["ci"]), j)
    assert res["etat"] == "PENDANTE" and res["oid_tag"] is None and res["pr_number"] == 7
    ev = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])
    assert ev["etat"] == "PENDANTE" and ev["sha_local"] == "b" * 40 and ev["pr_number"] == 7


@pytest.mark.parametrize(
    "reponse",
    [
        dict(_FUSION, merged=False),
        {k: v for k, v in _FUSION.items() if k != "sha_merge"},
        dict(_FUSION, merged="true"),
        dict(_ATTENTE, verdict="AUTRE"),
        dict(_ATTENTE, merged=True),
    ],
)
def test_active_reponse_hub_non_prouvee_refusee_nr(tmp_path: Path, reponse: dict[str, Any]) -> None:
    hub = _Hub({"bot_publier_par_pr": reponse})
    with pytest.raises(fga.GitHubAppAPIError):
        _publier(hub, _pol(tmp_path, actif=True, controles_requis=["ci"]), tmp_path / "j.jsonl")


def test_active_sans_controles_refus_avant_tout_appel_hub_nr(tmp_path: Path) -> None:
    hub = _Hub({"bot_publier_par_pr": _FUSION})
    with pytest.raises(fga.GitHubAppError):
        _publier(hub, _pol(tmp_path, actif=True, controles_requis=[]), tmp_path / "j.jsonl")
    assert hub.appels == []
