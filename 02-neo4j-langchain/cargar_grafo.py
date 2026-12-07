"""PASO 1: cargar el grafo de GraphRAG en Neo4j.

Idea: las tablas de GraphRAG ya SON un grafo.
  - cada fila de entities.parquet       -> un NODO   (:Entidad)
  - cada fila de relationships.parquet  -> una ARISTA [:RELACIONADO_CON]

Se corre desde esta carpeta:
    ..\\.venv\\Scripts\\python cargar_grafo.py
"""

import os

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()  # lee NEO4J_URI, NEO4J_USER y NEO4J_PASSWORD del archivo .env

OUTPUT = "../01-graphrag-microsoft/output"

entities = pd.read_parquet(f"{OUTPUT}/entities.parquet")
relationships = pd.read_parquet(f"{OUTPUT}/relationships.parquet")

driver = GraphDatabase.driver(
    os.environ["NEO4J_URI"],
    auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
)

with driver.session() as session:
    # 1) Un nombre de entidad no se puede repetir
    session.run(
        "CREATE CONSTRAINT entidad_nombre IF NOT EXISTS "
        "FOR (e:Entidad) REQUIRE e.nombre IS UNIQUE"
    )

    # 2) Nodos. MERGE = "crealo si no existe", asi puedes correr el script varias veces
    nodos = [
        {
            "nombre": row["title"],
            "tipo": row["type"],
            "descripcion": row["description"],
            "degree": int(row["degree"]),
        }
        for _, row in entities.iterrows()
    ]
    session.run(
        """
        UNWIND $nodos AS n
        MERGE (e:Entidad {nombre: n.nombre})
        SET e.tipo = n.tipo, e.descripcion = n.descripcion, e.degree = n.degree
        """,
        nodos=nodos,
    )

    # 3) Aristas
    aristas = [
        {
            "origen": row["source"],
            "destino": row["target"],
            "descripcion": row["description"],
            "peso": float(row["weight"]),
        }
        for _, row in relationships.iterrows()
    ]
    session.run(
        """
        UNWIND $aristas AS a
        MATCH (o:Entidad {nombre: a.origen})
        MATCH (d:Entidad {nombre: a.destino})
        MERGE (o)-[r:RELACIONADO_CON]->(d)
        SET r.descripcion = a.descripcion, r.peso = a.peso
        """,
        aristas=aristas,
    )

    # 4) Comprobacion
    n = session.run("MATCH (e:Entidad) RETURN count(e) AS c").single()["c"]
    r = session.run("MATCH ()-[r:RELACIONADO_CON]->() RETURN count(r) AS c").single()["c"]
    print(f"Cargado en Neo4j: {n} nodos y {r} relaciones")

driver.close()
