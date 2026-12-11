"""NR 06/12 (critique ChatGPT, P1 « decouverte du code et preuve limitees a Python ») : une citation
`proxy_deno/x.ts:symbole` n'etait meme pas reconnue par le jury du code (motif .py seul, resolution par l'AST Python),
et le controle (1) de la promotion ne verifiait que les symboles .py. Une membrane Deno citee restait sans preuve.
Resolution textuelle hors Python : declaration (function/class/const/interface/type/enum, export compris) jusqu'a
l'accolade fermante ; commentaire seul = INTROUVABLE ; ligne -> la declaration qui la contient."""
from nokido_agent.app import forge_watch_agent as W

TS = ('import { x } from "./y.ts";\n'                       # 1
      "\n"                                                   # 2
      "export async function filtrer(req: Request): Promise<Response> {\n"   # 3
      "  if (!req) {\n"                                      # 4
      '    return new Response("}");\n'                      # 5  accolade dans une chaine
      "  }\n"                                                # 6
      '  return new Response("ok");\n'                       # 7
      "}\n"                                                  # 8
      "\n"                                                   # 9
      "export const LIMITE = 42;\n"                          # 10
      "\n"                                                   # 11
      "export class Gardien {\n"                             # 12
      "  garder() { return 1; }\n"                           # 13
      "}\n"                                                  # 14
      "// function fantome() {}\n")                          # 15


def _racine(tmp_path):
    (tmp_path / "proxy_deno").mkdir()
    (tmp_path / "proxy_deno" / "membrane.ts").write_text(TS, encoding="utf-8")
    return tmp_path


def _manifeste(tmp_path, *cites):
    corps = "## 2. NOKIDO_EXISTING\n" + "".join("- [OBSERVED] voir `%s`.\n" % c for c in cites)
    d = W.preuves_de_code(corps, racine=_racine(tmp_path), code_head="abc123")
    return {e["citation"]: e for e in d["manifeste"]}, d


def test_symbole_ts_resolu_jusqu_a_l_accolade(tmp_path):
    m, d = _manifeste(tmp_path, "proxy_deno/membrane.ts:filtrer")
    e = m["proxy_deno/membrane.ts:filtrer"]
    assert e["statut"] == "RESOLU" and (e["debut"], e["fin"]) == (3, 8), e
    assert 'return new Response("ok")' in d["preuves"][e["id"]]


def test_const_et_classe_resolues(tmp_path):
    m, _ = _manifeste(tmp_path, "proxy_deno/membrane.ts:LIMITE", "proxy_deno/membrane.ts:Gardien")
    assert (m["proxy_deno/membrane.ts:LIMITE"]["debut"], m["proxy_deno/membrane.ts:LIMITE"]["fin"]) == (10, 10)
    assert (m["proxy_deno/membrane.ts:Gardien"]["debut"], m["proxy_deno/membrane.ts:Gardien"]["fin"]) == (12, 14)


def test_commentaire_seul_introuvable(tmp_path):
    m, _ = _manifeste(tmp_path, "proxy_deno/membrane.ts:fantome")
    assert m["proxy_deno/membrane.ts:fantome"]["statut"] == "INTROUVABLE"


def test_ligne_ts_donne_la_declaration_englobante(tmp_path):
    m, _ = _manifeste(tmp_path, "proxy_deno/membrane.ts:5", "proxy_deno/membrane.ts:2")
    assert (m["proxy_deno/membrane.ts:5"]["debut"], m["proxy_deno/membrane.ts:5"]["fin"]) == (3, 8)
    assert m["proxy_deno/membrane.ts:2"]["statut"] == "INTROUVABLE"  # ligne vide


def _fiche(cite):
    return ("## NOKIDO_EXISTING\n- `%s` filtre deja\n\n## EVIDENCE\n- [DECLARED] x (preuve: E1)\n\n"
            "## GAPS\n- [UNKNOWN] neant\n\n## DECISION\nvaleur: NOUVEAU\n" % cite)


def test_promotion_confronte_un_symbole_ts(tmp_path):
    r = _racine(tmp_path)
    assert not [x for x in W._controles_promotion(_fiche("proxy_deno/membrane.ts:filtrer"), r) if x.startswith("(1)")]
    m = W._controles_promotion(_fiche("proxy_deno/membrane.ts:fantome"), r)
    assert any("symbole cite absent" in x for x in m), m
