"""NR 30/11 (owner : « câbler la soumission API ») : soumettre un noyau take-home à paradigm est un geste PUBLIC gouverné.

Contrats : (1) aucun envoi sans `confirmer` = sha12 EXACT du fichier (geste owner explicite, à chaque envoi) ; (2) une
ligne portant un chemin ou une identité privés (hors lignes identiques au modèle officiel) bloque l'envoi ; (3) cooldown
`canSubmit` faux -> pas d'envoi, prochaine heure dite ; (4) l'envoi porte `Authorization: Bearer <clé du coffre>` et
`{"code": ...}`, le score est rendu ; (5) la clé n'apparaît JAMAIS dans le résultat ni dans le journal ;
(6) `_http` n'envoie jamais la signature `Python-urllib` (Cloudflare 1010 -> 403, mesuré job_2db2a11cc0b8) et un
corps d'erreur non JSON garde son extrait (le 403 muet a caché la cause).
"""
import hashlib
import io
import json
import sys
import urllib.error
from pathlib import Path

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "tools"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_paradigm_soumission as S  # noqa: E402

CLE = "pp_cle_de_test_jamais_journalisee"


class _Http:
    def __init__(self, cooldown=True, reponse=None):
        self.appels, self.cooldown, self.reponse = [], cooldown, reponse or {"status": "ok", "cycles": 953}

    def __call__(self, methode, url, entetes, corps=None):
        self.appels.append((methode, url, dict(entetes), corps))
        if url.endswith("/vliw/cooldown"):
            return 200, {"canSubmit": self.cooldown, "nextSubmissionAt": "2026-11-30T01:00:00Z"}
        return 202, self.reponse


def _fichier(tmp_path, texte="CYCLES = 953\n"):
    f = tmp_path / "perf_takehome.py"
    f.write_bytes(texte.encode("utf-8"))   # octets exacts : write_text ecrit \r\n sous Windows
    return f, hashlib.sha256(f.read_bytes()).hexdigest()[:12]


def _env(monkeypatch, tmp_path, http):
    monkeypatch.setattr(S, "_cle", lambda: CLE)
    monkeypatch.setattr(S, "_http", http)
    monkeypatch.setattr(S, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(S, "_lignes_officielles", lambda: set())


def test_sans_confirmation_exacte_aucun_envoi(tmp_path, monkeypatch):
    http = _Http()
    _env(monkeypatch, tmp_path, http)
    f, _sha = _fichier(tmp_path)
    r = S.soumettre(f, confirmer="000000000000")
    assert r["etat"] == "CONFIRMATION_REQUISE" and http.appels == []


def test_chemin_prive_bloque(tmp_path, monkeypatch):
    http = _Http()
    _env(monkeypatch, tmp_path, http)
    f, sha = _fichier(tmp_path, "import sys\nsys.path.insert(0, r'C:\\Users\\x\\Nokido')\n")
    r = S.soumettre(f, confirmer=sha)
    assert r["etat"] == "PRIVE_DETECTE" and http.appels == []


def test_cooldown_ferme_pas_d_envoi(tmp_path, monkeypatch):
    http = _Http(cooldown=False)
    _env(monkeypatch, tmp_path, http)
    f, sha = _fichier(tmp_path)
    r = S.soumettre(f, confirmer=sha)
    assert r["etat"] == "COOLDOWN" and "2026-11-30" in r["prochain"]
    assert [a[1].rsplit("/", 1)[-1] for a in http.appels] == ["cooldown"]


def test_envoi_porte_la_cle_et_le_code_rend_le_score_sans_fuite(tmp_path, monkeypatch):
    http = _Http()
    _env(monkeypatch, tmp_path, http)
    f, sha = _fichier(tmp_path)
    r = S.soumettre(f, confirmer=sha)
    post = [a for a in http.appels if a[0] == "POST"][0]
    assert post[1].endswith("/vliw/submissions") and post[2]["Authorization"] == "Bearer " + CLE
    assert json.loads(post[3])["code"] == "CYCLES = 953\n"
    assert r["etat"] == "ENVOYE" and r["http"] == 202 and r["reponse"]["cycles"] == 953
    assert CLE not in json.dumps(r) and CLE not in (tmp_path / "journal.jsonl").read_text(encoding="utf-8")


def test_http_reel_ua_non_urllib_et_extrait_du_403(monkeypatch):
    vus = []

    def _urlopen(req, timeout=None):
        vus.append(req)
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {"Server": "cloudflare"},
                                     io.BytesIO(b"error code: 1010"))

    monkeypatch.setattr(S.urllib.request, "urlopen", _urlopen)
    st, cd = S._http("GET", S.BASE + "/vliw/cooldown", {"Authorization": "Bearer " + CLE})
    ua = vus[0].get_header("User-agent") or ""
    assert ua and not ua.lower().startswith("python-urllib")
    assert vus[0].get_header("Authorization") == "Bearer " + CLE
    assert st == 403 and "1010" in cd["extrait"] and cd["server"] == "cloudflare"
    assert CLE not in json.dumps(cd)
