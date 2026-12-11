# AccessPrep AI setup

## Environment
Add these values to your existing `.env` file (do not commit `.env`):

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=llama-3.3-70b-versatile
```

Keep the existing `SNOW_INSTANCE_URL`, `SNOW_USERNAME`, and `SNOW_PASSWORD` values.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```

Open **AccessPrep AI** from the left navigation (next to **Excel Upload + AI**), paste the manager's message, and click **Extract and look up employees**.

Groq uses a function/tool call named `lookup_employee_master`. The Python application executes the ServiceNow lookup against `u_employee_master`. It accepts an email address and/or a 521 ID, checks that supplied identifiers agree with the master record, and flags missing, duplicate, invalid, or conflicting records.

Excel download is enabled only when every extracted employee is resolved. The workbook contains exactly one column named `userids`, with one 521 ID per row.

## Example input
Please provide Claude access for Rahul Sharma (rahul.sharma@demo.com) and Priya Reddy (priya.reddy@demo.com).

The feature does not provision access or update ServiceNow requests. It only prepares the reviewed ID file.

## AccessPrep AI: platform + manual dashboard tracking

Include the requested platform in the manager message, for example:

```text
Please add Claude access for Arjun Mehta (arjun.mehta@demo.com)
and Sneha Kapoor (sneha.kapoor@demo.com).
```

The LLM extracts the platform for each employee (and creates one employee-platform
entry per platform when multiple platforms are requested). Python resolves each
employee against `u_employee_master`.

After successful lookup, review the editable table:
- Platform: Claude, Perplexity, or NotebookLM
- Enablement date: set the actual date for the access operation
- Added status: choose `Added` or `Not Added` (defaults to `Not Added`)

Click **Save manual records to dashboard** to persist the rows in the local SQLite
`manual_access` table. These rows are marked `source=Manual` and are combined with
ServiceNow SR/RITM data by the existing dashboard, reports, and records pages.
The stored manual record also retains the employee's 521 ID and country. The
provisioning Excel format is unchanged: one `userids` column containing unique 521 IDs.
Saving a dashboard record does not provision access in the platform or ServiceNow.

The database initializer safely adds the new `employee_521id` and `country` columns
to an existing local database the next time the app starts.


## Excel Upload + AI page

The **Excel Upload + AI** page provides two data-entry routes:

1. **Excel upload**: Upload the existing manual-access workbook format. The existing parsing, validation, duplicate check, and import workflow is retained.
2. **AI-assisted details**: Paste a manager message or partial employee details. AccessPrep AI extracts email addresses and/or 521 IDs and the requested platform(s), then Python looks up each employee in the ServiceNow `u_employee_master` table. Review the enriched employee details, set the enablement date and Added / Not Added status, and save the records to the same SQLite manual-access table used by dashboard reporting.

Employees that cannot be uniquely resolved against Employee Master are flagged and are not saved. Name-only references cannot be safely matched automatically; provide an email address or 521 ID. This workflow does not grant or revoke platform access.
