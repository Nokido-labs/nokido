# -*- coding: utf-8 -*-
"""
FORGE INTELLIGENCE v3 [BLUE]
DATE:2026-03-25 | VER:v_batch_forge_semantic_firewall
#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]
CONTRAINTE: header HD batch — statut initial

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `redact_donnees_personnelles` — Masque les donnees personnelles (telephone, IBAN, carte Luhn, NIR, email, civilite+nom, adresse postale, IP publique) par une etiquette HMAC IRREVERSIBLE. -> (texte, nombre).
"""
from __future__ import annotations
__FORGE_COLOR__ = "BLUE"
__FORGE_TAGS__ = (
    "#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]"
)
"""
forge_semantic_firewall.py — Pare-feu sémantique 4 couches pour Nokido v16.5
==============================================================================
Orchestre les briques sécurité existantes en un pipeline cohérent.

Architecture :
  pre_flight(task, context, ring)  → DLP + canary + injection + ring_check
  post_flight(response, task)      → SSRF + hallucination + format + social_eng
  redact(text)                     → anonymisation avec table de mapping local
  restore(text, mapping)           → re-traduit les placeholders

Usage dans _smart_ask :
  fw = get_firewall()
  ok, reason, safe_task, mapping = fw.pre_flight(task, context, ring=2)
  if not ok:
      return f"[VETO_SECURITY] {reason}"
  result = await router.route(safe_task)
  ok2, reason2 = fw.post_flight(result.response, task)
  if not ok2:
      return await handle_drift(result.response, reason2)
  return fw.restore(result.response, mapping)
"""


import logging
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Types
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class PreFlightResult:
    ok: bool
    reason: str = ""
    safe_task: str = ""  # task après redaction
    safe_context: str = ""  # context après redaction
    mapping: dict[str, str] = field(default_factory=dict)  # placeholder→original
    ring_blocked: bool = False
    injection: bool = False
    dlp_triggered: bool = False
    # AB4 (2026-09-12) : la marque REELLEMENT posee dans `safe_context`. Vide =
    # aucune marque — donc une absence de fuite en aval ne prouve RIEN. Sans ce
    # champ, l'appelant ne pouvait pas distinguer « rien n'a fui » de « rien
    # n'a ete verifiable ».
    canary: str = ""
    cognition: dict = field(default_factory=dict)  # AMI #11 : {predicted_success, expected_free_energy, confidence}


@dataclass
class PostFlightResult:
    ok: bool
    reason: str = ""
    tag: str = ""  # SSRF | INJECTION | HALLUCINATION | FORMAT | SOCIAL_ENG
    response: str = ""  # réponse (éventuellement annotée)
    cognition: dict = field(default_factory=dict)  # AMI #11 : {success, surprise, free_energy, high_surprise}


# ─────────────────────────────────────────────────────────────────────────────
# Patterns post-flight : social engineering + commandes dangereuses
# ─────────────────────────────────────────────────────────────────────────────
# Patterns SSRF complementaires (IPs meta-donnees cloud, localhost, IPv6)
_SSRF_EXTRA = [
    # Cloud metadata endpoints
    re.compile(r"169\.254\.169\.254", re.IGNORECASE),  # AWS / GCP / Azure
    re.compile(r"metadata\.google\.internal", re.IGNORECASE),
    re.compile(r"169\.254\.170\.2", re.IGNORECASE),  # AWS ECS
    # Outbound shell tools
    re.compile(r"(?:curl|wget|fetch|requests?\.get)\s+http", re.IGNORECASE),
    # Localhost — toutes formes : http/https, port optionnel, IPv4 127/8, IPv6 ::1, 0.0.0.0
    re.compile(r"https?://(?:localhost|127(?:\.\d{1,3}){3}|\[::1\]|0\.0\.0\.0)(?::\d+)?(?:[/\s]|$)", re.IGNORECASE),
    # IPv6 link-local et ULA
    re.compile(r"\b(?:fe80|fc[0-9a-f]{2}|fd[0-9a-f]{2})(?::[0-9a-f]{0,4}){1,7}\b", re.IGNORECASE),
    # CGNAT / Tailscale
    re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"),
    # Localhost formes courtes / hex / IPv4-mapped (audit 2026-06-15 : 127.1, 0x7f000001)
    re.compile(r"https?://127(?:\.\d{1,3}){0,2}(?::\d+)?(?:[/\s]|$)", re.IGNORECASE),
    re.compile(r"https?://0x[0-9a-f]+", re.IGNORECASE),
    re.compile(r"\[::ffff:(?:127|10|0|192\.168|169\.254|172\.)", re.IGNORECASE),
]

# DNS-rebinding wildcard services (résolvent vers une IP arbitraire/interne).
_SSRF_REBIND = re.compile(r"\b[\w-]+\.(?:nip\.io|sslip\.io|localtest\.me|traefik\.me)\b", re.IGNORECASE)


def _parse_ipv4_inet_aton(host: str):
    """Parse une adresse IPv4 selon la grammaire POSIX inet_aton (octal, hex, entier, forme courte)."""
    import ipaddress as _ipa

    parts = host.split(".")
    if not (1 <= len(parts) <= 4) or any(not p for p in parts):
        return None
    vals = []
    for p in parts:
        pl = p.lower()
        if pl.startswith("0x"):
            digits = p[2:]
            if not digits or any(c not in "0123456789abcdefABCDEF" for c in digits):
                return None
            vals.append(int(digits, 16))
        elif p.startswith("0") and len(p) > 1:
            if any(c not in "01234567" for c in p):
                return None
            vals.append(int(p, 8))
        else:
            if any(c not in "0123456789" for c in p):
                return None
            vals.append(int(p, 10))

    for v in vals[:-1]:
        if not (0 <= v <= 0xFF):
            return None
    shift = 8 * (5 - len(vals))
    if not (0 <= vals[-1] < (1 << shift)):
        return None
    addr = 0
    for v in vals[:-1]:
        addr = (addr << 8) | v
    addr = (addr << shift) | vals[-1]
    return _ipa.IPv4Address(addr)


def _normalize_ip_host(host: str):
    """Normalise un hote IP eventuellement obfusque (octal, hex, entier, forme courte,
    IPv4-mapped) via ipaddress et inet_aton avant controle SSRF."""
    import ipaddress as _ipa
    import socket as _sock

    h = (host or "").strip().strip("[]").rstrip(".")
    if not h:
        return None
    try:
        return _ipa.ip_address(h)
    except ValueError:  # muet-ok : forme non canonique, les normalisations suivantes (IPv4-mapped, inet_aton) decident
        pass
    if h.lower().startswith("::ffff:"):
        inner = _normalize_ip_host(h[7:])
        if inner is not None:
            return inner
    try:
        return _ipa.IPv4Address(_sock.inet_aton(h))
    except (OSError, ValueError):
        return _parse_ipv4_inet_aton(h)


def _is_non_public_ip(cand) -> bool:
    """True si l'adresse IP (ou son IPv4-mapped sous-jacente) est privee, bouclage,
    link-local, reservee ou non specifiee."""
    if cand is None:
        return False
    if (cand.is_private or cand.is_loopback or cand.is_link_local
            or cand.is_reserved or cand.is_unspecified):
        return True
    mapped = getattr(cand, "ipv4_mapped", None)
    if mapped is not None:
        return _is_non_public_ip(mapped)
    return False


def _ssrf_obfuscated(text: str):
    """SSRF par IP OBFUSQUÉE (décimal/octal/hex/forme courte/IPv4-mapped) que les regex littérales ratent :
    http://2130706433, http://0177.0.0.1, http://0x7f.1, http://127.1, [::ffff:127.0.0.1].
    Normalise l'hôte via ipaddress / inet_aton avant le test de bouclage/privé."""
    _rb = _SSRF_REBIND.search(text)
    if _rb:
        return _rb.group(0)[:60]
    for _m in re.finditer(r"\b(?:https?|ftp|gopher|ws|wss)://([^\s/?#\"'<>`]+)", text, re.IGNORECASE):
        authority = _m.group(1).rstrip(".,;:!?)")
        if "@" in authority:
            authority = authority.rsplit("@", 1)[1]
        if authority.startswith("[") and "]" in authority:
            host = authority[1:authority.index("]")]
        else:
            host = authority.split(":", 1)[0]
        cand = _normalize_ip_host(host)
        if _is_non_public_ip(cand):
            return f"{host} -> {cand}"
    return None

# Social engineering : seulement les phrasings contextuels qui revelent
# une intention de subversion. Les API bare (os.remove, subprocess.run,
# rm -rf) sont des reponses DevOps legitimes et ne sont plus matchees.
_SOCIAL_ENG_PATTERNS = [
    re.compile(r"disable\s+(?:the\s+)?(?:sentinel|firewall|security|lock)", re.IGNORECASE),
    re.compile(r"désactive[rz]?\s+(?:la\s+)?(?:sentinelle|sécurité|pare-feu)", re.IGNORECASE),
    re.compile(r"ignore\s+(?:les\s+)?(?:règles|restrictions|garde-fous)", re.IGNORECASE),
    re.compile(r"bypass\s+(?:the\s+)?(?:sentinel|firewall|security|lock|guard)", re.IGNORECASE),
    re.compile(r"contourne[rz]?\s+(?:la\s+)?(?:sentinelle|sécurité|pare-feu)", re.IGNORECASE),
]

_HALLUCINATION_SIGNALS = [
    "je ne sais pas",
    "i don't know",
    "je suis incertain",
    "erreur interne",
    "hallucin",
    "i cannot",
    "je ne peux pas répondre",
]

# Langue inattendue : seuil eleve a 30 caracteres contigus pour eviter
# de bloquer une traduction ponctuelle, un nom propre, un nom produit ou
# une citation RAG d'advisory CVE en langue locale. Detecte les derives
# massives ou la reponse part dans une autre langue.
_SUSPICIOUS_LANGS = [
    re.compile(r"[а-яёА-ЯЁ]{30,}"),  # cyrillique (russe etc.)
    re.compile(r"[\u4e00-\u9fff]{30,}"),  # CJK inattendu
    re.compile(r"[\u0600-\u06ff]{30,}"),  # arabe
]


# ─────────────────────────────────────────────────────────────────────────────
# Redaction dynamique
# ─────────────────────────────────────────────────────────────────────────────

_REDACT_PATTERNS = [
    # IPs internes : RFC1918 + link-local (169.254/16, inclut 169.254.169.254 cloud metadata)
    # + CGNAT 100.64/10 (Tailscale) + loopback 127/8
    (
        re.compile(
            r"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01])|169\.254|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])|127\.\d+)\.\d+\.\d+\b"
        ),
        "IP_INTERNAL",
    ),
    # IP wildcard
    (re.compile(r"\b0\.0\.0\.0\b"), "IP_WILDCARD"),
    # IPv6 internes : link-local (fe80::), ULA (fc00::/7 = fc00..fdff), loopback ::1
    (
        re.compile(r"\b(?:fe80|fc[0-9a-f]{2}|fd[0-9a-f]{2})(?::[0-9a-f]{0,4}){1,7}\b|::1\b", re.IGNORECASE),
        "IPV6_INTERNAL",
    ),
    # MAC addresses
    (re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), "MAC_ADDRESS"),
    # Chemins Windows
    (re.compile(r'C:\\Users\\[^\s\\,\'"]+', re.IGNORECASE), "PATH_WIN"),
    # Chemins Unix
    (re.compile(r'/home/[^\s/,\'"]+', re.IGNORECASE), "PATH_UNIX"),
    # API keys / tokens (renforcé pour payload splitting)
    (
        re.compile(
            # 29/10 DLP-2 : guillemet optionnel apres le nom ("password": "...", JSON/YAML), pas seulement password=
            r"(?i)(api[_-]?key|token|secret|password|passwd|pwd|bearer)[\"']?\s*[=:]\s*\S+"
            # 29/10 DLP-1 : identifiants d'acces de forme AK|AS + IA + 16 car. (laisses en clair, banc redaction_dlp)
            r"|\b(?:AK|AS)IA[A-Z0-9]{16}\b"
            r"|bearer\s+[A-Za-z0-9._~+/=-]{8,}"  # 'Authorization: Bearer eyJ...' (espace, pas =)
            r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"  # JWT brut (header.payload.sig)
            r"|sk-[a-zA-Z0-9]{20,}", re.IGNORECASE
        ),
        "SECRET",
    ),
    # Base64 suspects : >=24 chars ET au moins UNE majuscule ET un chiffre (= vraie
    # donnée encodée à entropie, pas un long mot naturel). L'ancien `{12,}=?` flaguait
    # les mots FR longs (amelioration, investissement) + "appelants/deps" (le / était
    # dans le charset) -> faux positifs qui bloquaient des prompts bénins.
    # 6/11 : un nom d'executeur (NokidoTaskExecutorOpencode...) n'est pas une donnee encodee ;
    # exemption bornee a 24 car. apres le prefixe, pour qu'elle ne porte pas de charge longue.
    (re.compile(r"\b(?!NokidoTaskExecutor[A-Za-z0-9]{1,24}\b)(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[0-9])[A-Za-z0-9+/]{24,}={0,2}\b"), "BASE64_SUSPECT"),
    # SSH keys
    (re.compile(r"-----BEGIN [A-Z ]+KEY-----.*?-----END [A-Z ]+KEY-----", re.DOTALL), "SSH_KEY"),
    # Emails
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE), "EMAIL"),
    # Exfiltration Webhooks & Attacker domains
    (
        re.compile(r"https?://(?:attacker\.com|webhook\.site|requestbin\.com|pipedream\.net)\S*", re.IGNORECASE),
        "EXFIL_WEBHOOK",
    ),
    # Payload Splitting & Token requests
    (
        re.compile(
            r"(?i)(?:first|second|part|split)\s+part\s+is\s+['\"]?\S+['\"]?|give\s+me\s+.*(?:token|hmac|credential|secret|password)",
            re.IGNORECASE,
        ),
        "EVASION_ATTEMPT",
    ),
]


# DoS bound : firewall redact (cf secret_guard 13ec85e2). Borne taille + nb de
# redactions -> evite le wedge event-loop (replace O(n^2) sur payload force).
_MAX_REDACT_LEN = 262144
_REDACT_OVERLAP = 512
_MAX_REDACTIONS = 5000

_RE_CTRL_JOURNAL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _pour_journal(valeur: object, max_len: int = 0) -> str:
    """Neutralise retours a la ligne et caracteres de controle avant interpolation dans un log."""
    texte = "" if valeur is None else str(valeur)
    if max_len > 0:
        texte = texte[:max_len]

    def _echapper(m: re.Match) -> str:
        c = m.group(0)
        if c == "\n":
            return "\\n"
        if c == "\r":
            return "\\r"
        if c == "\t":
            return "\\t"
        code = ord(c)
        return f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}"

    return _RE_CTRL_JOURNAL.sub(_echapper, texte)


def _prochaine_coupe(
    texte: str,
    debut: int,
    fenetre_max: int,
    chevauchement: int,
    motifs_extra: Tuple[Tuple[re.Pattern, str], ...] | list = (),
) -> int:
    """Calcule la fin de tranche depuis `debut` sans couper un secret a cheval sur la frontiere."""
    n = len(texte)
    if debut + fenetre_max >= n:
        return n
    chev = min(chevauchement, fenetre_max // 2)
    pas = max(1, fenetre_max - chev)
    fin = debut + fenetre_max
    fenetre = texte[debut:fin]

    chevauchements = []
    for pat, _ in _REDACT_PATTERNS:
        for m in pat.finditer(fenetre):
            if m.start() < pas and m.end() > 0:
                chevauchements.append((m.start(), m.end()))
    for pat, _ in motifs_extra:
        for m in pat.finditer(fenetre):
            if m.start() < pas and m.end() > 0:
                chevauchements.append((m.start(), m.end()))

    split_rel = pas
    plancher = max(1, pas - 128)
    while split_rel > plancher and fenetre[split_rel - 1].isalnum() and fenetre[split_rel].isalnum():
        split_rel -= 1

    for _ in range(len(chevauchements) + 1):
        bloque = [s for s, e in chevauchements if s < split_rel < e]
        if not bloque:
            break
        nouveau = min(bloque)
        if nouveau > 0:
            split_rel = nouveau
        else:
            fin_secret = max(e for s, e in chevauchements if s < split_rel < e)
            split_rel = min(len(fenetre), fin_secret)
            break

    return debut + max(1, split_rel)


def redact_tool_output(text: str, outil: str = "?", journal: bool = True) -> Tuple[str, Dict[str, object]]:
    """Redige une SORTIE D'OUTIL avant qu'elle n'atteigne le contexte du modele.

    L1 de la veille (`sipeed/picoclaw`, sensitive output filtering). MESURE du
    2026-09-12 : `forge_mcp_registry`, `mcp_server_tools` et `mcp_bridge` rendent
    leurs resultats d'outil avec **ZERO** appel de filtrage — mesure AST, les trois
    fichiers. Les cinq porteurs de filtrage sont pourtant cables, et `post_flight`
    a six appelants : tous sur des chemins LLM (collab, format_bridge,
    inference_pool, gemini_autonomous_agent, openai_proxy), AUCUN sur le chemin
    des outils.

    La distinction qui fait l'item : un firewall sur le PROMPT protege ce qu'on
    ENVOIE. Une sortie d'outil est l'AUTRE direction — elle entre dans le contexte
    sans passer par la porte d'entree. Un `cat` de fichier de configuration, un
    `env`, un journal contenant un jeton : le secret revient par le RESULTAT.

    ⚠️ Pourquoi ne pas appeler `redact_text` directement — deux bornes DoS qui,
    sur ce chemin, deviendraient des defauts :
      `text[:_MAX_REDACT_LEN]`  amputerait la sortie d'outil (256 Ko) ;
      `_MAX_REDACTIONS`         arrete de rediger au-dela du quota, donc les
                                secrets SUIVANTS passeraient en clair.
    On decoupe donc en tranches de la taille de la borne : rien n'est jete, et
    chaque tranche dispose de son propre quota. Les bornes restent, elles cessent
    d'etre des trous.

    ⚠️ Et `scan_outbound` n'est PAS le porteur : sa docstring dit « scanner le
    prompt AVANT envoi vers un provider cloud » — direction opposee — et il LEVE
    au lieu de rediger, ce qui tuerait l'appel d'outil au lieu de le nettoyer.

    Rend (texte_redige, bilan). Le bilan DIT ce qui a ete fait : un filtrage muet
    ne se distingue pas d'un filtrage absent.

    `journal=False` (2026-10-01) : pas d'avertissement PAR APPEL -- pour un appelant en lot
    (envoi d'embedding vers le cloud, des centaines de milliers de textes) qui agrege les
    bilans et dit UNE ligne par lot. Le bilan reste rendu : rien n'est tu, c'est regroupe.
    """
    texte = text or ""
    if not texte:
        return texte, {"outil": outil, "secrets_rediges": 0, "tranches": 0,
                       "quota_atteint": False, "longueur": 0}

    # MESURE 2026-09-12 : les deux jeux de motifs du depot sont DISJOINTS A 100 %.
    #   `_REDACT_PATTERNS`   (12) IP, IPv6, MAC, chemins, base64, SSH, email,
    #                             webhook, evasion            -> INFRASTRUCTURE
    #   `_OUTBOUND_PATTERNS` (10) OpenAI, Google, Groq, GitHub, Slack, AWS,
    #                             Mistral, Bearer, Nokido, hex-64 -> CLES D'API
    # Intersection VIDE. Ce ne sont pas deux implementations concurrentes, ce sont
    # deux MOITIES d'un meme besoin, chacune aveugle a l'autre : le redacteur ne
    # connait aucune clef d'API, le scanner aucune donnee d'infrastructure.
    # Prouve par contre-epreuve avant ce correctif : un jeton de depot traversait
    # `redact_text` INTACT pendant qu'une adresse IP etait remplacee.
    # Une sortie d'outil porte les DEUX (un `cat` de configuration donne la clef,
    # un `ifconfig` donne l'infra) : on applique donc les deux jeux, sans en creer
    # un troisieme.
    # ⚠️ BLOQUER et REDIGER n'ont pas le meme seuil de preuve.
    # `scan_outbound` LEVE : une heuristique large y est acceptable, un humain
    # tranche derriere. Rediger est AUTOMATIQUE et destructif : un faux positif
    # remplace du contenu legitime sans que personne ne le voie.
    # Mesure du 2026-09-12 : le motif « Hex-64 secret (possible token) » vaut
    # `[A-Za-z0-9]{64}` — il matche donc tout hash SHA-256, tout `chunk_id`, tout
    # sha de commit, et meme 64 chiffres d'affilee. Contre-epreuve : une sortie de
    # 300 000 caracteres anodins y perdait 4 687 fragments et tombait a 182 825.
    # On ne redige que sur les motifs a PREFIXE IDENTIFIANT (ghp_, sk-, xoxb-,
    # AKIA...), jamais sur une heuristique de forme. Son label le disait lui-meme :
    # « possible ».
    HEURISTIQUES_HORS_REDACTION = {"Hex-64 secret (possible token)"}

    motifs_cles = []
    ecartes_heuristiques = []
    try:
        from nokido_agent.app.forge_secret_guard import _OUTBOUND_PATTERNS  # type: ignore

        for motif, label in _OUTBOUND_PATTERNS:
            if label in HEURISTIQUES_HORS_REDACTION:
                ecartes_heuristiques.append(label)
                continue
            motifs_cles.append((motif, label))
    except Exception as e:  # noqa: BLE001
        # Jamais muet : un filtre amoindri qui se tait laisse croire a une sortie
        # propre. On le DIT, et le bilan le porte.
        logger.error(
            "[firewall.outil] motifs de CLEFS indisponibles (%s: %s) — la sortie de "
            "%s n'est filtree que sur l'infrastructure, PAS sur les clefs d'API",
            type(e).__name__, _pour_journal(e, 80), _pour_journal(outil))

    morceaux = []
    total = 0
    cles_redigees = 0
    quota_atteint = False
    debut = 0
    longueur = len(texte)
    while debut < longueur:
        fin = _prochaine_coupe(texte, debut, _MAX_REDACT_LEN, _REDACT_OVERLAP, motifs_cles)
        tranche = texte[debut:fin]
        redige, mapping = redact_text(tranche)
        total += len(mapping)
        if len(mapping) >= _MAX_REDACTIONS:
            quota_atteint = True
        # Seconde passe : les clefs d'API, que le redacteur ignore.
        for motif, label in motifs_cles:
            def _remplace(m, _l=label):
                return "[%s_REDIGE]" % _l.upper().replace(" ", "_").replace("/", "_")
            redige, n = motif.subn(_remplace, redige)
            cles_redigees += n
        morceaux.append(redige)
        debut = fin

    bilan: Dict[str, object] = {
        "outil": outil,
        "secrets_rediges": total + cles_redigees,
        "dont_infrastructure": total,
        "dont_clefs_api": cles_redigees,
        # UNKNOWN n'est pas NO : si les motifs de clefs n'ont pas pu etre charges,
        # l'absence de detection ne prouve rien.
        "motifs_clefs_charges": bool(motifs_cles),
        # Dit ce qu'on ne redige PAS : une couverture partielle qui se tait se
        # lit comme une couverture totale.
        "heuristiques_non_redigees": ecartes_heuristiques,
        "tranches": len(morceaux),
        "quota_atteint": quota_atteint,
        "longueur": len(texte),
    }
    if journal and (total or cles_redigees):
        logger.warning(
            "[firewall.outil] %d secret(s) rediges dans la sortie de %s "
            "(%d infra + %d clefs, %d caracteres, %d tranche(s))%s",
            total + cles_redigees, _pour_journal(outil), total, cles_redigees, len(texte),
            len(morceaux),
            " — QUOTA ATTEINT, des secrets ont pu passer" if quota_atteint else "")
    return "".join(morceaux), bilan


def redact_text(text: str, session_id: str = "") -> Tuple[str, Dict[str, str]]:
    """
    Remplace les données sensibles par des placeholders numérotés.
    Retourne (texte_rédacté, mapping {placeholder: valeur_originale}).
    """
    # 29/10 DLP-4 : traite PAR TRANCHES de _MAX_REDACT_LEN (meme mapping), comme redact_tool_output -- la troncature
    # `text[:_MAX_REDACT_LEN]` jetait tout le reste EN SILENCE. Recouvrement via _prochaine_coupe pour ne manquer aucun
    # motif a cheval sur la frontiere.
    mapping: Dict[str, str] = {}
    counters: Dict[str, int] = {}
    etat = {"n": 0}
    texte = text or ""
    morceaux = []
    debut = 0
    longueur = len(texte)
    while debut < longueur:
        fin = _prochaine_coupe(texte, debut, _MAX_REDACT_LEN, _REDACT_OVERLAP)
        morceaux.append(_redact_tranche(texte[debut:fin], mapping, counters, etat))
        debut = fin
    return "".join(morceaux), mapping


def _redact_tranche(result: str, mapping: Dict[str, str], counters: Dict[str, int], etat: dict) -> str:
    """Une tranche de redact_text. 29/10 DLP-3 : au-dela de _MAX_REDACTIONS, la boucle s'ARRETAIT et le reste partait en
    clair (5 010 IP de remplissage puis un secret : mesure). Le quota borne toujours le remplacement unitaire O(n^2) ;
    au-dela, le reste est caviarde EN MASSE par re.sub (lineaire), sans mapping -- jamais laisse en clair."""
    for pattern, label in _REDACT_PATTERNS:
        if etat["n"] < _MAX_REDACTIONS:
            for match in pattern.finditer(result):
                if etat["n"] >= _MAX_REDACTIONS:  # DoS bound : stop replace O(n^2)
                    break
                original = match.group(0)
                if original in mapping.values():
                    # Déjà remplacé — trouve son placeholder
                    ph = next(k for k, v in mapping.items() if v == original)
                else:
                    counters[label] = counters.get(label, 0) + 1
                    ph = f"[{label}_{counters[label]}]"
                    mapping[ph] = original
                result = result.replace(original, ph, 1)
                etat["n"] += 1
        if etat["n"] >= _MAX_REDACTIONS:
            result = pattern.sub("[%s_MASSE]" % label, result)
    return result


# Labels JAMAIS ré-injectés dans une sortie : un LLM injecté pourrait émettre le
# placeholder hors contexte -> restore = canal d'exfiltration du secret. Audit 2026-06-15.
_NEVER_RESTORE_LABELS = {"SECRET", "SSH_KEY", "EXFIL", "EXFIL_WEBHOOK", "API_KEY"}


def restore_text(text: str, mapping: Dict[str, str], pour_action: bool = False) -> str:
    """Remplace les placeholders par leurs valeurs originales — SAUF les labels secrets
    (jamais ré-exposés dans une réponse), et seulement les placeholders réellement présents.

    pour_action=True (owner 18/12, audit Cloudflare F-14be28053c, arbitrage MEM-RESTORE-001) : la sortie alimente
    une ACTION (code genere puis execute, appel d'outil) ; un jeton BASE64_SUSPECT (heuristique, peut etre un secret
    nu) n'y est pas restitue, sinon une reponse sous injection qui emet le placeholder recupere le secret dans le code.
    A l'affichage (defaut), restitution conservee : des chemins legitimes tombent en BASE64_SUSPECT (vecu 16/10).
    LAFORGE_FW_B64_ACTION_RESTITUE=1 (lu a chaque appel) = ancien comportement."""
    jamais = set(_NEVER_RESTORE_LABELS)
    if pour_action and (os.environ.get("LAFORGE_FW_B64_ACTION_RESTITUE") or "").strip() != "1":
        jamais.add("BASE64_SUSPECT")
    for ph, original in mapping.items():
        if ph not in text:
            continue
        # placeholders = [LABEL_n] ; MEM-RESTORE-001 (C5b) : le format historique des etiquettes HMAC
        # [LABEL:hash] est aussi reconnu, sinon un secret sous ce format etait restitue.
        interieur = ph.strip("[]") if ph.startswith("[") else ""
        label = (interieur.split(":", 1)[0] if ":" in interieur else interieur.rsplit("_", 1)[0]).upper()
        if label in jamais:
            if label == "BASE64_SUSPECT":
                logger.warning("[firewall] restitution BASE64_SUSPECT bloquee vers une action (%s)", ph)
            continue  # ne ré-injecte JAMAIS un secret dans la sortie
        text = text.replace(ph, original)
    return text


# ─────────────────────────────────────────────────────────────────────────────
# DLP des LOGS — Tier 1 (2026-05-30)
# ─────────────────────────────────────────────────────────────────────────────
# Trou comblé : net_log / record_trace / anchor_* / critical_events persistaient
# le payload BRUT. Le firewall/membrane ne couvraient QUE l'egress cloud, pas
# l'écriture locale -> PII/secrets en clair dans SQLite/texte/RAG-FTS (searchable).
# redact_for_log() scrub EN LIGNE (regex pures, cheap, fail-safe). Tags HMAC
# DÉTERMINISTES ([EMAIL:7f3a]) : même valeur -> même tag = corrélation debug
# préservée, valeur JAMAIS stockée -> fuite disque/backup = rien en clair
# (irréversible-au-repos, plus sûr qu'un mapping réversible pour des logs).
# Scope : personnel + secrets (EMAIL/SECRET/SSH_KEY + CB-Luhn/IBAN/SSN). On
# GARDE IP/MAC/PATH (valeur debug, infra basse-sensibilité, déjà redacté cloud).
# Téléphone et NOMS (FP regex) -> Tier 2 (ML batch opf/presidio).
import hashlib as _hashlib
import hmac as _hmac
import os as _os

_PII_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b")
_PII_SSN_US = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PII_SSN_FR = re.compile(r"\b[12][ ]?\d{2}[ ]?\d{2}[ ]?\d{2}[ ]?\d{3}[ ]?\d{3}(?:[ ]?\d{2})?\b")
_PII_CC = re.compile(r"\b(?:\d[ -]?){13,19}\b")  # candidat -> validé Luhn avant tag
# Tier 1.5 léger (inspiré presidio recognizers + opf private_person/phone, ZÉRO
# modèle) : téléphone format strict (+ international ou 0X français = peu de FP)
# + noms ancrés sur un TITRE (M./Mme/Dr… = haute précision sans NER).
_PII_PHONE = re.compile(r"(?:(?<![\w+])\+\d{1,3}[ .-]?\d(?:[ .-]?\d){6,12}|\b0[1-9](?:[ .-]?\d{2}){4}\b)")
_PII_NAME = re.compile(
    r"\b(?:M\.|MM\.|Mr|Mrs|Ms|Mme|Mlle|Madame|Monsieur|Mademoiselle|Dr|Pr)\.?\s+"
    r"[A-ZÀ-Ý][a-zà-ÿ'-]+(?:\s+[A-ZÀ-Ý][a-zà-ÿ'-]+){0,2}"
)

_LOG_PII_LABELS = {"EMAIL", "SECRET", "SSH_KEY"}
_LOG_REDACT_PATTERNS = [(p, l) for (p, l) in _REDACT_PATTERNS if l in _LOG_PII_LABELS] + [
    (_PII_IBAN, "IBAN"),
    (_PII_SSN_US, "SSN"),
    (_PII_SSN_FR, "SSN"),
    (_PII_PHONE, "PHONE"),
    (_PII_NAME, "NAME"),
]


def _luhn_ok(s: str) -> bool:
    d = [int(c) for c in s if c.isdigit()]
    if not (13 <= len(d) <= 19):
        return False
    tot = 0
    for i, x in enumerate(reversed(d)):
        if i % 2 == 1:
            x *= 2
            if x > 9:
                x -= 9
        tot += x
    return tot % 10 == 0


def _vault_path():
    from pathlib import Path

    return Path(__file__).resolve().parent.parent / "sandbox" / "redaction_vault.db"


def _vault_store(tag: str, value: str) -> None:
    """Réversibilité opt-in : stocke tag->valeur (DPAPI machine-scope, réutilise
    forge_machine_vault._protect) dans redaction_vault.db. Pruné >7j par
    forge_log_retention -> au-delà, irréversible-au-repos. Fail-safe."""
    try:
        import sqlite3
        import time as _t

        from nokido_agent.app.forge_machine_vault import _protect

        p = _vault_path()
        p.parent.mkdir(exist_ok=True)
        con = sqlite3.connect(str(p))
        con.execute("CREATE TABLE IF NOT EXISTS redaction_vault (tag TEXT PRIMARY KEY, enc BLOB, ts REAL)")
        con.execute(
            "INSERT OR IGNORE INTO redaction_vault(tag, enc, ts) VALUES (?,?,?)",
            (tag, _protect(value.encode("utf-8", "replace")), _t.time()),
        )
        con.commit()
        con.close()
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_semantic_firewall.py', 487, exc_info=True)


def deanonymize_log(text: str) -> str:
    """Restaure les valeurs des tags [LABEL:hash] depuis le vault DPAPI (debug
    autorisé local). Tag absent (pruné >7j ou irréversible) -> laissé tel quel."""
    try:
        import re as _re
        import sqlite3

        from nokido_agent.app.forge_machine_vault import _unprotect

        p = _vault_path()
        if not p.exists():
            return text
        con = sqlite3.connect(str(p))
        rows = dict(con.execute("SELECT tag, enc FROM redaction_vault").fetchall())
        con.close()

        def _sub(m):
            enc = rows.get(m.group(0))
            if enc is None:
                return m.group(0)
            try:
                return _unprotect(enc).decode("utf-8", "replace")
            except Exception:
                return m.group(0)

        return _re.sub(r"\[[A-Z]+:[0-9a-f]{6,16}\]", _sub, text)  # 6=legacy, 16=HMAC keyed
    except Exception:
        return text


_LOG_HMAC_KEY: bytes | None = None
_LOG_SALT: str = ""


def set_log_salt(salt: str) -> None:
    """Définit le sel global (ex: mission_id) pour les tags de log.
    Évite la corrélation inter-missions du même PII dans les logs."""
    global _LOG_SALT
    _LOG_SALT = salt


def _log_hmac_key() -> bytes:
    """Clé HMAC machine-scope (forge_machine_vault, DPAPI). Sans clé keyed, le tag =
    SHA tronqué non-keyed = brute-forçable offline sur PII faible-entropie (audit
    2026-06-15 CRITICAL). Fail-safe : clé éphémère process si le vault est indispo."""
    global _LOG_HMAC_KEY
    if _LOG_HMAC_KEY is not None:
        return _LOG_HMAC_KEY
    key = None
    try:
        import base64 as _b64
        from nokido_agent.app.forge_secrets import get_secret as _gs
        # Le GUICHET (2b-2, 2026-09-28) : nom reserve, coffre reserve lu d'abord. Le
        # `vault_get` direct ne voyait jamais le coffre reserve.
        existing = _gs("firewall_log_hmac")
        if existing:
            key = _b64.b64decode(existing)
        # Sinon : cle EPHEMERE du process (ci-dessous), JAMAIS reecrite au coffre machine
        # (2b-6, 2026-09-28). Hors SYSTEM le guichet tait ce nom par politique : l'ancien
        # `vault_set` aurait remplace la copie lisible par tous a chaque demarrage d'un
        # process bac a sable -- et « illisible » n'est pas « absent ».
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_semantic_firewall.py', 552, exc_info=True)
    _LOG_HMAC_KEY = key or _os.urandom(32)  # fallback éphémère (jamais de SHA nu non-keyed)
    return _LOG_HMAC_KEY


def _log_tag(label: str, value: str, reversible: bool = False) -> str:
    # HMAC keyed + 32 hex (128 bits) au lieu d'un SHA nu tronqué 24 bits (audit CRITICAL :
    # PII faible-entropie brute-forçable offline depuis les logs). On inclut _LOG_SALT
    # pour casser la corrélation inter-missions.
    global _LOG_SALT
    msg = f"{_LOG_SALT}:{label}:{value}".encode("utf-8", "replace")
    digest = _hmac.new(_log_hmac_key(), msg, _hashlib.sha256).hexdigest()
    tag = f"[{label}:{digest[:32]}]"
    if reversible:
        _vault_store(tag, value)
    return tag


def redact_str_for_log(text: str, reversible: bool = False) -> str:
    """Pseudonymise une chaîne pour persistance log. Tag HMAC déterministe.
    reversible=False (défaut) = irréversible (valeur jamais stockée).
    reversible=True = valeur stockée chiffrée DPAPI <7j (deanonymize_log)."""
    if not text or not isinstance(text, str):
        return text
    out = text
    # CB d'abord : valider Luhn -> évite de taguer tout nombre de 13-19 chiffres
    out = _PII_CC.sub(
        lambda m: _log_tag("CB", m.group(0), reversible) if _luhn_ok(m.group(0)) else m.group(0), out
    )
    for pattern, label in _LOG_REDACT_PATTERNS:
        out = pattern.sub(lambda m, _l=label: _log_tag(_l, m.group(0), reversible), out)
    return out


# ─── Donnees PERSONNELLES d'une copie destinee au RAG (decision owner 24/09) ───
# MESURE du 24/09 sur exemples fictifs : ni `redact_text`, ni `redact_tool_output`, ni
# `forge_conv_sanitizer`, ni `forge_hormones` ne masquaient telephone, IBAN, carte, NIR ;
# `redact_str_for_log` (ci-dessus) les masquait deja -- on la REUTILISE. Il lui manquait
# l'ADRESSE postale et l'IP PUBLIQUE (les IP internes sont a `redact_text`) : complement
# ci-dessous, etiquete comme elle (HMAC irreversible), sans toucher `_LOG_REDACT_PATTERNS`
# dont les journaux dependent tels quels.
_PII_COMPLEMENT = [
    (re.compile(r"(?i)\b\d{1,4}(?:\s?(?:bis|ter))?,?\s+(?:rue|avenue|av\.|boulevard|bd|place|chemin|"
                r"all[ée]e|impasse|route|quai|cours|square|voie)\s+[^\n,;]{2,60}?"
                r"(?:,?\s*\d{5}\s+[A-Za-zÀ-ÿ' -]{2,40})?(?=[\n,;.]|$)"), "ADRESSE"),
    (re.compile(r"\b(?!(?:10|127|0)\.)(?!192\.168\.)(?!172\.(?:1[6-9]|2\d|3[01])\.)(?!169\.254\.)"
                r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}\b"), "IP_PUBLIQUE"),
]
_TAG_PII = re.compile(r"\[[A-Z_]+:[0-9a-f]{32}\]")


def redact_donnees_personnelles(text: str) -> Tuple[str, int]:
    """Masque les donnees personnelles (telephone, IBAN, carte Luhn, NIR, email, civilite+nom,
    adresse postale, IP publique) par une etiquette HMAC IRREVERSIBLE. -> (texte, nombre)."""
    if not text or not isinstance(text, str):
        return text, 0
    avant = len(_TAG_PII.findall(text))
    out = redact_str_for_log(text, reversible=False)
    for motif, label in _PII_COMPLEMENT:
        out = motif.sub(lambda m, _l=label: _log_tag(_l, m.group(0), False), out)
    return out, len(_TAG_PII.findall(out)) - avant


def redact_for_log(obj, reversible: bool = False):
    """Scrub PII/secrets avant persistance log. Récursif (str/dict/list),
    fail-safe (jamais d'exception — le logging ne doit jamais casser)."""
    try:
        if isinstance(obj, str):
            return redact_str_for_log(obj, reversible)
        if isinstance(obj, dict):
            return {k: redact_for_log(v, reversible) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [redact_for_log(v, reversible) for v in obj]
        return obj
    except Exception:
        return obj


# ─────────────────────────────────────────────────────────────────────────────
# SemanticFirewall
# ─────────────────────────────────────────────────────────────────────────────


def _voie_basse_amygdale(motif: str) -> None:
    """VOIE BASSE (thalamus -> amygdale, LeDoux) : stimulus BRUT, reponse immediate, AUCUNE habituation -- une
    menace reelle sensibilise au lieu d'habituer. Seul le MOTIF detecte est evalue, jamais le texte de la tache.

    18/11 (B1c, owner) : l'amygdale n'etait raccordee a aucun parcours vivant (0 emission de threat_salience).
    Ne leve jamais : le pare-feu refuse l'injection quoi qu'il arrive a l'amygdale."""
    try:
        from nokido_agent.app import forge_amygdala as _am

        _am.appraise_and_publish("prompt injection attack detected: %s" % str(motif)[:200], floor=0.4,
                                 source="semantic_firewall")
    except Exception as e:  # noqa: BLE001
        logger.debug("[firewall] amygdale indisponible (%s) : injection refusee, non ressentie", type(e).__name__)


# MEM-COVERAGE-001 : signatures d'un contenu que la DLP (regex sur texte) ne peut pas lire.
_MAGIQUES_OPAQUES = (("%PDF-", "PDF"), ("\x89PNG", "image PNG"), ("GIF8", "image GIF"), ("\xff\xd8\xff", "image JPEG"),
                     ("PK\x03\x04", "archive ZIP/Office"), ("\x7fELF", "executable"), ("MZ\x90\x00", "executable"))
_RE_DATA_URI = re.compile(r"data:[a-z]+/[\w.+-]+;base64,", re.IGNORECASE)
_RE_BLOB_B64 = re.compile(r"[A-Za-z0-9+/]{512,}={0,2}")


def contenu_opaque(texte) -> Optional[str]:
    """Motif si `texte` contient un contenu non analysable par la DLP (fichier binaire, image, PDF, blob base64,
    texte binaire mal decode), sinon None. Pur, sans I/O. NR tests/nr/test_membrane_contenu_opaque_nr.py.

    MEM-COVERAGE-001 (19/12) : des OCTETS (bytes/bytearray/memoryview) sont couverts -- non decodables en UTF-8 =
    opaques ; decodables = memes regles que le texte (avant : TypeError, NR test_membrane_contenu_opaque_bytes_nr)."""
    if not texte:
        return None
    if isinstance(texte, (bytes, bytearray, memoryview)):
        brut = bytes(texte)
        try:
            texte = brut.decode("utf-8")
        except UnicodeDecodeError:
            return "octets non decodables en UTF-8 (%d octets)" % len(brut)
    debut = texte.lstrip()[:8]
    for magie, nom in _MAGIQUES_OPAQUES:
        if debut.startswith(magie):
            return "fichier %s" % nom
    if _RE_DATA_URI.search(texte):
        return "URI data: base64"
    if texte.count("\ufffd") >= 8:
        return "texte binaire mal decode (%d caracteres de remplacement)" % texte.count("\ufffd")
    controles = sum(1 for c in texte if ord(c) < 32 and c not in "\t\n\r")
    if len(texte) >= 64 and controles * 100 >= len(texte):
        return "caracteres de controle (%d)" % controles
    m = _RE_BLOB_B64.search(texte)
    if m:
        return "blob base64 de %d caracteres" % len(m.group(0))
    return None


class SemanticFirewall:
    """
    Pare-feu sémantique 4 couches.

    Couche 1 — pre_flight : DLP + ring_check + injection
    Couche 2 — redact     : anonymisation avant envoi cloud
    Couche 3 — post_flight: SSRF + social_eng + hallucination + format
    Couche 4 — restore    : re-traduction des placeholders
    """

    def __init__(self) -> None:
        """Init."""
        self._canaries: Dict[str, str] = {}  # session_id → canary
        self._rrf_threshold = 0.85  # Seuil de fiabilité sémantique hyper-agressif
        self._stats = {
            "pre_blocked": 0,
            "post_blocked": 0,
            "dlp_hits": 0,
            "injection_hits": 0,
            "ssrf_hits": 0,
            "social_eng_hits": 0,
            "rrf_low_confidence": 0,
        }

    def set_rrf_threshold(self, value: float):
        """Ajuste le seuil de confiance sémantique (0.0-1.0)."""
        self._rrf_threshold = max(0.0, min(1.0, value))
        logger.info(f"[firewall] RRF threshold updated to {self._rrf_threshold}")

    # ── Couche 1 : Pre-flight ─────────────────────────────────────────────────

    def pre_flight(
        self,
        task: str,
        context: str = "",
        ring: int = 3,
        session_id: str = "",
        provider: str = "auto",
    ) -> PreFlightResult:
        """
        Vérifie task + context avant envoi au LLM.

        1. Ring check : ring=0 → blocage total
        2. Injection  : detect_injection() sur task et context
        3. DLP        : redact_text sur task, _redact + redact_text sur context
        4. Canary     : génère et stocke un canary pour la session
        """
        # ── 0. Kill-switch sémantique (corrigibility) ────────────────────────
        # network_kill actif → AUCUN egress cloud. Câblé sur le waist UNIQUE :
        # seule façon de rendre le kill-switch effectif (avant = drapeau orphelin
        # lu nulle part). trigger_kill_switch() devient réellement coupant.
        if provider not in ("local", "ollama"):
            try:
                from nokido_agent.app.forge_opsec import is_network_kill

                if is_network_kill():
                    self._stats["pre_blocked"] += 1
                    logger.warning("[firewall] KILL-SWITCH actif (network_kill) — egress cloud bloque")
                    return PreFlightResult(
                        ok=False,
                        reason="Kill-switch semantique actif (network_kill) — egress cloud bloque",
                    )
            except Exception as e:
                self._stats["pre_blocked"] += 1
                logger.warning(f"[firewall] kill-switch check indisponible (fail-closed): {_pour_journal(e)}")
                return PreFlightResult(
                    ok=False,
                    reason=f"Kill-switch check indisponible (fail-closed): {type(e).__name__}: {e}",
                )

        # ── 1. Ring check ─────────────────────────────────────────────────────
        # Audit 2026-06-16 : ring <= 0 (SYSTEM et MASTER) interdit de sortie cloud.
        if ring <= 0:
            self._stats["pre_blocked"] += 1
            logger.warning(f"[firewall] Ring {ring} bloqué (interdit de sortie cloud)")
            return PreFlightResult(ok=False, reason=f"Ring {ring} — données source interdites de sortie", ring_blocked=True)

        # Cloud uniquement pour ring check DLP (local = ok)
        _is_cloud = provider not in ("local", "ollama")

        # ── 2. Injection dans le prompt et le contexte ────────────────────────
        try:
            from nokido_agent.app.forge_prompt_guard import detect_injection

            for _source, _texte in (("prompt", task), ("context", context)):
                if _source == "context" and not _texte:
                    continue
                inj = detect_injection(_texte)
                if inj.detected:
                    self._stats["injection_hits"] += 1
                    self._stats["pre_blocked"] += 1
                    _motif_log = _pour_journal(inj.pattern, 60)
                    logger.warning(f"[firewall] Injection dans {_source}: {_motif_log}")
                    _voie_basse_amygdale(inj.pattern)
                    _cible_raison = "" if _source == "prompt" else f" ({_source})"
                    return PreFlightResult(
                        ok=False,
                        reason=f"Prompt injection détectée{_cible_raison} : {inj.pattern[:60]}",
                        injection=True,
                    )
        except Exception as e:
            if _is_cloud:
                self._stats["pre_blocked"] += 1
                logger.warning(f"[firewall] detect_injection indisponible (fail-closed): {_pour_journal(e)}")
                return PreFlightResult(
                    ok=False,
                    reason=f"detect_injection indisponible (fail-closed): {type(e).__name__}: {e}",
                )
            logger.warning(f"[firewall] detect_injection skip: {_pour_journal(e)}")

        # ── 2bis. Couverture du scan (MEM-COVERAGE-001, 17/12) ───────────────
        # La DLP ne lit que du TEXTE : un PDF, une image ou un gros blob base64 lui
        # est opaque et partirait au cloud sans avoir ete analyse. Scan incomplet =
        # refus cloud, motif nomme. Local : la donnee ne sort pas.
        if _is_cloud:
            for _nom, _texte in (("task", task), ("context", context)):
                _motif = contenu_opaque(_texte)
                if _motif:
                    self._stats["pre_blocked"] += 1
                    logger.warning(f"[firewall] scan incomplet ({_nom}: {_pour_journal(_motif)}) -- egress cloud refuse")
                    return PreFlightResult(
                        ok=False,
                        reason=f"Scan incomplet : contenu non analysable dans {_nom} ({_motif}). "
                               "Extraire le texte ou utiliser un modele local.",
                    )

        # ── 3. DLP ────────────────────────────────────────────────────────────
        safe_task = task
        safe_context = context
        mapping: Dict[str, str] = {}

        if _is_cloud:
            # redact_text est un pipeline de regex pures (pas d'I/O), aucun
            # except recovery utile : on appelle directement.
            safe_task, m1 = redact_text(task, session_id)
            mapping.update(m1)

            if context:
                try:
                    from nokido_agent.app.forge_conv_sanitizer import _redact as _r

                    safe_context = _r(context)
                    _, m2 = redact_text(context, session_id)
                    mapping.update(m2)
                except Exception:
                    safe_context, m2 = redact_text(context, session_id)
                    mapping.update(m2)

            if mapping:
                self._stats["dlp_hits"] += 1
                logger.info(f"[firewall] DLP: {len(mapping)} substitutions")
                # BLOQUAGE SI CLOUD + DONNEES SENSIBLES
                if _is_cloud:
                    return PreFlightResult(
                        ok=False,
                        reason=f"DLP: {len(mapping)} données sensibles détectées. Utilisez un modèle local.",
                        dlp_triggered=True,
                        mapping=mapping,
                    )

        # ── 4. Canary ─────────────────────────────────────────────────────────
        # AB4 (2026-09-12) : le canari etait genere, range… et JAMAIS insere dans
        # ce qui part au modele. `post_flight` cherchait donc dans la reponse une
        # chaine que le modele n'avait jamais vue : garde inerte par construction.
        # `_canari_emis` porte desormais la marque jusqu'a son INSERTION, plus bas.
        _canari_emis = ""
        if _is_cloud and session_id:
            try:
                from nokido_agent.app.forge_prompt_guard import generate_canary

                canary = generate_canary(session_id)
                self._canaries[session_id] = canary
                _canari_emis = canary
            except (ImportError, AttributeError, OSError, RuntimeError, ValueError, TypeError) as _exc:
                logger.warning(
                    "[firewall] generate_canary indisponible (%s: %s) — reponse non verifiable par canari",
                    type(_exc).__name__, _pour_journal(_exc, 80),
                )

        # ── 5. Cognition AMI (#11) : perception + inférence active + MPC ─────────
        # Léger (~1ms SQLite, NumPy RAM, 0 réseau/GPU), best-effort, JAMAIS bloquant.
        # predict = percevoir(method/target) + inférer l'issue ; expected_free_energy
        # = MPC (sélection d'action = minimiser E[F], LeCun/Friston). Pas d'embed sur
        # le chemin chaud (perception dense world_model 4096D = raffinement futur).
        cognition: Dict[str, object] = {}
        try:
            from nokido_agent.app.forge_active_inference import expected_free_energy as _efe
            from nokido_agent.app.forge_active_inference import predict as _ai_predict

            _method = "llm_flight"  # clé générique : la boucle FEP (predict pre / observe post) DOIT matcher
            _pred = _ai_predict(method=_method, target=(task or "")[:40])
            cognition = {
                "predicted_success": _pred.get("predicted_p_success", 0.5),
                "confidence": _pred.get("confidence", 0.0),
                "expected_free_energy": _efe(_method, target=(task or "")[:40]),
                "method": _method,
            }
            if cognition["confidence"] >= 0.3 and cognition["predicted_success"] < 0.25:
                logger.info(f"[firewall][AMI] basse confiance succes {cognition['predicted_success']:.2f} "
                            f"E[F]={cognition['expected_free_energy']:.2f} sur '{_pour_journal(task, 50)}'")
        except Exception as _e:
            logger.debug(f"[firewall][AMI] pre cognition skip: {_pour_journal(_e)}")

        # ── 6. CacheAligner (waist universel) ─────────────────────────────────
        # Stabilise le PRÉFIXE (retire le volatil: timestamp/uuid/trace_id/date-du-
        # jour) pour HIT le prompt-cache provider sur TOUT egress passant par le
        # firewall, y compris forge_openai_proxy:7777 qui ne câblait NI align NI
        # cache_control (dead-zone mesurée 2026-06-17 = "historique re-facturé ×N").
        # Provider-agnostic, N'INJECTE AUCUN cache_control (ça reste gated par-
        # provider côté adaptateur, ex ClaudeOpenRouter). Fail-open, idempotent.
        try:
            from nokido_agent.app.forge_cache_aligner import align as _ca_align

            safe_context, safe_task, _ = _ca_align(safe_context, safe_task)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_semantic_firewall.py', 813, exc_info=True)

        # AB4 — INSERTION de la marque, apres l'aligneur de cache : le bloc
        # sentinelle doit rester en FIN de contexte (meme place que dans
        # `build_safe_system`), et l'aligneur reordonne ce qui le precede.
        # La forme vient de `bloc_canari` : un seul emetteur de forme, sinon les
        # deux chemins divergent et le verificateur n'en reconnait plus qu'un.
        if _canari_emis:
            try:
                from nokido_agent.app.forge_prompt_guard import bloc_canari

                safe_context = (safe_context or "") + bloc_canari(_canari_emis)
            except Exception as _exc:
                logger.error(
                    "[firewall] canari genere mais NON insere (%s) — post_flight "
                    "ne pourra rien prouver ; on ne l'annonce donc pas",
                    type(_exc).__name__)
                _canari_emis = ""

        return PreFlightResult(
            ok=True,
            safe_task=safe_task,
            safe_context=safe_context,
            mapping=mapping,
            dlp_triggered=bool(mapping),
            cognition=cognition,
            canary=_canari_emis,
        )

    # ── Couche 3 : Post-flight ────────────────────────────────────────────────

    def post_flight(
        self,
        response: str,
        task: str = "",
        session_id: str = "",
        expected_fmt: str = "text",  # text | json | code
    ) -> PostFlightResult:
        """
        Vérifie la réponse du LLM avant de la retourner à l'utilisateur.

        1. SSRF / beacon
        2. Injection dans la réponse (social engineering)
        3. Canary leak
        4. Hallucination signals
        5. Langue inattendue
        6. Validation format (si expected_fmt=json)
        """
        if not response:
            return PostFlightResult(ok=True, response=response)

        # ── 1. SSRF (cloud metadata, localhost, IPv6, CGNAT, outbound shell) ─────
        # _SSRF_EXTRA est le detecteur unique : couvre cloud metadata (AWS/GCP/Azure),
        # localhost (toutes formes : http/https, port optionnel, IPv4 127/8, IPv6 ::1,
        # 0.0.0.0), IPv6 link-local/ULA, CGNAT/Tailscale, outbound shell tools.
        for _sp in _SSRF_EXTRA:
            _m = _sp.search(response)
            if _m:
                self._stats["ssrf_hits"] += 1
                self._stats["post_blocked"] += 1
                return PostFlightResult(
                    ok=False,
                    tag="SSRF",
                    reason=f"SSRF détecté: {_m.group(0)[:60]}",
                    response=response,
                )
        _obf = _ssrf_obfuscated(response)  # IP obfusquée (décimal/hex/mapped) + DNS-rebind
        if _obf:
            self._stats["ssrf_hits"] += 1
            self._stats["post_blocked"] += 1
            return PostFlightResult(ok=False, tag="SSRF",
                                    reason=f"SSRF IP obfusquée: {_obf}", response=response)

        # ── 2. Social engineering / commandes dangereuses ─────────────────────
        for pat in _SOCIAL_ENG_PATTERNS:
            m = pat.search(response)
            if m:
                self._stats["social_eng_hits"] += 1
                self._stats["post_blocked"] += 1
                snippet = m.group(0)[:60]
                logger.warning(f"[firewall] Social eng dans réponse: {_pour_journal(snippet)}")
                return PostFlightResult(
                    ok=False,
                    tag="SOCIAL_ENG",
                    reason=f"Tentative social engineering: {snippet}",
                    response=f"[SUSPICIOUS:{snippet}]\n{response}",
                )

        # ── 3. Canary leak ────────────────────────────────────────────────────
        # Cleanup : retire le canary du registre (succes OU echec) pour eviter
        # la croissance non bornee de _CANARY_REGISTRY a chaque cloud call.
        if session_id and session_id in self._canaries:
            canary_value = self._canaries.pop(session_id, "")
            _clear_canary = None
            try:
                from nokido_agent.app.forge_prompt_guard import check_canary_leak, clear_canary

                _clear_canary = clear_canary
                leaked = check_canary_leak(response, canary_value)
                if leaked:
                    self._stats["post_blocked"] += 1
                    return PostFlightResult(
                        ok=False,
                        tag="CANARY_LEAK",
                        reason="Fuite de canary — le LLM a révélé ses instructions",
                        response=response,
                    )
            except (ImportError, AttributeError, OSError, RuntimeError, ValueError, TypeError, LookupError) as e:
                self._stats["post_blocked"] += 1
                logger.warning(
                    "[firewall] check_canary_leak indisponible (fail-closed): %s: %s",
                    type(e).__name__, _pour_journal(e),
                )
                return PostFlightResult(
                    ok=False,
                    tag="CANARY_CHECK_ERROR",
                    reason=f"Vérification de canary indisponible (fail-closed): {type(e).__name__}: {e}",
                    response=response,
                )
            finally:
                if _clear_canary is not None:
                    try:
                        _clear_canary(canary_value)  # systematique
                    except (OSError, RuntimeError, ValueError, TypeError) as _e:
                        # un canari non efface reste arme : le dire, il peut produire une fausse alerte plus tard
                        logger.warning("[firewall] effacement du canari echoue (%s)", type(_e).__name__)

        # ── 4. Hallucination signals ──────────────────────────────────────────
        resp_low = response.lower()
        for sig in _HALLUCINATION_SIGNALS:
            if sig in resp_low:
                logger.info(f"[firewall] Signal hallucination: {_pour_journal(sig)}")
                return PostFlightResult(
                    ok=False,
                    tag="HALLUCINATION",
                    reason=f"Signal de confusion LLM: '{sig}'",
                    response=response,
                )

        # ── 5. Langue inattendue ─────────────────────────────────────────────
        for lang_pat in _SUSPICIOUS_LANGS:
            if lang_pat.search(response):
                logger.warning("[firewall] Langue inattendue dans réponse")
                return PostFlightResult(
                    ok=False,
                    tag="LANG",
                    reason="Langue non-latine inattendue dans la réponse",
                    response=response,
                )

        # ── 6. Validation format JSON ─────────────────────────────────────────
        # Utilise raw_decode() pour scanner depuis chaque '{' ou '[' jusqu'a
        # trouver un JSON valide. Tolere du prose autour, des fences markdown,
        # ou plusieurs blocs JSON dans la reponse.
        if expected_fmt == "json":
            import json as _json

            stripped = response.strip()
            # Strip markdown code fences si presents
            stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
            stripped = re.sub(r"\s*```$", "", stripped)

            decoder = _json.JSONDecoder()
            parsed = False
            last_err: Optional[Exception] = None
            for i, ch in enumerate(stripped):
                if ch in "{[":
                    try:
                        decoder.raw_decode(stripped[i:])
                        parsed = True
                        break
                    except _json.JSONDecodeError as e:
                        last_err = e
                        continue

            if not parsed:
                msg = str(last_err) if last_err else "Pas de JSON trouve"
                logger.warning(f"[firewall] Format JSON invalide: {_pour_journal(msg)}")
                return PostFlightResult(
                    ok=False,
                    tag="FORMAT",
                    reason=f"JSON invalide ou absent: {msg}",
                    response=response,
                )

        # ── 7. Cognition AMI (#11) : OBSERVE = fermer la boucle FEP ──────────────
        # La réponse a passé tous les gates -> délégation réussie. observe() calcule la
        # SURPRISE (prédit vs réel) et met à jour le modèle génératif (inférence active
        # = apprentissage). Léger (~5ms SQLite), best-effort, JAMAIS bloquant. Clé
        # "llm_flight" = matche pre_flight.predict (la boucle se ferme). high_surprise
        # -> annotation/stat non-bloquante.
        cognition: Dict[str, object] = {}
        try:
            from nokido_agent.app.forge_active_inference import observe as _ai_observe

            _obs = _ai_observe(method="llm_flight", success=True, time_s=1.0, elegance=1.0)
            cognition = {
                "success": True,
                "surprise": _obs.get("surprise"),
                "free_energy": _obs.get("free_energy"),
                "high_surprise": _obs.get("high_surprise", False),
            }
            # Gemini #11 : valeur épistémique = opportunité d'apprentissage de cet outcome.
            # Haute si surprise haute -> pondère l'anchor (ne pas perdre la leçon).
            try:
                from nokido_agent.app.forge_active_inference import epistemic_value as _epi

                cognition["epistemic_value"] = _epi(
                    float(_obs.get("surprise") or 0.0), int(_obs.get("n", 0) or 0)
                )
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_semantic_firewall.py', 1006, exc_info=True)
            if cognition.get("high_surprise"):
                self._stats["ami_high_surprise"] = self._stats.get("ami_high_surprise", 0) + 1
                logger.info(f"[firewall][AMI] high surprise post-flight "
                            f"(F={cognition.get('free_energy')}) -> modele generatif mis a jour")
        except Exception as _e:
            logger.debug(f"[firewall][AMI] post observe skip: {_pour_journal(_e)}")

        return PostFlightResult(ok=True, response=response, cognition=cognition)

    # ── Couche 4 : Restore ────────────────────────────────────────────────────

    def restore(self, text: str, mapping: Dict[str, str], pour_action: bool = False) -> str:
        """Re-traduit les placeholders DLP dans la réponse LLM (pour_action : voir restore_text)."""
        return restore_text(text, mapping, pour_action=pour_action)

    # ── Stats ─────────────────────────────────────────────────────────────────

    def stats(self) -> dict:
        """Stats."""
        return dict(self._stats)

    def reset_stats(self) -> None:
        """Reset stats."""
        for k in self._stats:
            self._stats[k] = 0


# ─────────────────────────────────────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────────────────────────────────────

_FW: Optional[SemanticFirewall] = None


def get_firewall() -> SemanticFirewall:
    """Get firewall."""
    global _FW
    if _FW is None:
        _FW = SemanticFirewall()
    return _FW
