"""Lanceur de confiance EXG-C16 G2 : execute une commande NON FIABLE dans un AppContainer SANS capacite.

Tourne sous LaForgeSbxExec, HORS conteneur, profil Windows charge (spawn_as_sandbox(charger_profil=True)) : sans ce
profil, CreateProcess en conteneur rend l'erreur 2 (job_b31962090f24). Le conteneur coupe DNS, ICMP, TCP sortant et
loopback, et n'ouvre de fichiers que ceux qui l'autorisent (mesures owner 12/12, SPEC EXG-C16).

Le code non fiable ne s'execute JAMAIS hors conteneur : toute impossibilite rend RC_REFUS avec un message nomme,
jamais un repli. Expiration = job object tue tout l'arbre (KILL_ON_JOB_CLOSE).

Usage : forge_lanceur_conteneur.py <dossier_de_travail> <commande_base64_utf8> [delai_s]
"""
from __future__ import annotations

__FORGE_COLOR__ = "Immunitaire/garde"

import base64
import ctypes
import ctypes.wintypes as W
import sys

NOM_CONTENEUR = "NokidoBacCodeNonFiable"
RC_REFUS = 125
RC_EXPIRE = 124
_HR_EXISTE = 0x800700B7
_ATTR_SECURITY_CAPABILITIES = 0x00020009
_EXTENDED_STARTUPINFO_PRESENT = 0x00080000
_ATTR_HANDLE_LIST = 0x00020002  # PROC_THREAD_ATTRIBUTE_HANDLE_LIST (EXG-C19)
_CREATE_SUSPENDED = 0x00000004
_CREATE_NO_WINDOW = 0x08000000
_STARTF_USESTDHANDLES = 0x00000100
_JOB_LIMIT_KILL_ON_CLOSE = 0x00002000
_WAIT_TIMEOUT = 0x00000102


class _SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = [("AppContainerSid", ctypes.c_void_p), ("Capabilities", ctypes.c_void_p),
                ("CapabilityCount", W.DWORD), ("Reserved", W.DWORD)]


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE),
                ("hStdError", W.HANDLE)]


class _STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", _STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("R", "W", "O", "RT", "WT", "OT")]


class _BASIC_LIMIT(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", W.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", W.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD), ("SchedulingClass", W.DWORD)]


class _EXTENDED_LIMIT(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _BASIC_LIMIT), ("IoInfo", _IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def _refus(motif: str) -> int:
    sys.stderr.write(f"CONTENEUR_REFUS : {motif} -- le code n'a PAS ete execute (jamais hors conteneur)\n")
    sys.stderr.flush()
    return RC_REFUS


def decoder(argv: list[str]) -> tuple[str, str, int]:
    """(dossier, commande, delai_s) depuis argv ; ValueError si mal forme."""
    if len(argv) < 3:
        raise ValueError("usage : <dossier_de_travail> <commande_base64_utf8> [delai_s]")
    commande = base64.b64decode(argv[2], validate=True).decode("utf-8")
    if not commande.strip():
        raise ValueError("commande vide")
    delai = int(argv[3]) if len(argv) > 3 else 120
    return argv[1], commande, max(1, delai)


def sid_conteneur():
    """SID du conteneur (profil cree a la premiere fois, derive ensuite). Exige le profil Windows du compte charge."""
    ue = ctypes.WinDLL("userenv", use_last_error=True)
    ue.CreateAppContainerProfile.restype = ctypes.c_long
    ue.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
    psid = ctypes.c_void_p()
    hr = ue.CreateAppContainerProfile(NOM_CONTENEUR, NOM_CONTENEUR, "bac Nokido : code non fiable (EXG-C16)", None, 0,
                                      ctypes.byref(psid)) & 0xFFFFFFFF
    if hr == 0:
        return psid
    if hr != _HR_EXISTE:
        raise OSError(f"CreateAppContainerProfile hr={hr:#x} (0x80070002 = profil Windows du compte non charge)")
    hr = ue.DeriveAppContainerSidFromAppContainerName(NOM_CONTENEUR, ctypes.byref(psid)) & 0xFFFFFFFF
    if hr != 0:
        raise OSError(f"DeriveAppContainerSidFromAppContainerName hr={hr:#x}")
    return psid


class _TRUSTEE_W(ctypes.Structure):
    _fields_ = [("pMultipleTrustee", ctypes.c_void_p), ("MultipleTrusteeOperation", ctypes.c_int),
                ("TrusteeForm", ctypes.c_int), ("TrusteeType", ctypes.c_int), ("ptstrName", ctypes.c_void_p)]


class _EXPLICIT_ACCESS_W(ctypes.Structure):
    _fields_ = [("grfAccessPermissions", W.DWORD), ("grfAccessMode", ctypes.c_int), ("grfInheritance", W.DWORD),
                ("Trustee", _TRUSTEE_W)]


# Droits MINIMAUX pour que user32 s'initialise dans le conteneur (mesure 13/12 : _ctypes, _ssl, _hashlib, winsound
# KO « routine d'initialisation de DLL » ; station Service-0x3-...$ sans ACE du conteneur, job_0145508cccac).
# Station : ENUMDESKTOPS | READATTRIBUTES | ACCESSGLOBALATOMS | ENUMERATE | READ_CONTROL.
# Bureau : READOBJECTS | CREATEWINDOW | CREATEMENU | WRITEOBJECTS | READ_CONTROL -- jamais HOOKCONTROL, JOURNAL*,
# SWITCHDESKTOP. Station et bureau sont ceux du LANCEUR : ephemeres, propres a cette ouverture de session du bac.
DROITS_STATION = 0x0001 | 0x0002 | 0x0020 | 0x0100 | 0x20000
DROITS_BUREAU = 0x0001 | 0x0002 | 0x0004 | 0x0080 | 0x20000


def ouvrir_station_au_conteneur(psid) -> list:
    """Ajoute une ACE (GRANT, sans heritage) au SID du conteneur sur la station et le bureau du lanceur.
    Rend la liste des echecs (vide = tout pose). Un echec ne bloque pas : l'isolation ne depend pas de ces droits,
    seuls les modules qui chargent user32 restent indisponibles."""
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32.GetProcessWindowStation.restype = W.HANDLE
    u32.GetThreadDesktop.restype = W.HANDLE
    u32.GetThreadDesktop.argtypes = [W.DWORD]
    echecs = []
    for nom, h, droits in (("station", u32.GetProcessWindowStation(), DROITS_STATION),
                           ("bureau", u32.GetThreadDesktop(k32.GetCurrentThreadId()), DROITS_BUREAU)):
        if not h:
            echecs.append(f"{nom}: handle nul ({ctypes.get_last_error()})")
            continue
        dacl, sd = ctypes.c_void_p(), ctypes.c_void_p()
        r = adv.GetSecurityInfo(W.HANDLE(h), 7, 4, None, None, ctypes.byref(dacl), None, ctypes.byref(sd))
        if r != 0:
            echecs.append(f"{nom}: GetSecurityInfo {r}")
            continue
        ea = _EXPLICIT_ACCESS_W(droits, 1, 0, _TRUSTEE_W(None, 0, 0, 0, psid))  # GRANT_ACCESS, TRUSTEE_IS_SID
        neuve = ctypes.c_void_p()
        r = adv.SetEntriesInAclW(1, ctypes.byref(ea), dacl, ctypes.byref(neuve))
        if r == 0:
            r = adv.SetSecurityInfo(W.HANDLE(h), 7, 4, None, None, neuve, None)
            k32.LocalFree(neuve)
        k32.LocalFree(sd)
        if r != 0:
            echecs.append(f"{nom}: SetSecurityInfo/SetEntriesInAcl {r}")
    return echecs


def executer(dossier: str, commande: str, delai: int) -> int:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetStdHandle.restype = W.HANDLE
    k32.CreateJobObjectW.restype = W.HANDLE
    try:
        psid = sid_conteneur()
    except OSError as e:
        return _refus(str(e))
    for echec in ouvrir_station_au_conteneur(psid):
        sys.stderr.write(f"CONTENEUR_STATION_NON_OUVERTE {echec} (modules user32 indisponibles)\n")
    capacites = _SECURITY_CAPABILITIES(psid, None, 0, 0)
    si = _STARTUPINFOEXW()
    si.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
    si.StartupInfo.dwFlags = _STARTF_USESTDHANDLES
    transmis = []
    for champ, num in (("hStdInput", -10), ("hStdOutput", -11), ("hStdError", -12)):
        h = k32.GetStdHandle(W.DWORD(num & 0xFFFFFFFF))
        if h:
            k32.SetHandleInformation(W.HANDLE(h), 1, 1)  # HANDLE_FLAG_INHERIT : l'enfant ecrit dans NOS tuyaux
            setattr(si.StartupInfo, champ, h)
            if h not in transmis:
                transmis.append(h)
    # EXG-C19 : l'enfant n'herite QUE de ces handles standard, jamais d'un autre handle heritable du lanceur
    # (mesure job_1425d936ddeb : sans liste, un temoin heritable du parent est present chez l'enfant).
    nb_attr = 2 if transmis else 1
    taille = ctypes.c_size_t()
    k32.InitializeProcThreadAttributeList(None, nb_attr, 0, ctypes.byref(taille))
    liste = (ctypes.c_byte * taille.value)()
    if not k32.InitializeProcThreadAttributeList(liste, nb_attr, 0, ctypes.byref(taille)):
        return _refus(f"InitializeProcThreadAttributeList erreur {ctypes.get_last_error()}")
    if not k32.UpdateProcThreadAttribute(liste, 0, _ATTR_SECURITY_CAPABILITIES, ctypes.byref(capacites),
                                         ctypes.sizeof(capacites), None, None):
        return _refus(f"UpdateProcThreadAttribute erreur {ctypes.get_last_error()}")
    hs = (W.HANDLE * max(1, len(transmis)))(*transmis)
    if transmis and not k32.UpdateProcThreadAttribute(liste, 0, _ATTR_HANDLE_LIST, hs, ctypes.sizeof(hs),
                                                      None, None):
        return _refus(f"UpdateProcThreadAttribute HANDLE_LIST erreur {ctypes.get_last_error()}")
    si.lpAttributeList = ctypes.addressof(liste)
    pi = _PROCESS_INFORMATION()
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return _refus(f"CreateJobObjectW erreur {ctypes.get_last_error()}")
    limite = _EXTENDED_LIMIT()
    limite.BasicLimitInformation.LimitFlags = _JOB_LIMIT_KILL_ON_CLOSE
    k32.SetInformationJobObject(W.HANDLE(job), 9, ctypes.byref(limite), ctypes.sizeof(limite))
    ok = k32.CreateProcessW(None, ctypes.create_unicode_buffer(commande), None, None, True,
                            _EXTENDED_STARTUPINFO_PRESENT | _CREATE_SUSPENDED | _CREATE_NO_WINDOW, None, dossier,
                            ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        return _refus(f"CreateProcess en conteneur erreur {ctypes.get_last_error()} (dossier {dossier!r})")
    if not k32.AssignProcessToJobObject(W.HANDLE(job), pi.hProcess):
        k32.TerminateProcess(pi.hProcess, RC_REFUS)
        return _refus(f"AssignProcessToJobObject erreur {ctypes.get_last_error()}")
    k32.ResumeThread(pi.hThread)
    if k32.WaitForSingleObject(pi.hProcess, W.DWORD(delai * 1000)) == _WAIT_TIMEOUT:
        k32.TerminateJobObject(W.HANDLE(job), RC_EXPIRE)
        sys.stderr.write(f"CONTENEUR_EXPIRE : {delai} s, arbre tue\n")
        return RC_EXPIRE
    code = W.DWORD()
    k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
    for h in (pi.hThread, pi.hProcess, job):
        k32.CloseHandle(W.HANDLE(h) if not isinstance(h, W.HANDLE) else h)
    return int(code.value)


def main(argv: list[str]) -> int:
    if sys.platform != "win32":
        return _refus("Windows seulement")
    try:
        dossier, commande, delai = decoder(argv)
    except (ValueError, UnicodeDecodeError) as e:
        return _refus(f"arguments : {e}")
    return executer(dossier, commande, delai)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
