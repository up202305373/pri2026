# Information Processing and Retrieval (PRI) - Project

**Course:** Master in Informatics Engineering and Computation (M.EIC), FEUP U.Porto

This project builds a searchable corpus of video-game reviews from Steam and Metacritic, indexes it in Apache Solr, and compares two retrieval setups over nine queries covering technical issues, aspect-based opinions, and game comparisons.

| Milestone | Scope | Status |
|--|--|--|
| [1](#milestone-1-data-preparation) | Data preparation | Complete |
| [2](#milestone-2-indexing-and-retrieval) | Indexing and retrieval | Complete |
| [3](#milestone-3-search-system) | Search system | Complete |

## Milestone 1: Data Preparation

The pipeline combines structured game metadata with unstructured textual reviews from two distinct data sources: Steam and Metacritic.

### Data Processing Pipeline

The data extraction and preparation process is fully automated. It normalizes game titles to find overlapping datasets, standardizes date formats, and aggressively filters raw Steam reviews to build a high-quality corpus for indexing.

#### Filtering & Quality Control

To ensure the final dataset is rich in meaningful textual data and suitable for text-based ad-hoc retrieval, the following filters are applied to the raw Steam reviews:

* **Deduplication:** Removes exact duplicate reviews to prevent spam and biased weightings.
* **Length Threshold:** Drops any review with fewer than 300 characters, ensuring documents have enough semantic density for indexing. Furthermore, we require reviews to have at least 40 words, ensuring the sampled reviews are meaningful.
* **Language & Encoding Verification:** Evaluates the character composition, requiring at least 85% of the text to be standard Latin ASCII (a-z, 0-9). To further filter out non-English reviews and corrupted encodings, we ensured the reviews had a considerable amount of english words (at least 50% should be in the Oxford 3000 Word List).
* **Data Sampling:** Limits Steam reviews to a maximum of 500 per game to manage storage footprint and indexing time while maintaining a large, diverse dataset.
* **Metacritic Curation:** Extracts the Metacritic summaries and injects them as distinct review documents.

![pipeline](./milestone1/images/pipelineDiagram.png)
![class](./milestone1/images/classDiagram.png)

### Conceptual Domain Model

The conceptual model centers on a **One-to-Many (1-to-N)** relationship between the physical games and their associated textual reviews.

Both Steam user reviews and Metacritic critical summaries share the `Review` schema. The `source` attribute tracks the origin, allowing for distinct retrieval strategies and query boosting in future milestones.

### Repository Structure & Prerequisites

To run this pipeline, ensure your directory is structured as follows:

```text
.
├── Makefile
├── data/
│   ├── raw/
│   │   ├── Steam/
│   │   │   ├── games.json         # Steam metadata dataset
│   │   │   └── Game Reviews/      # uncompressed Steam reviews
│   │   │       ├── 8980_1910.csv
│   │   │       └── ...
│   │   ├── Metacritic/
│   │   │   └── dataset_metacritic_scraper_2025-02-15.csv
│   │   └── Oxford/
│   │       └── The_Oxford_3000.txt
│   ├── processed/                 # generated corpus and statistics
│   ├── solr_lexical/              # generated lexical update batches (M2)
│   └── solr_semantics/            # generated dense batches + vector cache (M3, gitignored)
├── milestone1/
│   ├── parser.py
│   ├── data_statistics.py
│   ├── splitter.py
│   ├── corpus_analysis.py
│   └── images/
├── milestone2/
│   ├── apply_schema.py
│   ├── prepare_solr.py
│   ├── queries.py
│   ├── evaluate.py
│   ├── schema_basic.json
│   ├── schema_improved.json
│   ├── images/
│   └── results/{basic,improved}/
├── milestone3/
│   ├── app.py                     # HTTP server for the web UI
│   ├── web.py                     # HTML rendering
│   ├── queries.py                 # dense retrieval + negation/direction ranking
│   ├── prepare_solr.py            # chunks reviews, builds embeddings and Solr batches
│   ├── apply_schema.py
│   ├── schema_semantics.json
│   ├── evaluate.py
│   ├── static/
│   ├── templates/
│   ├── images/
│   └── results/
```

**Requirements:**

* Python 3.11+ (tested with 3.15.2 on Windows)
* Python packages: `pip install pandas numpy matplotlib sentence-transformers torch`
* Docker (Docker Desktop on Windows/macOS, Docker Engine on Linux) for the Apache Solr 10 container used in Milestones 2 and 3. The commands below call `docker` directly; prefix them with `sudo` only if your Linux installation requires it.
* GNU Make is optional. The `Makefile` targets assume a Unix shell (`bash`, `rm`, `for`); on Windows use the PowerShell commands in [Running the web UI](#running-the-web-ui) instead.

### Usage

Ensure the raw datasets are placed in their respective `data/raw/` directories. You can then run the entire pipeline and view the resulting dataset statistics using the included Makefile:

```bash
# Run the pipeline and generate statistics
make all

# Or run them individually:
make process
make stats
```

If GNU Make is not available, run the same steps directly:

```bash
python milestone1/parser.py
python milestone1/data_statistics.py
python milestone1/splitter.py
```

### Generated Outputs

Executing the pipeline generates the following outputs:

1. **`Final_Search_Corpus.csv.gz`**: A GZIP-compressed CSV file containing all filtered unstructured textual reviews and their specific metrics (playtime, helpfulness, metascore, source). Compressed to adhere to storage limits while maintaining thousands of textual documents.
2. **`final_games.json`**: A lightweight JSON file containing only the structured metadata (Title, Release Date, Genres, Userscore) for the specific games that successfully passed through the filtering pipeline.
3. **`analysis_output_*.txt`**: A record of the statistics displayed in the user's terminal.

The final dataset includes 456,840 steam reviews and 1,787 Metacritic reviews. Due to its sheer size, we have divided `Final_Search_Corpus.csv.gz` into 3 files, so as to allow their usage in the github environment.

### Datasets & Provenance

This project integrates two distinct datasets to satisfy the requirement of combining structured data with unstructured, rich textual fields.

1. **Steam Reviews Dataset**
   * **Source:** [Mendeley Data - Steam Reviews](https://data.mendeley.com/datasets/jxy85cr3th/2)
   * **Description:** Provides extensive user reviews, playtime metrics, and helpfulness votes from the Steam platform. This serves as our primary source of unstructured textual data for indexing.
   * **Files Used:** `games.json` (metadata) and the nested CSV review files.

2. **Metacritic Games Scrape**
   * **Source:** [Kaggle - Metacritic Games Scrape](https://www.kaggle.com/datasets/zaireali/metacritic-games-scrape)
   * **Description:** Contains structured critical reception data, release dates, and professional summaries for video games.
   * **Files Used:** `dataset_metacritic_scraper_2025-02-15.csv`.

3. **Oxford 3000 Word List**
   * **Source:** [The-Oxford-3000 (Github Repo)](https://github.com/sapbmw/The-Oxford-3000), based on [Oxford Learner's Dictionaries](http://www.oxfordlearnersdictionaries.com/us/wordlist/english/oxford3000/)
   * **Description:** Provides a text file with the 3000 most important English words, one per line.
   * **Files Used:** `The_Oxford_3000.txt`

### Running

```bash
make process   # run the M1 pipeline: build the corpus and final_games.json
make stats     # compute the data characterization from the processed files
make split     # split the review corpus into three files
make clean     # delete processed corpus, metadata and statistics logs
```

## Milestone 2: Indexing and Retrieval

The corpus is indexed in Apache Solr 10 as nested documents: each game is a parent document, and its Steam and Metacritic reviews are child documents under the `_childDocuments_` key. A single collection holds both levels, distinguished by `doc_type`.

Two setups are compared on the same queries:

|Setup|Core|Schema|Review analysis|
|--|--|--|--|
|basic|games_basic|schema_basic.json|text_general|
|improved|games_improved|schema_improved.json|text_en (stopwords, stemming)|

The two setups differ in the analyzer only, as the schemas show. The improved setup also wraps each query in quotes with a slop of 3 (see queries.py), so the comparison of the two setups is not an analyzer-only change.

### Running

```bash
make solr-start             # start the Solr container
make solr-index-basic       # recreate games_basic from schema_basic.json and post the batches
make solr-index-improved    # recreate games_improved from schema_improved.json and post the batches
make solr-count             # print game and review counts for both cores
make solr-stop              # stop the container
```

`data/solr_lexical/` is committed, so the batches do not need to be regenerated. On Windows, use the PowerShell setup in [Running the web UI](#running-the-web-ui); it starts Solr, creates the three cores, applies the schemas and posts the same batches.

### Queries and Evaluation

Nine queries are split across three search scenarios:

| Scenario | IDs | Example queries |
|--|--|--|
| Technical issues | S1-a – S1-c | `won't start`, `crashes boot`, `stuck loading` |
| Aspect-based opinions | S2-a – S2-c | `great soundtrack`, `amazing music`, `best sound` |
| Game comparison | S3-a – S3-c | `original better`, `sequel worse`, `downgrade original` |

Run them against both cores and evaluate the results with:

```bash
python milestone2/queries.py basic       # writes milestone2/results/basic/dump.txt and results.txt
python milestone2/queries.py improved    # writes milestone2/results/improved/dump.txt and results.txt
python milestone2/evaluate.py            # MAP, P@30 and precision-recall curves
```

Relevance is recorded manually in `milestone2/results/<setup>/judgements.txt` on a 0–2 scale (0 = not relevant, 1 = partially relevant, 2 = relevant). `evaluate.py` uses these judgements to compute mean average precision (MAP) and precision at 30 (P@30), and plots 11-point interpolated precision–recall curves.

| Setup | MAP | P@30 |
|--|--|--|
| basic | 0.7261 | 0.6148 |
| improved | 0.7300 | 0.7241 |

![Overall PR curve](./milestone2/images/pr_curve.png)

Per-query curves are available in [`milestone2/images/per_query/`](./milestone2/images/per_query/).

## Milestone 3: Search System

Milestone 3 adds dense retrieval on top of the lexical baselines and a web UI that exposes every setup and the chunk-grouping strategy.

### Retrieval design

* **Review embedding:** each review is split into two 128-token chunks and encoded with `all-MiniLM-L6-v2` (`sentence-transformers`). Vectors are L2-normalised and reused through a cache in `data/solr_semantics/`.
* **Solr field:** `review_vector` is a `solr.DenseVectorField` with 384 dimensions, cosine similarity and HNSW. The same core keeps each chunk's text in `review`, analyzed with `text_en`.
* **Query path:** `queries.py` embeds the query, runs a kNN search (`topK = 2 chunks × 30 results × 10 = 600`), re-ranks the pool with a phrase query over `review` (`reRankWeight=0.1`), then groups chunks back to one result per `review_id`. Grouping by `sum` adds both chunk scores; `max` keeps the best chunk.
* **Setups:** `semantics` is dense kNN + phrase rerank; `negation` penalises reviews whose only matches are negated (`not`, `won't`, ...); `direction` boosts reviews that agree with an original/sequel comparison in the query; `everything` combines both rules. The negation and direction rules are driven by query content rather than query ids, so the same rule applies to every query. Constants live at the top of `milestone3/queries.py`.

### Running the web UI

The UI serves six setups: the two lexical baselines from Milestone 2 (`basic`, `improved`) and the four dense setups above. It highlights query terms, shows retrieval scores and timings, exposes chunk grouping for the dense setups, and expands long reviews.

```powershell
python milestone3/app.py          # http://127.0.0.1:8000
python milestone3/app.py 8080     # if port 8000 is already taken
```

#### One-time Solr setup (Windows / PowerShell)

Run these commands from the repository root. Start the existing container, or create it the first time:

```powershell
docker start pri_solr 2>$null
if ($LASTEXITCODE -ne 0) { docker run --name pri_solr -p 8983:8983 -d solr:10 }

# Wait until Solr answers, then check the status code.
Start-Sleep -Seconds 15
Invoke-WebRequest -UseBasicParsing http://localhost:8983/solr/ | Select-Object StatusCode
```

Create the three cores. If you are re-indexing an existing setup, delete the old cores first:

```powershell
foreach ($core in "games_basic", "games_improved", "games_semantics") {
    docker exec pri_solr solr delete -c $core
}
```

```powershell
docker exec pri_solr solr create -c games_basic
docker exec pri_solr solr create -c games_improved
docker exec pri_solr solr create -c games_semantics
```

Apply the schemas:

```powershell
python milestone2/apply_schema.py games_basic milestone2/schema_basic.json
python milestone2/apply_schema.py games_improved milestone2/schema_improved.json
python milestone3/apply_schema.py games_semantics milestone3/schema_semantics.json
```

Index the committed lexical batches into both lexical cores:

```powershell
foreach ($core in "games_basic", "games_improved") {
    Get-ChildItem data\solr_lexical\games_batch_*.json | Sort-Object Name | ForEach-Object {
        curl.exe --fail-with-body -s -X POST -H "Content-Type: application/json" `
            --data-binary "@$($_.FullName)" "http://localhost:8983/solr/$core/update"
        Write-Host "indexed $($_.Name) -> $core"
    }
    curl.exe -s "http://localhost:8983/solr/$core/update?commit=true"
}
```

The dense batches are not committed because of their size. If `data/solr_semantics/` is empty, build them once (CPU-heavy and needs several GB of free disk), then index them:

```powershell
python milestone3/prepare_solr.py

Get-ChildItem data\solr_semantics\games_batch_*.json | Sort-Object Name | ForEach-Object {
    curl.exe --fail-with-body -s -X POST -H "Content-Type: application/json" `
        --data-binary "@$($_.FullName)" "http://localhost:8983/solr/games_semantics/update"
    Write-Host "indexed $($_.Name) -> games_semantics"
}
curl.exe -s "http://localhost:8983/solr/games_semantics/update?commit=true"
```

Check the indexed document counts:

```powershell
python -c "import json,urllib.request as u; [print(c, json.load(u.urlopen(f'http://localhost:8983/solr/{c}/select?q=*:*&rows=0&fq=doc_type:review'))['response']['numFound'], 'reviews') for c in ('games_basic','games_improved','games_semantics')]"
```

On Linux/macOS, `make solr-start solr-index-basic solr-index-improved solr-index-semantics` runs the same steps, and `make solr-stop` stops the container. The `solr-index-semantics` target assumes `data/solr_semantics/` has already been generated.

### Suggested 2-minute demo

1. Open <http://127.0.0.1:8000>.
2. Search `won't start` with **Semantics**; point out the highlighted terms, scores and timings.
3. Switch to **Negation**, then toggle chunk grouping between **Sum** and **Max**.
4. Search `great soundtrack`, then `original better` with **Direction** or **Everything**.
5. Expand a long review with **Show full review**.
6. Switch to **Basic** and **Improved** to compare the dense results with the lexical baselines.

### Query runs and evaluation

The query sets live in `milestone3/queries.py`. Re-running a setup prints its ranked results and writes a fresh run under `milestone3/results/<setup>/`:

```bash
python milestone3/queries.py semantics
```

The committed runs in `milestone3/results/` (setups with `-sum` and `-max` grouping) are used by `milestone3/evaluate.py`, which reports MAP, P@30, P@10, nDCG@10 and writes the precision-recall curves under `milestone3/images/`:

```bash
pip install matplotlib
python milestone3/evaluate.py
```

![Overall PR curve](./milestone3/images/pr_curve.png)

### Troubleshooting

* **`Could not reach Solr at http://localhost:8983`** — the container is stopped or still starting. Check `docker ps` and open <http://localhost:8983/solr/>.
* **Port 8000 is busy** — start the UI with another port: `python milestone3/app.py 8001`.
* **The dense core is empty** — regenerate `data/solr_semantics/` with `python milestone3/prepare_solr.py`, then re-run the semantic indexing loop above.
* **Disk space** — the semantic index and batches are large. Keep at least ~8 GB free before indexing the dense core.
