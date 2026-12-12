# SmartOps AI – AI-Powered Platform Operations Assistant

SmartOps AI is an AI-powered platform operations assistant designed to simplify enterprise AI platform administration, employee access management, incident handling, and operational reporting.

The application integrates **Generative AI, Python, Streamlit, and ServiceNow** to automate repetitive operational tasks, reduce manual effort, and improve data accuracy.

## Key Features

### 1. AccessPrep AI – Intelligent Access Data Preparation

AccessPrep AI simplifies employee access preparation for enterprise AI platforms such as:

- Claude
- Perplexity
- NotebookLM

**Capabilities:**
- Extract employee information from manager-provided text.
- Upload Excel files containing multiple employees.
- Supports email addresses, 521 IDs, or both in the same spreadsheet.
- Handles inconsistent Excel column names and incomplete employee information.
- Uses Groq LLM to interpret and structure input data.
- Retrieves authoritative employee master data from ServiceNow.
- Enriches employee records with:
  - Username
  - Email address
  - 521 ID
  - Business function
  - Country
- Identifies missing employees and duplicate records.
- Provides a reviewable output before saving.
- Generates a provisioning-ready Excel file containing a single `userids` column.

**Employee lookup logic:**

1. Identify the employee using email or 521 ID.
2. Query the ServiceNow Employee Master table.
3. Retrieve the matching employee details.
4. Validate the result and identify missing or ambiguous matches.
5. Present the consolidated employee data for review.

The application does not invent missing employee identifiers or automatically grant access.

### 2. Excel Upload and Manual Access Tracking

- Upload formatted employee access spreadsheets.
- Process incomplete or email-only employee spreadsheets through AccessPrep AI.
- Add individual access records manually.
- Maintain employee, platform, request type, and enablement information.
- Track access status using:
  - Added
  - Not Added
  - Pending
  - Rejected
- Detect duplicate records before saving.
- Maintain a centralized record of manually tracked access activities.

### 3. ServiceNow Integration

Connects to ServiceNow using its Table API.

The integration supports:
- Retrieving employee master information.
- Fetching Service Requests (SRs).
- Fetching Requested Items (RITMs).
- Extracting request and catalog variable information.
- Supporting operational reporting using ServiceNow records.

**Employee Master Table:** `u_employee_master`

| Field | Description |
|---|---|
| `u_username` | Employee username |
| `u_email` | Employee email address |
| `u_521id` | Unique employee identifier |
| `u_business_function` | Employee business function |
| `u_country` | Employee country |

### 4. Dashboard and Reporting

The dashboard provides an overview of platform access operations.

Features include:
- ServiceNow request tracking.
- Manual access record tracking.
- Platform-wise access summaries.
- Employee access status.
- Operational reporting and visualizations.
- Record-level review and updates.

**Important:** A ServiceNow request approval and actual access provisioning are separate activities. The dashboard tracks actual enablement status independently.

### 5. Records Management

- View employee access records.
- Review ServiceNow request records.
- Edit manually maintained records.
- Track access status and effective dates.
- Identify duplicate and incomplete entries.

---

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Streamlit |
| Backend | Python |
| LLM | Groq |
| LLM Model | Llama 3.3 70B Versatile |
| Database | SQLite |
| Enterprise Integration | ServiceNow REST API |
| Data Processing | Pandas |
| Excel Processing | OpenPyXL |
| Data Visualization | Plotly |
| RAG / Retrieval | LangChain, FAISS |
| Configuration | Python dotenv |

## Project Architecture

```text
                 SmartOps AI
                      |
             Streamlit Application
                      |
        +-------------+-------------+
        |             |             |
     Dashboard    AccessPrep AI   Reports
        |             |             |
        |       Input Processing    |
        |             |             |
        |        Groq LLM           |
        |             |             |
        |       Data Extraction     |
        |             |             |
        |       ServiceNow API      |
        |             |             |
        |       Employee Master     |
        |             |             |
        |       Data Validation     |
        |             |             |
        |       Review & Export     |
        |                           |
        +---------- SQLite ---------+
                      |
               Operational Data
```

## Project Structure

```text
SmartOps-AI/
│
├── app.py
├── snow_connector.py
├── local_store.py
├── dummy_data.py
├── seed_employee_data.py
│
├── views/
│   ├── home.py
│   ├── manual_entry.py
│   ├── ai_user_formatter.py
│   ├── records.py
│   └── reports.py
│
├── services/
│   ├── access_formatter.py
│   └── data_service.py
│
├── ui/
│   ├── styles.py
│   └── components.py
│
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

*The structure above describes the main application modules; individual project versions may contain additional files.*

---

## Installation and Setup

### Prerequisites

- Python 3.10 or later
- ServiceNow instance with API access
- Groq API key
- Git (optional)

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd AI-Powered-Platform-Operations-Assistant
```

### 2. Create a Virtual Environment

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root directory.

```env
SNOW_INSTANCE_URL=https://your-instance.service-now.com
SNOW_USERNAME=your_servicenow_username
SNOW_PASSWORD=your_servicenow_password

GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=llama-3.3-70b-versatile
```

Replace the placeholder values with your actual credentials.

**Security:** Never commit your `.env` file, API keys, passwords, or other sensitive credentials to GitHub.

### 5. Configure ServiceNow

Create or configure the Employee Master custom table:

`u_employee_master`

Ensure the ServiceNow integration user has the required permissions to read employee master data and the relevant request tables.

### 6. Run the Application

```bash
streamlit run app.py
```

The application will be available at:

```text
http://localhost:8501
```

---

## AccessPrep AI – Excel Input Examples

AccessPrep AI supports different employee spreadsheet formats.

### Example 1: Email-only Excel

| email |
|---|
| employee1@company.com |
| employee2@company.com |

### Example 2: 521 ID-only Excel

| 521 ID |
|---|
| employeeone1 |
| employeetwo1 |

### Example 3: Email and 521 ID

| email | 521 ID | platform |
|---|---|---|
| employee1@company.com | employeeone1 | Claude |
| employee2@company.com | employeetwo1 | Perplexity |

The application identifies the available employee identifiers and retrieves the corresponding master data from ServiceNow.

### Duplicate and Validation Handling

AccessPrep AI validates uploaded records and identifies:

- Duplicate rows within the uploaded spreadsheet.
- Records already present in the manual access database.
- Missing email addresses and 521 IDs.
- Employees not found in ServiceNow.
- Multiple or conflicting employee matches.

Duplicate and unresolved records are displayed for review instead of being silently accepted.

## Output Format

For access provisioning, the generated Excel file uses the following structure:

| userids |
|---|
| employeeone1 |
| employeetwo1 |
| employeethree1 |

The output contains only the `userids` column, with one employee 521 ID per row.

Only validated employee identifiers should be included.

---

## Security and Data Validation

SmartOps AI follows these principles:

- ServiceNow Employee Master is the source of truth for employee information.
- LLMs assist with input interpretation and structuring, not inventing employee records.
- Duplicate records are flagged before saving.
- Unmatched employees require review.
- API credentials are maintained in environment variables.
- Access provisioning remains a separate, human-controlled activity.


## Project Objective

The objective of SmartOps AI is to transform repetitive enterprise AI platform operations into a more intelligent, efficient, and data-driven workflow using Generative AI and enterprise system integrations.

**SmartOps AI – Simplifying Platform Operations with AI.**

## Incident management and operational status tracking

- The **Incidents** page retrieves only ServiceNow incidents with category `Inquiry / Help` (choice value `inquiry`).
- New incidents automatically receive a RAG suggestion using the existing `docs/` FAQ knowledge base.
- Suggestions are persisted in SQLite by ServiceNow incident `sys_id`; revisiting the page does not call RAG again for incidents that already have a saved suggestion.
- The incident register includes an editable **Completed** checkbox. Its state is saved locally and is reflected in the Dashboard and Reports.
- The **Reports → Access tracking** tab provides a checkbox for each ServiceNow/manual access record. Checked means completed/access added; unchecked means removed/not added.
- Every checkbox transition refreshes the corresponding enablement or removal date. Repeated add/remove cycles update the latest date for that transition.
- Access completed/removed reporting is calculated from the saved checkbox state, grouped by platform and business function.

New modules:
- `services/incident_service.py` — incident retrieval, RAG suggestion caching and incident completion state.
- `views/incidents.py` — dedicated incident register UI.
- `access_tracking`, `incident_suggestions`, and `incident_tracking` — SQLite tables created automatically by `initialize_database()`.
