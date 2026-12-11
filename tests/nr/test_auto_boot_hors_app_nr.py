"""NR (audit Option 4, decision owner 01/12 « 2 ok ») : les copies auto_boot_*.py ne s'ecrivent plus DANS app/.

Mesure job_083f3a8a9058 : 19 fichiers (3,5 Mo) dans app/backups, ignores par git mais lus par tout ce qui parcourt
le disque (agents, vulture : 85 alertes dominees par ces copies, job_f9c25a5feb0f). Deux producteurs identiques :
app/Nokido.py (on_mount) et app/forge_mixin_ui.py. Attendu : sandbox/backups/auto_boot, hors du code.
"""
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
PRODUCTEURS = ("app/Nokido.py", "app/forge_mixin_ui.py")


def test_aucun_producteur_n_ecrit_dans_app():
    for rel in PRODUCTEURS:
        src = (RACINE / rel).read_text(encoding="utf-8", errors="replace")
        assert '_APP_DIR / "backups"' not in src, f"{rel} ecrit encore les copies auto_boot dans app/backups"
        assert '"sandbox" / "backups" / "auto_boot"' in src, f"{rel} : destination sandbox/backups/auto_boot absente"
