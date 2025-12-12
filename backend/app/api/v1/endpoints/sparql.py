from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from rdflib import Graph, URIRef, Literal, Namespace

router = APIRouter()

@router.post("/", summary="SPARQL endpoint (basic)")
async def sparql(body: dict, db: AsyncSession = Depends(get_db)):
    query = body.get("query")
    from app.models.dataset import Dataset
    res = await db.execute(select(Dataset))
    g = Graph()
    NS = Namespace("http://metrics.ug/dataset/")
    for d in res.scalars().all():
        subj = URIRef(f"{NS}{d.id}")
        g.add((subj, URIRef("http://purl.org/dc/terms/title"), Literal(d.title)))
        if d.category:
            g.add((subj, URIRef("http://metrics.ug/terms/category"), Literal(d.category)))
    result = g.query(query)
    rows = []
    for r in result:
        rows.append([str(x) for x in r])
    return {"results": rows}