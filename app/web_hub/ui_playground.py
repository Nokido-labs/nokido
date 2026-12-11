"""web_hub/ui_playground.py -- /ui/playground : interface de creation d'UI (section L, 23/11).

Avant : un seul champ texte postant vers `/ui/generate` (generation LLM), sans palette,
sans apercu editable, sans export. Desormais :
  * PALETTE : composants du style PARTAGE :8766 -- chaque classe citee existe dans
    `static/nokido.css` (verifie par `catalogue()` a chaque rendu : une classe disparue
    retire le composant au lieu d'exporter une coquille sans style) ;
  * COMPOSITION : ajout, selection, edition des proprietes, monter/descendre, supprimer ;
  * APERCU vivant, construit en DOM (textContent) -- jamais d'innerHTML de saisie ;
  * EXPORT : HTML autonome (lien /static/nokido.css), telechargement .html, JSON
    reimportable ; etat garde dans localStorage du navigateur ;
  * la generation LLM existante (`POST /ui/generate`) reste accessible, inchangee.

Le comportement vit dans `static/ui_playground.js` (script same-origin, sans eval : la CSP
du portail reste stricte, aucune expression Alpine). La route reste dans `app.py`
(fichier critique non modifie) et passe par `htmx_helpers.render_ui_playground`.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_CSS = Path(__file__).resolve().parent / "static" / "nokido.css"

_TONS_KPI = ["ok", "info", "warn", "err"]
_TONS_ALERTE = ["info", "success", "warning", "error"]
_TONS_ETAT = ["ok", "warn", "err", "off"]

# type, libelle, classes partagees utilisees, proprietes editables (nom, libelle, genre, defaut, options)
_CATALOGUE: list[dict] = [
    {"type": "titre", "label": "Titre", "classes": ["laforge-card-title"],
     "props": [{"nom": "texte", "label": "Texte", "genre": "text", "defaut": "Titre de section"}]},
    {"type": "texte", "label": "Paragraphe", "classes": ["nk-muted"],
     "props": [{"nom": "texte", "label": "Texte", "genre": "textarea", "defaut": "Texte explicatif."},
               {"nom": "attenue", "label": "Atténué", "genre": "select", "defaut": "oui",
                "options": ["oui", "non"]}]},
    {"type": "kpi", "label": "Indicateur (KPI)", "classes": ["nk-kpi", "nk-kpi__val", "nk-kpi__lbl"],
     "props": [{"nom": "label", "label": "Libellé", "genre": "text", "defaut": "Appels"},
               {"nom": "valeur", "label": "Valeur", "genre": "text", "defaut": "—"},
               {"nom": "ton", "label": "Ton", "genre": "select", "defaut": "info", "options": _TONS_KPI}]},
    {"type": "table", "label": "Tableau dense", "classes": ["nk-table-dense"],
     "props": [{"nom": "colonnes", "label": "Colonnes (séparées par ,)", "genre": "text",
                "defaut": "Nom, État"},
               {"nom": "lignes", "label": "Lignes (une par ligne, cellules séparées par ,)",
                "genre": "textarea", "defaut": "—, —"}]},
    {"type": "alerte", "label": "Alerte", "classes": ["nk-alert"],
     "props": [{"nom": "texte", "label": "Texte", "genre": "textarea", "defaut": "Message"},
               {"nom": "ton", "label": "Ton", "genre": "select", "defaut": "info", "options": _TONS_ALERTE}]},
    {"type": "bouton", "label": "Bouton", "classes": ["laforge-btn", "laforge-btn-ghost"],
     "props": [{"nom": "texte", "label": "Texte", "genre": "text", "defaut": "Valider"},
               {"nom": "variante", "label": "Variante", "genre": "select", "defaut": "primaire",
                "options": ["primaire", "ghost", "success", "danger"]}]},
    {"type": "champ", "label": "Champ de saisie", "classes": ["lf-field", "lf-field__label", "lf-input"],
     "props": [{"nom": "label", "label": "Libellé", "genre": "text", "defaut": "Nom"},
               {"nom": "placeholder", "label": "Indication", "genre": "text", "defaut": ""},
               {"nom": "type", "label": "Type", "genre": "select", "defaut": "text",
                "options": ["text", "number", "email", "date"]}]},
    {"type": "carte", "label": "Carte", "classes": ["laforge-card", "laforge-card-title"],
     "props": [{"nom": "titre", "label": "Titre", "genre": "text", "defaut": "Carte"},
               {"nom": "texte", "label": "Contenu", "genre": "textarea", "defaut": "Contenu de la carte."}]},
    {"type": "etat", "label": "Pastille d'état", "classes": ["nk-state"],
     "props": [{"nom": "texte", "label": "Texte", "genre": "text", "defaut": "OK"},
               {"nom": "ton", "label": "Ton", "genre": "select", "defaut": "ok", "options": _TONS_ETAT}]},
    {"type": "puce", "label": "Puce", "classes": ["lf-chip", "lf-chip--new"],
     "props": [{"nom": "texte", "label": "Texte", "genre": "text", "defaut": "nouveau"}]},
]


def _classe_existe(css: str, cls: str) -> bool:
    return re.search(r"\." + re.escape(cls) + r"(?![\w-])", css) is not None


@lru_cache(maxsize=4)
def _catalogue_pour(mtime_ns: int) -> tuple:
    try:
        css = _CSS.read_text(encoding="utf-8")
    except OSError:
        return ()
    return tuple(c for c in _CATALOGUE if all(_classe_existe(css, k) for k in c["classes"]))


def catalogue() -> list[dict]:
    """Composants dont TOUTES les classes existent dans nokido.css (relu si le fichier change)."""
    try:
        mt = _CSS.stat().st_mtime_ns
    except OSError:
        return []
    return [dict(c) for c in _catalogue_pour(mt)]


def _json_script(obj) -> str:
    # `</` ne doit jamais fermer la balise script hote.
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def render_ui_playground() -> str:
    from app.web_hub.htmx_helpers import htmx_form, htmx_layout

    cat = catalogue()
    retires = len(_CATALOGUE) - len(cat)
    note_retires = (f'<p class="nk-muted" data-testid="pg-retires">{retires} composant(s) retiré(s) : '
                    "classe absente de /static/nokido.css.</p>") if retires else ""
    generation = htmx_form(
        fields=[{"name": "description", "label": "Description", "type": "text",
                 "value": "Tableau des dernieres veilles avec colonnes theme/n_ingested/age"}],
        action_url="/ui/generate", submit_label="Générer", target="#result")
    body = f"""<header class="nk-console-head">
  <div class="nk-console-title"><strong>UI Playground</strong><span>composer · prévisualiser · exporter (style :8766)</span></div>
</header>
<main class="nk-console-main"><div class="nk-wrap">
<script type="application/json" id="pg-catalogue">{_json_script(cat)}</script>
<div class="nk-pg">
  <section>
    <h3 class="laforge-card-title">Composants</h3>
    <div class="nk-pg-palette" data-testid="pg-palette"></div>
    <p class="nk-muted" style="font-size:11px">Classes de <code>/static/nokido.css</code> uniquement.</p>
    {note_retires}
  </section>
  <section>
    <h3 class="laforge-card-title">Composition</h3>
    <div class="nk-pg-list" data-testid="pg-canvas">
      <p class="nk-muted" data-testid="pg-vide">Aucun composant : choisis-en un dans la palette.</p>
    </div>
    <div class="laforge-card" data-testid="pg-inspector">
      <p class="nk-muted">Sélectionne un composant pour éditer ses propriétés.</p>
    </div>
  </section>
  <section>
    <h3 class="laforge-card-title">Aperçu</h3>
    <div class="laforge-card nk-pg-preview" data-testid="pg-preview"></div>
  </section>
</div>
<section style="margin-top:16px">
  <h3 class="laforge-card-title">Export</h3>
  <div class="nk-pg-tools">
    <button type="button" class="laforge-btn" data-testid="pg-export-html">HTML</button>
    <button type="button" class="laforge-btn laforge-btn-ghost" data-testid="pg-export-json">JSON</button>
    <button type="button" class="laforge-btn laforge-btn-ghost" data-testid="pg-copy">Copier</button>
    <button type="button" class="laforge-btn laforge-btn-ghost" data-testid="pg-download">Télécharger .html</button>
    <button type="button" class="laforge-btn laforge-btn-ghost" data-testid="pg-import">Importer le JSON</button>
    <button type="button" class="laforge-btn laforge-btn-danger" data-testid="pg-clear">Tout effacer</button>
    <span class="nk-pg-status" data-testid="pg-status" role="status" aria-live="polite"></span>
  </div>
  <textarea class="laforge-input nk-pg-code" data-testid="pg-export" spellcheck="false"
    aria-label="Code exporté ou JSON à importer"></textarea>
</section>
<details style="margin-top:16px">
  <summary class="laforge-card-title">Génération assistée (LLM, POST /ui/generate)</summary>
  <div class="nk-grid-2" style="margin-top:10px">
    <div>{generation}</div>
    <div id="result" class="laforge-card" style="min-height:120px"><em class="nk-muted">Le composant généré apparaîtra ici…</em></div>
  </div>
</details>
</div></main>
<script src="/static/ui_playground.js" defer></script>"""
    return htmx_layout("UI Playground", body)


__all__ = ["catalogue", "render_ui_playground"]
