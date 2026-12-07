"""Genera grafo.html, un grafo interactivo a partir de las tablas de GraphRAG.

- Cada NODO es una fila de output/entities.parquet
- Cada LINEA es una fila de output/relationships.parquet
- Tamano del nodo = degree (cantidad de vecinos distintos)
- Color del nodo = type
- Pasa el mouse sobre un nodo o linea para ver su descripcion
"""

import pandas as pd
from pyvis.network import Network

entities = pd.read_parquet("output/entities.parquet")
relationships = pd.read_parquet("output/relationships.parquet")

COLORES = {
    "ORGANIZATION": "#4C78A8",
    "PERSON": "#F58518",
    "TEAM": "#54A24B",
    "SYSTEM": "#E45756",
    "PROJECT": "#B279A2",
    "GEO": "#9D755D",
    "EVENT": "#EECA3B",
}

net = Network(height="900px", width="100%", bgcolor="#1e1e1e", font_color="white")
net.barnes_hut(gravity=-8000, spring_length=160)

for _, e in entities.iterrows():
    net.add_node(
        e["title"],
        label=e["title"],
        size=10 + int(e["degree"]) * 2,
        color=COLORES.get(e["type"], "#999999"),
        title=f"{e['title']} ({e['type']})\n\n{e['description'][:400]}",
    )

for _, r in relationships.iterrows():
    net.add_edge(r["source"], r["target"], title=r["description"], color="#888888")

net.write_html("grafo.html")
print(f"Listo: {len(entities)} nodos y {len(relationships)} relaciones -> grafo.html")
print("Leyenda de colores:", ", ".join(f"{k}={v}" for k, v in COLORES.items()))
