"""Read-only model suggestions for specification drafts. Never select a quote or contact a service."""
from .catalog import KINDS, norm, similarity
from .commands import fields
from .money import Clarify


def option(kind,part,score=None):
    values=fields(kind,part)
    return dict(name=part["name"],values=values,score=score)


def lookup(catalog,kind,query,offset=0):
    if (kind not in KINDS or not isinstance(query,str) or not norm(query) or len(query)>150
            or type(offset) is not int or offset<0):
        raise Clarify("부품 종류와 제품명을 확인하세요.")
    query=query.strip()
    hit=catalog.resolve(kind,query)
    if hit["status"]=="exact":
        return dict(status="exact",items=[option(kind,hit["items"][0],100)],total=1)

    # Only reuse known example specifications for explicit model input. Leave
    # the installed catalogue and every saved build untouched.
    extras=[]
    if kind in ("psu","case"):
        from .desktop_example import ENCLOSURE
        from .comparison_models import EXTRAS
        q=norm(query)
        for data in (ENCLOSURE[kind],*EXTRAS[kind]):
            name=data["label"]
            key=norm(name)
            if key in catalog.exact[kind]:
                continue
            item=dict(name=name,values=dict(data),score=round(similarity(q,key),2))
            if q==key:
                return dict(status="exact",items=[item],total=1)
            extras.append(item)

    # The correction list is complete even when it exceeds a page of substring matches.
    choices=[option(kind,p,p["score"]) for p in hit["items"]]
    choices.extend(p for p in extras if p["score"]>=90)
    if choices:
        choices.sort(key=lambda p:(-p["score"],p["name"]))
        return dict(status="select",items=choices,total=len(choices))
    page=catalog.browse(kind,query,offset)
    items=[option(kind,catalog.parts[p["id"]]) for p in page["items"]]
    partial=[p for p in extras if norm(query) in norm(p["name"])]
    start=max(0,offset-page["total"])
    items.extend(partial[start:start+50-len(items)])
    total=page["total"]+len(partial)
    return dict(status="partial" if total else "none",items=items,total=total)
