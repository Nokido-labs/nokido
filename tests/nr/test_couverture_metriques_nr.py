"""NR de COUVERTURE 2026-11-24 (owner : « capter TOUTES les metriques de la machine et de Nokido, ne rien rater :
sans ca l'auto-regulation homeostatique ne fonctionnera jamais »).

Chaque famille relevee le 24/11 (collecteurs v3/v4, debat AGY f59fdf557, npuinfo) doit exister comme CANAL de
forge_vitals_channels.SCHEMA : l'export OTLP (forge_otel_export) part de SCHEMA, donc un canal absent ici n'est ni
regule ni observe. Un oubli devient un test ROUGE, pas une impression. Lots : A machine (AGY), C Nokido interne
(executant gratuit), D Windows, B processus ephemeres (collecteur Rust, en conception -> xfail EXPLICITE)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
# 24/11 : forge_otel_export vit dans tools/ ; sans ce chemin le test ne passait qu'apres un voisin qui l'ajoutait.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_vitals_channels as v  # noqa: E402

NOMS = set(v.SCHEMA.values())

FAMILLES = {
    # --- lot A : machine (PDH en memoire, requete ouverte une fois ; jamais de subprocess) ---
    "A.cpu": ["cpu.frequence_pct", "cpu.dpc_pct", "cpu.irq_pct", "cpu.file_attente"],
    "A.memoire": ["mem.engagee_go", "mem.limite_engagee_go", "mem.standby_go", "mem.modifiee_go",
                  "mem.pool_pagine_mo", "mem.pool_non_pagine_mo", "mem.fautes_page_s", "mem.pages_disque_s"],
    "A.disque": ["disque.latence_max_ms", "disque.inactif_min_pct", "disque.volume_libre_min_go"],
    "A.reseau": ["net.erreurs_s", "net.pertes_s", "net.connexions_etablies"],
    "A.gpu": ["gpu.moteur_video_pct", "gpu.moteur_copie_pct", "gpu.temperature_c", "gpu.puissance"],
    "A.npu": ["accelerateur.memoire_mo"],
    "A.energie": ["energie.paquet_w"],
    # --- lot C : Nokido interne (lectures locales, AUCUN balayage de %NOKIDO_DATA%\embeddings.db) ---
    "C.modeles": ["modeles.charges_n", "modeles.en_traitement_n", "modeles.rss_go"],
    "C.embedding": ["embed.reliquat", "embed.sondages_sautes_pct"],
    "C.jobs": ["jobs.actifs_n", "jobs.en_attente_n", "taches.en_attente_n"],
    "C.services": ["services.actifs_n", "services.endormis_n", "services.redemarrages_1h"],
    "C.stockage": ["bases.wal_max_mo", "journaux.croissance_kb_s"],
    "C.observabilite": ["otel.collecteur_joignable"],
    # --- lot D : Windows (WMI dans le processus du hub, SYSTEM ; jamais PowerShell recurrent) ---
    "D.windows": ["windows.services_actifs_n", "windows.taches_planifiees_en_cours_n", "windows.defender_temps_reel",
                  "windows.vm_memoire_mo"],
}


@pytest.mark.parametrize("famille", sorted(FAMILLES))
def test_famille_couverte(famille):
    manquants = [n for n in FAMILLES[famille] if n not in NOMS]
    assert not manquants, "famille %s : canaux absents de SCHEMA (donc ni exportes ni regules) : %s" % (famille, manquants)


@pytest.mark.xfail(reason="lot B : processus nes/morts entre deux mesures -> collecteur Rust (ETW) en conception ; "
                          "xfail EXPLICITE, jamais un vert silencieux", strict=False)
def test_b_processus_ephemeres():
    assert {"process.nes_s", "process.morts_s"} <= NOMS


def test_le_schema_est_la_source_de_l_export():
    import forge_otel_export as oe  # noqa: E402

    assert oe.nom_metrique("cmax") == "nokido.vitaux." + v.SCHEMA["cmax"]
