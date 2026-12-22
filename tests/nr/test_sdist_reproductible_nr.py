"""NR 21/12 -- L4R-REPRO-001 : deux builds du meme SHA rendent un sdist aux MEMES octets.

Mesure SLSA phase 1 (runs 50817277997 / 50817318920 sur 28da5fb5d) : wheel identique, sdist DIFFERENT alors que
le contenu des 2 835 entrees est identique (job_40f8862d1ed5). Seules les dates different : en-tete gzip (heure du
build) et mtime de chaque entree tar (heure du checkout). `SOURCE_DATE_EPOCH` fige la wheel, pas le sdist de
setuptools. Contrat : `forge_release_chaine.normaliser_sdist(chemin, sde)` reecrit l'archive de facon
deterministe, et release.yml l'appelle apres le build.
"""
import gzip
import hashlib
import io
import sys
import tarfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import forge_release_chaine as rc  # noqa: E402

SDE = 1797800000
FICHIERS = {"pkg-1.0/PKG-INFO": b"Name: pkg\n", "pkg-1.0/pkg/__init__.py": b"x = 1\n"}


def _sdist(chemin: Path, horloge: float, uid: int, fichiers=FICHIERS) -> Path:
    brut = io.BytesIO()
    with tarfile.open(fileobj=brut, mode="w", format=tarfile.PAX_FORMAT) as tf:
        d = tarfile.TarInfo("pkg-1.0")
        d.type, d.mtime, d.uid = tarfile.DIRTYPE, horloge, uid
        tf.addfile(d)
        for nom, data in reversed(list(fichiers.items())):   # ordre volontairement different
            ti = tarfile.TarInfo(nom)
            ti.size, ti.mtime, ti.uid, ti.uname = len(data), horloge + 0.123, uid, "runner%d" % uid
            tf.addfile(ti, io.BytesIO(data))
    gz = io.BytesIO()
    with gzip.GzipFile(filename="pkg-1.0.tar", mode="wb", fileobj=gz, mtime=int(horloge)) as g:
        g.write(brut.getvalue())
    chemin.write_bytes(gz.getvalue())
    return chemin


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_deux_builds_aux_dates_differentes_donnent_les_memes_octets(tmp_path):
    a = _sdist(tmp_path / "a.tar.gz", 1797861763.93, 1001)
    b = _sdist(tmp_path / "b.tar.gz", 1797861771.55, 1002)
    assert _sha(a) != _sha(b)
    rc.normaliser_sdist(a, SDE)
    rc.normaliser_sdist(b, SDE)
    assert _sha(a) == _sha(b)


def test_le_contenu_et_les_noms_sont_preserves_dates_figees(tmp_path):
    a = _sdist(tmp_path / "a.tar.gz", 1797861763.93, 1001)
    rc.normaliser_sdist(a, SDE)
    with tarfile.open(a, "r:gz") as tf:
        lus = {m.name: (tf.extractfile(m).read() if m.isfile() else None, m.mtime, m.uid, m.uname)
               for m in tf.getmembers()}
    assert {n: v[0] for n, v in lus.items() if v[0] is not None} == FICHIERS
    assert {v[1] for v in lus.values()} == {SDE}
    assert {(v[2], v[3]) for v in lus.values()} == {(0, "")}
    assert int.from_bytes(a.read_bytes()[4:8], "little") == SDE


def test_un_contenu_different_reste_different(tmp_path):
    """Negatif : la normalisation efface les DATES, jamais une difference de contenu."""
    a = _sdist(tmp_path / "a.tar.gz", 1797861763.93, 1001)
    autre = dict(FICHIERS, **{"pkg-1.0/pkg/__init__.py": b"x = 2\n"})
    b = _sdist(tmp_path / "b.tar.gz", 1797861763.93, 1001, autre)
    rc.normaliser_sdist(a, SDE)
    rc.normaliser_sdist(b, SDE)
    assert _sha(a) != _sha(b)


def test_release_yml_normalise_le_sdist_apres_le_build():
    yml = (RACINE / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "normaliser_sdist" in yml, "release.yml ne normalise pas le sdist : L4R-REPRO-001 non tenu"
    assert yml.index("normaliser_sdist") > yml.index("uv build"), "normalisation avant le build : sans effet"
