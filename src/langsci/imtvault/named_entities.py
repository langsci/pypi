"""Named entities of an example translation: Wikidata IDs from a GROBID/NERD service, plus their ancestors.

Two files are read from the working directory, on first use (not on import):

- `entitiestitles.json`: Wikidata ID -> label cache
- `closure.csv`: `ancestor<TAB>distance<TAB>descendant` lines, as written by
  `langsci.imtvault.transitiveclosure`

IDs listed in `misextractions` are never returned: they are known misextractions of the
NERD service (radio stations, sitcoms, ... which are not what a linguistic example is about).
"""

import json
import re
from collections import defaultdict

import requests

from langsci.imtvault.misextractions import misextractions


NUMPATTERN = re.compile("[A-Za-z][-0-9]+")  # stuff like M2-34 is not any good

NERD_URL = "http://localhost:8090/service/disambiguate"
ENTITIES_TITLES_FILE = "entitiestitles.json"
CLOSURE_FILE = "closure.csv"

_entitiescache = None
_parentcache = None


def _titles():
    global _entitiescache
    if _entitiescache is None:
        with open(ENTITIES_TITLES_FILE, encoding="utf-8") as titlesfile:
            _entitiescache = json.load(titlesfile)
    return _entitiescache


def _parents():
    """descendant ID -> {ancestor ID: True}"""
    global _parentcache
    if _parentcache is None:
        _parentcache = defaultdict(dict)
        with open(CLOSURE_FILE, encoding="utf-8") as closurefile:
            for line in closurefile:
                ancestor, degree, child = line.strip().split("\t")
                _parentcache[child][ancestor] = True
    return _parentcache


def get_entities(text, nercache=None):
    try:
        cached_entities = nercache[text]
        try:
            return [x for x in cached_entities if x["wdid"] not in misextractions]
        except TypeError:
            list_ = [
                {"label": cached_entities[x][0], "wdid": x}
                for x in cached_entities
                if x not in misextractions
            ]
            nercache[text] = list_
            return list_
    except KeyError:
        pass
    except TypeError:
        print(f"TypeError for {text}")
    # send text to online resolver and retrieve wikidataId's
    if len(text.split()) < 5:  # cannot do NER on less than 5 words
        return []
    rtext = requests.post(NERD_URL, json={"text": text}, timeout=1200).text
    # parse json
    if rtext is None or rtext == "":
        return []
    retrieved_entities = json.loads(rtext).get("entities", [])
    # extract names and wikidataId's
    result = [
        {"wdid": x["wikidataId"], "label": x["rawName"]}
        for x in retrieved_entities
        if x.get("wikidataId")
        and x["wikidataId"] not in misextractions
        and not NUMPATTERN.match(x["rawName"])
        and x["confidence_score"] > 0.4
    ]
    nercache[text] = result
    return result


def get_title(wikidata_ID):
    """label of a Wikidata ID from the cache; None (remembered) if the ID is not cached.

    The old code tried to look unknown IDs up with `wptools`, which was never imported;
    the NameError was swallowed by a bare `except`, so the result was always None.
    """
    titles = _titles()
    try:
        title = titles[wikidata_ID]
    except KeyError:
        title = None
        titles[wikidata_ID] = title
    return title


def get_parent_entities(entities, excludelist=misextractions):
    parents = []
    for entity_d in entities:
        entity = entity_d["wdid"]
        if entity in excludelist:
            continue
        parents += list(_parents()[entity].keys())
    result = [
        {"wdid": parent, "label": get_title(parent)}
        for parent in parents
        if parent not in entities and parent not in excludelist
    ]
    return result
