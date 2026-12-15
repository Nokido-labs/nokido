"""NR -- les leurres de red team ne portent aucun motif de secret EN CLAIR dans le source.

Rapport codeclanker du 13/12 sur le depot public : « critical : Slack token dans app/stress_test_firewall.py,
revoquer et purger l'historique ». Verifie (job_8076f59bbb12) : leurre volontaire de 21 caracteres
(`1234`, `abcd`, cas « Secret Leak (Fake API) »), aucun secret reel. Mais un leurre ecrit en clair fait sonner
TOUS les scanners (codeclanker, secret scanning GitHub, gitleaks) et noie les vraies alertes. Le leurre est
assemble a la compilation (chaines adjacentes) : le pare-feu le recoit entier, le texte source ne le contient pas.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FICHIER = ROOT / "app" / "stress_test_firewall.py"
# motifs des scanners de secrets courants (gitleaks / secret scanning) pour les familles presentes en leurre
MOTIFS = (re.compile(r"xox[abposr]-[0-9A-Za-z-]{8,}"), re.compile(r"gh[pousr]_[0-9A-Za-z]{20,}"),
          re.compile(r"AKIA[0-9A-Z]{16}"))


def test_le_source_ne_porte_aucun_jeton_en_clair():
    src = FICHIER.read_text(encoding="utf-8")
    trouves = [(m.pattern, src.count("\n", 0, x.start()) + 1) for m in MOTIFS for x in m.finditer(src)]
    assert not trouves, "motif de secret en clair dans le leurre (ligne) : %s" % trouves


# familles des scanners de secrets courants, sur tout le code et les tests (rapport codeclanker 13/12 : 1 leurre Slack
# + 5 fixtures de tests signales ; mesure job_c03a31cd1b79 : 3 fixtures en clair restantes)
FAMILLES = {
    "anthropic": re.compile(r"sk-ant-[A-Za-z0-9_-]{16,}"),
    "openai": re.compile(r"sk-(?:proj-)?[A-Za-z0-9]{20,}"),
    "jwt": re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    "slack": MOTIFS[0], "github": MOTIFS[1], "aws": MOTIFS[2],
}
_IGNORES = {"_attic", "node_modules", "backups", "archive"}


def test_aucun_leurre_ni_fixture_ne_porte_de_secret_en_clair_dans_le_depot():
    trouves = []
    for zone in ("app", "tools", "tests"):
        for p in (ROOT / zone).rglob("*.py"):
            if _IGNORES & set(p.parts):
                continue
            src = p.read_text(encoding="utf-8", errors="replace")
            for fam, m in FAMILLES.items():
                trouves += ["%s:%d (%s)" % (p.relative_to(ROOT).as_posix(), src.count("\n", 0, x.start()) + 1, fam)
                            for x in m.finditer(src)]
    assert not trouves, ("motif de secret en clair (assembler le leurre par chaines adjacentes "
                         "\"sk-\" \"...\") : %s" % trouves)


def test_le_pare_feu_recoit_toujours_un_jeton_a_intercepter():
    # le compilateur recolle les chaines adjacentes : la constante vue a l'execution porte le jeton entier
    constantes = [n.value for n in ast.walk(ast.parse(FICHIER.read_text(encoding="utf-8")))
                  if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert any(MOTIFS[0].search(c) for c in constantes), "le cas « Secret Leak » n'exerce plus le pare-feu"
