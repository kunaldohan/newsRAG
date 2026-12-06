# NewsRAG

NewsRAG is a solo Python project for searching and summarizing news from RSS feeds. Ask a question, narrow it by category, publisher, or date, and get a short summary with links to the original articles. The dashboard uses Streamlit, and FastAPI exposes the same search as an HTTP endpoint.

## Run it locally

Use Python 3.11 and open a terminal in the folder containing `run.py`. From the folder containing the Dockerfile, run `cd news-rag` first.

**Windows PowerShell**

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --ingest
.\.venv\Scripts\python.exe run.py
~~~

**macOS or Linux**

~~~bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --ingest
.venv/bin/python run.py
~~~

Open **http://localhost:8501** for the dashboard and **http://localhost:8000/docs** for the interactive API docs. The first import fetches live RSS feeds and downloads the embedding model if it is missing from the local cache. You can start just the dashboard with `python run.py --frontend` or just the API with `python run.py --api` using your virtual environment's Python.

### Optional Ollama summaries

If Ollama is installed, start it and pull the default model in a terminal.

~~~sh
ollama pull qwen2.5:7b-instruct
~~~

Run `ollama serve` in a separate terminal if the Ollama service is stopped. The app uses `http://localhost:11434` by default. Set `OLLAMA_MODEL`, `OLLAMA_BASE_URL`, or `OLLAMA_API_KEY` in the environment or in a `.env` file in the app directory to use another configuration. If generation fails, the app shows a rule-based summary made from the retrieved headlines and previews.

### Refresh the news

Use **Fetch Latest News** in the dashboard, rerun `python run.py --ingest`, or call `POST /ingest`. The API responds while ingestion runs in the background. The scheduler in `scheduler/update_news.py` is opt-in through `start_scheduler()`. The normal launcher starts the two web services. Run one ingestion at a time when using multiple processes with the same local data files.

## How it works

~~~text
Ingestion  RSS feeds → clean and classify → SQLite article records
                                                        ↓
                                       article embeddings → ChromaDB

Search     user query → infer filters → embed query → ChromaDB matches
                                                        ↓
               summary and source links ← article previews from SQLite
~~~

1. **Import news.** The app reads titles, descriptions, dates, and links from configured RSS feeds. It cleans the description and counts topic keywords to assign a category. When none match, it uses the feed's default category. SQLite uses the URL to identify duplicate articles.
2. **Index articles.** The BGE embedding model converts each title and the start of its description to a vector. ChromaDB stores that vector with the SQLite article ID, so the app can retrieve the record later. A repeat ingestion indexes missing vectors, including articles that SQLite saved before a previous indexing failure.
3. **Find matches.** The same model embeds the query. The parser can infer a category, publisher, or date range from phrases like “TechCrunch in the last 7 days.” Explicit filters take priority. ChromaDB uses cosine distance to rank eligible articles, and SQLite provides the matching article records. If the index returns no usable matches, the app tries recent SQLite records within the same filters. The default fallback window is seven days.
4. **Generate the summary.** The app puts up to five article previews, publisher names, and URLs into an Ollama prompt. The prompt asks the model to ground claims in those previews and attribute developments to their sources. The dashboard shows links so readers can check the original coverage.

The local files are `news_rag.db` for article records and `chroma_db/` for the vector index. The embedding model is `BAAI/bge-small-en-v1.5`. By default a search requests 10 candidates and returns up to five articles with the summary.

## Code map

| Where | What to explain |
| --- | --- |
| [run.py](news-rag/run.py) | Starts the dashboard, API, or one-time ingestion. |
| [scheduler/update_news.py](news-rag/scheduler/update_news.py) | Coordinates the RSS import and fills in missing vectors. |
| [ingestion/](news-rag/ingestion/) | Defines RSS feeds, parses entries, cleans text, and classifies articles. |
| [database/](news-rag/database/) | Stores article records and supports filters and counts. |
| [embeddings/](news-rag/embeddings/) | Encodes text and queries the ChromaDB index. |
| [retrieval/search_pipeline.py](news-rag/retrieval/search_pipeline.py) | Runs the shared filter, retrieve, and summarize flow. |
| [llm/](news-rag/llm/) | Builds the prompt, calls Ollama, and provides a rule-based fallback. |
| [api/main.py](news-rag/api/main.py) and [frontend/streamlit_app.py](news-rag/frontend/streamlit_app.py) | Expose the same search through HTTP and the dashboard. |

## API

| Method | Path | What it returns |
| --- | --- | --- |
| GET | `/health` | SQLite and ChromaDB article counts. |
| POST | `/search` | Summary, matching articles, and the filters used. |
| GET | `/articles` | Recent articles, with optional category, source, and date filters. |
| GET | `/categories` | Available categories. |
| GET | `/sources` | Publishers that have saved articles. |
| GET | `/stats` | Article counts by category and publisher. |
| POST | `/ingest` | Acknowledgment that background ingestion started. |

To try a search, use **POST /search** in the API docs with this body. Actual results depend on the articles available in your local index.

~~~json
{
  "query": "AI announcements from TechCrunch",
  "days": 7,
  "n_results": 10
}
~~~

## Interview walkthrough

**30-second explanation**

> I built NewsRAG to answer questions about news using recent articles. It imports RSS entries into SQLite and puts embeddings in ChromaDB. When someone searches, it turns their question into a vector, retrieves similar articles within their filters, and gives Ollama a few article previews to summarize. The result includes links to the original coverage. If Ollama is unavailable, the app can still display the retrieved headlines and snippets.

**Demo and talking points**

- Start with **Fetch Latest News** or run a one-time import before the demo. Search for a topic with articles in the index, apply a publisher or date filter, and open one of the returned links.
- **Why two stores?** SQLite keeps the article records and supports structured lookups. ChromaDB indexes numerical vectors for similarity search. The shared article ID connects them.
- **What makes this RAG?** The app retrieves article previews at question time and puts them in the prompt as context. The news corpus can change each time ingestion runs.
- **Why use feed descriptions?** They are quick to import and work across publishers. Brief descriptions limit the evidence the model can summarize, especially for detailed questions.
- **How does ingestion recover?** SQLite enforces unique URLs, and each vector is written under its article ID. The next run checks which saved IDs still need a vector.
