## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- PDF: <https://aclanthology.org/2026.findings-emnlp.227.pdf> [PDF ](https://aclanthology.org/2026.findings-emnlp.227.pdf "Open PDF of 'Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon LLM Agents'")[Cite ](https://aclanthology.org/2026.findings-emnlp.227/ "Open dialog for exporting citations")[Search ](https://www.semanticscholar.org/search?+q=Aligning+Progress+and+Feasibility%3A+A+Neuro-Symbolic+Dual+Memory+Framework+for+Long-Horizon+LLM+Agents "Search for 'Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon LLM Agents' on Semantic Scholar")[ Fix data](https://aclanthology.org/2026.findings-emnlp.227/ "Correct problems with title, author list, and abstract") * * * ##### Export citation * [BibTeX](https://aclanthology.org/2026.findings-emnlp.227/#citeBibtex) * [MODS XML](https://aclanthology.org/2026.findings-emnlp.227/#citeMods) * [Endnote](https://aclanthology.org/2026.findings-emnlp.227/#citeEndnote) * [Preformatted](https://aclanthology.org/2026.findings-emnlp.227/#citeMarkdown) ``` @inproceedings{wen-etal-2026-aligning, title = "Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon {LLM} Agents", author = "Wen, Bin and Zhang, Ruoxuan and Chen, Yang and Xie, Hongxia and Guo, Lan-Zhe", editor = "Lee, Hung-Yi and Dev, Sunipa and Li, Jessy and Elliott, Desmond", booktitle = "Findings of the {A}ssociation for {C}omputational {L}inguistics: {EMNLP} 2026", month = oct, year = "2026", address = "Budapest, Hungary", publisher = "Association for Computational Linguistics", url = "https://aclanthology.org/2026.findings-emnlp.227/", doi = "10.18653/2026.findings-emnlp.227", pages = "4767--4791", ISBN = "979-8-89176-462-0", abstract = "Large language models (LLMs) have demonstrated strong potential in long-horizon decision-making tasks, such as embodied manipulation and web interaction. (source: https://aclanthology.org/2026.findings-emnlp.227/)
- Download as File Copy to Clipboard ##### Markdown (Informal) [Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon LLM Agents](https://aclanthology.org/2026.findings-emnlp.227/) (Wen et al., Findings 2026) * [Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon LLM Agents](https://aclanthology.org/2026.findings-emnlp.227/) (Wen et al., Findings 2026) ##### ACL * Bin Wen, Ruoxuan Zhang, Yang Chen, Hongxia Xie, and Lan-Zhe Guo. (source: https://aclanthology.org/2026.findings-emnlp.227/)
- [Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon LLM Agents](https://aclanthology.org/2026.findings-emnlp.227/). (source: https://aclanthology.org/2026.findings-emnlp.227/)
- Anthology ID: 2026.findings-emnlp.227 Volume: [Findings of the Association for Computational Linguistics: EMNLP 2026](https://aclanthology.org/volumes/2026.findings-emnlp/) Month: October Year: 2026 Address: Budapest, Hungary Editors: [Hung-Yi Lee](https://aclanthology.org/people/hung-yi-lee/), [Sunipa Dev](https://aclanthology.org/people/sunipa-dev/unverified/), [Jessy Li](https://aclanthology.org/people/jessy-li/unverified/), [Desmond Elliott](https://aclanthology.org/people/desmond-elliott/) (source: https://aclanthology.org/2026.findings-emnlp.227/)
- Code is available at \url{https://github.com/LAMDA-NeSy/DualMemory}." } ``` Download as File Copy to Clipboard ``` <?xml version="1.0" encoding="UTF-8"?> <modsCollection xmlns="http://www.loc.gov/mods/v3"> <mods ID="wen-etal-2026-aligning"> <titleInfo> <title>Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Horizon LLM Agents</title> </titleInfo> (source: https://aclanthology.org/2026.findings-emnlp.227/)

## NOKIDO_EXISTING
- `app/forge_signal_atlas.py:470` findings
- `app/forge_signal_coupling.py:711` findings
- `app/Nokido.py:3` LLM
- `app/Nokido.py:1366` LLM

## EVIDENCE
- [OBSERVED] « PDF: <https://aclanthology.org/2026.findings-emnlp.227.pdf> [PDF ](https://aclanthology.org/2026.findings-emnlp.227.pdf "Open PDF of 'Aligning Progress and Feasibility: A Neuro-Symbolic Dual Memory Framework for Long-Hor » extrait verbatim des fragments complets (rag_chunks) (source: wj_9989faf007)
- [OBSERVED] score deterministe 78/100 = nouveaute 30 + pertinence 14 (cos moyen top-3 0.571, embedder local BGE-M3) + vivant 20 + densite technique 8 + source 6, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_9989faf007_robustness_augmentation_llm_findings_emn_2026-12-01.md@f4424e48004d)
- [OBSERVED] 4 emplacement(s) du code relie(s) par introspect, existence verifiee sur disque (source: app/forge_signal_atlas.py:470)

## GAPS
- mot-cle « type » sans emplacement correspondant dans le code cite
- mot-cle « namePart » sans emplacement correspondant dans le code cite
- mot-cle « Memory » sans emplacement correspondant dans le code cite
- mot-cle « Feasibility » sans emplacement correspondant dans le code cite
- mot-cle « Progress » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.571, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_9989faf007 par la voie deterministe de l'organe
