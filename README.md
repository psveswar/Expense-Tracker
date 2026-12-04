# Personal Finance Manager — Streamlit

A browser-based expense tracker converted from a Tkinter desktop project into a Streamlit web app.

# Personal Expense Tracker

A Streamlit-based personal finance management application built using Python and SQLite.

**Live Demo:** https://expense-tracker-femsimvxxyvtjqedt8tsja.streamlit.app/

## Features
- User registration, login, and recovery-answer password reset
- Password and recovery-answer hashing using PBKDF2-HMAC-SHA256
- Add, view, edit, and delete income/expense transactions
- Monthly budget creation and budget progress
- Dashboard with income, expenses, balance, and budget metrics
- Search and filter transactions by text, type, category, and month
- Monthly income-vs-expense chart and expense-category chart
- Downloadable PDF financial report and CSV transaction export
- SQLite database created automatically

## Tech stack
Python · Streamlit · SQLite3 · Pandas · Plotly · ReportLab

## Run locally

1. Install Python 3.10 or newer.
2. Extract this project folder and open a terminal inside it.
3. (Recommended) Create and activate a virtual environment:

   Windows:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

   macOS/Linux:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

4. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Start the app:

   ```bash
   streamlit run app.py
   ```

6. Streamlit will open the app in your browser. If it does not, open the local URL printed in the terminal (usually http://localhost:8501).

## Database
The app creates `expense_tracker_streamlit.db` automatically in the project folder. This database stores accounts, transactions, and budgets.

**Do not upload the database to GitHub.** It may contain private financial data and account information.

## Important notes
- This is a local portfolio/demo application, not a production financial service.
- The Streamlit version uses a separate database file so it does not overwrite the original Tkinter app's `expense_tracker.db`.
- Existing users and transactions from the Tkinter version are not automatically migrated. Export or back up any data you need before making changes.
- For a public deployment, add stronger production-grade authentication, secrets management, HTTPS, database backups, and appropriate privacy controls.
