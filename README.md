# RescuePaw AI

## Run it on Windows
1. Install Python 3.12 from python.org (3.11 and 3.13 also work).
2. Extract the zip, then double-click `run.bat`. The first run installs packages and takes a few minutes.
3. Create the admin account when the page opens.
4. Add the Gemini key to Streamlit Secrets (see below), then open AI chatbot.

By hand (Mac/Linux too):

    python -m venv venv
    source venv/bin/activate       # Windows: venv\Scripts\activate
    pip install -r requirements-ai.txt
    python test_project.py
    streamlit run app.py

The app works without a key using the offline rules. It starts with a fast Gemini model and moves to another
one by itself when that is busy. To choose a different model, set RESCUEPAW_MODEL.
Free-tier data may be used by Google, so use sample data only.

## Files
- sim.py: ABM (Mesa), experiments, optimiser
- agents.py: Manager, specialist and Evaluator agents
- actions.py: database changes the chatbot and the pages can make
- auth.py, insights.py: accounts and roles, database questions
- db.py: SQLite database (created on first run with fictional data)
- app.py: Streamlit dashboard
- Project_Report.docx: report (add your name)

- test_gemini.py: live test of the Gemini chatbot (double-click test_gemini.bat)
- ui.py, style.css, static/: look of the app (Archivo typeface, open license)

## Demo questions
Show me animals that need medical attention / Compare 2 and 4 doctors /
What if arrivals double? / How many doctors and staff do we need? / Assign Dr. Sample One to Mano /
Koi kali billi hai? / I want to adopt Simba

The offline chatbot understands only these kinds of question.

## Accounts and roles
On first run, create the admin account. Customers can use the app as soon as they register.
Staff and veterinarians must be approved by the manager on the Accounts page.

| Role | Access |
|---|---|
| Admin (manager) | Everything, including simulation and account approval |
| Veterinarian | Animals, medical records, prescriptions, medicine stock (view), vet chat |
| Shelter staff | Animals, rescue requests, adoptions, staff chat |
| Customer | Report or give up an animal, adopt, see own requests, customer chat |

Limits of this classroom prototype: refreshing the browser signs you out, there is no password reset
or limit on sign-in attempts, and it should not be put on the public internet with real data.

## API key file
Locally, create `.streamlit/secrets.toml` containing `GEMINI_API_KEY = "your-key"`. On Streamlit Cloud, paste the same line in the app's Settings, Secrets. Never upload the file to GitHub.

## How the chatbot works
With Gemini on, the Manager agent picks the Rescue, Medical or Adoption and Analysis agent. That agent uses
database tools limited by role, then the Evaluator checks the draft against the records.

| Role | The chatbot can change |
|---|---|
| Customer | Adoption requests, reports, giving up a pet |
| Admin | Animals, doctors, rescue requests, medicine stock, adoptions, accounts |
| Staff | Animals, rescue requests, adoptions |
| Veterinarian | Animals, own patients, medical records, prescriptions |

Prescriptions, adoption decisions and account access need the user's Confirm button.
Offline, commands that need free text (registering animals, records, reports) are done on the pages.
Offline the chatbot understands English and a few
Roman Urdu words. New sample data appears only when rescuepaw.db does not exist.
