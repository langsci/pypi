# bibnouns: what was dropped, moved or left to a rule (2026-11-24)

Decided with the maintainer while the lists of `langsci/bib/bibnouns.py` were audited against 993 bib files (`notes/bibnouns_review/`). The protection only puts braces around letters that are capitalised already; it never turns a lower case letter into a capital.

## Fences against these strings coming back

- `bibnouns.EXCLUDES` holds every string below that was dropped (137 strings, with the reason as a comment). They are in no list; `bibpatterns.PRESERVATIONPATTERN` leaves them out even if somebody adds them to a list again; `tests/test_bibnouns_dropped.py` fails if a list contains one, if the pattern protects one, or if a protection that was moved or made redundant has gone.
- `notes/bibnouns_review/build_sets.py` puts the strings of `EXCLUDES` into set D (`set_D_dropped_on_purpose.tsv`) and never proposes them again.
- To bring one back on purpose: delete it from `EXCLUDES`, add it to a list, and say why here.

## Dropped (in `EXCLUDES`)

### common words: capitalised only by title-case styling, protecting them would keep a capital that nobody chose (33)

Alto, Bottom, Dative, Emigrants, Fantasy, Festschrift, Files, Folklore, Graph, Humanities, Hundred, Illustrations, Kappa, Key, Machine, Migrations, Morphosyntax, Motion, Neutral, Neutralization, Posse, Poster, Romantic, Rules, Schwa, Sonorants, Surface, Tales, Version, Visualization, Warps, Wave, Years

### Slave: a language, but the common word is far more frequent (1)

Slave

### words of other languages that are lower case there: Português, Italiana, Indiens, Noroeste, Histoire (5)

Histoire, Indiens, Italiana, Noroeste, Português

### conferences are not protected by bibnouns (a separate pattern does Conference|Workshop on ...) (7)

Actas, Atti, Evolang, GLDV-Conference, Icetod, Interspeech, Nodalida

### typos, fragments and an entry in lower case (10)

Gujarai, Konversations, Popul, Schaupiel, Stimm, Stokholm, Theroy, Ukranian, Westjid, cherokee

### odd transliterations and other strings of single titles (51)

Almone, Ashret, Babele, Babli, Bagh-o-Bahaar, Bagrifn, Beḥinatan, Galac, Gengo, Gengochizu, Geshikhte, Heiyô, Hinoki, Hôhô, Induk, Kotoba, Kyoju, Kyôju, Leshonenu, Livelli, Mago, Mokum, Morrocco, Muette, Mulamuds, Nay, Nordisk, Osnovy, Ossi, Peristân, Pneumotachograph, POS-tagged, Rajas, Rajdeu, Riflessioni, Roe, Sefar, Shahi, Siin, Stxolilal, Taparahi, Tette, Tohfa-e-Dil, Tussentaal, Vaz, Verkenning, Westgermaanse, Wàogdgò, Yekl, Yerushalmi, Zoeloe-grammatika

### entries of one or two letters whose lower case form is a common word: To, La, E, ... (27)

As, Be, E, En, Ga, Ha, Ir, Ka, Ku, La, Le, Na, No, Od, Ro, Se, Si, So, To, U, We, Wh, Wo, Ya, Ye, Yi, Yu

### leftovers of the dissolved `OCCURREDREPLACEMENTS` that fit no category (3)

Nano, Phoca, Swish

## Dropped because a rule protects them anyway (44, not in `EXCLUDES`)

Words with a capital after the first letter are braced by `bibtools.protect` (`bibpatterns.has_inner_capital`; a capital that begins a part of a hyphenated word does not count), so the entries were redundant: ArcGIS, BalkaNet, BEAUti, BildungBiografie, BootCaT, BrE, ChaSen, ChiS, ciCewa, CoreNLP, CroCo, CrossTowns, DIalektgrenzen, ERPs, EXMARaLDA, GIVENness, GOing, ICLaVE, IVth, LCAAJ, LinES, LinGO, McDavid, McMahon, MetricsM, MetricsMATR, MiGro, mtDNA, NPs, SchweizerDeutschen, SciTex, SiSwati, SplitsTree, TIGERSearch, TransLIT, VIIth, VIIèmes, WH, WordNet, XIIème, XIth, XIVth, XVIth, XVth, XXIVèmes, XXVèmes, YouTube

## Moved

- `CONTINENTNAMES` and `OCEANNAMES` are now part of `GEOGRAPHY`; `COUNTRIES` was renamed `GEOGRAPHY`.
- All months and days of the week (English and German) are in the new list `CALENDAR`.
- `Mikro` is in `GERMANWORDS`; `Roman`, `Creole`, `Creoles`, `Pidgin`, `Pidgins`, `Englishes`, `Englishness`, `Welshness` and `Babel` are in `LANGUAGENAMES`; `Neanderthal`, `Querétaro` and the directions (East, North, South, West and their forms, also those that Glottolog had in `LANGUAGENAMES`) are in `GEOGRAPHY`; `Pāli` is in `LANGUAGENAMES`, `Querétaro` in `GEOGRAPHY`; all entries of all lists are in Unicode NFC (the decomposed forms were merged with the precomposed ones), so input files have to be normalized to NFC before the titles are matched; `August` is no language name (removed there, it is in `CALENDAR`).
- `OCCURREDREPLACEMENTS` is dissolved: its entries went to `PERSONS`, `ORGANISATIONS`, `RELIGION` (also `Wyclifite`), `GERMANWORDS`, `GEOGRAPHY` (also `Aboriginal`, `Carry-the-Kettle`), `CITIES`, `LANGUAGENAMES` (also `Singlish`) or `CALENDAR`; `Nano`, `Phoca`, `Swish` fit nowhere and are in `EXCLUDES`.
- German words moved into `GERMANWORDS` (also the German names of places and languages).

## Kept on purpose, although they are common words

The directions (now in `GEOGRAPHY`): somebody who capitalised them meant a name (West Africa). Wrongly keeping such a word in a title in Title Case is accepted. The names of bibnouns are applied to every title, also to those in Title Case: that is what keeps their capitals there.
