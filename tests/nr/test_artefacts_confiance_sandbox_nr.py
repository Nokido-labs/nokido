"""NR EXG-C15 (12/12) -- les artefacts de confiance de sandbox/ sortent de l'heritage du bac.

Mesure job_cceaeaf2500e : Modify du groupe du bac sur caddy.exe (lance par NokidoCaddyTLS sous le compte du
superviseur), Caddyfile, tls/key.pem, tls/clients_ca.key.pem. Incident du matin (envs conda) : jamais de DENY, jamais
d'ACL sur un fichier a liens durs."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_sandbox_setup as fs  # noqa: E402


def _bac(tmp_path, monkeypatch):
    s = tmp_path / "sandbox"
    (s / "tls").mkdir(parents=True)
    (s / "tls" / "key.pem").write_text("k")
    (s / "caddy.exe").write_bytes(b"MZ")
    (s / "Caddyfile").write_text("{}")
    (s / "etat_service.json").write_text("{}")
    monkeypatch.setattr(fs, "SANDBOX_DIR", s)
    appels = []
    monkeypatch.setattr(fs, "icacls", lambda cible, *a, timeout=120: appels.append((Path(cible).name, a)))
    return s, appels


def test_reset_puis_heritage_coupe_owner_systeme_admins_seuls(tmp_path, monkeypatch):
    s, appels = _bac(tmp_path, monkeypatch)
    faits = fs.proteger_artefacts_de_confiance(owner="user")
    assert set(faits) == {"caddy.exe", "Caddyfile", "tls"}
    for nom in faits:
        les_miens = [a for n, a in appels if n == nom]
        assert les_miens[0][0] == "/reset", f"{nom} : /reset d'abord (grants explicites des passes /T)"
        coupe = les_miens[1]
        assert coupe[0] == "/inheritance:r" and "/grant:r" in coupe
        texte = " ".join(coupe)
        assert "*S-1-5-18:" in texte and "*S-1-5-32-544:" in texte and "user:" in texte
        assert "LaForge" not in texte and "/deny" not in texte.lower()
    assert not any(n == "etat_service.json" for n, _ in appels), "l'etat des services du bac reste au bac"


def test_dossier_tls_heritable_fichier_non(tmp_path, monkeypatch):
    s, appels = _bac(tmp_path, monkeypatch)
    fs.proteger_artefacts_de_confiance(owner="user")
    tls = [a for n, a in appels if n == "tls"][1]
    exe = [a for n, a in appels if n == "caddy.exe"][1]
    assert any("(OI)(CI)(F)" in x for x in tls) and not any("(OI)" in x for x in exe)


def test_lien_dur_jamais_touche(tmp_path, monkeypatch):
    s, appels = _bac(tmp_path, monkeypatch)
    os.link(s / "caddy.exe", tmp_path / "autre_chemin.exe")
    faits = fs.proteger_artefacts_de_confiance(owner="user")
    assert "caddy.exe" not in faits and not any(n == "caddy.exe" for n, _ in appels)


def test_protection_apres_les_passes_t_dans_les_deux_parcours():
    src = (ROOT / "tools" / "forge_sandbox_setup.py").read_text(encoding="utf-8")
    corps = src[src.index("def main() -> int:"):]
    for debut in ("if args.acls_only:", 'print("=== provisioning Nokido sandbox ===")'):
        bloc = corps[corps.index(debut):]
        bloc = bloc[:bloc.index("return 0")]
        assert bloc.index("proteger_artefacts_de_confiance()") > bloc.index("set_trusted_acls()"), debut


def test_caddy_du_service_est_dans_la_liste():
    toml = (ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8")
    assert "sandbox/caddy.exe" in toml and "caddy.exe" in fs.ARTEFACTS_DE_CONFIANCE
