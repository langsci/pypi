"""Retrieve all superclasses (P279) of a list of Wikidata IDs, recursively, from wikidata.org.

Run in a directory with `superclasses.json` (the cache of everything retrieved so far; the
file must exist, `{}` is fine). IDs from `langsci.imtvault.wikidata_ids` which are not in the
cache are retrieved, and the cache is written back. Needs the optional dependency `wptools`
(`pip install "langsci[wikidata]"`) and network access.

Instances (P31) are only stored for the IDs of the initial list: otherwise we get "class
is instance of metaclass" statements, which we do not want.

IDs in `wikidata_exclude.excludelist` are not followed upwards. Feed the result to
`langsci.imtvault.transitiveclosure`.
"""

import json
import time

from langsci.imtvault.wikidata_exclude import excludelist
from langsci.imtvault.wikidata_ids import wikidata_ids

CACHE_FILE = "superclasses.json"
DELETED_PAGES = ["Q6481826", "Q7504509"]


def fetch_claims(ID):
    """claims of a Wikidata item as a dict, or None if the item cannot be retrieved"""
    import wptools  # optional dependency

    page = wptools.page(wikibase=ID, silent=True, skip=["imageinfo", "labels", "requests"])
    try:
        page.get_wikidata()
    except LookupError:
        return None
    return page.data["claims"]


class SuperclassCrawler:
    """Depth-first retrieval of superclasses.

    `cache` (ID -> {"p31s": ..., "p279s": ...}) is filled in place. `initqueue` holds the IDs
    which the caller will process itself; they are not entered from the recursion.
    """

    def __init__(self, cache, initqueue, fetch=fetch_claims, excluded=excludelist, delay=0.1):
        self.cache = cache
        self.initqueue = initqueue
        self.fetch = fetch
        self.excluded = excluded
        self.delay = delay
        self.queuelength = len(initqueue)

    def _report(self, ID):
        if self.queuelength > 1000:
            print(int(self.queuelength / 1000) * "K", ID)
        elif self.queuelength > 100:
            print(int(self.queuelength / 100) * "C", ID)
        else:
            print(self.queuelength * "Q", ID)

    def _unknown(self, IDs):
        return [
            p
            for p in IDs
            if p not in self.cache and p not in self.initqueue and p not in self.excluded
        ]

    def process(self, ID, first=False):
        """find all classes this ID subclasses and recurse"""
        time.sleep(self.delay)
        self._report(ID)
        # we are working on an item off the queue
        self.queuelength -= 1
        if ID == "novalue":  # wptools returns this string, rather than None
            return
        claims = self.fetch(ID)
        if claims is None:
            return
        # 279 is the code for subclass_of
        p279s = claims.get("P279")
        # 31 is the code for instance_of
        p31s = claims.get("P31") if first else []
        self.cache[ID] = {"p31s": p31s, "p279s": p279s}
        new279s = self._unknown(p279s or [])
        self.queuelength += len(new279s)
        new31s = self._unknown(p31s or [])
        self.queuelength += len(new31s)
        for super_id in new279s:
            self.process(super_id)
        for super_id in new31s:
            self.process(super_id)


def main():
    # read cached info to reduce load on the wikidata server
    with open(CACHE_FILE, encoding="utf-8") as cachefile:
        cache = json.load(cachefile)
    print(len(cache), "cached items")
    # we are only interested in info which is not already in the cache
    initqueue = [x for x in wikidata_ids if x not in cache and x not in DELETED_PAGES]
    crawler = SuperclassCrawler(cache, initqueue)
    print("retrieving parents for %i items from wikidata" % len(initqueue))
    for wikidata_id in initqueue:
        print(wikidata_id)
        crawler.process(wikidata_id, first=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as out:
        out.write(json.dumps(cache, indent=4, sort_keys=True))


if __name__ == "__main__":
    main()
