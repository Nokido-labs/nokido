"""
__FORGE_COLOR__ : cognition / metacognition (organe)

Adaptateur paresseux des juges formels bornes (Lot 2 — soif a couches, owner 30/11).

Pourquoi un module neuf (absence prouvee apres `introspect` + `tools/forge_retrieval_sweep.py juge`) :
- `app/forge_sandbox_exec.py` (Immunitaire) lance des commandes sous compte Windows sandbox ou WASM,
  sans protocole de verdict formel synchrone ;
- `app/forge_job_runner.py` (run_job) gere une file de jobs HTTP asynchrones sur disque ;
- `app/forge_portable_supervisor.py` (`PortableJobBox`) fournit l'isolation memoire OS (reutilisee ici
  quand disponible, avec repli ctypes Win32 Job Object / POSIX RLIMIT_AS).
Aucun organe existant ne portait l'execution synchrone en sous-processus borne (temps + RAM) avec
import paresseux de juges formels (z3, sympy, GF(2), ABC) et verdicts normalises
`TROUVE | IMPOSSIBLE | INCONNU | ILLISIBLE`.

Aucune dependance n'est jamais installee automatiquement : un juge absent rend `ILLISIBLE` et le dit.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_log = logging.getLogger(__name__)

VERDICT_TROUVE = "TROUVE"
VERDICT_IMPOSSIBLE = "IMPOSSIBLE"
VERDICT_INCONNU = "INCONNU"
VERDICT_ILLISIBLE = "ILLISIBLE"

VERDICTS_VALIDES = (
    VERDICT_TROUVE,
    VERDICT_IMPOSSIBLE,
    VERDICT_INCONNU,
    VERDICT_ILLISIBLE,
)

JUGES_SUPPORTES = ("z3", "sympy", "gf2", "abc")

_ALIAS_JUGES: dict[str, str] = {
    "z3": "z3",
    "sympy": "sympy",
    "gf2": "gf2",
    "gf(2)": "gf2",
    "gf_2": "gf2",
    "abc": "abc",
}


def normaliser_nom_juge(nom: Any) -> str:
    """Normalise le nom d'un juge ('GF(2)' -> 'gf2', 'ABC' -> 'abc', etc.)."""
    if not isinstance(nom, str):
        return ""
    cle = nom.strip().lower().replace(" ", "")
    return _ALIAS_JUGES.get(cle, cle)


def _resultat_illisible(
    juge: str,
    motif: str,
    *,
    duree_s: float = 0.0,
    pid: int | None = None,
    timeout_s: float | None = None,
    ram_mb: int | None = None,
) -> dict[str, Any]:
    return {
        "ok": False,
        "verdict": VERDICT_ILLISIBLE,
        "juge": juge,
        "motif": motif,
        "duree_s": round(float(duree_s), 4),
        "pid": pid,
        "processus_tue": False,
        "timeout": False,
        "oom": False,
        "temoin": None,
        "timeout_s": timeout_s,
        "ram_mb": ram_mb,
    }


# --- Containment OS (reutilisation PortableJobBox + repli ctypes Win32 / POSIX rlimit) -----------


class _ConteneurProcessus:
    """Attache un sous-processus a un plafond memoire + kill-on-close quand l'OS le permet."""

    def __init__(self, ram_mb: int) -> None:
        self.ram_mb = int(ram_mb) if ram_mb and ram_mb > 0 else 0
        self._portable_box = None
        self._win_job_handle: int | None = None
        self.ram_enforcee = False

    def attacher(self, pid: int) -> bool:
        if sys.platform != "win32" or self.ram_mb <= 0:
            return False
        # 1. Tenter l'organe existant PortableJobBox (si pywin32 present)
        try:
            from nokido_agent.app.forge_portable_supervisor import PortableJobBox

            box = PortableJobBox(name="soif_juge", mem_mb=self.ram_mb)
            if box.apply(pid):
                self._portable_box = box
                self.ram_enforcee = True
                return True
        except Exception:  # repli ctypes ci-dessous ; la cause reste lisible
            _log.debug("PortableJobBox indisponible pour le juge pid=%s", pid, exc_info=True)
        # 2. Repli stdlib ctypes Win32 Job Object (aucune dependance externe)
        try:
            self._win_job_handle = _attacher_job_win32_ctypes(pid, self.ram_mb * 1024 * 1024)
            self.ram_enforcee = self._win_job_handle is not None
            return self.ram_enforcee
        except Exception:  # ram_enforcee=False est RAPPORTE dans le verdict, la cause journalisee
            _log.debug("Job Object ctypes refuse pour le juge pid=%s", pid, exc_info=True)
            return False

    def tuer_et_fermer(self) -> None:
        if self._portable_box is not None:
            handle = getattr(self._portable_box, "_job_handle", None)
            if handle is not None:
                try:
                    import win32api  # type: ignore
                    import win32job  # type: ignore

                    try:
                        win32job.TerminateJobObject(handle, 1)
                    except Exception:
                        _log.debug("TerminateJobObject (PortableJobBox) refuse", exc_info=True)
                    win32api.CloseHandle(handle)
                except Exception:
                    _log.debug("fermeture du Job Object PortableJobBox refusee", exc_info=True)
                self._portable_box._job_handle = None
            self._portable_box = None
        if self._win_job_handle is not None:
            _fermer_job_win32_ctypes(self._win_job_handle, terminer=True)
            self._win_job_handle = None

    def fermer(self) -> None:
        if self._portable_box is not None:
            handle = getattr(self._portable_box, "_job_handle", None)
            if handle is not None:
                try:
                    import win32api  # type: ignore

                    win32api.CloseHandle(handle)
                except Exception:
                    _log.debug("CloseHandle (PortableJobBox) refuse", exc_info=True)
                self._portable_box._job_handle = None
            self._portable_box = None
        if self._win_job_handle is not None:
            _fermer_job_win32_ctypes(self._win_job_handle, terminer=False)
            self._win_job_handle = None


def _attacher_job_win32_ctypes(
    pid: int,
    mem_bytes: int | None,
    *,
    job_mem_bytes: int | None = None,
    kernel32_dll=None,
) -> int | None:
    """Cree un Job Object Win32 (KILL_ON_JOB_CLOSE + PROCESS_MEMORY et/ou JOB_MEMORY) en ctypes pur.

    `mem_bytes=None` et `job_mem_bytes=None` : KILL_ON_JOB_CLOSE seul (07/12, docling : la vie de l'enfant
    liee a celle du parent, sans plafond par processus -- le garde RSS de l'arbre coupe ET dit son motif).
    `job_mem_bytes` (> 0) arme JOB_OBJECT_LIMIT_JOB_MEMORY (plafond total de l'arbre du job, EXG-13 Lot 1).
    """
    import ctypes
    from ctypes import wintypes as wt

    if mem_bytes is not None and int(mem_bytes) <= 0:
        return None
    if job_mem_bytes is not None and int(job_mem_bytes) <= 0:
        return None

    kernel32 = kernel32_dll if kernel32_dll is not None else ctypes.WinDLL("kernel32", use_last_error=True)

    JOB_OBJECT_EXTENDED_LIMIT_INFO = 9
    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wt.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wt.DWORD),
            ("Affinity", ctypes.c_void_p),
            ("PriorityClass", wt.DWORD),
            ("SchedulingClass", wt.DWORD),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    if kernel32_dll is None:
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wt.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wt.HANDLE
        kernel32.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
        kernel32.SetInformationJobObject.restype = wt.BOOL
        kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        kernel32.OpenProcess.restype = wt.HANDLE
        kernel32.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wt.BOOL
        kernel32.CloseHandle.argtypes = [wt.HANDLE]
        kernel32.CloseHandle.restype = wt.BOOL

    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if mem_bytes is not None:
        info.BasicLimitInformation.LimitFlags |= JOB_OBJECT_LIMIT_PROCESS_MEMORY
        info.ProcessMemoryLimit = int(mem_bytes)
    if job_mem_bytes is not None:
        info.BasicLimitInformation.LimitFlags |= JOB_OBJECT_LIMIT_JOB_MEMORY
        info.JobMemoryLimit = int(job_mem_bytes)
    ok = kernel32.SetInformationJobObject(
        job, JOB_OBJECT_EXTENDED_LIMIT_INFO, ctypes.byref(info), ctypes.sizeof(info)
    )
    if not ok:
        kernel32.CloseHandle(job)
        return None
    hproc = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, int(pid))
    if not hproc:
        kernel32.CloseHandle(job)
        return None
    try:
        if not kernel32.AssignProcessToJobObject(job, hproc):
            kernel32.CloseHandle(job)
            return None
    finally:
        kernel32.CloseHandle(hproc)
    return int(job)


def _job_memoire_depassee_win32_ctypes(handle: int, *, kernel32_dll=None) -> bool:
    """Interroge QueryInformationJobObject pour savoir si le plafond JOB_MEMORY a ete atteint."""
    if not handle:
        return False
    try:
        import ctypes
        from ctypes import wintypes as wt

        kernel32 = kernel32_dll if kernel32_dll is not None else ctypes.WinDLL("kernel32", use_last_error=True)
        JOB_OBJECT_EXTENDED_LIMIT_INFO = 9
        JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wt.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wt.DWORD),
                ("Affinity", ctypes.c_void_p),
                ("PriorityClass", wt.DWORD),
                ("SchedulingClass", wt.DWORD),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        if kernel32_dll is None:
            kernel32.QueryInformationJobObject.argtypes = [
                wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p
            ]
            kernel32.QueryInformationJobObject.restype = wt.BOOL

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        ok = kernel32.QueryInformationJobObject(
            wt.HANDLE(handle),
            JOB_OBJECT_EXTENDED_LIMIT_INFO,
            ctypes.byref(info),
            ctypes.sizeof(info),
            None,
        )
        if not ok:
            return False
        flags = int(info.BasicLimitInformation.LimitFlags or 0)
        limite = int(info.JobMemoryLimit or 0)
        pic = int(info.PeakJobMemoryUsed or 0)
        return bool((flags & JOB_OBJECT_LIMIT_JOB_MEMORY) and limite > 0 and pic >= limite)
    except Exception:
        _log.debug("QueryInformationJobObject ctypes refuse", exc_info=True)
        return False


def _fermer_job_win32_ctypes(handle: int, *, terminer: bool = False) -> None:
    try:
        import ctypes
        from ctypes import wintypes as wt

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if terminer:
            kernel32.TerminateJobObject.argtypes = [wt.HANDLE, wt.UINT]
            kernel32.TerminateJobObject.restype = wt.BOOL
            kernel32.TerminateJobObject(wt.HANDLE(handle), 1)
        kernel32.CloseHandle.argtypes = [wt.HANDLE]
        kernel32.CloseHandle.restype = wt.BOOL
        kernel32.CloseHandle(wt.HANDLE(handle))
    except Exception:
        _log.debug("fermeture du Job Object ctypes refusee", exc_info=True)


# --- Implementation des juges (appelee UNIQUEMENT dans le sous-processus worker) ----------------


def _appliquer_rlimit_posix(ram_mb: int) -> None:
    if sys.platform == "win32" or ram_mb <= 0:
        return
    try:
        import resource

        octets = int(ram_mb) * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (octets, octets))
    except Exception as exc:  # dans le fils : stderr remonte au parent, le plafond non pose n'est pas tu
        print(f"[soif_juges] RLIMIT_AS non pose ({type(exc).__name__}: {exc})", file=sys.stderr)


def _resoudre_gf2(matrice: list[list[int]], cible: list[int]) -> dict[str, Any]:
    """Elimination de Gauss-Jordan exacte sur GF(2) pour A x = b (mod 2)."""
    if not isinstance(matrice, list) or not isinstance(cible, list):
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "gf2 : matrice et cible doivent etre des listes"}
    if len(matrice) != len(cible):
        return {
            "ok": False,
            "verdict": VERDICT_ILLISIBLE,
            "motif": f"gf2 : dimensions incompatibles ({len(matrice)} lignes != {len(cible)} cibles)",
        }
    m = len(matrice)
    if m == 0:
        return {"ok": True, "verdict": VERDICT_TROUVE, "motif": "systeme GF(2) vide trivial", "temoin": []}
    n = len(matrice[0]) if isinstance(matrice[0], list) else -1
    if n < 0 or any(not isinstance(row, list) or len(row) != n for row in matrice):
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "gf2 : lignes de matrice non rectangulaires"}

    # Representation en entiers bitsets (exacte et rapide)
    lignes: list[int] = []
    for row, rhs in zip(matrice, cible):
        bits = 0
        for j, v in enumerate(row):
            if int(v) & 1:
                bits |= 1 << j
        if int(rhs) & 1:
            bits |= 1 << n
        lignes.append(bits)

    pivots: list[tuple[int, int]] = []
    r = 0
    for col in range(n):
        pivot = -1
        mask = 1 << col
        for i in range(r, m):
            if lignes[i] & mask:
                pivot = i
                break
        if pivot == -1:
            continue
        lignes[r], lignes[pivot] = lignes[pivot], lignes[r]
        for i in range(m):
            if i != r and (lignes[i] & mask):
                lignes[i] ^= lignes[r]
        pivots.append((r, col))
        r += 1
        if r == m:
            break

    rhs_mask = 1 << n
    coeffs_mask = rhs_mask - 1
    for i in range(r, m):
        if (lignes[i] & coeffs_mask) == 0 and (lignes[i] & rhs_mask):
            return {
                "ok": True,
                "verdict": VERDICT_IMPOSSIBLE,
                "motif": f"systeme GF(2) inconsistant (ligne reduite {i} : 0 = 1)",
                "temoin": {"ligne_contradiction": i, "rang": len(pivots)},
            }

    sol = [0] * n
    for row_idx, col_idx in pivots:
        sol[col_idx] = 1 if (lignes[row_idx] & rhs_mask) else 0

    return {
        "ok": True,
        "verdict": VERDICT_TROUVE,
        "motif": f"solution GF(2) trouvee (rang {len(pivots)}/{n})",
        "temoin": {"solution": sol, "rang": len(pivots)},
    }


def _executer_juge_gf2(spec: dict[str, Any]) -> dict[str, Any]:
    action = str(spec.get("action") or "resoudre").strip().lower()
    if action == "equiv":
        a = spec.get("matrice_a")
        b = spec.get("matrice_b")
        if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b):
            return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "gf2 equiv : matrice_a et matrice_b requises"}
        for i, (ra, rb) in enumerate(zip(a, b)):
            if not isinstance(ra, list) or not isinstance(rb, list) or len(ra) != len(rb):
                return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "gf2 equiv : dimensions incompatibles"}
            for j, (va, vb) in enumerate(zip(ra, rb)):
                if (int(va) & 1) != (int(vb) & 1):
                    return {
                        "ok": True,
                        "verdict": VERDICT_IMPOSSIBLE,
                        "motif": f"matrices GF(2) distinctes en ({i}, {j})",
                        "temoin": {"ligne": i, "colonne": j},
                    }
        return {"ok": True, "verdict": VERDICT_TROUVE, "motif": "matrices GF(2) identiques mod 2", "temoin": True}
    if action == "rang":
        mat = spec.get("matrice")
        if not isinstance(mat, list):
            return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "gf2 rang : matrice requise"}
        res = _resoudre_gf2(mat, [0] * len(mat))
        if not res.get("ok"):
            return res
        rang = int((res.get("temoin") or {}).get("rang", 0))
        attendu = spec.get("rang_attendu")
        if attendu is not None:
            ok_rang = rang == int(attendu)
            return {
                "ok": True,
                "verdict": VERDICT_TROUVE if ok_rang else VERDICT_IMPOSSIBLE,
                "motif": f"rang GF(2)={rang} (attendu={int(attendu)})",
                "temoin": {"rang": rang},
            }
        return {"ok": True, "verdict": VERDICT_TROUVE, "motif": f"rang GF(2)={rang}", "temoin": {"rang": rang}}
    if action == "resoudre":
        return _resoudre_gf2(spec.get("matrice"), spec.get("cible", spec.get("b")))  # type: ignore[arg-type]
    return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"gf2 : action inconnue {action!r}"}


def _executer_juge_z3(spec: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    try:
        import z3  # type: ignore
    except ImportError as exc:
        return {
            "ok": False,
            "verdict": VERDICT_ILLISIBLE,
            "motif": f"juge absent : module Python 'z3' non installe ({exc})",
        }

    solver = z3.Solver()
    if timeout_s and timeout_s > 0:
        solver.set("timeout", max(1, int(float(timeout_s) * 1000)))

    smt2 = spec.get("smt2")
    if isinstance(smt2, str) and smt2.strip():
        try:
            assertions = z3.parse_smt2_string(smt2)
            solver.add(assertions)
        except Exception as exc:
            return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"z3 smt2 invalide : {exc}"}
    else:
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "z3 : champ 'smt2' requis"}

    res = solver.check()
    if res == z3.sat:
        m = solver.model()
        temoin = {str(d.name()): str(m[d]) for d in m.decls()}
        return {"ok": True, "verdict": VERDICT_TROUVE, "motif": "modele Z3 satisfiable trouve", "temoin": temoin}
    if res == z3.unsat:
        return {"ok": True, "verdict": VERDICT_IMPOSSIBLE, "motif": "contraintes Z3 insatisfiables (UNSAT)", "temoin": None}
    raison = ""
    try:
        raison = str(solver.reason_unknown())
    except Exception:
        raison = "unknown"
    return {"ok": True, "verdict": VERDICT_INCONNU, "motif": f"Z3 inconnu ({raison})", "temoin": None}


def _executer_juge_sympy(spec: dict[str, Any]) -> dict[str, Any]:
    try:
        import sympy  # type: ignore
    except ImportError as exc:
        return {
            "ok": False,
            "verdict": VERDICT_ILLISIBLE,
            "motif": f"juge absent : module Python 'sympy' non installe ({exc})",
        }

    action = str(spec.get("action") or ("equiv" if ("cible" in spec or "attendu" in spec) else "simplify")).strip().lower()
    expr_txt = spec.get("expr")
    if not isinstance(expr_txt, str) or not expr_txt.strip():
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "sympy : champ 'expr' requis"}

    try:
        expr = sympy.sympify(expr_txt)
    except Exception as exc:
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"sympy : expression illisible ({exc})"}

    if action == "equiv":
        cible_txt = spec.get("cible", spec.get("attendu"))
        if not isinstance(cible_txt, str) or not cible_txt.strip():
            return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "sympy equiv : champ 'cible' requis"}
        try:
            cible = sympy.sympify(cible_txt)
            diff = sympy.simplify(expr - cible)
        except Exception as exc:
            return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"sympy equiv erreur : {exc}"}
        if diff == 0:
            return {"ok": True, "verdict": VERDICT_TROUVE, "motif": "equivalence symbolique prouvee", "temoin": "0"}
        return {
            "ok": True,
            "verdict": VERDICT_IMPOSSIBLE,
            "motif": f"expressions non equivalentes (difference={diff})",
            "temoin": str(diff),
        }
    if action == "solve":
        var_name = spec.get("variable")
        sym = sympy.Symbol(str(var_name)) if var_name else None
        sols = sympy.solve(expr, sym) if sym is not None else sympy.solve(expr)
        if sols:
            return {
                "ok": True,
                "verdict": VERDICT_TROUVE,
                "motif": f"{len(sols)} solution(s) symbolique(s)",
                "temoin": [str(s) for s in sols],
            }
        return {"ok": True, "verdict": VERDICT_IMPOSSIBLE, "motif": "aucune solution symbolique", "temoin": []}
    if action == "simplify":
        s = sympy.simplify(expr)
        return {"ok": True, "verdict": VERDICT_TROUVE, "motif": "simplification calculee", "temoin": str(s)}
    return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"sympy : action inconnue {action!r}"}


def _executer_juge_abc(spec: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    binaire = spec.get("binaire")
    if isinstance(binaire, str) and binaire.strip():
        exe = shutil.which(binaire) or (binaire if Path(binaire).is_file() else None)
    else:
        exe = shutil.which("abc") or shutil.which("yosys-abc")
    if not exe:
        return {
            "ok": False,
            "verdict": VERDICT_ILLISIBLE,
            "motif": "juge absent : binaire 'abc' (ou 'yosys-abc') introuvable",
        }
    commandes = spec.get("commandes")
    if not isinstance(commandes, str) or not commandes.strip():
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": "abc : champ 'commandes' requis"}
    try:
        proc = subprocess.run(
            [exe, "-c", commandes],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=max(0.1, float(timeout_s)),
        )
    except subprocess.TimeoutExpired:
        return {"ok": True, "verdict": VERDICT_INCONNU, "motif": f"abc : delai depasse ({timeout_s}s)"}
    except OSError as exc:
        return {"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"abc : lancement impossible ({exc})"}

    sortie = (proc.stdout or "") + "\n" + (proc.stderr or "")
    low = sortie.lower()
    if "networks are not equivalent" in low or "not equivalent" in low:
        return {"ok": True, "verdict": VERDICT_IMPOSSIBLE, "motif": "ABC : reseaux non equivalents", "temoin": sortie[:400]}
    if "networks are equivalent" in low:
        return {"ok": True, "verdict": VERDICT_TROUVE, "motif": "ABC : equivalence prouvee", "temoin": sortie[:400]}
    return {
        "ok": True,
        "verdict": VERDICT_INCONNU,
        "motif": f"ABC : sortie non conclusive (rc={proc.returncode})",
        "temoin": sortie[:400],
    }


def _worker_main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except Exception as exc:
        print(json.dumps({"ok": False, "verdict": VERDICT_ILLISIBLE, "motif": f"charge JSON worker illisible : {exc}"}))
        return 0
    juge = normaliser_nom_juge(payload.get("juge"))
    spec = payload.get("spec") if isinstance(payload.get("spec"), dict) else {}
    timeout_s = float(payload.get("timeout_s") or 10.0)
    ram_mb = int(payload.get("ram_mb") or 0)
    _appliquer_rlimit_posix(ram_mb)

    try:
        if juge == "gf2":
            res = _executer_juge_gf2(spec)
        elif juge == "z3":
            res = _executer_juge_z3(spec, timeout_s)
        elif juge == "sympy":
            res = _executer_juge_sympy(spec)
        elif juge == "abc":
            res = _executer_juge_abc(spec, timeout_s)
        else:
            res = {
                "ok": False,
                "verdict": VERDICT_ILLISIBLE,
                "motif": f"juge absent ou inconnu : {payload.get('juge')!r}",
            }
    except MemoryError:
        res = {
            "ok": True,
            "verdict": VERDICT_INCONNU,
            "motif": f"plafond memoire depasse ({ram_mb} Mo)",
            "oom": True,
        }
    except Exception as exc:  # noqa: BLE001
        res = {
            "ok": False,
            "verdict": VERDICT_ILLISIBLE,
            "motif": f"erreur interne juge {juge!r} : {type(exc).__name__}: {exc}",
        }

    print(json.dumps(res, ensure_ascii=False))
    return 0


# --- Interface publique unique (Lot 2) ----------------------------------------------------------


def verifier_fenetre(
    spec: dict[str, Any],
    timeout_s: float = 10.0,
    ram_mb: int = 512,
    *,
    _worker_argv: list[str] | None = None,
) -> dict[str, Any]:
    """Execute un juge formel (z3, sympy, GF(2), ABC) en SOUS-PROCESSUS borne (temps, RAM).

    - Import paresseux uniquement dans le processus fils (jamais d'installation de dependance).
    - Juge absent ou spec invalide -> `ILLISIBLE` (avec motif explicite).
    - Depassement de temps -> `INCONNU` et processus fils tue (plus Job Object Win32 termine).
    - Verdicts : `TROUVE | IMPOSSIBLE | INCONNU | ILLISIBLE`.
    """
    t0 = time.monotonic()
    if not isinstance(spec, dict):
        return _resultat_illisible("", "spec invalide : dictionnaire attendu", timeout_s=timeout_s, ram_mb=ram_mb)

    juge_brut = spec.get("juge")
    juge = normaliser_nom_juge(juge_brut)
    if not juge:
        return _resultat_illisible("", "champ 'juge' manquant dans spec", timeout_s=timeout_s, ram_mb=ram_mb)
    if juge not in JUGES_SUPPORTES and _worker_argv is None:
        return _resultat_illisible(
            juge,
            f"juge absent : {juge_brut!r} non supporte (supportes : {', '.join(JUGES_SUPPORTES)})",
            timeout_s=timeout_s,
            ram_mb=ram_mb,
        )

    try:
        delai = float(timeout_s)
        plafond_ram = int(ram_mb)
    except (TypeError, ValueError):
        return _resultat_illisible(juge, "timeout_s ou ram_mb invalide", timeout_s=None, ram_mb=None)
    if delai <= 0 or plafond_ram <= 0:
        return _resultat_illisible(juge, "timeout_s et ram_mb doivent etre strictement positifs", timeout_s=delai, ram_mb=plafond_ram)

    argv = list(_worker_argv) if _worker_argv is not None else [sys.executable, str(Path(__file__).resolve()), "--worker"]
    charge = json.dumps({"juge": juge, "spec": spec, "timeout_s": delai, "ram_mb": plafond_ram}, ensure_ascii=False)

    conteneur = _ConteneurProcessus(plafond_ram)
    popen_kw: dict[str, Any] = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if sys.platform != "win32":
        popen_kw["start_new_session"] = True

    try:
        proc = subprocess.Popen(argv, **popen_kw)
    except OSError as exc:
        return _resultat_illisible(
            juge,
            f"lancement sous-processus juge impossible : {exc}",
            duree_s=time.monotonic() - t0,
            timeout_s=delai,
            ram_mb=plafond_ram,
        )

    pid = proc.pid
    conteneur.attacher(pid)

    try:
        stdout, stderr = proc.communicate(input=charge, timeout=delai)
    except subprocess.TimeoutExpired:
        conteneur.tuer_et_fermer()
        try:
            proc.kill()
        except OSError:  # deja mort ou Job Object l'a tue : on constate, on ne se tait pas
            _log.debug("kill du juge pid=%s refuse", pid, exc_info=True)
        try:
            proc.communicate(timeout=2.0)
        except Exception:
            try:
                proc.wait(timeout=2.0)
            except Exception:
                _log.debug("juge pid=%s non reaped apres kill", pid, exc_info=True)
        return {
            "ok": True,
            "verdict": VERDICT_INCONNU,
            "juge": juge,
            "motif": f"delai depasse ({delai}s) : processus fils tue (pid={pid})",
            "duree_s": round(time.monotonic() - t0, 4),
            "pid": pid,
            "processus_tue": True,
            "timeout": True,
            "oom": False,
            "temoin": None,
            "timeout_s": delai,
            "ram_mb": plafond_ram,
            "ram_enforcee": conteneur.ram_enforcee,
        }
    finally:
        conteneur.fermer()

    duree = round(time.monotonic() - t0, 4)
    rc = proc.returncode
    # Si le sous-processus a ete tue par OOM / plafond memoire
    if rc != 0 and not (stdout or "").strip():
        err_low = (stderr or "").lower()
        oom = ("memoryerror" in err_low) or (rc in (-9, 137, -1073741801, 3221225495, -1073741571))
        if oom:
            return {
                "ok": True,
                "verdict": VERDICT_INCONNU,
                "juge": juge,
                "motif": f"plafond memoire depasse ({plafond_ram} Mo, rc={rc})",
                "duree_s": duree,
                "pid": pid,
                "processus_tue": True,
                "timeout": False,
                "oom": True,
                "temoin": None,
                "timeout_s": delai,
                "ram_mb": plafond_ram,
                "ram_enforcee": conteneur.ram_enforcee,
            }
        return _resultat_illisible(
            juge,
            f"sous-processus juge termine en erreur (rc={rc}) : {(stderr or '')[:240]}",
            duree_s=duree,
            pid=pid,
            timeout_s=delai,
            ram_mb=plafond_ram,
        )

    # Extraire la derniere ligne JSON produite par le worker
    lignes = [l.strip() for l in (stdout or "").splitlines() if l.strip()]
    if not lignes:
        return _resultat_illisible(
            juge,
            f"sortie vide du sous-processus juge (rc={rc})",
            duree_s=duree,
            pid=pid,
            timeout_s=delai,
            ram_mb=plafond_ram,
        )
    try:
        rep = json.loads(lignes[-1])
    except ValueError as exc:
        return _resultat_illisible(
            juge,
            f"sortie JSON du juge illisible ({exc})",
            duree_s=duree,
            pid=pid,
            timeout_s=delai,
            ram_mb=plafond_ram,
        )

    verdict = str(rep.get("verdict") or VERDICT_ILLISIBLE).upper()
    if verdict not in VERDICTS_VALIDES:
        verdict = VERDICT_ILLISIBLE
    return {
        "ok": bool(rep.get("ok", verdict != VERDICT_ILLISIBLE)) and verdict != VERDICT_ILLISIBLE,
        "verdict": verdict,
        "juge": juge,
        "motif": str(rep.get("motif") or ""),
        "duree_s": duree,
        "pid": pid,
        "processus_tue": False,
        "timeout": False,
        "oom": bool(rep.get("oom", False)),
        "temoin": rep.get("temoin"),
        "timeout_s": delai,
        "ram_mb": plafond_ram,
        "ram_enforcee": conteneur.ram_enforcee,
    }


if __name__ == "__main__":
    if "--worker" in sys.argv[1:]:
        raise SystemExit(_worker_main())
