"""NR -- l'audit README contre code doit MORDRE, pas seulement rendre vert.

POURQUOI. `forge_capability_audit` rend aujourd'hui 8 ALIGNE sur 8. Un garde
entierement vert est exactement ce qu'on traque ailleurs : il peut l'etre parce
que tout va bien, ou parce qu'il ne mesure plus rien. Ces tests fabriquent des
declarations FAUSSES et exigent la divergence, puis des declarations justes et
exigent le silence.

Ils portent sur les trois controles PURS (README + pyproject passes en
argument). Les autres lisent le depot et sont couverts par l'execution reelle.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

for _zone in ("tools", "app"):
    _p = str(ROOT / _zone)
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _audit():
    chemin = ROOT / "tools" / "forge_capability_audit.py"
    assert chemin.exists(), "module absent : %s" % chemin
    spec = importlib.util.spec_from_file_location("forge_capability_audit", chemin)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["forge_capability_audit"] = mod
    sys.modules["nokido_agent.tools.forge_capability_audit"] = mod
    spec.loader.exec_module(mod)
    return mod


_PYPROJECT = """
[project]
name = "nokido-agent"

[project.scripts]
nokido = "x:main"
nokido-hub = "x:hub"

[project.optional-dependencies]
hub = ["a"]
rag = ["b"]
full = ["a", "b"]
all = ["a", "b"]
"""


def _rc_main(monkeypatch, compte):
    mod = _audit()
    rapport = {"resultats": [{"controle": "c", "statut": "ALIGNE", "declare": "-", "mesure": "-", "note": ""}],
               "compte": compte}
    monkeypatch.setattr(mod, "auditer", lambda: rapport)
    monkeypatch.setattr(sys, "argv", ["forge_capability_audit.py"])
    return mod.main()


def test_un_non_mesure_sans_divergence_ne_sort_pas_vert(monkeypatch):
    """Revue du pair 10/12 : INDETERMINE n'est pas un succes -> rc 2 (NON MESURE pour le gate), jamais 0."""
    assert _rc_main(monkeypatch, {"ALIGNE": 3, "DIVERGE": 0, "INDETERMINE": 1}) == 2
    assert _rc_main(monkeypatch, {"ALIGNE": 3, "DIVERGE": 1, "INDETERMINE": 1}) == 1
    assert _rc_main(monkeypatch, {"ALIGNE": 4, "DIVERGE": 0, "INDETERMINE": 0}) == 0


def test_un_paquet_pip_perime_est_detecte():
    m = _audit()
    faux = "pip install git+https://x#egg=laforge-agent[hub]"
    assert m.c_nom_paquet(faux, _PYPROJECT)["statut"] == m.DIVERGE


def test_le_bon_paquet_pip_ne_declenche_rien():
    m = _audit()
    juste = "pip install git+https://x#egg=nokido-agent[hub]"
    assert m.c_nom_paquet(juste, _PYPROJECT)["statut"] == m.ALIGNE


def test_une_commande_inexistante_est_detectee():
    m = _audit()
    faux = "Entry points : `laforge-hub`, `nokido-hub`."
    r = m.c_entrypoints(faux, _PYPROJECT)
    assert r["statut"] == m.DIVERGE
    assert "laforge-hub" in r["note"]


def test_un_nom_de_modele_n_est_pas_pris_pour_une_commande():
    """`laforge-qwen` est un modele Ollama : le garde ne doit pas exiger un
    entrypoint du meme nom, sinon il crie a faux et se fait desarmer."""
    m = _audit()
    prose = "Ollama sert 12 modeles (qwen2.5-coder, laforge-qwen, deepseek-r1)."
    assert m.c_entrypoints(prose, _PYPROJECT)["statut"] == m.ALIGNE


def test_un_conteneur_docker_n_est_pas_pris_pour_une_commande():
    m = _audit()
    bloc = "```bash\ndocker exec laforge-ollama ollama pull qwen\n```"
    assert m.c_entrypoints(bloc, _PYPROJECT)["statut"] == m.ALIGNE


def test_un_nombre_d_extras_faux_est_detecte():
    m = _audit()
    r = m.c_extras("Nokido se package en **17 extras** modulaires.", _PYPROJECT)
    assert r["statut"] == m.DIVERGE
    assert r["mesure"] == 2  # hub + rag ; full et all sont des bundles


def test_le_bon_nombre_d_extras_ne_declenche_rien():
    m = _audit()
    r = m.c_extras("Nokido se package en **2 extras** modulaires.", _PYPROJECT)
    assert r["statut"] == m.ALIGNE


def test_un_controle_qui_ne_peut_pas_mesurer_le_DIT():
    """INDETERMINE n'est ni un succes ni un echec -- mais il doit exister."""
    m = _audit()
    r = m.c_extras("Nokido se package en **17 extras**.", "[project]\nname = 'x'")
    assert r["statut"] == m.INDETERMINE


# --- tableau « Project status » face a la politique des services -------------
# Mesure 2026-09-30 : le README affichait A2A « operational » alors que NokidoA2A
# est disabled, et l'homeostasie « daemon deliberately stopped » alors qu'elle
# tourne. Seize controles etaient ALIGNES : aucun ne lisait ce bloc.

def _readme_statut(*lignes, vivant=True):
    prose = "Live state on your machine: `nokido-doctor --vivant`.\n\n" if vivant else ""
    return ("# 🔬 Project status\n\n" + prose + "```text\nCOMMUNICATION\n"
            + "\n".join(lignes) + "\n```\n")


def _toml(**services):
    return "".join('[[service]]\nname = "%s"\ndisabled = %s\n'
                   % (nom, "true" if coupe else "false")
                   for nom, coupe in services.items())


def test_un_service_coupe_affiche_operationnel_est_detecte():
    m = _audit()
    r = m.c_statut(_readme_statut("  A2A Tier-1                      ✅ operational"),
                   "", toml=_toml(NokidoA2A=True))
    assert r["statut"] == m.DIVERGE
    assert "A2A" in r["note"]


def test_un_service_actif_dit_arrete_est_detecte():
    m = _audit()
    r = m.c_statut(_readme_statut(
        "  Emergency homeostasis           ✅ achieved (safeguard mode: the",
        "                                  regulation daemon is deliberately",
        "                                  stopped since 2026-09-05)"),
        "", toml=_toml(NokidoHomeostasis=False))
    assert r["statut"] == m.DIVERGE
    assert "homeostasis" in r["note"].lower()


def test_un_tableau_aligne_ne_declenche_rien():
    m = _audit()
    r = m.c_statut(_readme_statut(
        "  A2A Tier-1                      ⏸️ paused            `NokidoA2A`, disabled by default",
        "  Emergency homeostasis           ✅ achieved          `NokidoHomeostasis`, enabled by default"),
        "", toml=_toml(NokidoA2A=True, NokidoHomeostasis=False))
    assert r["statut"] == m.ALIGNE, r


def test_un_tableau_sans_service_connu_le_DIT():
    """Aucune ligne confrontable n'est pas un tableau juste : c'est une mesure absente."""
    m = _audit()
    r = m.c_statut(_readme_statut("  A2A Tier-1                      ✅ operational       `forge_a2a_card`"),
                   "", toml="")
    assert r["statut"] == m.INDETERMINE


# --- un corps VIVANT ne se fige pas dans un README (owner 2026-10-01) ------------

def test_not_measured_est_une_divergence():
    m = _audit()
    r = m.c_statut(_readme_statut("  Swarm                           🟡 hardening         not measured by this table"),
                   "", toml=_toml())
    assert r["statut"] == m.DIVERGE and "not measured" in r["note"]


def test_un_check_sans_preuve_du_depot_est_une_divergence():
    m = _audit()
    r = m.c_statut(_readme_statut("  M2M                             ✅ operational       protocol in use"),
                   "", toml=_toml())
    assert r["statut"] == m.DIVERGE and "M2M" in r["note"]


def test_une_preuve_citee_qui_n_existe_pas_est_une_divergence():
    m = _audit()
    r = m.c_statut(_readme_statut("  M2M                             ✅ operational       `forge_m2m_inexistant`"),
                   "", toml=_toml())
    assert r["statut"] == m.DIVERGE and "forge_m2m_inexistant" in r["note"]


def test_une_preuve_citee_qui_existe_est_acceptee():
    m = _audit()
    r = m.c_statut(_readme_statut(
        "  M2M                             ✅ operational       `forge_m2m_protocol` validator",
        "  CI architectural gate           ✅ achieved          `anatomie` gate, blocking",
        "  Emergency homeostasis           ✅ achieved          `NokidoHomeostasis`, enabled by default"),
        "", toml=_toml(NokidoHomeostasis=False))
    assert r["statut"] == m.ALIGNE, r


def test_la_section_doit_designer_la_mesure_vivante():
    m = _audit()
    r = m.c_statut(_readme_statut(
        "  Emergency homeostasis           ✅ achieved          `NokidoHomeostasis`, enabled by default",
        vivant=False), "", toml=_toml(NokidoHomeostasis=False))
    assert r["statut"] == m.DIVERGE and "--vivant" in r["note"]


def test_les_traductions_portent_le_MEME_tableau_que_le_README():
    """Le controle lit README.md ; les 7 traductions copient son tableau. Mesure
    2026-10-01 : elles avaient garde l'ancien tableau (A2A « operational ») apres la
    correction de l'anglais -- deux fois en une semaine. Le bloc doit etre identique."""
    import re
    # 1/11 : les sections du README sont passees en `##` (gate de conformite, titres coherents)
    motif = re.compile(r"\n#{1,6} 🔬[^\n]*\n.*?```text\n(.*?)```", re.S)
    ref = motif.search((ROOT / "README.md").read_text(encoding="utf-8"))
    assert ref, "tableau de statut introuvable dans README.md"
    for p in sorted((ROOT / "docs" / "i18n").glob("README.*.md")):
        m = motif.search(p.read_text(encoding="utf-8"))
        assert m, "%s : tableau de statut introuvable" % p.name
        assert m.group(1) == ref.group(1), "%s : tableau different du README" % p.name


def test_le_controle_du_tableau_est_cable_dans_l_audit():
    """Le chemin reel : auditer() doit le jouer, pas seulement la fonction exister."""
    m = _audit()
    assert "tableau de statut" in [nom for nom, _ in m.CONTROLES]


# --- bloc pip genere (decision owner 2026-10-01) -------------------------------

_PYPROJECT_PIP = "[project]\nname = \"nokido-agent\"\n"


def test_un_bloc_pip_retouche_a_la_main_diverge():
    m = _audit()
    readme = ("<!-- PIP:BEGIN nokido-agent version=0.21.0 -->\n"
              "```bash\npip install nokido-agent==0.22.0\n```\n<!-- PIP:END -->\n")
    assert m.c_bloc_pip(readme, _PYPROJECT_PIP)["statut"] == m.DIVERGE


def test_le_controle_du_bloc_pip_est_cable_dans_l_audit():
    m = _audit()
    assert "bloc pip" in [nom for nom, _ in m.CONTROLES]


# --- gestes 1 et 4 audit Z.ai (owner 2026-11-08) : c_env_docker + sample.env ----

_README_DOCKER = """
```bash
cp Nokido.env.example Nokido.env
docker compose -f docker/nokido/docker-compose.yml --profile core up -d
```
"""


def test_c_env_docker_lit_le_vrai_compose_du_depot():
    """c_env_docker lit docker/nokido/docker-compose.yml (pas docker/docker-compose.yml)
    et rend ALIGNE sur le depot corrige, jamais INDETERMINE silencieux."""
    m = _audit()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    r = m.c_env_docker(readme)
    assert r["statut"] == m.ALIGNE, r
    assert "Nokido.env" in r["mesure"]["env_file"]
    assert "docker/nokido/Dockerfile" in r["mesure"]["dockerfiles"]


def test_c_env_docker_aligne_sur_compose_factice_coherent(tmp_path):
    m = _audit()
    (tmp_path / "docker" / "nokido").mkdir(parents=True)
    (tmp_path / "docker" / "nokido" / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    compose = (
        "x-base: &base\n"
        "  env_file:\n"
        "    - ../../Nokido.env\n"
        "services:\n"
        "  laforge-hub:\n"
        "    <<: *base\n"
        "    build:\n"
        "      context: ../..\n"
        "      dockerfile: docker/nokido/Dockerfile\n"
        "    profiles: [\"core\", \"full\"]\n"
    )
    (tmp_path / "docker" / "nokido" / "docker-compose.yml").write_text(compose, encoding="utf-8")
    r = m.c_env_docker(_README_DOCKER, racine=tmp_path)
    assert r["statut"] == m.ALIGNE, r


def test_c_env_docker_ecart_sur_env_file_faux(tmp_path):
    m = _audit()
    (tmp_path / "docker" / "nokido").mkdir(parents=True)
    (tmp_path / "docker" / "nokido" / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    compose = (
        "x-base: &base\n"
        "  env_file:\n"
        "    - ../../LaForge.env\n"
        "services:\n"
        "  laforge-hub:\n"
        "    <<: *base\n"
        "    build:\n"
        "      context: ../..\n"
        "      dockerfile: docker/nokido/Dockerfile\n"
        "    profiles: [\"core\"]\n"
    )
    (tmp_path / "docker" / "nokido" / "docker-compose.yml").write_text(compose, encoding="utf-8")
    r = m.c_env_docker(_README_DOCKER, racine=tmp_path)
    assert r["statut"] == m.DIVERGE
    assert "LaForge.env" in r["note"]


def test_c_env_docker_detecte_dockerfile_absent(tmp_path):
    m = _audit()
    (tmp_path / "docker" / "nokido").mkdir(parents=True)
    (tmp_path / "docker" / "nokido" / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    compose = (
        "x-base: &base\n"
        "  env_file:\n"
        "    - ../../Nokido.env\n"
        "services:\n"
        "  laforge-hub:\n"
        "    build:\n"
        "      dockerfile: docker/nokido/Dockerfile\n"
        "    profiles: [\"core\"]\n"
        "  brain-worker:\n"
        "    build:\n"
        "      dockerfile: docker/brain_worker/Dockerfile\n"
        "    profiles: [\"full\", \"all\"]\n"
    )
    (tmp_path / "docker" / "nokido" / "docker-compose.yml").write_text(compose, encoding="utf-8")
    r = m.c_env_docker(_README_DOCKER, racine=tmp_path)
    assert r["statut"] == m.DIVERGE
    assert "docker/brain_worker/Dockerfile" in r["note"]


def test_c_env_docker_jamais_indetermine_silencieux_quand_compose_existe(tmp_path):
    """Si le fichier compose existe mais ne declare aucun .env, c'est un ECART (DIVERGE),
    jamais un INDETERMINE silencieux."""
    m = _audit()
    (tmp_path / "docker" / "nokido").mkdir(parents=True)
    (tmp_path / "docker" / "nokido" / "docker-compose.yml").write_text(
        "services:\n  ollama:\n    image: ollama/ollama:latest\n",
        encoding="utf-8",
    )
    r = m.c_env_docker(_README_DOCKER, racine=tmp_path)
    assert r["statut"] == m.DIVERGE


def test_controle_sample_env_detecte_cle_en_clair():
    m = _audit()
    faux = (
        "# Google Gemini\n"
        "# GEMINI_API_KEY=AIza...\n"
        "# GROQ_API_KEY=gsk_...\n"
    )
    r = m.c_env_examples(fichiers={"sample.env": faux})
    assert r["statut"] == m.DIVERGE
    assert "GEMINI_API_KEY" in r["note"]
    assert "GROQ_API_KEY" in r["note"]


def test_controle_sample_env_aligne_sur_le_depot():
    m = _audit()
    r = m.c_env_examples()
    assert r["statut"] == m.ALIGNE, r
    sample = (ROOT / "sample.env").read_text(encoding="utf-8")
    assert "nokido-secrets set --key" in sample


def test_le_controle_sample_env_est_cable_dans_l_audit():
    m = _audit()
    assert "cles en clair dans sample.env" in [nom for nom, _ in m.CONTROLES]

