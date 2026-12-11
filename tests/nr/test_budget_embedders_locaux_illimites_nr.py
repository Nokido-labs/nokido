"""NR -- un embedder LOCAL n'est pas rationne par un budget quotidien de jetons.

Mesure 2026-11-19 (job_ac147265f8fe) : depuis un job, `forge_embed_router.embed` rendait None en 0,1 s alors que :8099
repondait en direct (1 024 dimensions). Le gestionnaire de budget refusait `llama8099` -- « daily budget exhausted
(101980/100000) » -- et le routeur sautait ce refus sans rien journaliser. La table des budgets exemptait deja les
fournisseurs locaux (`ollama`, `lmstudio`, `llamacpp` : infini), mais l'embedder local s'appelle `llama8099` dans le
routeur et l'embedder NPU `brain_worker` : absents de la table, ils tombaient sur le plafond par defaut.

Consequence : apres environ un millier de fragments encodes dans la journee, tout appel unitaire a l'embedder local
etait refuse jusqu'au lendemain -- la porte de compatibilite de l'import Kaggle comptait « 0 comparaison », et
l'encodage d'une question pouvait partir au cloud ou ne rien rendre.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from nokido_agent.app import forge_llm_budget as B  # noqa: E402


def test_les_embedders_locaux_sont_illimites():
    for nom in ("llama8099", "brain_worker"):
        assert B.DEFAULT_DAILY_BUDGETS.get(nom) == float("inf"), nom


def test_les_fournisseurs_cloud_gardent_leur_plafond():
    for nom in ("cloudflare", "openrouter", "groq", "huggingface"):
        assert B.DEFAULT_DAILY_BUDGETS[nom] != float("inf"), nom


def test_le_routeur_nomme_bien_ses_embedders_locaux_comme_la_table():
    """Garde de coherence : si le routeur renomme un embedder local, ce test tombe au lieu de le laisser se faire rationner."""
    from nokido_agent.app import forge_embed_router as R

    noms = {p[0] for p in R.PROVIDERS}
    for nom in ("llama8099", "brain_worker"):
        assert nom in noms, "le routeur ne declare plus %s : reporter son nouveau nom dans DEFAULT_DAILY_BUDGETS" % nom
