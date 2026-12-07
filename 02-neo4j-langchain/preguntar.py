"""PASO 2: preguntarle al grafo de Neo4j en lenguaje natural, con LangChain + Bedrock.

Flujo (GraphCypherQAChain):
  1. LangChain lee el ESQUEMA del grafo (que nodos y relaciones existen)
  2. El LLM traduce tu pregunta a una consulta CYPHER
  3. Se ejecuta el Cypher en Neo4j
  4. El LLM redacta la respuesta usando las filas que devolvio Neo4j

Antes de correr:  aws sso login --profile <tu perfil>  (el mismo de AWS_PROFILE_NAME en .env)
Uso:              ..\\.venv\\Scripts\\python preguntar.py "tu pregunta"
"""

import os
import sys

from dotenv import load_dotenv
from langchain_aws import ChatBedrockConverse
from langchain_neo4j import GraphCypherQAChain, Neo4jGraph
from langchain_core.prompts import PromptTemplate

load_dotenv()

pregunta = (
    " ".join(sys.argv[1:])
    or "¿Quién detectó el problema en el incidente y a quién avisó?"
)

CYPHER_PROMPT = PromptTemplate(
    input_variables=["schema", "question", "examples"],
    template="""Task: Generate a Cypher statement to query a graph database.

Schema:
{schema}

Reglas sobre ESTE grafo (muy importante):
1. Los nombres de las entidades están en mayúsculas, por ejemplo "TOMÁS AYALA".
2. La propiedad descripcion de las relaciones es una frase completa en inglés. NUNCA la compares con =, usa "CONTAINS"  (pista: lo que usamos en la consulta de prueba).
3. El tipo de relación siempre es RELACIONADO_CON; el significado está en la propiedad descripcion.
4. Los valores reales para tipo son ORGANIZATION, PERSON, GEO, TEAM, SYSTEM, PROJECT, EVENT

{examples}

Devuelve SOLO la consulta Cypher, sin explicaciones.

Pregunta: {question}""",
)

graph = Neo4jGraph(
    url=os.environ["NEO4J_URI"],
    username=os.environ["NEO4J_USER"],
    password=os.environ["NEO4J_PASSWORD"],
)

llm = ChatBedrockConverse(
    model="us.anthropic.claude-haiku-4-5-20251001-v1:0",
    credentials_profile_name=os.environ["AWS_PROFILE_NAME"],
    region_name="us-east-1",
    temperature=0,  # 0 = respuestas mas deterministas, importante para generar Cypher
)

chain = GraphCypherQAChain.from_llm(
    cypher_prompt=CYPHER_PROMPT,
    llm=llm,
    graph=graph,
    verbose=True,  # imprime el Cypher generado y las filas que devolvio Neo4j
    return_intermediate_steps=True,
    allow_dangerous_requests=True,  # obligatorio: el LLM escribe consultas que se ejecutan en tu DB
)

resultado = chain.invoke({"query": pregunta})
print("\n=== RESPUESTA ===")
print(resultado["result"])
