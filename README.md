# Tidal

Tidal is a local workbench for exploring a 3,000-paper OpenAlex subset with Python and interactive D3 v7 charts. Each turn keeps the user question, generated Python aggregation, output table, and D3 module together so follow-up questions can either reuse the previous table or run a new query.

![System overview](docs/Project1_System_Architecture.png)

## Quick start

Tested on macOS with Python 3.12, `uv`, Node.js 22+, and `npm`.

```sh
./start
```

Then open `http://127.0.0.1:8765/`.

On first launch, `./start` installs locked backend/frontend dependencies, builds the React frontend, and installs Playwright Chromium. Once built, `backend/.venv/bin/python backend/serve.py` starts the app offline.

You can browse all four saved sessions on the home screen without any model setup. Asking a new live question uses a local `codex` CLI login by default (or `WHALES_PROVIDER=claude` / `WHALES_PROVIDER=compatible` with `.env` copied from `.env.example`).

## Saved sessions

- [Team size over time](http://127.0.0.1:8765/?run=87f2c26bac8a43e2be18457e3ce01c44): compares annual shares and paper counts, with year-range filtering and a highlight toggle for 4+ author teams.
- [Which fields cite each other?](http://127.0.0.1:8765/?run=73652ac33df94ec0a88c2eda5de8a2b0): force-directed cross-field citation network with node search, dragging, and minimum link weight slider.
- [Bundling the same links](http://127.0.0.1:8765/?run=a8aad8e84eb64eb0891d1ca14bfd514a): follow-up turn on the network above that switches to hierarchical edge bundling grouped by domain while keeping the exact same 26 fields and 103 directed links (927 cross-field citations).
- [Flows among eight fields](http://127.0.0.1:8765/?run=dfe26432b1c847b28737f82f2b575443): directed chord diagram over the eight most connected fields (646 citations among them), with hover focus and incoming/outgoing toggles.

In the UI, the **Agent trace** tab shows the plan, Python script, and D3 code for each turn, and the **Data** tab inspects the rows backing the chart.

## How it is put together

- **Schema profiling and planning** (`backend/app/main.py`, `backend/app/agents`): FastAPI inspects the DuckDB tables first and passes column summaries plus any parent turn context to the planner, which decides whether new data computation is needed.
- **Data step**: writes Python against a read-only DuckDB connection in a separate worker process and returns JSON over a pipe.
- **Visualization step**: writes a plain ES module exporting `render(container, data, controls, helpers)` using local D3 v7 / `d3-sankey` helpers. There is no chart template lookup on `POST /api/query`.
- **Browser check** (`backend/app/harness/vis_verifier.py`): Playwright renders every generated module in headless Chromium at `960x640` and `680x520` to catch runtime errors, missing SVG/Canvas marks, `NaN` coordinates, or clipped labels, retrying up to three times on failure before streaming the result to the iframe.

Saved runs live in `examples/` (and new live runs go to `runs/`), each storing `run.json`, `data.json`, and `data_profile.json`.

## Data and tests

See [data/DATASET_CARD.md](data/DATASET_CARD.md) for how the 3,000 OpenAlex papers (including 1,000 FSU-affiliated works and 1,713 internal citation links) were collected. Because connected papers were added intentionally to make network views denser, raw annual counts in this subset should not be read as overall publication growth.

To run the test suite and re-verify all saved examples offline:

```sh
(cd frontend && npm test && npm run build)
(cd backend && uv run --locked pytest -q)
cmp examples/73652ac33df94ec0a88c2eda5de8a2b0/data.json examples/a8aad8e84eb64eb0891d1ca14bfd514a/data.json
(cd backend && uv run --offline --no-sync python verify_examples.py)
```

For local dev with hot reload, run `uv run uvicorn app.main:app` in `backend/` and `npm run dev` in `frontend/`.

## Notes and limitations

- The browser check catches broken layouts and bad coordinates, not bad analytical choices (for instance, a misleading join or poor color scale can still pass).
- Closing the browser tab mid-run does not currently cancel an in-flight backend job.
- Tested on macOS; Linux process sandboxing was not tested natively here.
