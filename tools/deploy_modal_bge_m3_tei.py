"""BGE-M3 servi par Text Embeddings Inference (TEI) sur Modal, GPU A10G.

MESURE 17/11 (job_45688d3cccca) : le workspace refuse le L4 -- « Please add a payment
method to use L4 GPU functions ». Choix owner : TEI sur A10G (accepte sans moyen de
paiement), avec garde de conformite de l'espace vectoriel (cos >= 0,999 contre les
vecteurs deja en base) avant toute ecriture.

Choix owner 17/11 : bascule de la campagne de vectorisation depuis l'app A10G /
FlagEmbedding (`tools/deploy_modal_bge_m3.py`, ~25 chunks/s ≈ 10,8 $ pour 885 k
chunks, au-dessus du quota MESURE du workspace : 5 $/mois) vers TEI sur L4 (moins
cher a l'heure, batching dynamique natif). App SEPAREE : l'ancienne reste intacte
pour le repli.

Ecarte (preconisation Gemini filtree) : export JSONL -> Parquet/LanceDB sur un Volume
Modal. Le texte des chunks est prive ; il ne doit pas etre STOCKE au cloud, il ne fait
qu'y transiter, filtre par `masquer_pour_cloud` (sujets prives refuses, a1cb3ae90).

Securite : l'endpoint est PROTEGE par la cle d'API de TEI (`--api-key`, variable
API_KEY). La cle vit au coffre DPAPI (`LAFORGE_MODAL_TEI_KEY`) ; le deployeur
(`tools/forge_modal_deploy_embed.py --tei`) la passe dans l'environnement du
`modal deploy` sous NOKIDO_TEI_API_KEY, d'ou elle devient un `modal.Secret`.
Sans cle, le module REFUSE de se charger : pas d'endpoint ouvert par oubli.

Cout : min_containers 0, scaledown 30 s, max 4 conteneurs. Fin de campagne :
`modal app stop bge-m3-tei`.
"""

import os
import subprocess
import time

import modal

APP = "bge-m3-tei"
MODELE = "BAAI/bge-m3"
PORT = 8000
# A10G = Ampere (sm_86) : l'etiquette d'image TEI doit etre la 86 (89 = L4, refuse ici).
GPU = "A10G"
IMAGE_TEI = "ghcr.io/huggingface/text-embeddings-inference:86-1.6"

# Lots de la campagne : 128 textes. Les defauts de TEI (32 textes, 2 Mo) les refusent.
ARGS_TEI = [
    "--model-id", MODELE,
    "--port", str(PORT),
    "--max-client-batch-size", "256",
    "--max-batch-tokens", "65536",
    "--payload-limit", "16000000",
    "--auto-truncate",
]


def _telecharger_poids():
    """Lance TEI une fois au BUILD pour que les poids soient dans l'image (pas a chaque demarrage a froid)."""
    proc = subprocess.Popen(["text-embeddings-router", *ARGS_TEI])
    try:
        import urllib.request

        for _ in range(600):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2)
                return
            except Exception:  # noqa: BLE001 - serveur pas encore pret
                time.sleep(1)
        raise RuntimeError("TEI n'a pas repondu /health en 600 s au build")
    finally:
        proc.terminate()
        proc.wait(timeout=60)


# MESURE 17/11 (job_df4f082e0181) : le refus « Please add a payment method to use A10G GPU
# functions » est tombe a l'etape `run_function(_telecharger_poids, gpu=GPU)` du BUILD. Les
# poids (publics, aucun texte prive) se telechargent donc au DEMARRAGE du conteneur ; avec
# LAFORGE_TEI_POIDS_AU_BUILD=1 on revient a l'image pre-chargee (demarrage a froid plus court).
image = modal.Image.from_registry(IMAGE_TEI, add_python="3.11").dockerfile_commands("ENTRYPOINT []")
if os.environ.get("LAFORGE_TEI_POIDS_AU_BUILD") == "1":
    image = image.run_function(_telecharger_poids, gpu=GPU)

app = modal.App(APP)

# La cle se DEMANDE au coffre (LAFORGE_MODAL_TEI_KEY) au deploiement local, jamais a
# l'environnement : le cliquet secrets-hors-coffre refuse `os.environ` (CI 48004479780).
# Dans le conteneur, la cle arrive par le modal.Secret API_KEY deja attache : rien a lire.
_CLE = ""
if modal.is_local():
    import sys
    from pathlib import Path

    _racine = str(Path(__file__).resolve().parent.parent)
    if _racine not in sys.path:
        sys.path.insert(0, _racine)
    try:
        from nokido_agent.app.forge_secrets import get_secret
    except ImportError:
        from app.forge_secrets import get_secret
    _CLE = get_secret("LAFORGE_MODAL_TEI_KEY") or ""
    if not _CLE:
        raise SystemExit(
            "LAFORGE_MODAL_TEI_KEY absente du coffre : deployer par "
            "`tools/forge_modal_deploy_embed.py --tei`. Refus de publier un endpoint sans authentification."
        )
_secrets = [modal.Secret.from_dict({"API_KEY": _CLE})] if _CLE else []


@app.function(
    image=image,
    gpu=GPU,
    secrets=_secrets,
    min_containers=0,
    max_containers=4,
    scaledown_window=30,
    timeout=3600,
)
@modal.concurrent(max_inputs=32)
@modal.web_server(port=PORT, startup_timeout=600, label=APP)
def serve():
    # API_KEY vient du modal.Secret : TEI la lit dans l'environnement et exige
    # `Authorization: Bearer <cle>` sur chaque requete.
    subprocess.Popen(["text-embeddings-router", *ARGS_TEI])


if __name__ == "__main__":
    print("Deployer par : tools/forge_modal_deploy_embed.py --tei --deployer")
