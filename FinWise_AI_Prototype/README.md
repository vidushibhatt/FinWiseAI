# FinWise AI — Python Prototype

A working financial decision-support prototype based on the supplied FinWise AI project documentation.

## Features
- User registration, sign in and sign out (passwords are hashed).
- SQLite persistence for users, financial entries, savings goals and saved scenarios.
- Dashboard with monthly income, expenses, commitments, estimated cash flow and savings rate.
- Weekly/monthly/yearly frequency normalization.
- Decision Lab for hypothetical recurring costs and one-time purchases.
- Decision Journal to save and revisit scenarios.
- Savings goals with progress contributions.
- Insight cards, largest-outflow view and a simple cash runway estimate.
- CSV export of a user's transaction records.
- Responsive landing page and application interface.

## Run locally (Windows)
1. Install Python 3.10 or newer.
2. Open this folder in VS Code.
3. In the terminal run:

   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   python app.py
   ```
4. Open `http://127.0.0.1:5000`.
5. Create an account using your own email and password.

The SQLite database `finwise.db` is created automatically in this folder.

## Important notes
- The calculations are deterministic Python calculations; AI is not connected in this prototype. The Insights page uses transparent rule-based explanations, not a generative AI model.
- This prototype does not connect to bank accounts or initiate payments.
- Monthly estimates use 52/12 weeks per month and yearly/12. One-time purchases are shown separately in Decision Lab and spread over the user-selected comparison period only when explicitly selected.
- Entered figures are stored locally in SQLite. Do not use real bank credentials or highly sensitive financial information in a classroom demo.
- Before deployment, set a strong `SECRET_KEY`, disable Flask debug mode, use HTTPS, add CSRF protection, backups and production-grade hosting/database configuration.
- This is an educational decision-support tool, not financial, investment, tax, credit or legal advice.

## Project structure
- `app.py` — Flask routes, authentication, SQLite persistence and financial calculations.
- `templates/` — landing, authentication and app pages.
- `static/css/style.css` — responsive visual design.
- `static/js/app.js` — small UI interactions.
