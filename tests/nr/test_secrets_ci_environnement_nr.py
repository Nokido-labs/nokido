"""NR — secrets de CI cantonnes a un environnement (owner 12/12). Les 8 secrets des miroirs etaient au niveau du depot
public : tout workflow pousse sous une identite en ecriture (Copilot CLI sur une branche audit/*) les lisait sans
approbation. Ils vivent desormais dans l'environnement « miroirs », reserve a main ; ce NR garde le cote workflow :
tout job qui lit un secret de publication declare un environnement."""
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
WORKFLOWS = RACINE / ".github" / "workflows"
yaml = pytest.importorskip("yaml")
SECRETS_PUBLICATION = re.compile(r"secrets\.(MIROIR_\w+|CODEBERG_TOKEN|GITLAB_TOKEN|HF_TOKEN|SF_DEPLOY_KEY|PYPI\w*)")


def _jobs():
    for wf in sorted(WORKFLOWS.glob("*.y*ml")):
        doc = yaml.safe_load(wf.read_text(encoding="utf-8")) or {}
        for nom, job in (doc.get("jobs") or {}).items():
            yield wf.name, nom, job


def test_miroirs_dans_l_environnement_miroirs():
    job = next(j for f, n, j in _jobs() if f == "miroirs-publics.yml" and n == "miroirs")
    env = job.get("environment")
    assert (env if isinstance(env, str) else (env or {}).get("name")) == "miroirs"


def test_identifiants_miroirs_en_variables_lisibles():
    texte = (WORKFLOWS / "miroirs-publics.yml").read_text(encoding="utf-8")
    assert "secrets.MIROIR_" not in texte, "identifiants publics repasses en secrets (illisibles, inverifiables)"
    for nom in ("MIROIR_CODEBERG", "MIROIR_GITLAB", "MIROIR_SF_USER", "MIROIR_HF_SPACE"):
        assert f"vars.{nom}" in texte, nom


def test_tout_job_lisant_un_secret_de_publication_declare_un_environnement():
    fautifs = []
    for fichier, nom, job in _jobs():
        texte = yaml.safe_dump(job, allow_unicode=True)
        if SECRETS_PUBLICATION.search(texte) and not job.get("environment"):
            fautifs.append(f"{fichier}::{nom}")
    assert not fautifs, fautifs
