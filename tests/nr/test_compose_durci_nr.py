"""Tests NR pour le durcissement des fichiers docker-compose (A30-5)."""

from pathlib import Path
import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILES = [
    REPO_ROOT / "docker-compose.yml",
    REPO_ROOT / "docker" / "nokido" / "docker-compose.yml",
]

SEARXNG_ALLOWED_CAPS = {"CHOWN", "SETUID", "SETGID", "DAC_OVERRIDE"}
PROVEN_READ_ONLY_SERVICES: set[str] = set()


def _load_compose(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_compose_services_durcis():
    """Chaque service doit avoir no-new-privileges:true et cap_drop: [ALL]."""
    for compose_path in COMPOSE_FILES:
        data = _load_compose(compose_path)
        services = data.get("services", {})
        assert services, f"Aucun service trouve dans {compose_path}"
        for name, cfg in services.items():
            sec_opt = cfg.get("security_opt", [])
            assert "no-new-privileges:true" in sec_opt, (
                f"{compose_path.name}:{name} doit avoir security_opt: [no-new-privileges:true]"
            )
            cap_drop = cfg.get("cap_drop", [])
            assert "ALL" in cap_drop, (
                f"{compose_path.name}:{name} doit avoir cap_drop: [ALL]"
            )


def test_cap_add_autorise_seulement_pour_searxng():
    """cap_add n'est autorise que pour searxng (CHOWN, SETUID, SETGID, DAC_OVERRIDE)."""
    for compose_path in COMPOSE_FILES:
        data = _load_compose(compose_path)
        for name, cfg in data.get("services", {}).items():
            cap_add = set(cfg.get("cap_add", []))
            if name == "searxng":
                assert cap_add == SEARXNG_ALLOWED_CAPS, (
                    f"{compose_path.name}:searxng doit avoir cap_add={sorted(SEARXNG_ALLOWED_CAPS)}, "
                    f"recu {sorted(cap_add)}"
                )
            else:
                assert not cap_add, (
                    f"{compose_path.name}:{name} ne doit pas avoir cap_add (recu {sorted(cap_add)})"
                )


def test_read_only_seulement_services_prouves():
    """read_only: true n'est exige que pour les services dont toutes les ecritures sont confinees."""
    for compose_path in COMPOSE_FILES:
        data = _load_compose(compose_path)
        for name, cfg in data.get("services", {}).items():
            if name in PROVEN_READ_ONLY_SERVICES:
                assert cfg.get("read_only") is True, (
                    f"{compose_path.name}:{name} doit avoir read_only: true"
                )


def test_pas_de_commentaire_durcissement_exempt():
    """Les commentaires trompeurs # durcissement-exempt: sont interdits."""
    for compose_path in COMPOSE_FILES:
        content = compose_path.read_text(encoding="utf-8")
        assert "durcissement-exempt:" not in content, (
            f"{compose_path.name} contient encore '# durcissement-exempt:'"
        )


def test_ollama_volume_present():
    """Ollama doit monter un volume sur /root/.ollama."""
    for compose_path in COMPOSE_FILES:
        data = _load_compose(compose_path)
        ollama = data["services"]["ollama"]
        volumes = ollama.get("volumes", [])
        assert any("/root/.ollama" in str(v) for v in volumes), (
            f"{compose_path.name}:ollama doit monter un volume sur /root/.ollama"
        )
