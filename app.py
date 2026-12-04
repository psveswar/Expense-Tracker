import hashlib
import hmac
import io
import re
import secrets
import sqlite3
from datetime import date, datetime

import pandas as pd
import plotly.express as px
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DB_NAME = "expense_tracker_streamlit.db"
CATEGORIES = {
    "Expense": ["Food", "Travel", "Shopping", "Education", "Bills",
                "Entertainment", "Health", "Rent", "Other"],
    "Income": ["Salary", "Freelancing", "Business", "Pocket Money",
               "Investment", "Gift", "Other"],
}

st.set_page_config(
    page_title="Personal Finance Manager",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ----------------------------- DATABASE -----------------------------
def get_connection():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                recovery_hash TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                trans_type TEXT NOT NULL CHECK(trans_type IN ('Income','Expense')),
                title TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount > 0),
                category TEXT NOT NULL,
                date TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                month TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount > 0),
                UNIQUE(username, month)
            )
        """)
        conn.commit()


# ----------------------------- SECURITY -----------------------------
def hash_secret(value: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", value.encode("utf-8"), salt, 310_000
    )
    return f"{salt.hex()}${digest.hex()}"


def verify_secret(value: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        candidate = hash_secret(value, bytes.fromhex(salt_hex)).split("$", 1)[1]
        return hmac.compare_digest(candidate, digest_hex)
    except (ValueError, TypeError):
        return False


def valid_username(username: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username))


def money(value) -> str:
    return f"₹{float(value or 0):,.2f}"


# ----------------------------- DATA ACCESS -----------------------------
def create_user(username: str, password: str, recovery: str):
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO users(username, password_hash, recovery_hash) VALUES (?, ?, ?)",
            (username.strip().lower(), hash_secret(password),
             hash_secret(recovery.strip().lower()))
        )
        conn.commit()


def authenticate(username: str, password: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE username=?",
            (username.strip().lower(),)
        ).fetchone()
    return bool(row and verify_secret(password, row["password_hash"]))


def reset_user_password(username: str, recovery: str, new_password: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT recovery_hash FROM users WHERE username=?",
            (username.strip().lower(),)
        ).fetchone()
        if not row or not verify_secret(recovery.strip().lower(), row["recovery_hash"]):
            return False
        conn.execute(
            "UPDATE users SET password_hash=? WHERE username=?",
            (hash_secret(new_password), username.strip().lower())
        )
        conn.commit()
    return True


def get_transactions(username: str) -> pd.DataFrame:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, trans_type AS Type, title AS Title, amount AS Amount,
                   category AS Category, date AS Date
            FROM transactions
            WHERE username=?
            ORDER BY date DESC, id DESC
        """, (username,)).fetchall()
    return pd.DataFrame([dict(row) for row in rows],
                        columns=["id", "Type", "Title", "Amount", "Category", "Date"])


def add_transaction(username, trans_type, title, amount, category, trans_date):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO transactions(username, trans_type, title, amount, category, date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (username, trans_type, title.strip(), float(amount), category, trans_date.isoformat()))
        conn.commit()


def update_transaction(username, trans_id, trans_type, title, amount, category, trans_date):
    with get_connection() as conn:
        conn.execute("""
            UPDATE transactions
            SET trans_type=?, title=?, amount=?, category=?, date=?
            WHERE id=? AND username=?
        """, (trans_type, title.strip(), float(amount), category,
              trans_date.isoformat(), int(trans_id), username))
        conn.commit()


def delete_transaction(username, trans_id):
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM transactions WHERE id=? AND username=?",
            (int(trans_id), username)
        )
        conn.commit()


def save_budget(username, month, amount):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO budgets(username, month, amount)
            VALUES (?, ?, ?)
            ON CONFLICT(username, month) DO UPDATE SET amount=excluded.amount
        """, (username, month, float(amount)))
        conn.commit()


def get_budget(username, month):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT amount FROM budgets WHERE username=? AND month=?",
            (username, month)
        ).fetchone()
    return float(row["amount"]) if row else 0.0


# ----------------------------- REPORT -----------------------------
def build_pdf(username: str, df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Personal Finance Manager", styles["Title"]),
        Spacer(1, 8),
        Paragraph(f"Financial report for: {username}", styles["Normal"]),
        Paragraph(f"Generated: {datetime.now().strftime('%d %B %Y, %I:%M %p')}",
                  styles["Normal"]),
        Spacer(1, 16),
    ]

    if df.empty:
        story.append(Paragraph("No transactions recorded.", styles["Normal"]))
    else:
        income = df.loc[df["Type"] == "Income", "Amount"].sum()
        expenses = df.loc[df["Type"] == "Expense", "Amount"].sum()
        summary = [
            ["Total Income", money(income)],
            ["Total Expenses", money(expenses)],
            ["Current Balance", money(income - expenses)],
        ]
        summary_table = Table(summary, colWidths=[220, 180])
        summary_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.whitesmoke),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("PADDING", (0, 0), (-1, -1), 8),
        ]))
        story.extend([summary_table, Spacer(1, 18)])
        rows = [["Date", "Type", "Title", "Category", "Amount"]]
        for _, row in df.iterrows():
            rows.append([
                str(row["Date"]), str(row["Type"]), str(row["Title"])[:28],
                str(row["Category"]), money(row["Amount"])
            ])
        table = Table(rows, repeatRows=1, colWidths=[75, 55, 145, 90, 90])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.lightgrey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("PADDING", (0, 0), (-1, -1), 5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.whitesmoke]),
        ]))
        story.append(table)

    doc.build(story)
    return buffer.getvalue()


# ----------------------------- AUTH SCREENS -----------------------------
def auth_screen():
    st.markdown(
        "<div style='text-align:center;padding:1.5rem 0 0.5rem'>"
        "<div style='font-size:3rem'>💰</div>"
        "<h1>Personal Finance Manager</h1>"
        "<p style='color:#8292a6'>Track income • Manage expenses • Build better habits</p>"
        "</div>",
        unsafe_allow_html=True,
    )
    login_tab, register_tab, reset_tab = st.tabs(
        ["Login", "Create account", "Forgot password"]
    )

    with login_tab:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", type="primary", use_container_width=True)
        if submitted:
            if authenticate(username, password):
                st.session_state.authenticated = True
                st.session_state.username = username.strip().lower()
                st.rerun()
            else:
                st.error("Invalid username or password.")

    with register_tab:
        with st.form("register_form"):
            new_user = st.text_input("Choose a username")
            new_pass = st.text_input("Password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            recovery = st.text_input("Recovery answer", type="password",
                                     help="You will need this answer to reset your password.")
            submitted = st.form_submit_button("Create account", use_container_width=True)
        if submitted:
            clean_user = new_user.strip().lower()
            if not all([clean_user, new_pass, confirm, recovery]):
                st.warning("Please complete every field.")
            elif not valid_username(clean_user):
                st.warning("Username must be 3–30 characters: letters, numbers, _, . or -.")
            elif len(new_pass) < 8:
                st.warning("Use a password with at least 8 characters.")
            elif new_pass != confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    create_user(clean_user, new_pass, recovery)
                    st.success("Account created. You can now log in.")
                except sqlite3.IntegrityError:
                    st.error("That username is already registered.")

    with reset_tab:
        with st.form("reset_form"):
            reset_user = st.text_input("Username", key="reset_username")
            reset_answer = st.text_input("Recovery answer", type="password")
            reset_pass = st.text_input("New password", type="password")
            reset_confirm = st.text_input("Confirm new password", type="password")
            submitted = st.form_submit_button("Reset password", use_container_width=True)
        if submitted:
            if len(reset_pass) < 8:
                st.warning("New password must contain at least 8 characters.")
            elif reset_pass != reset_confirm:
                st.error("Passwords do not match.")
            elif reset_user.strip() and reset_user.strip().lower() and reset_answer and reset_user:
                if reset_user_password(reset_user, reset_answer, reset_pass):
                    st.success("Password reset. Please log in.")
                else:
                    st.error("Username or recovery answer is incorrect.")


# ----------------------------- MAIN APP -----------------------------
def main_app():
    username = st.session_state.username
    df = get_transactions(username)
    current_month = date.today().strftime("%Y-%m")

    with st.sidebar:
        st.title("💰 Finance Manager")
        st.caption(f"Signed in as **{username}**")
        page = st.radio(
            "Navigation",
            ["Dashboard", "Transactions", "Monthly Budget", "Reports"],
            label_visibility="collapsed",
        )
        st.divider()
        if st.button("Log out", use_container_width=True):
            st.session_state.authenticated = False
            st.session_state.username = None
            st.rerun()
        st.caption("Your data is stored in a local SQLite database.")

    st.title(page)
    st.caption("A simple workspace to understand and manage your money.")

    if page == "Dashboard":
        income = df.loc[df["Type"] == "Income", "Amount"].sum() if not df.empty else 0
        expenses = df.loc[df["Type"] == "Expense", "Amount"].sum() if not df.empty else 0
        balance = income - expenses
        budget = get_budget(username, current_month)
        month_expenses = (
            df[(df["Type"] == "Expense") & (df["Date"].str.startswith(current_month))]["Amount"].sum()
            if not df.empty else 0
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total income", money(income))
        c2.metric("Total expenses", money(expenses))
        c3.metric("Current balance", money(balance))
        c4.metric("This month's budget", money(budget))

        if budget:
            remaining = budget - month_expenses
            st.progress(min(max(month_expenses / budget, 0), 1),
                        text=f"This month's expenses: {money(month_expenses)} of {money(budget)}")
            if remaining < 0:
                st.warning(f"You are {money(abs(remaining))} over your monthly budget.")
            else:
                st.success(f"{money(remaining)} remaining in this month's budget.")

        st.subheader("Recent transactions")
        if df.empty:
            st.info("No transactions yet. Add your first transaction from the Transactions page.")
        else:
            st.dataframe(df.head(8), use_container_width=True, hide_index=True)
            left, right = st.columns(2)
            by_type = df.groupby("Type", as_index=False)["Amount"].sum()
            left.plotly_chart(px.pie(by_type, names="Type", values="Amount",
                                     hole=0.55, title="Income vs Expenses"),
                              use_container_width=True)
            expense_df = df[df["Type"] == "Expense"]
            if not expense_df.empty:
                category_df = expense_df.groupby("Category", as_index=False)["Amount"].sum()
                right.plotly_chart(px.pie(category_df, names="Category", values="Amount",
                                          hole=0.55, title="Expenses by category"),
                                   use_container_width=True)

    elif page == "Transactions":
        st.subheader("Add a transaction")
        with st.form("add_transaction_form", clear_on_submit=True):
            col1, col2, col3 = st.columns(3)
            trans_type = col1.selectbox("Transaction type", ["Expense", "Income"])
            category = col2.selectbox("Category", CATEGORIES[trans_type])
            trans_date = col3.date_input("Date", value=date.today())
            title = st.text_input("Title / Description")
            amount = st.number_input("Amount (₹)", min_value=0.01, step=100.0, format="%.2f")
            submitted = st.form_submit_button("Add transaction", type="primary")
        if submitted:
            if not title.strip():
                st.error("Please enter a title.")
            else:
                add_transaction(username, trans_type, title, amount, category, trans_date)
                st.success("Transaction added.")
                st.rerun()

        st.divider()
        st.subheader("Transaction history")
        if df.empty:
            st.info("No transactions available.")
        else:
            f1, f2, f3 = st.columns(3)
            search = f1.text_input("Search title or category")
            type_filter = f2.selectbox("Type filter", ["All", "Income", "Expense"])
            categories = ["All"] + sorted(df["Category"].dropna().unique().tolist())
            category_filter = f3.selectbox("Category filter", categories)
            month_filter = st.text_input("Month filter (YYYY-MM)", placeholder="e.g. 2026-12")
            filtered = df.copy()
            if search:
                mask = (
                    filtered["Title"].str.contains(search, case=False, na=False)
                    | filtered["Category"].str.contains(search, case=False, na=False)
                )
                filtered = filtered[mask]
            if type_filter != "All":
                filtered = filtered[filtered["Type"] == type_filter]
            if category_filter != "All":
                filtered = filtered[filtered["Category"] == category_filter]
            if month_filter:
                if re.fullmatch(r"\d{4}-\d{2}", month_filter):
                    filtered = filtered[filtered["Date"].str.startswith(month_filter)]
                else:
                    st.warning("Enter the month as YYYY-MM.")
            st.dataframe(filtered, use_container_width=True, hide_index=True)

            st.markdown("**Edit or delete a transaction**")
            ids = filtered["id"].tolist()
            if ids:
                selected_id = st.selectbox(
                    "Choose transaction ID",
                    ids,
                    format_func=lambda x: f"#{x} — {filtered.loc[filtered['id'] == x, 'Title'].iloc[0]}"
                )
                selected = filtered[filtered["id"] == selected_id].iloc[0]
                with st.expander("Edit selected transaction"):
                    with st.form("edit_transaction_form"):
                        e1, e2 = st.columns(2)
                        edit_type = e1.selectbox(
                            "Type", ["Expense", "Income"],
                            index=["Expense", "Income"].index(selected["Type"])
                        )
                        edit_category = e2.text_input("Category", value=str(selected["Category"]))
                        edit_title = st.text_input("Title", value=str(selected["Title"]))
                        edit_amount = st.number_input(
                            "Amount (₹)", min_value=0.01, value=float(selected["Amount"]), step=100.0
                        )
                        try:
                            edit_date_value = date.fromisoformat(str(selected["Date"]))
                        except ValueError:
                            edit_date_value = date.today()
                        edit_date = st.date_input("Date", value=edit_date_value)
                        save_edit = st.form_submit_button("Save changes")
                    if save_edit:
                        if edit_title.strip() and edit_category.strip():
                            update_transaction(username, selected_id, edit_type, edit_title,
                                               edit_amount, edit_category, edit_date)
                            st.success("Transaction updated.")
                            st.rerun()
                        else:
                            st.error("Title and category are required.")
                if st.button("Delete selected transaction", type="secondary"):
                    st.session_state.confirm_delete_id = selected_id
                if st.session_state.get("confirm_delete_id") == selected_id:
                    st.warning("Are you sure you want to delete this transaction?")
                    yes, no = st.columns(2)
                    if yes.button("Yes, delete", type="primary"):
                        delete_transaction(username, selected_id)
                        st.session_state.confirm_delete_id = None
                        st.success("Transaction deleted.")
                        st.rerun()
                    if no.button("Cancel"):
                        st.session_state.confirm_delete_id = None
                        st.rerun()

    elif page == "Monthly Budget":
        st.subheader("Set or update your monthly budget")
        with st.form("budget_form"):
            selected_month = st.text_input("Month (YYYY-MM)", value=current_month)
            budget_amount = st.number_input("Budget amount (₹)", min_value=0.01, step=500.0)
            save = st.form_submit_button("Save budget", type="primary")
        if save:
            try:
                datetime.strptime(selected_month, "%Y-%m")
                save_budget(username, selected_month, budget_amount)
                st.success("Budget saved.")
                st.rerun()
            except ValueError:
                st.error("Enter a valid month in YYYY-MM format.")
        saved_budget = get_budget(username, current_month)
        this_month_expenses = (
            df[(df["Type"] == "Expense") & (df["Date"].str.startswith(current_month))]["Amount"].sum()
            if not df.empty else 0
        )
        st.metric("Current month's budget", money(saved_budget))
        st.metric("Current month's expenses", money(this_month_expenses))
        if saved_budget:
            st.progress(min(this_month_expenses / saved_budget, 1.0))
            st.write(f"Remaining: **{money(saved_budget - this_month_expenses)}**")

    elif page == "Reports":
        st.subheader("Charts and downloadable report")
        if df.empty:
            st.info("Add transactions to generate charts and reports.")
        else:
            monthly = df.copy()
            monthly["Month"] = monthly["Date"].str[:7]
            monthly_summary = monthly.groupby(["Month", "Type"], as_index=False)["Amount"].sum()
            st.plotly_chart(
                px.bar(monthly_summary, x="Month", y="Amount", color="Type",
                       barmode="group", title="Monthly income vs expenses"),
                use_container_width=True
            )
            expenses = df[df["Type"] == "Expense"]
            if not expenses.empty:
                category_summary = expenses.groupby("Category", as_index=False)["Amount"].sum()
                st.plotly_chart(
                    px.pie(category_summary, names="Category", values="Amount",
                           hole=0.45, title="Expense category breakdown"),
                    use_container_width=True
                )
            pdf_bytes = build_pdf(username, df)
            st.download_button(
                "📄 Download financial report (PDF)",
                data=pdf_bytes,
                file_name=f"finance_report_{username}_{date.today().isoformat()}.pdf",
                mime="application/pdf",
                type="primary",
            )
            csv_bytes = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Download transactions (CSV)",
                data=csv_bytes,
                file_name=f"transactions_{username}.csv",
                mime="text/csv",
            )


def main():
    init_db()
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if "username" not in st.session_state:
        st.session_state.username = None
    if st.session_state.authenticated and st.session_state.username:
        main_app()
    else:
        auth_screen()


if __name__ == "__main__":
    main()
