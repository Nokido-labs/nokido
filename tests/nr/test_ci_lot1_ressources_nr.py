"""NR Lot 1 CI : ressources (EXG-12 bail unique renouvelable, EXG-13 shards bornes et Job Object rss_cap_mb).

Spec : docs/ci/SPEC_CI_ACCELEREE_2026-12-12.md (§7.1-7.3, §10 EXG-12 et EXG-13, §11 Lot 1).
Pur : horloge et RAM injectees, faux bail en memoire, faux Popen et Job Object Win32 simule.
"""
from __future__ import annotations

import contextlib
import ctypes
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_soif_juges  # noqa: E402
import ci_local  # noqa: E402


@pytest.fixture(autouse=True)
def _nettoyer_etat_bail():
    """Garantit l'isolation du singleton de bail entre cas de test."""
    ci_local._rendre_bail()
    ci_local._BAIL_ACTIF = None
    ci_local._DERNIERE_PROGRESSION_TS = None
    yield
    ci_local._rendre_bail()
    ci_local._BAIL_ACTIF = None
    ci_local._DERNIERE_PROGRESSION_TS = None


# ── EXG-12 : Bail unique & renouvelable ──────────────────────────────────────


def _fabriquer_faux_serveur_bail(horloge):
    """Simule le registre de baux cote hub avec TTL et expiration reelle sur `horloge`."""
    etat = {
        "acquisitions": [],
        "renouvellements": [],
        "liberations": [],
        "baux": {},
    }

    def _expirer():
        now = horloge()
        for b in etat["baux"].values():
            if b["etat"] == "ACTIF" and now > b["expire_le"]:
                b["etat"] = "EXPIRE"

    @contextlib.contextmanager
    def fake_bail_priorite(motif, classe="court", ttl_s=10.0, agent="CI_REFERENCE"):
        now = horloge()
        ident = "bail_test_%d" % (len(etat["acquisitions"]) + 1)
        bail = {
            "id": ident,
            "motif": motif,
            "classe": classe,
            "ttl_s": float(ttl_s),
            "agent": agent,
            "cree_le": now,
            "expire_le": now + float(ttl_s),
            "etat": "ACTIF",
        }
        etat["baux"][ident] = bail
        etat["acquisitions"].append(ident)
        res = {"ok": True, "bail": dict(bail, mode="ARME")}
        try:
            yield res
        finally:
            _expirer()
            if bail["etat"] == "ACTIF":
                bail["etat"] = "LIBERE"
                bail["clos_le"] = horloge()
            etat["liberations"].append((ident, horloge()))

    def fake_demander_bail(action, agent=None, **champs):
        _expirer()
        ident = champs.get("id")
        bail = etat["baux"].get(ident)
        if action == "renouveler":
            if bail is None or bail["etat"] != "ACTIF":
                return {"ok": False, "error": "bail_inconnu_ou_clos"}
            now = horloge()
            bail["renouvele_le"] = now
            bail["expire_le"] = now + bail["ttl_s"]
            etat["renouvellements"].append((ident, now))
            return {"ok": True, "bail": dict(bail)}
        return {"ok": False, "error": "action_inattendue"}

    return etat, fake_bail_priorite, fake_demander_bail, _expirer


def test_exg12_positif_bail_unique_renouvele_et_libere_vite():
    """Execution sur > 3x ttl_s reduit avec progression : 1 seul bail, valide en continu, libere < 5 s."""
    horloge = time.monotonic
    etat, fake_bail, fake_demander, expirer = _fabriquer_faux_serveur_bail(horloge)
    ttl_s = 0.45
    periode_s = 0.12

    ctx1 = ci_local._bail_precontrole(
        "test exg12 positif",
        ttl_s=ttl_s,
        periode_renouvellement_s=periode_s,
        stall_timeout_s=5.0,
        horloge=horloge,
        bail_fn=fake_bail,
        demander_bail_fn=fake_demander,
        coordinator_alive_fn=lambda: True,
    )
    ctx2 = ci_local._bail_precontrole(
        "tentative second bail",
        ttl_s=ttl_s,
        periode_renouvellement_s=periode_s,
        horloge=horloge,
        bail_fn=fake_bail,
        demander_bail_fn=fake_demander,
        coordinator_alive_fn=lambda: True,
    )

    with contextlib.ExitStack() as pile:
        ci_local._PILE_BAIL = pile
        try:
            res1 = ci_local._prendre_bail(ctx1)
            # Second appel pendant que le bail est actif : aucun second bail instancie
            res2 = ci_local._prendre_bail(ctx2)
            assert res1["bail"]["id"] == res2["bail"]["id"]
            assert len(etat["acquisitions"]) == 1

            # Duree > 3x ttl_s (3 * 0.45 = 1.35 s) avec progression signalee
            fin_attente = horloge() + (3.2 * ttl_s)
            while horloge() < fin_attente:
                ci_local.signaler_progression(horloge=horloge)
                expirer()
                assert etat["baux"][res1["bail"]["id"]]["etat"] == "ACTIF"
                time.sleep(0.05)

            assert len(etat["renouvellements"]) >= 3
            t_avant_lib = horloge()
            ci_local._rendre_bail()
            dt_lib = horloge() - t_avant_lib
            assert dt_lib < 5.0
            assert etat["baux"][res1["bail"]["id"]]["etat"] == "LIBERE"
            assert len(etat["liberations"]) == 1
        finally:
            ci_local._PILE_BAIL = None


def test_exg12_positif_finally_libere_bail_sur_exception():
    """Un arret par exception libere le bail dans `finally` en < 5 s et nettoie le singleton."""
    horloge = time.monotonic
    etat, fake_bail, fake_demander, _ = _fabriquer_faux_serveur_bail(horloge)
    ctx = ci_local._bail_precontrole(
        "test exception",
        ttl_s=1.0,
        periode_renouvellement_s=0.3,
        horloge=horloge,
        bail_fn=fake_bail,
        demander_bail_fn=fake_demander,
        coordinator_alive_fn=lambda: True,
    )
    t_exc = None
    with pytest.raises(RuntimeError, match="boom"):
        with ctx as res:
            assert res["bail"]["id"] == "bail_test_1"
            t_exc = horloge()
            raise RuntimeError("boom")
    assert t_exc is not None
    assert horloge() - t_exc < 5.0
    assert etat["baux"]["bail_test_1"]["etat"] == "LIBERE"
    assert ci_local._BAIL_ACTIF is None


def test_exg12_negatif_coordinateur_mort_arrete_renouvellement(capsys):
    """Coordinateur mort -> renouveler_bail refuse, la boucle s'arrete et le bail expire au terme de ttl_s."""
    t = [100.0]

    def horloge():
        return t[0]

    etat, fake_bail, fake_demander, expirer = _fabriquer_faux_serveur_bail(horloge)
    vivant = {"ok": True}
    ttl_s = 0.30
    periode_s = 0.08

    ctx = ci_local._bail_precontrole(
        "test coord mort",
        ttl_s=ttl_s,
        periode_renouvellement_s=periode_s,
        horloge=horloge,
        bail_fn=fake_bail,
        demander_bail_fn=fake_demander,
        coordinator_alive_fn=lambda: vivant["ok"],
        progression_stalled_fn=lambda: False,
    )
    with ctx as res:
        ident = res["bail"]["id"]
        # Verification directe de renouveler_bail quand coordinateur vivant vs mort
        r_ok = ci_local.renouveler_bail(
            ident,
            coordinator_alive_fn=lambda: True,
            progression_stalled_fn=lambda: False,
            demander_bail_fn=fake_demander,
        )
        assert r_ok["renouvele"] is True

        vivant["ok"] = False
        r_ko = ci_local.renouveler_bail(
            ident,
            coordinator_alive_fn=lambda: vivant["ok"],
            progression_stalled_fn=lambda: False,
            demander_bail_fn=fake_demander,
        )
        assert r_ko["renouvele"] is False
        assert r_ko["raison"] == "COORDINATEUR_MORT"

        # Le thread de renouvellement s'arrete de lui-meme des qu'il constate COORDINATEUR_MORT
        assert ctx._thread is not None
        ctx._thread.join(timeout=2.0)
        assert not ctx._thread.is_alive()
        nb_apres_mort = len(etat["renouvellements"])
        time.sleep(0.12)
        assert len(etat["renouvellements"]) == nb_apres_mort

        # Avancer l'horloge au-dela de ttl_s : le bail expire de lui-meme
        t[0] += ttl_s + 0.05
        expirer()
        assert etat["baux"][ident]["etat"] == "EXPIRE"

    assert "COORDINATEUR_MORT" in capsys.readouterr().out


def test_exg12_negatif_stalled_arrete_renouvellement_et_expire(capsys):
    """Progression figee (STALLED) -> renouvellement arrete et expiration naturelle au terme de ttl_s."""
    t = [1000.0]

    def horloge():
        return t[0]

    etat, fake_bail, fake_demander, expirer = _fabriquer_faux_serveur_bail(horloge)
    ttl_s = 0.30
    periode_s = 0.08
    stall_s = 5.0

    ctx = ci_local._bail_precontrole(
        "test stalled",
        ttl_s=ttl_s,
        periode_renouvellement_s=periode_s,
        stall_timeout_s=stall_s,
        horloge=horloge,
        bail_fn=fake_bail,
        demander_bail_fn=fake_demander,
        coordinator_alive_fn=lambda: True,
    )
    with ctx as res:
        ident = res["bail"]["id"]
        assert ci_local.progression_stalled(stall_timeout_s=stall_s, horloge=horloge) is False

        # Fige la progression au-dela de stall_s
        t[0] += stall_s + 1.0
        assert ci_local.progression_stalled(stall_timeout_s=stall_s, horloge=horloge) is True
        r_ko = ci_local.renouveler_bail(
            ident,
            coordinator_alive_fn=lambda: True,
            progression_stalled_fn=lambda: ci_local.progression_stalled(stall_timeout_s=stall_s, horloge=horloge),
            demander_bail_fn=fake_demander,
        )
        assert r_ko["renouvele"] is False
        assert r_ko["raison"] == "STALLED"

        assert ctx._thread is not None
        ctx._thread.join(timeout=2.0)
        assert not ctx._thread.is_alive()
        nb_apres_stall = len(etat["renouvellements"])
        time.sleep(0.12)
        assert len(etat["renouvellements"]) == nb_apres_stall

        t[0] += ttl_s + 0.05
        expirer()
        assert etat["baux"][ident]["etat"] == "EXPIRE"

    assert "STALLED" in capsys.readouterr().out


# ── EXG-13 : Shards bornes et garde RAM ──────────────────────────────────────


def test_exg13_positif_shards_mesures_et_ram_illisible_non_mesure(capsys):
    """4,1 Go -> 1 shard ; 6,7 Go -> 2 shards ; > 6,7 Go -> max 2 ; RAM illisible -> 1 shard NON_MESURE."""
    go = 2 ** 30

    d1 = ci_local.determine_shards(int(4.1 * go))
    assert d1["shards"] == 1 and d1["etat"] == "OK"
    assert ci_local._nb_shards(libre_go=4.1) == 1

    d2 = ci_local.determine_shards(int(6.7 * go))
    assert d2["shards"] == 2 and d2["etat"] == "OK"
    assert ci_local._nb_shards(libre_go=6.7) == 2

    d_haut = ci_local.determine_shards(16 * go)
    assert d_haut["shards"] == 2 and d_haut["plafond"] == 2

    capsys.readouterr()
    for illisible in (None, 0, -1, float("nan")):
        d_nm = ci_local.determine_shards(illisible)
        assert d_nm["shards"] == 1 and d_nm["etat"] == "NON_MESURE"
    assert ci_local._nb_shards(lire_ram_bytes=lambda: (_ for _ in ()).throw(OSError("ram illisible"))) == 1
    sortie = capsys.readouterr().out
    assert "NON_MESURE" in sortie

    # Cote reservation RAM : illisible ne bloque pas et reste borne a 1 shard NON_MESURE
    n_res, info_res = ci_local._reserver_ram_suite(
        2,
        reserver=lambda _b, _m: {"ok": False, "libre_go": None, "etat": "REGULATION_INDISPONIBLE"},
    )
    assert n_res == 1 and info_res["etat"] == "NON_MESURE"


def test_exg13_negatif_surcharge_refusee_et_ram_insuffisante(capsys):
    """NOKIDO_CI_SHARDS_MAX > 2 refuse et dit ; RAM < 4,1 Go -> 0 shard et attente/refus borne ; illisible <= 1."""
    go = 2 ** 30

    # (a) Surcharge 4 shards sans decision owner -> refusee, ramenee a 2 et dite
    d4 = ci_local.determine_shards(20 * go, env={"NOKIDO_CI_SHARDS_MAX": "4"})
    assert d4["shards"] == 2
    assert d4["plafond"] == 2
    assert d4["surcharge_refusee"] is True
    assert ci_local._nb_shards(libre_go=20.0, env={"NOKIDO_CI_SHARDS_MAX": "4"}) == 2
    sortie_refus = capsys.readouterr().out
    assert "REFUS" in sortie_refus and "NOKIDO_CI_SHARDS_MAX=4" in sortie_refus

    # (b) RAM mesuree < 4,1 Go -> 0 shard (jamais lance au mepris de 2,6 + 1,5 Go)
    for bas in (4.0, 2.0, 0.6):
        d_bas = ci_local.determine_shards(int(bas * go))
        assert d_bas["shards"] == 0 and d_bas["etat"] == "INTERRUPTED_LOW_RAM"
        assert ci_local._nb_shards(libre_go=bas) == 0
    assert ci_local._nb_shards(libre_go=0.0) == 0

    # Attente bornee puis refus INTERRUPTED_LOW_RAM avec horloge et sommeil injectes
    t = [0.0]
    appels = []

    def fake_sleep(dt):
        t[0] += dt

    def fake_reserver(besoin, mini):
        appels.append((besoin, mini, t[0]))
        return {"ok": False, "libre_go": 3.2, "etat": "LOW_RAM"}

    n_zero, res_zero = ci_local._reserver_ram_suite(
        0,
        reserver=fake_reserver,
        attente_max_s=5.0,
        intervalle_s=2.0,
        horloge=lambda: t[0],
        dormir=fake_sleep,
    )
    assert n_zero == 0
    assert res_zero["etat"] == "INTERRUPTED_LOW_RAM"
    assert t[0] >= 5.0
    assert len(appels) >= 3

    # (c) RAM illisible ne donne JAMAIS plus d'1 shard meme avec NOKIDO_CI_SHARDS_MAX=4
    d_nm4 = ci_local.determine_shards(None, env={"NOKIDO_CI_SHARDS_MAX": "4"})
    assert d_nm4["shards"] == 1 and d_nm4["etat"] == "NON_MESURE"


# ── EXG-13 : Plafond memoire Job Object (rss_cap_mb) ─────────────────────────


def _faux_kernel32(
    *,
    create_ok: bool = True,
    set_info_ok: bool = True,
    open_ok: bool = True,
    assign_ok: bool = True,
    peak_job_bytes: int = 0,
):
    """Simule kernel32 Win32 pour tester JOB_OBJECT_LIMIT_JOB_MEMORY sans API OS reelle."""
    appels = {
        "limit_flags": None,
        "process_limit": None,
        "job_limit": None,
        "assigned_pid": None,
        "closed": [],
        "terminated": [],
    }

    class FakeKernel32:
        def CreateJobObjectW(self, _sec, _name):
            return 9001 if create_ok else 0

        def SetInformationJobObject(self, _job, _cls, ptr, _size):
            info = ptr._obj
            appels["limit_flags"] = int(info.BasicLimitInformation.LimitFlags)
            appels["process_limit"] = int(info.ProcessMemoryLimit)
            appels["job_limit"] = int(info.JobMemoryLimit)
            return 1 if set_info_ok else 0

        def OpenProcess(self, _acc, _inh, pid):
            appels["assigned_pid"] = int(pid)
            return 8001 if open_ok else 0

        def AssignProcessToJobObject(self, _job, _hproc):
            return 1 if assign_ok else 0

        def QueryInformationJobObject(self, _job, _cls, ptr, _size, _ret):
            info = ptr._obj
            info.BasicLimitInformation.LimitFlags = appels["limit_flags"] or 0
            info.JobMemoryLimit = appels["job_limit"] or 0
            info.PeakJobMemoryUsed = int(peak_job_bytes)
            return 1

        def CloseHandle(self, h):
            val = getattr(h, "value", h)
            appels["closed"].append(int(val))
            return 1

        def TerminateJobObject(self, h, code):
            val = getattr(h, "value", h)
            appels["terminated"].append((int(val), int(code)))
            return 1

    return FakeKernel32(), appels


def test_exg13_positif_job_object_mem_cap_et_armement_prouve(capsys):
    """JOB_OBJECT_LIMIT_JOB_MEMORY arme en ctypes et etat d'armement prouve sur shard et arbre."""
    k32, appels = _faux_kernel32()
    cap_bytes = 256 * 1024 * 1024
    handle = forge_soif_juges._attacher_job_win32_ctypes(
        4242, None, job_mem_bytes=cap_bytes, kernel32_dll=k32
    )
    assert handle == 9001
    # KILL_ON_JOB_CLOSE (0x2000) | JOB_OBJECT_LIMIT_JOB_MEMORY (0x0200)
    assert appels["limit_flags"] == (0x00002000 | 0x00000200)
    assert appels["job_limit"] == cap_bytes
    assert appels["process_limit"] == 0
    assert appels["assigned_pid"] == 4242

    # Verification depassement via QueryInformationJobObject
    k32_bas, _ = _faux_kernel32(peak_job_bytes=cap_bytes - 1024)
    forge_soif_juges._attacher_job_win32_ctypes(4242, None, job_mem_bytes=cap_bytes, kernel32_dll=k32_bas)
    assert forge_soif_juges._job_memoire_depassee_win32_ctypes(9001, kernel32_dll=k32_bas) is False

    k32_haut, _ = _faux_kernel32(peak_job_bytes=cap_bytes)
    forge_soif_juges._attacher_job_win32_ctypes(4242, None, job_mem_bytes=cap_bytes, kernel32_dll=k32_haut)
    assert forge_soif_juges._job_memoire_depassee_win32_ctypes(9001, kernel32_dll=k32_haut) is True

    # Armement par shard et par armer_arbre_mortel
    recus = []

    def fake_attacher(pid, mem_bytes, *, job_mem_bytes=None):
        recus.append((pid, mem_bytes, job_mem_bytes))
        return 777

    etat_shard = ci_local.armer_job_shard(
        4242, 512, env={"LAFORGE_CI_JOB_OBJECT": "1"}, attacher=fake_attacher
    )
    assert etat_shard["arme"] is True
    assert etat_shard["plafonne"] is True
    assert etat_shard["etat_plafond"] == "PLAFONNE"
    assert etat_shard["rss_cap_mb"] == 512
    assert recus[-1] == (4242, None, 512 * 1024 * 1024)

    etat_arbre = ci_local.armer_arbre_mortel(
        env={"LAFORGE_CI_JOB_OBJECT": "1"},
        noms_runner=(),
        rss_cap_mb=512,
        pid=4242,
        attacher=fake_attacher,
    )
    assert etat_arbre["job"] is True
    assert etat_arbre["plafonne"] is True
    assert etat_arbre["etat_plafond"] == "PLAFONNE"
    assert etat_arbre["rss_cap_mb"] == 512
    assert "PLAFONNE 512 Mo" in capsys.readouterr().out


def test_exg13_negatif_desarme_echec_et_depassement_oom(tmp_path, monkeypatch, capsys):
    """LAFORGE_CI_JOB_OBJECT=0 -> non plafonne dit ; echec -> dit ; depassement plafond -> FAIL + 0 orphelin."""
    # (a) LAFORGE_CI_JOB_OBJECT=0 : jamais de faux arme
    appele = []
    etat_s0 = ci_local.armer_job_shard(
        1111, 512, env={"LAFORGE_CI_JOB_OBJECT": "0"},
        attacher=lambda *a, **k: appele.append(1) or 1,
    )
    assert etat_s0["arme"] is False and etat_s0["plafonne"] is False
    assert etat_s0["etat_plafond"] == "NON_PLAFONNE"
    assert appele == []

    etat_a0 = ci_local.armer_arbre_mortel(
        env={"LAFORGE_CI_JOB_OBJECT": "0"}, rss_cap_mb=512,
        attacher=lambda *a, **k: appele.append(1) or 1,
    )
    assert etat_a0["job"] is False and etat_a0["plafonne"] is False
    assert etat_a0["etat_plafond"] == "NON_PLAFONNE"
    sortie0 = capsys.readouterr().out.lower()
    assert "non plafonne" in sortie0

    # (b) Echec d'armement -> dit, jamais silencieux ni faux arme
    k32_ko, _ = _faux_kernel32(set_info_ok=False)
    assert forge_soif_juges._attacher_job_win32_ctypes(
        1111, None, job_mem_bytes=1024 * 1024, kernel32_dll=k32_ko
    ) is None

    etat_ko1 = ci_local.armer_job_shard(1111, 256, env={"LAFORGE_CI_JOB_OBJECT": "1"}, attacher=lambda *a, **k: None)
    assert etat_ko1["arme"] is False and etat_ko1["plafonne"] is False
    assert etat_ko1["etat_plafond"] == "NON_PLAFONNE"

    def _boom(*_a, **_k):
        raise OSError("acces refuse")

    etat_ko2 = ci_local.armer_job_shard(1111, 256, env={"LAFORGE_CI_JOB_OBJECT": "1"}, attacher=_boom)
    assert etat_ko2["arme"] is False and etat_ko2["plafonne"] is False
    assert "NON PLAFONNE" in capsys.readouterr().out

    # (c) Depassement d'un plafond arme sur un shard -> SHARD_OOM_CAP_EXCEEDED (FAIL) + fermeture terminante
    class FakeProc:
        def __init__(self, *args, **kwargs):
            self.pid = 7777
            self.stdout = iter(["collecte...\n"])

        def wait(self):
            return 1

    monkeypatch.setattr(ci_local.subprocess, "Popen", FakeProc)
    fermes = []
    art = tmp_path / "art"
    art.mkdir()
    rendu = ci_local._lancer_blocs_suite_pure(
        tmp_path,
        [["tests/nr/fake_a_nr.py"]],
        art,
        art / "bt",
        [],
        {"LAFORGE_CI_JOB_OBJECT": "1", "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig")},
        rss_cap_mb=128,
        job_attacher=lambda pid, mem, job_mem_bytes=None: 5555,
        job_fermer=lambda h, terminer=False: fermes.append((h, terminer)),
        verifier_oom_job=lambda _job, _rc, _q: True,
    )
    assert rendu["verdict"] is False
    assert rendu["blocs"]["bloc 1/1"] == "FAIL"
    assert rendu["oom_shards"] == ["bloc 1/1"]
    assert fermes == [(5555, True)]
    assert "SHARD_OOM_CAP_EXCEEDED" in capsys.readouterr().out

    # Meme avec un JUnit partiel vert, un depassement OOM arme vaut FAIL
    bilan_partiel = {"tests": 5, "failures": 0, "errors": 0, "problemes": 0, "skipped": 0}
    assert ci_local.verdict_bloc(0, "", bilan_partiel, oom_cap_depasse=True) == "FAIL"
