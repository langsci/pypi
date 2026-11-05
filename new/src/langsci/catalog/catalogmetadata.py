"""Catalog data that is not per book: the ISSN of each series.

Per-book data (metalanguage, object language, editions, license) is in `data/books.csv`, see `langsci.catalog.books`.
"""

# Book IDs; purpose not documented and nothing uses the list. It has duplicates (see notes/findings.md F41).
ROMANCE = [
    236,
    308,
    165,
    27,
    286,
    258,
    16,
    183,
    143,
    200,
    160,
    369,
    358,
    241,
    350,
    358,
    369,
    376,
    382,
    384,
]


SERIES = {
    "Studies in Diversity Linguistics": "2363-5568",
    "Translation and Multilingual Natural Language Processing": "2364-8899",
    "Textbooks in Language Sciences": "2364-6209",
    "Open Generative Syntax": "2568-7336",
    "Empirically Oriented Theoretical Morphology and Syntax": "2366-3529",
    "Studies in Laboratory Phonology": "2363-5576",
    "Topics at the Grammar-Discourse Interface": "2567-3335",
    "Conceptual Foundations of Language Science": "2363-877X",
    "Language Variation": "2366-7818",
    "History and Philosophy of the Language Sciences": "2629-172X",
    "Contact and Multilingualism": "2700-855X",
    "Contemporary African Linguistics": "2511-7726",
    "Open Slavic Linguistics": "2627-8332",
    "Classics in Linguistics": "2366-374X",
    "African Language Grammars and Dictionaries": "2512-4862",
    "Comprehensive Grammar Library": "2749-7798",
    "Phraseology and Multiword Expressions": "2625-3127",
    "Computational Models of Language Evolution": "2364-7809",
    "EuroSLA Studies": "2626-2665",
    "Studies in Caribbean Languages": "2627-1834",
    "Niger-Congo Comparative Studies": "2627-0048",
    "Morphological Investigations": "2567-742X",
    "Research on Comparative Grammar": "2749-781X",
    "Open Germanic Linguistics": "2750-557X",
    "Languages of the Caucasus": "2699-0156",
    "Open Romance Linguistics": "2940-1100",
    "Current Issues in Bilingualism": "2747-9927",
    "Estudios de Lingüística Amerindia / Estudos de Linguística Ameríndia / Studies of Amerindian Linguistics / Études de Linguistique Amérindienne": "2943-0658",
    'Topics in Phonological Diversity': "2943-6540",
    # "Im­ple­ment­ed Gram­mars": "",
    "Advances in Historical Linguistics" : "2943-064X",
    "World Histories of Lexicography and Lexicology" : "3052-993X",
    "Current Issues in Celtic Linguistics" : "3053-030X",
    " Current Issues in Celtic Linguistics" : "3053-030X",
    "Open Text Collections" : "3052-9956",
    "Frame-Based Approaches to Semantics" : "3053-0288"
}
