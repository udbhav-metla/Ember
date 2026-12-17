"""Groups questions that ask the same thing, so a maintainer can answer once and resolve the rest.

TF-IDF cosine over title + opening text, joined with union-find. No model call: it's instant and runs on every
inbox load. shortcut: lexical similarity misses paraphrases with no shared words; upgrade to embeddings if needed.
"""
import math
import re
from collections import Counter

STOP = set("""a an and are as at be but by can do does for from has have how i if in into is it its me my no not of on
or so that the their them then there these this to too was we what when where which who why will with you your
get got use using used im ive dont doesnt cant cannot also just any some all one would could should like
please help thanks thank hi hello issue question problem error bug""".split())


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z][a-z0-9_.+-]{1,}", text.lower())
    return [w.strip(".-") for w in words if w.strip(".-") not in STOP and len(w.strip(".-")) > 2]


def _vectors(docs: list[str]) -> list[dict[str, float]]:
    toks = [Counter(_tokens(d)) for d in docs]
    df = Counter(w for t in toks for w in t)
    n = len(docs)
    out = []
    for t in toks:
        v = {w: (1 + math.log(c)) * (1 + math.log((1 + n) / (1 + df[w]))) for w, c in t.items()}  # +1: shared words still count
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out.append({w: x / norm for w, x in v.items()})
    return out


def _cos(a: dict, b: dict) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def group(items: list[dict], threshold: float = 0.3) -> list[dict]:
    """Returns clusters of 2+ items: [{"id", "label", "items": [ids], "answered": [ids]}].

    Items with status 'answered' join clusters too, so an open question next to an answered twin shows up.
    """
    if len(items) < 2:
        return []
    vecs = _vectors([f"{i['title']} {i['title']} {(i.get('body') or '')[:400]}" for i in items])
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _cos(vecs[i], vecs[j]) >= threshold:
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        ids = [items[m]["id"] for m in members]
        open_ids = [items[m]["id"] for m in members if items[m].get("status") == "new"]
        if not open_ids:
            continue
        # label: the shortest title reads best as the stack's name
        label = min((items[m]["title"] for m in members), key=len)
        out.append({"id": "c:" + ids[0], "label": label, "items": open_ids,
                    "answered": [i for i in ids if i not in open_ids]})
    return sorted(out, key=lambda c: -len(c["items"]))
