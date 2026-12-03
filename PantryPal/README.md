# PantryPal | CISC 593
Smart Pantry and Meal Planning System — local educational application, v1.0.0.

## Features
Registration/login and stored dietary notes and allergies; pantry CRUD; expiration alerts; recipe ranking and peanut filtering; weekly lunch/dinner planning; aggregated shopping list; estimated expired-inventory waste dashboard. The bundled demonstration catalog contains four recipes. All inventory and recipe quantities are grams. It is not a production deployment or medical allergy-safety tool.

## Setup
Tested using Python 3.13.5, FastAPI 0.128.2, Uvicorn 0.48.0, SQLite 3.46.1, React 16.0.0 / React DOM 16.0.1. The React UMD builds are bundled with MIT license; no Node build or npm install is needed. These versions reflect the installed environment, not the prior proposed baseline. Upgrade the frontend dependencies before any production deployment.

From the extracted repository root:

```sh
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000 in your own browser. The API and React frontend are served on the same origin. Register a disposable account (password at least 8 characters), then add pantry items and schedule recipes. SQLite creates its schema on launch; the default `pantrypal.db` is ignored by Git. For a different database, set `PANTRYPAL_DB` to a writable path before starting. Stop the server with Ctrl+C. API reference: http://127.0.0.1:8000/docs.

The launch and API integration were verified in the supplied Python environment. A fresh online dependency installation and browser rendering were not verified because registry access and local browser navigation were restricted.

## Acceptance criteria (fixed before the execution)
- Expiration: date before D = expired; D = due today; D+1 through D+3 = upcoming; D+4 onward = fresh. D is the local server date. Expired items cannot fulfill recipe or shopping requirements.
- Recipe match = 100 × number of ingredient types with sufficient usable stock / number required. Rank descending by match, then by number of matched ingredients due within 3 days (including today), then recipe ID. Declared known allergens must exclude recipes from the recommendation list and prevent scheduling; peanut/peanuts aliases supported.
- Waste estimate = 100 × grams currently expired / total grams currently in inventory; rounded to two decimals, zero if inventory is empty. This is potential waste, not historical discarded food.
- Planning does not deduct inventory. Shopping shortage is max(0, sum of planned requirements − available nonexpired stock) per ingredient.
- Private state requires an authenticated session. All changes to pantry and meal data are scoped to the signed-in account.

## Tests and evidence
```sh
python -m pip install -r tests/requirements.txt
python tests/api_system_test.py
```
The runner launches a real Uvicorn server at port 8765, creates an isolated temporary SQLite database and verifies all 17 cases at the HTTP/API and data layer. It also checks served frontend files and restarts the server to verify persistence. The captured run in `evidence/` contains request/response JSON per case, server log, test log, versions, source manifest and restart trace. Password values are redacted in traces. Run from a clean checkout to avoid overwriting original evidence.

To finish the original browser-level system verification on a machine that allows localhost:
```sh
python -m playwright install chromium
python tests/system_test.py
```
Or set `CHROMIUM_PATH` to an installed Chromium executable. This runner uses a separate temporary database, opens a browser, executes the original UI flows and saves results and screenshots under `evidence/browser/`. A local browser policy blocked the initial attempt (`evidence/browser-blocked.log`), so the original 17 browser cases are BLOCKED in the submitted report, not passed. The script is supplied for rerun but has not completed a browser run. The earlier standalone prototype archive was not recovered and its reported results are not represented as new execution.

## Repository contents
`backend/` API and SQLite logic; `frontend/` browser assets; `tests/` repeatable checks; `evidence/` actual captured output; `docs/` revised test plan and environment guide. Do not commit personal data, real credentials or database files. Upload the extracted contents to a GitHub repository and share access with the instructor if required. No repository has been created or published by this package.
