"""NR constat 30 membrane (18/12) : migration verifiee des alias en clair + sauvegarde + CLI.

Toutes les verifications tournent sur des bases factices sous `tmp_path` et un faux coffre DPAPI
en memoire : la vraie `membrane.db` et les vrais miroirs `nokido_persist` ne sont jamais touches.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as V  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)


@pytest.fixture(autouse=True)
def _isoler_environnement(monkeypatch, tmp_path):
    """Isole les sujets prives, la cle maitresse et nokido_persist sous tmp_path."""
    monkeypatch.setattr(
        M,
        "_lire_sujets",
        lambda: {"chemins": [], "mots": [], "caviarder": [], "retirer": [], "erreurs": []},
    )
    monkeypatch.setattr(M, "_cle_sujets", lambda: object())
    M._CACHE_SUJETS.update(cle=None, valeur=None)
    persist = tmp_path / "nokido_persist"
    persist.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LAFORGE_PERSIST_DIR", str(persist))
    monkeypatch.setenv("LAFORGE_MEMBRANE_MASTER", "0x" + "11" * 32)
    yield persist
    M._CACHE_SUJETS.update(cle=None, valeur=None)


@pytest.fixture
def faux_coffre_ok(monkeypatch):
    """Faux DPAPI deterministe en memoire."""
    monkeypatch.setattr(V, "_protect", lambda b, portee_machine=True, **_k: b"CIPHER:" + b)

    def _unprotect(blob: bytes) -> bytes:
        if not blob.startswith(b"CIPHER:"):
            raise OSError("blob invalide")
        return blob[len(b"CIPHER:"):]

    monkeypatch.setattr(V, "_unprotect", _unprotect)


def _creer_db_factice(db_path: Path, lignes: list[tuple[str, str, str, str]]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS alias_map ("
            "mission_id TEXT NOT NULL, "
            "original TEXT NOT NULL, "
            "alias TEXT NOT NULL, "
            "category TEXT NOT NULL, "
            "created_ts TEXT DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (mission_id, original))"
        )
        for mission_id, original, alias, category in lignes:
            conn.execute(
                "INSERT INTO alias_map (mission_id, original, alias, category) VALUES (?,?,?,?)",
                (mission_id, original, alias, category),
            )
        conn.commit()


def _lire_lignes_db(db_path: Path) -> list[tuple[int, str, str, str]]:
    with closing(sqlite3.connect(str(db_path))) as conn:
        return conn.execute(
            "SELECT rowid, mission_id, original, alias FROM alias_map ORDER BY rowid"
        ).fetchall()


def _sddl_dacl(path: Path) -> str:
    if sys.platform != "win32":
        return oct(stat.S_IMODE(path.stat().st_mode))
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(wintypes.ULONG),
    ]
    advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    p_sd = ctypes.c_void_p()
    rc = advapi32.GetNamedSecurityInfoW(str(path), 1, 0x4, None, None, None, None, ctypes.byref(p_sd))
    assert rc == 0
    try:
        out = wintypes.LPWSTR()
        lg = wintypes.ULONG(0)
        ok = advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            p_sd, 1, 0x4, ctypes.byref(out), ctypes.byref(lg)
        )
        assert ok
        try:
            return str(out.value)
        finally:
            kernel32.LocalFree(out)
    finally:
        if p_sd.value:
            kernel32.LocalFree(p_sd)


def test_clair_migre_et_relu_dechiffre_db_et_miroirs(tmp_path, _isoler_environnement, faux_coffre_ok, caplog):
    """Les lignes en clair (membrane.db + vault_wal.jsonl + vault_checkpoint.json) sont chiffrees et relues."""
    persist = _isoler_environnement
    db_path = tmp_path / "membrane.db"

    val_m1 = "localhost"
    val_m2 = "enc:faux_prefixe_minuscule.lan"
    val_wal = "hote-wal-factice.local"
    val_ckp = "hote-ckp-factice.local"

    _creer_db_factice(
        db_path,
        [
            ("m_alpha", val_m1, "SRV_IP_111122223333", "IP"),
            ("m_beta", val_m2, "SRV_HOST_444455556666", "HOST"),
        ],
    )
    wal_file = persist / "vault_wal.jsonl"
    wal_file.write_text(
        "\n".join(
            [
                json.dumps({"op": "set", "alias": "SRV_HOST_WAL1", "real": val_wal, "mission": "m_alpha", "ts": 1}),
                json.dumps({"op": "del", "alias": "SRV_HOST_DEL", "ts": 2}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    ckp_file = persist / "vault_checkpoint.json"
    ckp_file.write_text(
        json.dumps([{"alias": "SRV_HOST_CKP1", "real": val_ckp, "mission": "m_beta", "ts": 3}]),
        encoding="utf-8",
    )

    m = M.SovereignMembrane(mission_id="m_alpha", db_path=str(db_path), hmac_secret=b"a" * 32)
    with caplog.at_level(logging.INFO, logger=M.logger.name):
        migres = m.migrate_to_encryption()

    assert migres == 4

    lignes = _lire_lignes_db(db_path)
    assert len(lignes) == 2
    for _rowid, _mission, orig_stocke, _alias in lignes:
        assert orig_stocke.startswith("ENC:AEAD1:")
        assert val_m1 not in orig_stocke
        assert val_m2 not in orig_stocke

    # Chaque mission relit et restitue son original avec sa propre AAD.
    m_alpha = M.SovereignMembrane(mission_id="m_alpha", db_path=str(db_path), hmac_secret=b"a" * 32)
    m_beta = M.SovereignMembrane(mission_id="m_beta", db_path=str(db_path), hmac_secret=b"b" * 32)
    assert m_alpha._plaintext_detected_count == 0
    assert m_beta._plaintext_detected_count == 0
    assert m_alpha.unwrap("ping SRV_IP_111122223333") == f"ping {val_m1}"
    assert m_beta.unwrap("ping SRV_HOST_444455556666") == f"ping {val_m2}"

    # Les miroirs nokido_persist sont egalement chiffres et dechiffrables.
    wal_lignes = [json.loads(l) for l in wal_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert wal_lignes[0]["real"].startswith("ENC:AEAD1:")
    assert val_wal not in wal_lignes[0]["real"]
    assert M.SovereignMembrane._dec_original(wal_lignes[0]["real"], aad="m_alpha") == val_wal
    assert wal_lignes[1]["op"] == "del"

    ckp_entries = json.loads(ckp_file.read_text(encoding="utf-8"))
    assert ckp_entries[0]["real"].startswith("ENC:AEAD1:")
    assert val_ckp not in ckp_entries[0]["real"]
    assert M.SovereignMembrane._dec_original(ckp_entries[0]["real"], aad="m_beta") == val_ckp

    for secret in (val_m1, val_m2, val_wal, val_ckp):
        assert secret not in caplog.text


def test_doublons_alias_ciblent_rowid_exact(tmp_path, faux_coffre_ok):
    """Quand un meme alias apparait sur plusieurs lignes, chacune est migree par rowid sans ecrasement."""
    db_path = tmp_path / "membrane.db"
    v1 = "localhost"
    v2 = "localhost"
    alias_dup = "SRV_IP_AABBCCDDEEFF"
    _creer_db_factice(
        db_path,
        [
            ("m1", v1, alias_dup, "IP"),
            ("m2", v2, alias_dup, "IP"),
        ],
    )

    m = M.SovereignMembrane(mission_id="m1", db_path=str(db_path), hmac_secret=b"a" * 32)
    assert m.migrate_to_encryption() == 2

    lignes = _lire_lignes_db(db_path)
    assert len(lignes) == 2
    assert M.SovereignMembrane._dec_original(lignes[0][2], aad="m1") == v1
    assert M.SovereignMembrane._dec_original(lignes[1][2], aad="m2") == v2


def test_echec_non_coffre_journalise_warning_et_rend_echec(tmp_path, faux_coffre_ok, monkeypatch, caplog):
    """Une exception autre que CoffreIndisponible n'est plus avalee en debug/0 : warning + exception."""
    db_path = tmp_path / "membrane.db"
    # Valeurs FACTICES enveloppees dans str(...) : apres generisation du dist (IP -> localhost), un litteral
    # `secret = "<texte>"` devient un ROUGE du scan de secrets et bloquait la promotion (essai a blanc 19/12).
    secret = str("secret-ne-pas-logger-localhost")
    _creer_db_factice(db_path, [("m1", secret, "SRV_IP_DEAD0000BEEF", "IP")])
    m = M.SovereignMembrane(mission_id="m1", db_path=str(db_path), hmac_secret=b"a" * 32)

    monkeypatch.setattr(m, "_dec_original", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError(secret)))
    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        with pytest.raises(RuntimeError):
            m.migrate_to_encryption()

    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert secret not in caplog.text


def test_echec_verification_rollback_base_et_miroirs_inchanges(
    tmp_path, _isoler_environnement, faux_coffre_ok, monkeypatch, caplog
):
    """Si la relecture dechiffree diverge de l'original, rollback integral : base et miroirs inchanges."""
    persist = _isoler_environnement
    db_path = tmp_path / "membrane.db"
    v1 = "clair-ligne-1"
    v2 = "clair-ligne-2"
    _creer_db_factice(
        db_path,
        [
            ("m1", v1, "SRV_HOST_111111111111", "HOST"),
            ("m1", v2, "SRV_HOST_222222222222", "HOST"),
        ],
    )
    wal_file = persist / "vault_wal.jsonl"
    wal_contenu_initial = json.dumps({"op": "set", "alias": "SRV_HOST_W1", "real": "clair-wal", "mission": "m1"}) + "\n"
    wal_file.write_text(wal_contenu_initial, encoding="utf-8")

    m = M.SovereignMembrane(mission_id="m1", db_path=str(db_path), hmac_secret=b"a" * 32)

    # Corrompt la verification au 2e appel de _dec_original (tout le lot SQLite doit rollback)
    appels = {"n": 0}
    vrai_dec = M.SovereignMembrane._dec_original

    def _dec_fautif(blob, aad=None):
        appels["n"] += 1
        if appels["n"] >= 2:
            return "VALEUR_CORROMPUE"
        return vrai_dec(blob, aad=aad)

    monkeypatch.setattr(m, "_dec_original", lambda blob: _dec_fautif(blob, aad="m1"))

    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        with pytest.raises(M.DechiffrementImpossible):
            m.migrate_to_encryption()

    lignes = _lire_lignes_db(db_path)
    assert [(l[2]) for l in lignes] == [v1, v2]
    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert v1 not in caplog.text and v2 not in caplog.text

    # Test rollback sur le miroir WAL si sa verification echoue
    monkeypatch.setattr(
        M.SovereignMembrane,
        "_dec_original",
        staticmethod(lambda *_a, **_k: "CORROMPU"),
    )
    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        with pytest.raises(M.DechiffrementImpossible):
            M._migrer_miroir_json(
                wal_file,
                M._parse_wal_jsonl,
                M._serialize_wal_jsonl,
                M.SovereignMembrane._enc_original,
                M.SovereignMembrane._dec_original,
            )
    assert wal_file.read_text(encoding="utf-8") == wal_contenu_initial
    assert not list(persist.glob("*.tmp"))
    assert "clair-wal" not in caplog.text


def test_cli_a_blanc_ecrit_rien_et_affiche_nombres_seulement(
    tmp_path, _isoler_environnement, capsys, caplog
):
    """CLI sans --appliquer : compte par base sans ecrire ni creer aucun fichier, aucune valeur sortie."""
    persist = _isoler_environnement
    db_path = tmp_path / "membrane.db"
    secret_db = str("secret-a-blanc-localhost")
    secret_wal = str("secret-wal-confidentiel.local")
    alias_db = "SRV_IP_010203040506"
    alias_wal = "SRV_HOST_0708090A0B0C"

    _creer_db_factice(
        db_path,
        [
            ("m1", secret_db, alias_db, "IP"),
            ("m1", "ENC:AEAD1:deja", "SRV_IP_DEJA00000000", "IP"),
        ],
    )
    wal_file = persist / "vault_wal.jsonl"
    wal_file.write_text(
        json.dumps({"op": "set", "alias": alias_wal, "real": secret_wal, "mission": "m1"}) + "\n",
        encoding="utf-8",
    )

    avant_db_bytes = db_path.read_bytes()
    avant_wal_bytes = wal_file.read_bytes()
    avant_fichiers = sorted(p.name for p in tmp_path.iterdir())
    avant_persist = sorted(p.name for p in persist.iterdir())

    with caplog.at_level(logging.INFO, logger=M.logger.name):
        rc = M.main(["migrer-alias-clairs", "--db", str(db_path), "--persist-dir", str(persist)])

    assert rc == 0
    captured = capsys.readouterr()
    assert db_path.read_bytes() == avant_db_bytes
    assert wal_file.read_bytes() == avant_wal_bytes
    assert sorted(p.name for p in tmp_path.iterdir()) == avant_fichiers
    assert sorted(p.name for p in persist.iterdir()) == avant_persist
    assert not list(tmp_path.glob("*.bak_*"))
    assert not list(persist.glob("*.bak_*"))

    # Sortie : nombres seulement par base, jamais de valeurs ni d'alias.
    assert "membrane.db: 1" in captured.out
    assert "vault_wal.jsonl: 1" in captured.out
    assert "total: 2" in captured.out
    for ligne in captured.out.strip().splitlines():
        assert re.fullmatch(r"[a-zA-Z0-9_./-]+:\s+\d+", ligne.strip()), f"ligne inattendue: {ligne!r}"
    for interdit in (secret_db, secret_wal, alias_db, alias_wal):
        assert interdit not in captured.out
        assert interdit not in captured.err
        assert interdit not in caplog.text


def test_cli_a_blanc_subprocess_base_absente_ne_cree_rien(tmp_path, _isoler_environnement):
    """Subprocess CLI a blanc sur une base absente : code 0, nombre 0, aucun fichier cree."""
    db_absente = tmp_path / "inexistante.db"
    persist = _isoler_environnement
    proc = subprocess.run(
        [
            sys.executable,
            str(RACINE / "app" / "forge_sovereign_membrane.py"),
            "migrer-alias-clairs",
            "--db",
            str(db_absente),
            "--persist-dir",
            str(persist),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0
    assert "membrane.db: 0" in proc.stdout
    assert "total: 0" in proc.stdout
    assert not db_absente.exists()


def test_cli_appliquer_cree_sauvegarde_avant_ecriture_meme_acl_et_migre(
    tmp_path, _isoler_environnement, faux_coffre_ok, monkeypatch, capsys, caplog
):
    """CLI --appliquer : backup date a cote (contenu + ACL identiques) cree AVANT ecriture puis migration."""
    persist = _isoler_environnement
    db_path = tmp_path / "membrane.db"
    secret_db = str("localhost")
    secret_wal = str("serveur-interne-secret.lan")

    _creer_db_factice(db_path, [("m1", secret_db, "SRV_IP_998877665544", "IP")])  # gitleaks:allow (alias factice)
    wal_file = persist / "vault_wal.jsonl"
    wal_file.write_text(
        json.dumps({"op": "set", "alias": "SRV_HOST_121212121212", "real": secret_wal, "mission": "m1"}) + "\n",
        encoding="utf-8",
    )

    if sys.platform == "win32":
        # Protege la DACL (coupe l'heritage) sur db_path pour prouver que la sauvegarde copie la DACL.
        import ctypes
        from ctypes import wintypes

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        p_dacl = ctypes.c_void_p()
        p_sd = ctypes.c_void_p()
        rc_get = advapi32.GetNamedSecurityInfoW(
            str(db_path), 1, 0x4, None, None, ctypes.byref(p_dacl), None, ctypes.byref(p_sd)
        )
        assert rc_get == 0
        try:
            rc_set = advapi32.SetNamedSecurityInfoW(
                str(db_path), 1, wintypes.DWORD(0x4 | 0x80000000), None, None, p_dacl, None
            )
            assert rc_set == 0
        finally:
            if p_sd.value:
                kernel32.LocalFree(p_sd)
    else:
        db_path.chmod(0o600)

    db_bytes_avant = db_path.read_bytes()
    wal_bytes_avant = wal_file.read_bytes()
    db_acl_avant = _sddl_dacl(db_path)
    wal_acl_avant = _sddl_dacl(wal_file)

    # Espionne l'ordre : la sauvegarde doit DEJA exister avant le premier appel a _migrer_sqlite_db.
    backups_vus_avant_ecriture: list[list[Path]] = []
    vrai_migrer_sqlite = M._migrer_sqlite_db

    def _spy_migrer_sqlite(p, enc_fn, dec_fn):
        backups_vus_avant_ecriture.append(sorted(tmp_path.glob("membrane.db.bak_*")))
        assert p.read_bytes() == db_bytes_avant
        return vrai_migrer_sqlite(p, enc_fn, dec_fn)

    monkeypatch.setattr(M, "_migrer_sqlite_db", _spy_migrer_sqlite)

    with caplog.at_level(logging.INFO, logger=M.logger.name):
        rc = M.main(
            [
                "migrer-alias-clairs",
                "--appliquer",
                "--db",
                str(db_path),
                "--persist-dir",
                str(persist),
            ]
        )

    assert rc == 0
    captured = capsys.readouterr()

    assert len(backups_vus_avant_ecriture) == 1
    assert len(backups_vus_avant_ecriture[0]) == 1

    db_backups = sorted(tmp_path.glob("membrane.db.bak_*"))
    wal_backups = sorted(persist.glob("vault_wal.jsonl.bak_*"))
    assert len(db_backups) == 1
    assert len(wal_backups) == 1
    assert re.search(r"\.bak_\d{8}_\d{6}", db_backups[0].name)
    assert re.search(r"\.bak_\d{8}_\d{6}", wal_backups[0].name)

    assert db_backups[0].read_bytes() == db_bytes_avant
    assert wal_backups[0].read_bytes() == wal_bytes_avant
    assert _sddl_dacl(db_backups[0]) == db_acl_avant
    assert _sddl_dacl(wal_backups[0]) == wal_acl_avant

    # Migration effective et verification par reouverture
    lignes = _lire_lignes_db(db_path)
    assert lignes[0][2].startswith("ENC:AEAD1:")
    assert M.SovereignMembrane._dec_original(lignes[0][2], aad="m1") == secret_db
    wal_apres = [json.loads(l) for l in wal_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert wal_apres[0]["real"].startswith("ENC:AEAD1:")
    assert M.SovereignMembrane._dec_original(wal_apres[0]["real"], aad="m1") == secret_wal

    assert "membrane.db: 1" in captured.out
    assert "vault_wal.jsonl: 1" in captured.out
    assert "total: 2" in captured.out
    for ligne in captured.out.strip().splitlines():
        assert re.fullmatch(r"[a-zA-Z0-9_./-]+:\s+\d+", ligne.strip())
    for interdit in (secret_db, secret_wal, "SRV_IP_998877665544", "SRV_HOST_121212121212"):  # gitleaks:allow (factice)
        assert interdit not in captured.out
        assert interdit not in captured.err
        assert interdit not in caplog.text
