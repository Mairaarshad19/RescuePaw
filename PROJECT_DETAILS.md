# RescuePaw AI — Project Details

This report describes only what exists in the source and database. It is not based on `README.md` or comments. Claims are attributed to a file and function or top-level code section.

## 1. Project overview

RescuePaw AI is a Streamlit shelter-management application with an SQLite database, role-based pages, a text chatbot, optional CrewAI/Gemini agents, and a Mesa shelter simulation. The main entry point is `app.py`, with `main`-level Streamlit code executed from the top of the file.

### Folder and file structure

| Path | Purpose |
|---|---|
| `app.py` | Main Streamlit application: login/registration, navigation, role pages, chatbot UI, API-key entry, tables, forms, confirmation buttons, and simulation UI. |
| `auth.py` | Roles and allowed navigation (`ROLES`, `PAGES`); password hashing, login, account approval, and first-admin behavior (`register`, `login`, `current`, `set_approved`). |
| `db.py` | SQLite connection, schema creation and migration, sample seeding, generic add/update operations, adoption approval effects, and vet prescriptions (`init`, `seed`, `add`, `set_value`, `prescribe`). |
| `actions.py` | Role-checked shelter operations used by pages and chatbot: adoption, rescue reporting, doctor assignment, treatment, registration, requests, medicine, records, prescriptions, adoption decisions, and account access (`request_adoption`, `report_animal`, `prepare`, `confirm`, and the other functions). |
| `agents.py` | Offline rule-based chatbot, AI routing, specialist-tool definitions, CrewAI/Gemini orchestration, evaluation, and final answer handling (`answer`, `answer_offline`, `answer_ai`, `make_tools`, `run_agent`). |
| `insights.py` | Database reports and offline search: adoptable-animal filters, English/Roman Urdu filter extraction, monthly report, current simulation inputs, and treatment data (`search_animals`, `filters_from`, `monthly_report`, `current_params`, `treatments`). |
| `sim.py` | Mesa agent-based shelter model and experiments (`Params`, `Animal`, `Staff`, `Doctor`, `Adopter`, `Shelter`, `experiment`, `optimize`). |
| `ui.py` | Streamlit and visual helpers: SVG pet images, escaped HTML tables, cards, KPIs, stock bars, charts, agent path display, and the login hero (`pet_image`, `show`, `pet_cards`, `chart`, `hero`). |
| `style.css` | Global visual styling for the Streamlit UI. |
| `rescuepaw.db` | SQLite database used by the application. |
| `requirements.txt` | Base runtime dependencies and pinned Mesa/Streamlit/Plotly constraints. |
| `requirements-ai.txt` | Adds `crewai[google-genai]==1.15.54`. |
| `run.bat` | Windows launcher: creates/uses `venv`, installs requirements, then runs Streamlit. |
| `test_project.py` | Offline unit/integration-style assertions for database, auth, roles, actions, insights, chatbot, and simulation. |
| `test_gemini.bat` | Windows launcher for `test_gemini.py`. |
| `test_gemini.py` | Live Gemini/CrewAI test script using a temporary database and 11 role-based cases. It can prompt for a key. |
| `static/logo.svg` | Logo asset used by `ui.py`/Streamlit. |
| `static/wordmark.svg` | Wordmark asset used by `ui.py`/Streamlit. |
| `static/archivo.woff2` | Archivo font asset referenced by the UI styling. |
| `static/archivo-LICENSE.txt` | Font license file. |
| `venv/` | Local Python virtual environment. It is not source code. |
| `Project_Report.docx` | Existing report/document artifact; there is no code that reads or generates it. |
| `PROJECT_DETAILS.md` | This code-derived report. |

## 2. Technology stack

### Languages and framework

- Python. The launcher searches for Python 3.12, 3.11, or 3.13 and can create a virtual environment (`run.bat`). The inspected environment is Python 3.11.7.
- Streamlit UI and routing (`app.py`, top-level Streamlit code).
- SQLite, accessed through Python's `sqlite3` module (`db.py`, `db.connect`).
- HTML/CSS/SVG generation (`ui.py`, `style.css`).

### Libraries

The exact manifest constraints are:

- Mesa `==3.5.5` for Python >=3.12, or `==3.3.1` for Python <3.12 (`requirements.txt`).
- Streamlit `==1.69.0` (`requirements.txt`); installed version 1.69.0.
- Plotly `==7.3.0` (`requirements.txt`); installed version 7.3.0.
- pandas (unversioned in `requirements.txt`); installed version 3.1.2 in the inspected environment.
- CrewAI Google GenAI extra `crewai[google-genai]==1.15.54` (`requirements-ai.txt`).

Other installed packages observed but not pinned in the project manifests include NumPy 2.4.6 and PyArrow 26.0.1. They are transitive/dependency environment observations, not direct project requirements.

The inspected virtual environment does not currently have the `crewai` package metadata/import package installed.

### Gemini model

The model is not a fixed single string in the code. `MODELS` in `agents.py` uses `RESCUEPAW_MODEL` if that environment variable is set, followed by:

1. `gemini/gemini-3.5-flash-lite`
2. `gemini/gemini-3.6-flash`
3. `gemini/gemini-3.8-flash`

These are the exact model strings in `agents.py`, `MODELS`, and `run_agent`. The first `gemini/gemini-3.5-flash-lite` is used unless `RESCUEPAW_MODEL` overrides it or a busy/quota/404/retired-model response causes fallback to the next model. No environment override was configured during inspection.

## 3. Features by role

### Customer

- Register and sign in; customer accounts are automatically approved (`auth.register`, `auth.login`).
- Pages: AI chatbot, Report a rescue, and Adopt a pet (`auth.PAGES["customer"]`).
- Report a sick/stray animal or surrender a pet, with species, color, gender, age, temperament, location, and details (`app.py`, `page == "Report a rescue"`; `actions.report_animal`).
- Browse available pets and submit an adoption request (`app.py`, `page == "Adopt a pet"`; `actions.request_adoption`).
- Use filters in chat for species, color, gender, temperament, and maximum age (`insights.search_animals`, `insights.filters_from`).
- View the customer's own rescue/adoption statuses (`app.py` pages; `insights.mine_data` called in `answer_ai`; `actions`/database queries).
- Ask about available pets and own requests through the chatbot (`agents.customer_offline`, `agents.act`, `agents.make_tools`).

### Admin (`manager`)

- Dashboard and monthly shelter report (`app.py`, `page == "Dashboard"`).
- All manager navigation: Dashboard, AI chatbot, Animals, Rescue requests, Doctors and records, Medicines, Adoptions, ABM simulation, Accounts (`auth.PAGES["manager"]`).
- Register/change animal status and assign doctors (`app.py`, `page == "Animals"`; `actions.assign_doctor`, `actions.register_animal`, `actions.set_animal_status`).
- Create/assign/cancel rescue requests and accept an animal into the shelter (`app.py`, `page == "Rescue requests"`; `actions.create_request`, `actions.set_request_status`, `actions.accept_request`).
- Set doctor availability, add medicines, and change stock (`app.py`, `page == "Doctors and records"` / `page == "Medicines"`; `actions.set_doctor_available`, `actions.add_medicine`, `actions.set_stock`).
- Create and review adoption requests; approving or rejecting requires confirmation in the UI/chat (`app.py`, `page == "Adoptions"`; `actions.decide_adoption`, `actions.prepare`, `actions.confirm`).
- Approve or block staff/vets (`app.py`, `page == "Accounts"`; `auth.set_approved`).
- Run, compare, and optimize the Mesa simulation (`app.py`, `page == "ABM simulation"`).

### Staff

- Dashboard, chatbot, Animals, Rescue requests, and Adoptions (`auth.PAGES["staff"]`).
- Register animals and change shelter statuses (`actions.register_animal`, `actions.set_animal_status`).
- Create rescue requests, change pending/assigned/cancelled status, and accept requests into the shelter (`actions.create_request`, `actions.set_request_status`, `actions.accept_request`).
- Add walk-in adoption requests and approve/reject pending requests; chat decisions require confirmation (`actions.create_adoption`, `actions.decide_adoption`, `actions.prepare`, `actions.confirm`).

### Vet

- Dashboard, chatbot, Animals, Doctors and records, and Medicines (`auth.PAGES["vet"]`).
- Register animals and change statuses (`actions.register_animal`, `actions.set_animal_status`).
- See assigned untreated animals and mark a personally assigned patient as treated today (`app.py`, `page == "Animals"`; `actions.mark_treated`).
- Add medical records as the signed-in vet (`actions.add_record`; `app.py` medical records tab).
- Prepare and record prescriptions; the normal chat flow requires confirmation before stock and prescription changes are written (`actions.prescribe`, `actions.prepare`, `db.prescribe`, `actions.confirm`).

## 4. Database

The database is SQLite and is initialized by `db.init`. The schema and migrations are in `db.SCHEMA` and `db.COLUMNS`.

| Table | Columns |
|---|---|
| `users` | `id INTEGER PRIMARY KEY`, `username TEXT UNIQUE NOT NULL`, `name TEXT NOT NULL`, `role TEXT NOT NULL`, `phone TEXT`, `salt TEXT NOT NULL`, `hash TEXT NOT NULL`, `approved INTEGER NOT NULL` |
| `animals` | `id INTEGER PRIMARY KEY`, `name TEXT NOT NULL`, `species TEXT`, `condition TEXT`, `status TEXT` (`needs attention`, `in care`, `available`, `adopted`), `arrived TEXT`, plus `color`, `gender`, `age REAL`, `temperament`, `vaccinated INTEGER DEFAULT 0`, `doctor_id INTEGER`, `treated_on TEXT` |
| `rescue_requests` | `id INTEGER PRIMARY KEY`, `reporter TEXT NOT NULL`, `location TEXT NOT NULL`, `details TEXT`, `status TEXT` (`pending`, `assigned`, `completed`, `cancelled`), `created TEXT`, plus `user_id INTEGER`, `species TEXT`, `color TEXT`, `gender TEXT`, `age REAL`, `temperament TEXT` |
| `adoptions` | `id INTEGER PRIMARY KEY`, `animal_id INTEGER` referencing `animals`, `adopter TEXT NOT NULL`, `contact TEXT`, `status TEXT` (`pending`, `approved`, `rejected`), `date TEXT`, plus `user_id INTEGER` |
| `doctors` | `id INTEGER PRIMARY KEY`, `name TEXT NOT NULL`, `phone TEXT`, `available INTEGER`, plus `user_id INTEGER` |
| `medical_records` | `id INTEGER PRIMARY KEY`, `animal_id INTEGER` referencing `animals`, `doctor_id INTEGER` referencing `doctors`, `notes TEXT NOT NULL`, `date TEXT` |
| `medicines` | `id INTEGER PRIMARY KEY`, `name TEXT UNIQUE NOT NULL`, `stock INTEGER CHECK(stock>=0)` |
| `prescriptions` | `id INTEGER PRIMARY KEY`, `animal_id INTEGER` referencing `animals`, `doctor_id INTEGER NOT NULL` referencing `doctors`, `medicine_id INTEGER` referencing `medicines`, `quantity INTEGER CHECK(quantity>0)`, `date TEXT` |

Relationships:

- `adoptions.animal_id -> animals.id`.
- `medical_records.animal_id -> animals.id`.
- `medical_records.doctor_id -> doctors.id`.
- `prescriptions.animal_id -> animals.id`.
- `prescriptions.doctor_id -> doctors.id`.
- `prescriptions.medicine_id -> medicines.id`.
- `doctors.user_id` and `animals.doctor_id` link application-level records to a doctor/user, but they are not declared as SQLite foreign keys in `db.SCHEMA`.
- `rescue_requests.user_id` and `adoptions.user_id` link requests/adoptions to users at application level, but are not declared SQLite foreign keys.

### Existing database data

Actual inspection of `rescuepaw.db` showed:

- 24 animals
- 2 doctors
- 3 medicines
- 1 user
- 0 adoption requests
- 0 medical records
- 0 prescriptions
- 0 rescue requests

The animals, doctors, and medicines are sample/fictional seed data created by `db.seed`: 24 named animals, two “Dr. Sample” doctors, and medicines named “Sample antibiotic,” “Sample dewormer,” and “Sample vaccine.” `db.seed` explicitly says the seed is fictional sample data spread over six months. The existing user is not identified here because this report does not need or expose personal account data.

## 5. Agents

### CrewAI

CrewAI is implemented in `agents.answer_ai`, `agents.run_agent`, and `agents.make_tools`, and is installed only through `requirements-ai.txt`. The code imports `crewai.Agent`, `crewai.Task`, `crewai.Crew`, and `crewai.LLM` only when Gemini AI mode is used. The CrewAI package is not installed in the inspected virtual environment.

The implementation does not create one shared multi-agent `Crew` for a full request. `run_agent` creates a separate one-agent, one-task `Crew` for each Manager, specialist, or Evaluator call (`agents.run_agent`). This is still actual CrewAI use for AI mode.

### Manager agent

`agents.answer_ai` creates a CrewAI agent with role `Manager Agent`. It receives the user's current and earlier context plus specialist descriptions and is instructed to return only specialist names separated by commas, or `none` for a greeting. It does not call tools itself.

### Specialist agents

The actual specialists are selected by `agents.SPECIALISTS` and role-specific tool sets from `agents.make_tools`:

- `Rescue and Animal Agent`: shelter animals, status, rescue requests, and give-up-a-pet reporting. Tools include `animals_in_shelter`, `register_animal`, `set_animal_status`, `create_rescue_request`, `set_request_status`, `accept_request`, and customer `report_animal`.
- `Medical and Medicine Agent`: doctors, medicine stock, treatments, records, and prescriptions. Tools include `doctors_and_medicines`, `assign_doctor`, `mark_treated`, `add_medical_record`, `record_prescription`, `set_doctor_available`, `add_medicine`, `set_medicine_stock`.
- `Accounts Agent`: account listing and access changes. Tools: `list_accounts`, `set_account_access`.
- `Adoption and Shelter Analysis Agent`: adoption listings/requests, walk-in adoption requests, decisions, monthly reports, and Mesa simulation. Tools: `search_animals`, `adoption_requests`, `add_adoption_request`, `decide_adoption`, `monthly_report`, `run_simulation`.

Role restrictions are enforced twice: tool sets differ by role in `agents.make_tools`, and data/action checks are enforced by `agents.gather` and `actions._only`.

### Evaluator agent

`agents.answer_ai` creates a CrewAI `Evaluator Agent` after the specialists. It receives the drafts, saved actions, confirm-waiting actions, and database records, and is instructed to remove unsupported claims and produce the final reply in the user's language. `agents.evaluate` also provides offline warning notes for unavailable doctors and low-stock medicines.

### Specialist tools

Actual tools are defined with `@tool` in `agents.make_tools`. Tools that read data append to `used`; tools that change data append to `saved`; hard-to-undo actions append to `waiting` and do not execute until `actions.confirm` is called. The tool list for an account is role-filtered.

## 6. Message flow

### AI mode

1. The Streamlit chat page calls `answer(question, user, use_ai, recent_history)` in `app.py`, `page == "AI chatbot"`.
2. `agents.answer` sees whether Gemini mode and `GEMINI_API_KEY` are present.
3. `agents.answer_ai` builds a context containing the user's role, phone-status label, recent history, and question.
4. A CrewAI Manager Agent selects specialist names.
5. Each selected specialist runs as a separate CrewAI Agent/Crew and may call only its role-approved tools.
6. Tool reads collect database facts; mutating tools either save immediately or prepare a confirmation item.
7. The Evaluator Agent receives drafts and collected records and generates the final text.
8. `agents.reply` returns text, confirmation items, saved-action notes, and agent path labels.
9. If an AI exception occurs, `agents.answer` returns a fallback or offline answer unless an action was already saved; in that case it reports the saved action and waiting confirmation without repeating an action.

### Offline mode

`agents.answer_offline` runs rule-based checks. It first calls `agents.act` for database-changing commands, then handles customers, manager reports, treatments, adoption search, simulation, route words, and general database summaries.

Real example:

- A customer enters `show playful dogs for adoption`.
- `app.py` passes the question to `agents.answer` as `use_ai=False` if Gemini is unavailable or disabled.
- `agents.answer_offline` calls `agents.act`, which returns `None` because this is a question, not a recognized mutating command.
- It calls `agents.customer_offline`, then `agents.search`, where `insights.filters_from` extracts `species=dog` and `temperament=playful`, and `insights.search_animals` queries only `status='available'`.
- `agents.reply` returns text, matching rows, and an agent path of `Evaluator`/adoption logic. No LLM is called.

### Requests that skip the LLM

The following are handled without LLM by `agents.answer_offline`, regardless of Gemini configuration:

- Direct offline database mutations recognized by `agents.act`, except actions that are prepared for confirmation.
- Customer own-request and available-pet summaries (`agents.customer_offline`).
- Monthly reports for managers (`answer_offline`).
- Treatment summaries (`answer_offline`).
- Adoptable-animal search (`agents.search`).
- Mesa comparisons and optimization (`agents.is_simulation`, `agents.simulate`).
- Rescue/medical/adoption database summaries (`answer_offline`, `agents.route`, `agents.gather`).

In AI mode, user input still reaches the Manager LLM before specialists. It is the AI result that is wrapped by role checks and tool access.

## 7. Mesa agent-based simulation

### Implementation

The simulation is defined in `sim.py` and uses Mesa `mesa.Agent` and `mesa.Model`. One model step represents one hour (`sim.py` module docstring). It is an illustrative classroom model, not real shelter data.

### Agent types

- `Animal`: enters `transit`, then `intake`, `exam_wait`, `exam`, `recovery`, or `adoptable`. It tracks species, urgency, timer, arrival hour, and feeding state.
- `Staff`: when open, registers one highest-priority intake animal, or feeds up to six unfed animals. It otherwise records busy time.
- `Doctor`: when open, takes one waiting animal, examines it for `exam_hours`, then sends it to recovery.
- `Adopter`: created during open hours, chooses cat/dog/any preference, checks up to five matches, has a 30% adoption probability per match, and leaves after a visit.

### Parameters and defaults

`Params` in `sim.py`:

- `doctors=2`
- `staff=3`
- `capacity=60`
- `arrivals_per_day=8.0`
- `adopters_per_day=10.0`
- `transport_hours=3`
- `exam_hours=2`
- `recovery_days=4.0`
- `urgent_share=0.2`
- `days=45`
- `warmup_days=10`

The actual UI sliders in `app.py`, `page == "ABM simulation"` replace several values: doctors 1-6 default 2, staff 1-6 default 3, kennels 20-120 default 60, rescues/day 1-20 default 8, adopters/day 1-25 default 10, transport 0-24 hours default 3.

### Rules

- Staff and doctors operate only from hours 9 through 16 (`OPEN=9`, `CLOSE=17`, `Shelter.is_open`).
- Rescue reports arrive randomly at `arrivals_per_day/24` probability per hour; a full shelter increments `turned_away`.
- Adopters arrive randomly during open hours at `adopters_per_day/8` probability per hour.
- Animals are urgent with probability `urgent_share`; urgent and nonurgent intake priority follows urgency then earliest arrival.
- Doctors assign wait time and recovery time in hours.
- End-of-day state appends a history row and resets feeding flags.

### Outputs

`Shelter.results` returns:

- `turned_away_pct`
- `avg_wait_h`
- `urgent_wait_h`
- `missed_meals_per_day`
- `adoptions_per_day`
- `occupancy_pct`
- `doctor_load_pct`
- `staff_load_pct`

The UI also plots the sample run's `animals`, `waiting_exam`, and `adoptable` history (`app.py`, `page == "ABM simulation"`).

### Randomness and seeds

`Shelter(seed=0)` passes the seed to Mesa through `rng=seed`. `experiment(params, runs=10)` runs seeds `0` through `runs-1` and averages results, so each seed produces the same scenario under repeated runs. `test_project.py` explicitly asserts reproducibility for `Shelter(Params(), 1)`.

The scenario comparison in `experiment` uses the same seed range for every setup (`sim.experiment`), but a scenario with a different parameter set will still produce different random trajectories. Results change between independent seed ranges or random runs not sharing equal seeds, while repeated run-sets with the same seeds are reproducible.

## 8. Safety

### Login

- The first account must be `manager`; later registration cannot add another manager (`auth.register`, `auth.has_manager`).
- Staff and vet registrations require manager approval; customer and the first manager are approved automatically (`auth.register`).
- `auth.login` is username/password only and checks approval.
- `auth.current` re-queries approval on every page load, so blocking an account takes effect at once.

### Password storage

Passwords are not stored as plaintext. `_hash` in `auth.py` uses PBKDF2-HMAC-SHA256 with a random 16-byte salt and 600,000 iterations. The salt and hex hash are stored in `users.salt` and `users.hash`. Login uses `hmac.compare_digest`.

### Role permissions

- Navigation is role-specific in `auth.PAGES`; `app.py` constructs only that role's pages.
- Chat data is gated by `agents.ALLOWED` and `agents.gather`.
- Mutating database actions use `actions._only` or a named role check.
- Page forms also call role-appropriate actions, although most direct UI updates go through `db.set_value`; role visibility is the primary UI gate.

### Confirm steps

Chat confirmation is used for prescriptions, adoption decisions, and account approval/blocking (`actions.CONFIRM`, `actions.prepare`, `actions.confirm`). The chat UI renders Confirm and Cancel buttons in `app.py`, `page == "AI chatbot"`. Page-level UI also asks for an adoption checkbox before direct adoption status updates (`app.change`) and the vet prescription form performs the stock update immediately; its form does not use the chat dry-run confirmation.

### Input validation

- Required username/name/password length checks and vet phone requirement are in `auth.register`.
- Username uniqueness and blank text are checked by the database/action code.
- `db.add` rejects blank text values, and `db.set_value` allowlists allowed table/column combinations.
- Medicine stock is nonnegative in `db.add`/`db.set_value` and quantity checks in `db.prescribe`.
- Species/status value checks exist in `actions.register_animal`, `actions.set_animal_status`, and rescue/adoption status actions.
- Simulation parameters are range-checked in `agents.simulate` and constrained by UI sliders.
- HTML table values and pet text are escaped in `ui.show`, `ui.cell`, and `ui.pet_cards`.

Not implemented: server-side CSRF protection, password reset, rate limiting, secure session signing details beyond Streamlit session state, or an audit log.

## 9. Tests

### `test_project.py`

Run command: `python test_project.py`.

Real output in the inspected environment:

```text
All tests passed
```

The test uses a temporary SQLite database, so it does not modify `rescuepaw.db`. It covers Mesa reproducibility, capacity, doctor load/staff load ranges, 1-vs-4 doctor wait, 2-vs-4 doctor scenario parsing, login approval, role access, stock checks, search filters, monthly reports, actions, confirm-before-save, and several role checks.

### `test_gemini.py`

It was not run. A Gemini key is not set as `GEMINI_API_KEY`, and no `.streamlit/secrets.toml` file exists in the inspected project. The live test script therefore did not meet the requested run condition.

`test_gemini.py` contains 11 live cases for customer, staff, manager, and vet behavior. It creates a temporary database and would write pass/fail lines to `test_gemini_results.txt`; no result file was used or created by this report task.

## 10. Comparison and measurement code

- `test_project.py` compares 1 doctor with 4 doctors and compares 2 versus 4 doctors (`test_project.py`; `agents.simulate`).
- `sim.experiment` averages several runs and can compare scenarios, and `sim.optimize` tests 48 setups (4 doctors × 4 staff × 3 capacities) and ranks them by target gap and cost.
- The UI compares 1 to 5 doctors and reports simulation metrics (`app.py`, `page == "ABM simulation"`).
- `test_gemini.py` has live pass/fail checks but not a benchmark.

Not implemented: an explicit single-agent versus multi-agent quality comparison, a standalone accuracy test, a formal benchmark that measures accuracy, elapsed time, or token usage for AI answers. The only timing code in `test_gemini.py` is `time.sleep(8)` between live calls to avoid quota limits.

## 11. Known bugs and limitations

- CrewAI is optional and was not installed in the inspected environment (`agents.answer_ai`, `requirements-ai.txt`).
- The default Gemini model strings are unusual/future-style model names; the code does not verify that they exist. A model string is only tried and can fall back (`agents.MODELS`, `agents.busy`, `agents.run_agent`).
- Offline answers are deterministic rule outputs, not a general language model (`agents.answer_offline`).
- `agents.answer_offline` route matching uses broad substring/regex terms and may misclassify questions.
- `agents.answer_ai` creates a separate one-agent Crew for each stage rather than a single shared multi-agent crew (`agents.run_agent`).
- Manager, specialist, and Evaluator labels are re-composed by `agents.reply`; the Evaluator may still make unsupported claims if tool output or record collection is incomplete.
- `run_agent` can keep a model after one stage and may pop the model list between agents; fallback behavior is in `agents.run_agent`.
- The AI live test may call tools and wait for confirmation, but it is explicitly reported live only if `Evaluator Agent` appears in `out["agents"]` (`test_gemini.py`, live test logic).
- The simulation is explicitly illustrative and uses assumptions; database-derived values are only used for available doctors and 30-day arrivals (`insights.current_params`).
- `Shelter.results` divides by `days-warmup_days`; with `warmup_days >= days`, it can divide by zero or a negative value. The default and UI keep 10 < 45, but custom code can pass unsafe `Params`.
- `Shelter.results` and optimize assume warmup and targets exist; no validation is in `Params` for `days`, `warmup_days`, negative percentages, or capacity below 1.
- The simulation has no database persistence for results; it is calculated in memory (`sim.Shelter`, `app.py` simulation page).
- Passwords use SHA256 PBKDF2 as implemented, but account secrets are not encrypted elsewhere and Streamlit session state controls login (`auth.login`, `app.py`).
- The API key can be saved by the app to `.streamlit/secrets.toml` as plain text in the project (`app.py`, Gemini API-key form).
- Direct UI database updates do not always use the `actions` role-check wrappers, so role restrictions rely on page availability and `auth.PAGES`.
- `db.SCHEMA` does not declare foreign keys for `rescue_requests.user_id`, `adoptions.user_id`, `doctors.user_id`, or `animals.doctor_id`.
- `db.set_value` changes adoption status from direct UI and updates the animal to adopted for approval; direct UI adoption status is not dry-run confirmed in the `change` helper unless an adoption change checkbox is checked.
- The chat confirmation items are stored in Streamlit session state; refresh/session behavior is not persistent beyond the app session.
- The database can migrate missing columns but does not enforce all relationships in one foreign-key model.
- No migration framework or backup/restore feature is implemented.
- Test coverage is assertion-based and mostly offline; no browser end-to-end test is present.

## 12. How to run

On Windows:

1. Install Python 3.12 (preferred by `run.bat`; the script also looks for 3.11 or 3.13).
2. Run `run.bat` from the project folder.
3. `run.bat` creates `venv` if missing, installs `requirements.txt`, attempts to install `requirements-ai.txt`, and starts `venv\Scripts\python.exe -m streamlit run app.py`.

Manual equivalent:

```bat
py -3.12 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python -m pip install -r requirements-ai.txt
venv\Scripts\python -m streamlit run app.py
```

On first launch, the app asks for creation of the first admin account. Later staff and vet accounts must be approved by that manager.

To run the offline tests:

```bat
venv\Scripts\python test_project.py
```

The live Gemini test should only be run after a key is configured; it can be run with:

```bat
test_gemini.bat
```

The live test reads `GEMINI_API_KEY` or `.streamlit/secrets.toml`, and can ask for a key in the console. It was not run in this report because neither source was configured.

## Simple explanation

RescuePaw AI is a shelter website where people can report or adopt animals, shelter staff can manage rescues and adoptions, vets can add treatments and prescriptions, and an admin can manage accounts and resources. It stores its records in SQLite. Its ordinary chatbot works from fixed rules and database lookups, while an optional CrewAI and Gemini mode uses separate Manager, specialist, and Evaluator agents. Mesa also creates a simple model with animal, staff, doctor, and adopter agents to estimate shelter wait times and resource needs.
