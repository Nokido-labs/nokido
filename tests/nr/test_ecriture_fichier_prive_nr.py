"""NR pour ecrire_fichier_prive : unicite, ordre creation-vide -> icacls -> verification -> ecriture, et nettoyage sur echec."""
from __future__ import annotations

import builtins
import re
import subprocess
from pathlib import Path
from unittest.mock import patch

from tools import forge_sandbox_setup as fss


def _faux_icacls(sortie_relue, appels):
    import subprocess as _sp

    def faux(cmd, **kw):
        appels.append(list(cmd))
        if cmd[:1] == ["whoami"]:
            return _sp.CompletedProcess(cmd, 0, stdout='"poste\\\\owner","S-1-5-21-1-2-3-1001"\n', stderr="")
        if "/inheritance:r" in cmd:
            return _sp.CompletedProcess(cmd, 0, stdout="ok", stderr="")
        return _sp.CompletedProcess(cmd, 0, stdout=sortie_relue(cmd), stderr="")
    return faux


def test_relecture_acl_systeme_francais_acceptee(tmp_path, monkeypatch):
    """20/12 : icacls traduit les noms. La liste de noms en dur d'AGY rejetait « AUTORITE NT\\Système »."""
    import subprocess as _sp
    from tools.forge_sandbox_setup import ecrire_fichier_prive

    cible = tmp_path / "cle_factice.kf"
    appels = []
    sortie = lambda cmd: ("%s AUTORITE NT\\Système:(F)\n        BUILTIN\\Administrateurs:(F)\n\n"
                          "Fichiers correctement traités : 1 ; échec du traitement de 0 fichiers\n" % cmd[1])
    monkeypatch.setattr(_sp, "run", _faux_icacls(sortie, appels))
    ok, motif = ecrire_fichier_prive(cible, b"valeur-factice", ("*S-1-5-18", "*S-1-5-32-544"))
    assert ok, motif
    assert cible.read_bytes() == b"valeur-factice"


def test_ace_heritee_refusee_et_fichier_retire(tmp_path, monkeypatch):
    import subprocess as _sp
    from tools.forge_sandbox_setup import ecrire_fichier_prive

    cible = tmp_path / "cle_factice.kf"
    sortie = lambda cmd: "%s NT AUTHORITY\\SYSTEM:(F)\n        BUILTIN\\Users:(I)(RX)\n" % cmd[1]
    monkeypatch.setattr(_sp, "run", _faux_icacls(sortie, []))
    ok, motif = ecrire_fichier_prive(cible, b"valeur-factice", ("*S-1-5-18",))
    assert not ok and "acl_unexpected_ace" in motif
    assert not cible.exists()


def test_lecteurs_par_defaut_incluent_le_compte_du_processus(tmp_path, monkeypatch):
    """Sans le compte ecrivain, un processus non eleve se ferme l'acces au fichier qu'il cree."""
    import subprocess as _sp
    from tools.forge_sandbox_setup import ecrire_fichier_prive

    cible = tmp_path / "cle_factice.kf"
    appels = []
    sortie = lambda cmd: ("%s NT AUTHORITY\\SYSTEM:(F)\n        BUILTIN\\Administrators:(F)\n"
                          "        POSTE\\owner:(F)\n" % cmd[1])
    monkeypatch.setattr(_sp, "run", _faux_icacls(sortie, appels))
    ok, motif = ecrire_fichier_prive(cible, b"valeur-factice")
    assert ok, motif
    pose = next(a for a in appels if "/inheritance:r" in a)
    assert "*S-1-5-21-1-2-3-1001:(F)" in pose


# Dette DECLAREE : sites encore en ecriture brute parce que leurs LECTEURS ne sont pas etablis (restreindre a
# l'aveugle couperait un service qui lit sous un autre compte). Elle ne peut que DIMINUER : une entree qui ne
# viole plus fait echouer le cliquet, pour qu'on la retire.
# 20/12 : forge_mtls_ca solde (lecteurs etablis, docs/ci/LECTEURS_FICHIERS_PRIVES_20dec.md). Reste hors motif du
# cliquet (ecriture multi-ligne) : forge_searxng_keeper._write_settings, lecteur Docker Desktop en session owner,
# compte du service NokidoSearxng NON etabli.
DETTE_LECTEURS_NON_ETABLIS: dict = {}


def test_cliquet_aucune_ecriture_privee_non_gouvernee():
    """Famille CodeQL clear-text-storage (tri 20/12) : aucune ecriture brute d'un secret hors helper gouverne."""
    import re as _re

    racine = Path(__file__).resolve().parents[2]
    pat_write = _re.compile(r"\b(write_text|write_bytes)\s*\(\s*(secret|cle|key|token)\b")
    pat_open600 = _re.compile(r"\bos\.open\s*\([^)]*0o600")
    violations = {}
    for dossier in ("tools", "app"):
        for py in (racine / dossier).rglob("*.py"):
            rel = py.relative_to(racine).as_posix()
            if rel == "tools/forge_sandbox_setup.py":
                continue
            for idx, ligne in enumerate(py.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if "ecriture-privee-ok" in ligne or ligne.lstrip().startswith("#"):
                    continue  # un commentaire qui CITE l'ancien motif n'ecrit rien
                if pat_write.search(ligne) or pat_open600.search(ligne):
                    violations.setdefault(rel, []).append("%d: %s" % (idx, ligne.strip()))
    nouvelles = {f: v for f, v in violations.items() if f not in DETTE_LECTEURS_NON_ETABLIS}
    assert not nouvelles, "ecriture privee non gouvernee : %s" % nouvelles
    soldees = [f for f in DETTE_LECTEURS_NON_ETABLIS if f not in violations]
    assert not soldees, "dette soldee, retirer de DETTE_LECTEURS_NON_ETABLIS : %s" % soldees


def test_freebox_cred_out_passe_par_l_helper(tmp_path, monkeypatch):
    import tools.forge_freebox as fb
    import tools.forge_sandbox_setup as ss

    vus = []
    monkeypatch.setattr(fb, "_vault_get", lambda: "jeton-factice")
    monkeypatch.setattr(ss, "ecrire_fichier_prive", lambda chemin, contenu, *a, **k: (vus.append((chemin, contenu)) or (True, "ok")))
    r = fb.cmd_cred_out(str(tmp_path / "jeton.txt"))
    assert r["ok"] and vus and vus[0][1] == "jeton-factice"


def test_definition_unique_ecrire_fichier_prive():
    src = Path(fss.__file__).read_text(encoding="utf-8")
    defs = re.findall(r"^def\s+ecrire_fichier_prive\s*\(", src, flags=re.MULTILINE)
    assert len(defs) == 1, f"Attendu 1 definition de ecrire_fichier_prive, trouve {len(defs)}"


def test_ordre_icacls_avant_ecriture_octets(tmp_path):
    cible = tmp_path / "secret.bin"
    events: list[str] = []
    real_open = builtins.open

    class _TrackedFile:
        def __init__(self, f, mode):
            self._f = f
            self._mode = mode

        def write(self, data):
            if data:
                events.append(f"write:{len(data)}")
            return self._f.write(data)

        def __enter__(self):
            self._f.__enter__()
            return self

        def __exit__(self, *args):
            return self._f.__exit__(*args)

    def fake_open(file, mode="r", *args, **kwargs):
        f = real_open(file, mode, *args, **kwargs)
        if Path(file) == cible and any(m in mode for m in ("w", "r+")):
            events.append(f"open:{mode}")
            return _TrackedFile(f, mode)
        return f

    def fake_run(cmd, *args, **kwargs):
        if cmd and cmd[0] == "icacls":
            if "/inheritance:r" in cmd:
                events.append("icacls:restrict")
                return subprocess.CompletedProcess(cmd, 0, stdout="processed 1 file", stderr="")
            events.append("icacls:verify")
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=f"{cible} NT AUTHORITY\\SYSTEM:(F)\n                 BUILTIN\\Administrators:(F)\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with patch("builtins.open", side_effect=fake_open), patch.object(fss.subprocess, "run", side_effect=fake_run):
        ok, msg = fss.ecrire_fichier_prive(cible, b"SECRET_DATA")

    assert ok, f"ecrire_fichier_prive a echoue: {msg}"
    assert cible.read_bytes() == b"SECRET_DATA"
    idx_restrict = events.index("icacls:restrict")
    idx_verify = events.index("icacls:verify")
    idx_write = next(i for i, e in enumerate(events) if e.startswith("write:"))
    assert idx_restrict < idx_verify < idx_write, f"Ordre invalide: {events}"


def test_icacls_echec_supprime_fichier(tmp_path):
    cible = tmp_path / "secret_fail.bin"

    def fake_run(cmd, *args, **kwargs):
        return subprocess.CompletedProcess(cmd, 5, stdout="", stderr="Access is denied")

    with patch.object(fss.subprocess, "run", side_effect=fake_run):
        ok, msg = fss.ecrire_fichier_prive(cible, b"SECRET_DATA")

    assert not ok
    assert msg == "icacls_failed"
    assert not cible.exists(), "Le fichier doit etre supprime si icacls echoue"
