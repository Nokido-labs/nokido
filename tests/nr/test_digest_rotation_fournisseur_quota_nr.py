"""NR 04/12 : la sonde de santé voit Groq « READY » (200 sur une requête légère) alors que son quota JOURNALIER
(TPD 200 000) est épuisé ; chaque lot tombait alors en 429, sans relais, et la digestion se bornait à ~25 lots/jour.
Un 429/quota rend le fournisseur ÉPUISÉ pour le run et le relais passe au suivant de l'ordre ; plus personne ->
None (abstention : rien n'est marqué digéré)."""
from nokido_agent.app import forge_veille_digest as D


def test_reconnait_un_quota_epuise():
    assert D.est_quota_epuise("hub ask KO (groq): Error code: 429 - Rate limit reached ... tokens per day (TPD)")
    assert D.est_quota_epuise("quota exceeded for model")
    assert not D.est_quota_epuise("pas de JSON dans la reponse groq (12 chars)")


def test_lot_en_quota_marque_le_fournisseur_epuise(monkeypatch):
    monkeypatch.setattr(D, "_EPUISES", set())

    def faux(prompt, provider="", modele=""):
        raise RuntimeError("hub ask KO (groq): Error code: 429 - tokens per day (TPD) limit")

    monkeypatch.setattr(D, "_llm_json", faux)
    assert D.digest_batch([{"title": "t", "description": "d"}], "", "", provider="groq") == []
    assert "groq" in D._EPUISES


def test_relais_vers_le_suivant_puis_abstention(monkeypatch):
    sante = {"par_statut": {"200": ["groq", "openrouter"]}}
    monkeypatch.setattr(D, "_EPUISES", {"groq"})
    p, _m, etat, essais = D.relayer_fournisseur(sante, sonde_locale={"api": False})
    assert p == "openrouter_free" and etat == "READY", essais
    monkeypatch.setattr(D, "_EPUISES", {"groq", "openrouter_free"})
    p, _m, etat, essais = D.relayer_fournisseur(sante, sonde_locale={"api": False})
    assert p == "" and any(e["etat"] == "QUOTA_EPUISE" for e in essais), essais
