# Aprendiendo GraphRAG: del texto al grafo de conocimiento

Prueba de concepto en dos partes para entender cómo se pasa de **texto no estructurado** a un **grafo de conocimiento** y cómo se le hacen preguntas, usando **AWS Bedrock** como proveedor de LLM.

| Parte | Carpeta | Qué hace |
|---|---|---|
| 1 | [`01-graphrag-microsoft/`](01-graphrag-microsoft) | La librería oficial `graphrag` de Microsoft: indexa texto y responde con búsqueda *local* y *global*. |
| 2 | [`02-neo4j-langchain/`](02-neo4j-langchain) | Carga ese mismo grafo en **Neo4j** y lo consulta en lenguaje natural con **LangChain** (texto a Cypher). |

> **Los datos son 100% ficticios.** La empresa "Nimbus Pay" y todas las personas del corpus (`01-graphrag-microsoft/input/`) fueron inventadas para esta práctica. Cualquier parecido con personas reales es coincidencia.

---

## Qué aprendí

### 1. GraphRAG convierte texto en tablas relacionadas, usando un LLM

La entrada son archivos de texto comunes. GraphRAG no es una base de datos: es un **pipeline** que le pide a un LLM que lea el texto y construya la estructura.

```
.txt  ->  chunks  ->  LLM extrae entidades y relaciones  ->  tablas  ->  grafo  ->  comunidades  ->  reportes
```

El resultado es un conjunto de tablas (`.parquet`) en `output/`, relacionadas entre sí por ids:

| Tabla | Qué contiene |
|---|---|
| `entities` | Los **nodos**: personas, sistemas, equipos, eventos... |
| `relationships` | Las **aristas**: quién se conecta con quién y por qué. |
| `text_units` | Los trozos de texto originales (permiten citar la fuente). |
| `communities` / `community_reports` | Grupos de nodos muy conectados y su resumen. |

Ejemplo real: la frase *"Tomás Ayala detectó el problema y avisó a Rodrigo Villalba"* terminó como una fila de `relationships` entre dos nodos.

### 2. No se escribe código: se configura

Con la librería casi todo es configuración:

- `settings.yaml`: modelo, tamaño de chunks, tipos de entidad.
- `prompts/*.txt`: las instrucciones que recibe el LLM en cada paso. Los genera `graphrag init` y funcionan por defecto; solo se editan para mejorar la calidad.
- Dos comandos: `graphrag index` (construye el grafo) y `graphrag query` (pregunta).

### 3. Comunidades y los dos tipos de búsqueda

Un algoritmo (Leiden, **sin LLM**) agrupa los nodos muy conectados en *comunidades*, con niveles jerárquicos (como países y provincias). Luego el LLM escribe un reporte de cada una.

| Búsqueda | Sirve para | Cómo funciona |
|---|---|---|
| **local** | Preguntas concretas con varios saltos ("¿quién resolvió el incidente y cómo afectó a Frontera?") | Parte de las entidades y recorre sus relaciones. |
| **global** | Preguntas amplias ("¿cuáles son los riesgos de la empresa?") | Lee los reportes de comunidad en vez de buscar trozos de texto. |

### 4. Un grafo ya construido se puede llevar a Neo4j

Las tablas de GraphRAG **ya son un grafo**: cada fila de `entities` pasa a ser un nodo y cada fila de `relationships` una arista. `02-neo4j-langchain/cargar_grafo.py` lo hace con `MERGE`, así que se puede repetir sin duplicar datos.

### 5. Texto a Cypher: el LLM no ve tus datos, solo el esquema

`GraphCypherQAChain` traduce la pregunta a una consulta **Cypher** (el lenguaje de consultas de Neo4j, como SQL pero dibujando patrones de conexiones), la ejecuta y redacta la respuesta.

El aprendizaje más valioso fue ver **por qué falló** en las primeras pruebas. El LLM conoce el esquema pero no el contenido, y rellena lo que no sabe inventando:

| Intento | Qué inventó el LLM | Realidad en el grafo |
|---|---|---|
| 1 | `descripcion: "detectó"` (igualdad exacta) | Frases completas en inglés: *"...detected the problem and notified..."* |
| 2 | `tipo = "INCIDENTE"` | El valor real es `"EVENT"` |

En ambos casos Neo4j devolvió `[]` sin error, y el LLM respondió "no tengo información". **Es un fallo silencioso**: el dato existía, pero la consulta no lo encontró. La solución fue darle reglas sobre cómo es el grafo en un prompt propio (`CYPHER_PROMPT` en `preguntar.py`).

---

## Limitaciones y problemas encontrados

Documentarlos es parte de lo aprendido:

- **Entidades duplicadas.** El mismo concepto aparece como varios nodos: `PLATAFORMA`, `PLATAFORMA TEAM`, `EQUIPO PLATAFORMA`; `INCIDENT DEL 14 DE MARZO DE 2025` y `MARZO INCIDENT`. Mezclar español e inglés en los prompts lo empeora. Mejora posible: `graphrag prompt-tune` o traducir/adaptar los prompts.
- **La búsqueda global puede alucinar.** En una respuesta afirmó que un equipo "falló" en pruebas de carga cuando el texto solo decía que las haría en adelante, y escribió "Sentinel" en vez de "Centinela". Hay que contrastar siempre con las fuentes.
- **Todas las relaciones son del mismo tipo** (`RELACIONADO_CON`) y el significado vive en un campo de texto. Por eso las consultas Cypher son frágiles. Mejora posible: relaciones con tipo (`DETECTO`, `REPORTA_A`, `LIDERA`).
- **El prompt manual no escala.** Listar a mano los valores válidos funciona en un grafo de 33 nodos, no en uno grande. Alternativas: ejemplos de pregunta y Cypher en la variable `{examples}`, o inyectar automáticamente los valores distintos de cada propiedad.
- **`allow_dangerous_requests=True`** es obligatorio en `GraphCypherQAChain`: el LLM escribe consultas que se ejecutan en tu base. Usar solo en local o con un usuario de **solo lectura**.

---

## Trucos de configuración que costaron tiempo

**GraphRAG + Bedrock.** `graphrag` exige un `api_key`, pero LiteLLM lo interpreta como *bearer token* de Bedrock y falla con `Invalid API Key format`. Se resuelve sobrescribiéndolo con `null` en `call_args` (que se mezcla después del `api_key`), para que use las credenciales del perfil AWS:

```yaml
completion_models:
  default_completion_model:
    model_provider: bedrock
    model: us.anthropic.claude-haiku-4-5-20251001-v1:0
    api_key: unused
    call_args:
      api_key: null
      aws_profile_name: ${AWS_PROFILE_NAME}   # se lee del archivo .env
      aws_region_name: us-east-1
```

**Tamaño de vectores.** Titan Embed v2 genera vectores de **1024** dimensiones, pero GraphRAG asume 3072 (OpenAI). Hay que indicar `vector_size: 1024` en `vector_store`.

**Neo4j + LangChain necesita APOC.** `Neo4jGraph` falla con `apoc.meta.data ... not found` si el contenedor no tiene el plugin. En PowerShell las comillas dobles se pierden y Docker recibe `[apoc]` (JSON inválido), así que hay que escaparlas: `'NEO4J_PLUGINS=[\"apoc\"]'`.

---

## Cómo reproducirlo

Requisitos: Python 3.10+, Docker, y acceso a modelos de Bedrock (Claude y Titan Embed) con un perfil de AWS configurado.

```powershell
# 1) Entorno (un solo .venv compartido en la raiz)
python -m venv .venv
.\.venv\Scripts\python -m pip install graphrag boto3 pyvis neo4j langchain-neo4j langchain-aws python-dotenv

# 2) Parte 1: GraphRAG
aws sso login --profile <TU_PERFIL_AWS>
cd 01-graphrag-microsoft
Copy-Item .env.example .env                      # poner AWS_PROFILE_NAME=<TU_PERFIL_AWS>
..\.venv\Scripts\graphrag index --root .
..\.venv\Scripts\graphrag query --root . --method local  "¿Quién es Tomás Ayala y por qué es un riesgo?"
..\.venv\Scripts\graphrag query --root . --method global "¿Cuáles son los principales riesgos de la empresa?"
..\.venv\Scripts\python ver_grafo.py             # genera grafo.html (grafo interactivo)

# 3) Parte 2: Neo4j + LangChain
docker run -d --name poc-neo4j -p 7474:7474 -p 7687:7687 `
  -e NEO4J_AUTH=neo4j/<TU_PASSWORD_8+_CARACTERES> `
  -e 'NEO4J_PLUGINS=[\"apoc\"]' -v poc-neo4j-data:/data neo4j:5

cd ..\02-neo4j-langchain
Copy-Item .env.example .env                      # completar contrasena de Neo4j y AWS_PROFILE_NAME
..\.venv\Scripts\python cargar_grafo.py
..\.venv\Scripts\python preguntar.py "¿Quién detectó el problema en el incidente y a quién avisó?"
```

Versiones usadas: `graphrag 3.3.0`, `langchain-neo4j 0.11.0`, `langchain-aws 1.10.0`, `neo4j 6.4.1`, Python 3.13.

## Estructura

```
.
├── 01-graphrag-microsoft/
│   ├── input/            textos ficticios de entrada
│   ├── prompts/          prompts generados por graphrag init
│   ├── settings.yaml     configuracion (Bedrock)
│   ├── .env.example      plantilla con el perfil de AWS
│   └── ver_grafo.py      grafo interactivo con pyvis
├── 02-neo4j-langchain/
│   ├── cargar_grafo.py   tablas de GraphRAG -> Neo4j
│   ├── preguntar.py      preguntas en lenguaje natural (texto a Cypher)
│   └── .env.example      plantilla de credenciales (Neo4j y perfil de AWS)
└── .gitignore            ignora .venv, .env, output/, cache/ y logs/
```

`output/`, `cache/` y `logs/` no se versionan: se regeneran con `graphrag index`.

## Próximos pasos

- Resolver las entidades duplicadas (`graphrag prompt-tune` o prompts en un solo idioma).
- Cargar a Neo4j relaciones con tipo en vez de un único `RELACIONADO_CON`.
- Agregar ejemplos de pregunta y Cypher (`{examples}`) al prompt.
- Probar las búsquedas `drift` y `basic` de GraphRAG.
- Aplicarlo a datos propios: columnas de texto libre de una base relacional (tickets, comentarios), no sus tablas con claves foráneas.
