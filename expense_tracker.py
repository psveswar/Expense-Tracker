import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import hashlib
from datetime import datetime
import re

import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle


# =========================================================
# DATABASE
# =========================================================
DB_NAME = "expense_tracker.db"
conn = sqlite3.connect(DB_NAME)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    recovery_answer TEXT
)
""")

# Add recovery_answer to older databases created by previous versions.
try:
    cursor.execute("ALTER TABLE users ADD COLUMN recovery_answer TEXT")
except sqlite3.OperationalError:
    pass

cursor.execute("""
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    trans_type TEXT NOT NULL,
    title TEXT NOT NULL,
    amount REAL NOT NULL,
    category TEXT NOT NULL,
    date TEXT NOT NULL
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    month TEXT NOT NULL,
    amount REAL NOT NULL,
    UNIQUE(username, month)
)
""")
conn.commit()


# =========================================================
# HELPERS
# =========================================================
def hash_password(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def normalize_username(username):
    return username.strip().lower()


def valid_username(username):
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username))


def valid_month(month):
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        return False
    try:
        datetime.strptime(month, "%Y-%m")
        return True
    except ValueError:
        return False


# =========================================================
# APP
# =========================================================
root = tk.Tk()
root.title("Personal Finance Manager")
root.geometry("1250x780")
root.minsize(1100, 700)

current_username = None
dark_mode = False
login_frame = None
dashboard = None


# =========================================================
# THEME
# =========================================================
LIGHT = {
    "bg": "#f4f6f8",
    "fg": "#202124",
    "card": "#ffffff",
    "entry": "#ffffff",
    "button": "#e8eaed",
    "tree": "#ffffff",
    "select": "#dbeafe"
}

DARK = {
    "bg": "#181818",
    "fg": "#f5f5f5",
    "card": "#242424",
    "entry": "#303030",
    "button": "#3a3a3a",
    "tree": "#242424",
    "select": "#444444"
}


def theme():
    return DARK if dark_mode else LIGHT


def update_widget_theme(widget):
    t = theme()
    try:
        if isinstance(widget, (tk.Frame, tk.LabelFrame)):
            widget.configure(bg=t["bg"])
        elif isinstance(widget, tk.Label):
            widget.configure(bg=t["bg"], fg=t["fg"])
        elif isinstance(widget, tk.Button):
            widget.configure(
                bg=t["button"], fg=t["fg"],
                activebackground=t["button"],
                activeforeground=t["fg"]
            )
        elif isinstance(widget, tk.Entry):
            widget.configure(
                bg=t["entry"], fg=t["fg"],
                insertbackground=t["fg"]
            )
        elif isinstance(widget, tk.Text):
            widget.configure(
                bg=t["entry"], fg=t["fg"],
                insertbackground=t["fg"]
            )
    except tk.TclError:
        pass

    for child in widget.winfo_children():
        update_widget_theme(child)


def apply_theme():
    t = theme()
    root.configure(bg=t["bg"])

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(
        "Treeview",
        background=t["tree"],
        foreground=t["fg"],
        fieldbackground=t["tree"],
        rowheight=30
    )
    style.map(
        "Treeview",
        background=[("selected", t["select"])],
        foreground=[("selected", t["fg"])]
    )
    style.configure(
        "Treeview.Heading",
        background=t["button"],
        foreground=t["fg"],
        font=("Arial", 10, "bold")
    )
    style.configure(
        "TCombobox",
        fieldbackground=t["entry"],
        background=t["button"],
        foreground=t["fg"]
    )

    for widget in root.winfo_children():
        update_widget_theme(widget)


# =========================================================
# FORGOT PASSWORD
# =========================================================
def open_forgot_password():
    win = tk.Toplevel(root)
    win.title("Forgot Password")
    win.geometry("430x500")
    win.resizable(False, False)

    tk.Label(
        win, text="Reset Password",
        font=("Arial", 23, "bold")
    ).pack(pady=25)

    tk.Label(win, text="Username").pack()
    username_entry = tk.Entry(win, width=32)
    username_entry.pack(pady=8)

    tk.Label(
        win,
        text="Recovery answer (required for new accounts)\n"
             "Leave blank for an older account with no recovery answer.",
        justify="center"
    ).pack(pady=(15, 5))
    answer_entry = tk.Entry(win, width=32)
    answer_entry.pack(pady=8)

    tk.Label(win, text="New Password").pack(pady=(15, 5))
    new_password = tk.Entry(win, width=32, show="*")
    new_password.pack(pady=8)

    tk.Label(win, text="Confirm New Password").pack(pady=(15, 5))
    confirm_password = tk.Entry(win, width=32, show="*")
    confirm_password.pack(pady=8)

    def reset_password():
        u = normalize_username(username_entry.get())
        answer = answer_entry.get().strip().lower()
        p = new_password.get()
        c = confirm_password.get()

        if not u or not p or not c:
            messagebox.showwarning(
                "Missing Data",
                "Username and both password fields are required.",
                parent=win
            )
            return

        if len(p) < 6:
            messagebox.showwarning(
                "Weak Password",
                "Password must contain at least 6 characters.",
                parent=win
            )
            return

        if p != c:
            messagebox.showerror(
                "Error",
                "Passwords do not match.",
                parent=win
            )
            return

        cursor.execute(
            "SELECT recovery_answer FROM users WHERE lower(username)=?",
            (u,)
        )
        row = cursor.fetchone()

        if not row:
            messagebox.showerror(
                "Error",
                "Username not found.",
                parent=win
            )
            return

        # New accounts must verify the recovery answer.
        # Old accounts have NULL recovery_answer, so this keeps them usable.
        if row[0]:
            if row[0] != answer:
                messagebox.showerror(
                    "Error",
                    "Incorrect recovery answer.",
                    parent=win
                )
                return

        cursor.execute(
            "UPDATE users SET password=? WHERE lower(username)=?",
            (hash_password(p), u)
        )
        conn.commit()

        messagebox.showinfo(
            "Success",
            "Password reset successfully. You can now login.",
            parent=win
        )
        win.destroy()

    tk.Button(
        win,
        text="RESET PASSWORD",
        command=reset_password,
        width=25,
        pady=8
    ).pack(pady=25)

    apply_theme()
    win.transient(root)
    win.grab_set()


# =========================================================
# REGISTER
# =========================================================
def open_register():
    win = tk.Toplevel(root)
    win.title("Create Account")
    win.geometry("440x540")
    win.resizable(False, False)

    tk.Label(
        win,
        text="Create Account",
        font=("Arial", 24, "bold")
    ).pack(pady=25)

    tk.Label(win, text="Username (3–30 letters/numbers)").pack()
    username = tk.Entry(win, width=32)
    username.pack(pady=8)

    tk.Label(win, text="Password").pack()
    password = tk.Entry(win, width=32, show="*")
    password.pack(pady=8)

    tk.Label(win, text="Confirm Password").pack()
    confirm = tk.Entry(win, width=32, show="*")
    confirm.pack(pady=8)

    tk.Label(
        win,
        text="Recovery Answer\nExample: your favorite color",
        justify="center"
    ).pack(pady=(12, 5))
    recovery = tk.Entry(win, width=32)
    recovery.pack(pady=8)

    def register():
        u = normalize_username(username.get())
        p = password.get()
        c = confirm.get()
        answer = recovery.get().strip().lower()

        if not u or not p or not c or not answer:
            messagebox.showwarning(
                "Missing Data",
                "Please fill all fields.",
                parent=win
            )
            return

        if not valid_username(u):
            messagebox.showerror(
                "Invalid Username",
                "Username must be 3–30 characters and contain only letters, "
                "numbers, _, . or -.",
                parent=win
            )
            return

        if p != c:
            messagebox.showerror(
                "Error",
                "Passwords do not match.",
                parent=win
            )
            return

        if len(p) < 6:
            messagebox.showwarning(
                "Weak Password",
                "Password must contain at least 6 characters.",
                parent=win
            )
            return

        # Case-insensitive duplicate check.
        cursor.execute(
            "SELECT id FROM users WHERE lower(username)=?",
            (u,)
        )
        if cursor.fetchone():
            messagebox.showerror(
                "Username Already Exists",
                f"The username '{u}' is already registered.\n\n"
                "Use LOGIN or FORGOT PASSWORD instead.",
                parent=win
            )
            return

        cursor.execute(
            """
            INSERT INTO users(username, password, recovery_answer)
            VALUES (?, ?, ?)
            """,
            (u, hash_password(p), answer)
        )
        conn.commit()

        messagebox.showinfo(
            "Success",
            "Account created successfully!\nYou can now login.",
            parent=win
        )
        win.destroy()

    tk.Button(
        win,
        text="CREATE ACCOUNT",
        command=register,
        width=25,
        pady=8
    ).pack(pady=25)

    apply_theme()
    win.transient(root)
    win.grab_set()


# =========================================================
# LOGIN
# =========================================================
def login_user():
    global current_username

    username = normalize_username(login_username.get())
    password = login_password.get()

    if not username or not password:
        messagebox.showwarning(
            "Missing Data",
            "Enter username and password."
        )
        return

    # Case-insensitive username lookup + hashed password comparison.
    cursor.execute(
        """
        SELECT username, password
        FROM users
        WHERE lower(username)=?
        """,
        (username,)
    )
    user = cursor.fetchone()

    if user and user[1] == hash_password(password):
        current_username = user[0]
        login_frame.destroy()
        open_dashboard()
    else:
        messagebox.showerror(
            "Login Failed",
            "Invalid username or password.\n\n"
            "Check spelling/password or use Forgot Password."
        )


# =========================================================
# LOGIN SCREEN
# =========================================================
def create_login_screen():
    global login_frame, login_username, login_password

    login_frame = tk.Frame(root)
    login_frame.pack(expand=True)

    tk.Label(
        login_frame,
        text="💰",
        font=("Arial", 50)
    ).pack(pady=10)

    tk.Label(
        login_frame,
        text="Personal Finance Manager",
        font=("Arial", 26, "bold")
    ).pack()

    tk.Label(
        login_frame,
        text="Income • Expense • Budget",
        font=("Arial", 12)
    ).pack(pady=5)

    tk.Label(login_frame, text="Username").pack(pady=(30, 5))
    login_username = tk.Entry(
        login_frame, width=30, font=("Arial", 12)
    )
    login_username.pack()

    tk.Label(login_frame, text="Password").pack(pady=(15, 5))
    login_password = tk.Entry(
        login_frame, width=30, show="*", font=("Arial", 12)
    )
    login_password.pack()

    tk.Button(
        login_frame,
        text="LOGIN",
        command=login_user,
        width=25,
        pady=8
    ).pack(pady=18)

    tk.Button(
        login_frame,
        text="FORGOT PASSWORD?",
        command=open_forgot_password,
        width=25,
        pady=8
    ).pack(pady=3)

    tk.Button(
        login_frame,
        text="CREATE NEW ACCOUNT",
        command=open_register,
        width=25,
        pady=8
    ).pack(pady=3)

    login_password.bind("<Return>", lambda event: login_user())
    apply_theme()


# =========================================================
# DASHBOARD
# =========================================================
def open_dashboard():
    global dashboard
    dashboard = tk.Frame(root)
    dashboard.pack(fill="both", expand=True)

    header = tk.Frame(dashboard, padx=20, pady=15)
    header.pack(fill="x")

    tk.Label(
        header,
        text="💰 Personal Finance Manager",
        font=("Arial", 23, "bold")
    ).pack(side="left")

    tk.Label(
        header,
        text=f"Welcome, {current_username}",
        font=("Arial", 11)
    ).pack(side="left", padx=25)

    tk.Button(
        header,
        text="🌙 Dark Mode",
        command=toggle_dark_mode
    ).pack(side="right", padx=5)

    tk.Button(
        header,
        text="Logout",
        command=logout
    ).pack(side="right", padx=5)

    tk.Label(
        dashboard,
        text="Financial Dashboard",
        font=("Arial", 21, "bold")
    ).pack(anchor="w", padx=25)

    cards = tk.Frame(dashboard)
    cards.pack(fill="x", padx=20, pady=15)

    card_specs = [
        ("TOTAL INCOME", "₹0.00"),
        ("TOTAL EXPENSE", "₹0.00"),
        ("CURRENT BALANCE", "₹0.00"),
        ("MONTHLY BUDGET", "₹0.00")
    ]
    value_labels = []

    for title, initial in card_specs:
        card = tk.Frame(
            cards, bd=1, relief="solid",
            padx=20, pady=10
        )
        card.pack(
            side="left", fill="both",
            expand=True, padx=5
        )
        tk.Label(card, text=title).pack()
        value = tk.Label(
            card, text=initial,
            font=("Arial", 19, "bold")
        )
        value.pack(pady=5)
        value_labels.append(value)

    income_value, expense_value, balance_value, budget_value = value_labels

    main = tk.Frame(dashboard)
    main.pack(fill="both", expand=True, padx=20)

    left = tk.LabelFrame(
        main, text="Add Transaction",
        padx=15, pady=15
    )
    left.pack(side="left", fill="y", padx=5)

    tk.Label(left, text="Type").pack(anchor="w")
    type_combo = ttk.Combobox(
        left,
        values=["Income", "Expense"],
        state="readonly",
        width=25
    )
    type_combo.pack(pady=5)
    type_combo.set("Expense")

    tk.Label(left, text="Title").pack(anchor="w")
    title_entry = tk.Entry(left, width=28)
    title_entry.pack(pady=5)

    tk.Label(left, text="Amount").pack(anchor="w")
    amount_entry = tk.Entry(left, width=28)
    amount_entry.pack(pady=5)

    tk.Label(left, text="Category / Source").pack(anchor="w")
    category_combo = ttk.Combobox(left, width=25)
    category_combo.pack(pady=5)

    def update_categories(event=None):
        if type_combo.get() == "Expense":
            values = [
                "Food", "Travel", "Shopping", "Education",
                "Bills", "Entertainment", "Health", "Rent", "Other"
            ]
        else:
            values = [
                "Salary", "Freelancing", "Business",
                "Pocket Money", "Investment", "Gift", "Other"
            ]
        category_combo["values"] = values
        category_combo.set("")

    type_combo.bind("<<ComboboxSelected>>", update_categories)
    update_categories()

    def add_transaction():
        trans_type = type_combo.get()
        title = title_entry.get().strip()
        amount_text = amount_entry.get().strip()
        category = category_combo.get().strip()

        if not title or not amount_text or not category:
            messagebox.showwarning(
                "Missing Data",
                "Please fill all transaction fields."
            )
            return

        try:
            amount = float(amount_text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Invalid Amount",
                "Enter a valid positive amount."
            )
            return

        date = datetime.now().strftime("%Y-%m-%d")

        cursor.execute(
            """
            INSERT INTO transactions
            (username, trans_type, title, amount, category, date)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                current_username,
                trans_type,
                title,
                amount,
                category,
                date
            )
        )
        conn.commit()

        title_entry.delete(0, tk.END)
        amount_entry.delete(0, tk.END)
        category_combo.set("")

        update_dashboard()
        messagebox.showinfo(
            "Success",
            f"{trans_type} added successfully."
        )

    tk.Button(
        left,
        text="➕ ADD TRANSACTION",
        command=add_transaction,
        width=25,
        pady=8
    ).pack(pady=20)

    budget_box = tk.LabelFrame(
        left, text="Monthly Budget",
        padx=10, pady=10
    )
    budget_box.pack(fill="x", pady=10)

    tk.Label(budget_box, text="Month (YYYY-MM)").pack(anchor="w")
    budget_month = tk.Entry(budget_box, width=25)
    budget_month.insert(
        0, datetime.now().strftime("%Y-%m")
    )
    budget_month.pack(pady=5)

    tk.Label(budget_box, text="Budget Amount").pack(anchor="w")
    budget_entry = tk.Entry(budget_box, width=25)
    budget_entry.pack(pady=5)

    def save_budget():
        month = budget_month.get().strip()
        amount_text = budget_entry.get().strip()

        if not valid_month(month):
            messagebox.showerror(
                "Invalid Month",
                "Enter month in YYYY-MM format."
            )
            return

        try:
            amount = float(amount_text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Invalid Budget",
                "Enter a valid positive budget amount."
            )
            return

        cursor.execute(
            """
            INSERT INTO budgets(username, month, amount)
            VALUES (?, ?, ?)
            ON CONFLICT(username, month)
            DO UPDATE SET amount = excluded.amount
            """,
            (current_username, month, amount)
        )
        conn.commit()

        update_dashboard()
        messagebox.showinfo(
            "Success",
            "Monthly budget saved."
        )

    tk.Button(
        budget_box,
        text="💰 SAVE BUDGET",
        command=save_budget
    ).pack(pady=8)

    right = tk.Frame(main)
    right.pack(side="left", fill="both", expand=True, padx=5)

    filter_frame = tk.Frame(right)
    filter_frame.pack(fill="x", pady=5)

    tk.Label(filter_frame, text="Search:").pack(side="left")
    search_entry = tk.Entry(filter_frame, width=18)
    search_entry.pack(side="left", padx=5)

    tk.Label(filter_frame, text="Type:").pack(side="left")
    filter_type = ttk.Combobox(
        filter_frame,
        values=["All", "Income", "Expense"],
        state="readonly",
        width=10
    )
    filter_type.set("All")
    filter_type.pack(side="left", padx=5)

    tk.Label(filter_frame, text="Category:").pack(side="left")
    filter_category = ttk.Combobox(
        filter_frame,
        values=["All"],
        state="readonly",
        width=14
    )
    filter_category.set("All")
    filter_category.pack(side="left", padx=5)

    tk.Label(filter_frame, text="Month:").pack(side="left")
    filter_month = tk.Entry(filter_frame, width=10)
    filter_month.pack(side="left", padx=5)

    columns = ("ID", "Type", "Title", "Amount", "Category", "Date")
    table = ttk.Treeview(
        right, columns=columns, show="headings"
    )

    widths = {
        "ID": 55, "Type": 85, "Title": 150,
        "Amount": 105, "Category": 120, "Date": 100
    }
    for col in columns:
        table.heading(col, text=col)
        table.column(
            col, width=widths[col],
            anchor="center"
        )

    scrollbar = ttk.Scrollbar(
        right, orient="vertical",
        command=table.yview
    )
    table.configure(yscrollcommand=scrollbar.set)
    table.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    def refresh_table():
        for item in table.get_children():
            table.delete(item)

        search = search_entry.get().strip().lower()
        selected_type = filter_type.get()
        selected_category = filter_category.get()
        month = filter_month.get().strip()

        cursor.execute(
            """
            SELECT id, trans_type, title, amount, category, date
            FROM transactions
            WHERE username=?
            ORDER BY date DESC, id DESC
            """,
            (current_username,)
        )
        rows = cursor.fetchall()

        for trans_id, trans_type, title, amount, category, date in rows:
            text = f"{trans_type} {title} {category}".lower()

            if search and search not in text:
                continue
            if selected_type != "All" and trans_type != selected_type:
                continue
            if selected_category != "All" and category != selected_category:
                continue
            if month and not date.startswith(month):
                continue

            table.insert(
                "",
                tk.END,
                values=(
                    trans_id,
                    trans_type,
                    title,
                    f"₹{amount:.2f}",
                    category,
                    date
                )
            )

    def update_filter_categories():
        cursor.execute(
            """
            SELECT DISTINCT category
            FROM transactions
            WHERE username=?
            ORDER BY category
            """,
            (current_username,)
        )
        categories = [row[0] for row in cursor.fetchall()]
        filter_category["values"] = ["All"] + categories
        if filter_category.get() not in filter_category["values"]:
            filter_category.set("All")

    def clear_filters():
        search_entry.delete(0, tk.END)
        filter_type.set("All")
        filter_category.set("All")
        filter_month.delete(0, tk.END)
        refresh_table()

    tk.Button(
        filter_frame,
        text="🔍 Search / Filter",
        command=refresh_table
    ).pack(side="left", padx=5)

    tk.Button(
        filter_frame,
        text="Clear",
        command=clear_filters
    ).pack(side="left")

    def edit_transaction():
        selected = table.selection()
        if not selected:
            messagebox.showwarning(
                "Select Transaction",
                "Select a transaction first."
            )
            return

        trans_id = table.item(selected[0])["values"][0]

        cursor.execute(
            """
            SELECT trans_type, title, amount, category, date
            FROM transactions
            WHERE id=? AND username=?
            """,
            (trans_id, current_username)
        )
        row = cursor.fetchone()
        if not row:
            return

        win = tk.Toplevel(root)
        win.title("Edit Transaction")
        win.geometry("420x500")
        win.resizable(False, False)

        tk.Label(
            win,
            text="Edit Transaction",
            font=("Arial", 22, "bold")
        ).pack(pady=20)

        tk.Label(win, text="Type").pack()
        edit_type = ttk.Combobox(
            win,
            values=["Income", "Expense"],
            state="readonly",
            width=28
        )
        edit_type.set(row[0])
        edit_type.pack(pady=5)

        tk.Label(win, text="Title").pack()
        edit_title = tk.Entry(win, width=30)
        edit_title.insert(0, row[1])
        edit_title.pack(pady=5)

        tk.Label(win, text="Amount").pack()
        edit_amount = tk.Entry(win, width=30)
        edit_amount.insert(0, row[2])
        edit_amount.pack(pady=5)

        tk.Label(win, text="Category").pack()
        edit_category = tk.Entry(win, width=30)
        edit_category.insert(0, row[3])
        edit_category.pack(pady=5)

        tk.Label(win, text="Date (YYYY-MM-DD)").pack()
        edit_date = tk.Entry(win, width=30)
        edit_date.insert(0, row[4])
        edit_date.pack(pady=5)

        def save_edit():
            title = edit_title.get().strip()
            category = edit_category.get().strip()
            date = edit_date.get().strip()

            if not title or not category:
                messagebox.showwarning(
                    "Missing Data",
                    "Title and category are required.",
                    parent=win
                )
                return

            try:
                amount = float(edit_amount.get())
                if amount <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror(
                    "Error",
                    "Invalid amount.",
                    parent=win
                )
                return

            try:
                datetime.strptime(date, "%Y-%m-%d")
            except ValueError:
                messagebox.showerror(
                    "Error",
                    "Date must be YYYY-MM-DD.",
                    parent=win
                )
                return

            cursor.execute(
                """
                UPDATE transactions
                SET trans_type=?, title=?, amount=?,
                    category=?, date=?
                WHERE id=? AND username=?
                """,
                (
                    edit_type.get(),
                    title,
                    amount,
                    category,
                    date,
                    trans_id,
                    current_username
                )
            )
            conn.commit()

            win.destroy()
            update_dashboard()
            messagebox.showinfo(
                "Success",
                "Transaction updated successfully."
            )

        tk.Button(
            win,
            text="💾 SAVE CHANGES",
            command=save_edit,
            width=25,
            pady=8
        ).pack(pady=20)

        apply_theme()
        win.transient(root)
        win.grab_set()

    def delete_transaction():
        selected = table.selection()
        if not selected:
            messagebox.showwarning(
                "Select Transaction",
                "Select a transaction first."
            )
            return

        trans_id = table.item(selected[0])["values"][0]

        if not messagebox.askyesno(
            "Confirm Delete",
            "Delete selected transaction?"
        ):
            return

        cursor.execute(
            """
            DELETE FROM transactions
            WHERE id=? AND username=?
            """,
            (trans_id, current_username)
        )
        conn.commit()

        update_dashboard()
        messagebox.showinfo("Deleted", "Transaction deleted.")

    buttons = tk.Frame(right)
    buttons.pack(fill="x", pady=8)

    tk.Button(
        buttons, text="✏️ Edit",
        command=edit_transaction
    ).pack(side="left", padx=5)

    tk.Button(
        buttons, text="🗑️ Delete",
        command=delete_transaction
    ).pack(side="left", padx=5)

    tk.Button(
        buttons, text="📊 Monthly Chart",
        command=monthly_chart
    ).pack(side="left", padx=5)

    tk.Button(
        buttons, text="🥧 Category Chart",
        command=category_chart
    ).pack(side="left", padx=5)

    tk.Button(
        buttons, text="📄 PDF Report",
        command=generate_pdf
    ).pack(side="left", padx=5)

    def update_dashboard():
        cursor.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN trans_type='Income'
                    THEN amount ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN trans_type='Expense'
                    THEN amount ELSE 0 END), 0)
            FROM transactions
            WHERE username=?
            """,
            (current_username,)
        )
        total_income, total_expense = cursor.fetchone()
        balance = total_income - total_expense

        current_month = datetime.now().strftime("%Y-%m")
        cursor.execute(
            """
            SELECT amount
            FROM budgets
            WHERE username=? AND month=?
            """,
            (current_username, current_month)
        )
        budget_row = cursor.fetchone()
        budget = budget_row[0] if budget_row else 0

        income_value.config(text=f"₹{total_income:,.2f}")
        expense_value.config(text=f"₹{total_expense:,.2f}")
        balance_value.config(text=f"₹{balance:,.2f}")
        budget_value.config(text=f"₹{budget:,.2f}")

        refresh_table()
        update_filter_categories()
        apply_theme()

    update_dashboard()


# =========================================================
# CHARTS
# =========================================================
def monthly_chart():
    cursor.execute(
        """
        SELECT substr(date,1,7), trans_type, SUM(amount)
        FROM transactions
        WHERE username=?
        GROUP BY substr(date,1,7), trans_type
        ORDER BY substr(date,1,7)
        """,
        (current_username,)
    )
    rows = cursor.fetchall()

    if not rows:
        messagebox.showinfo(
            "No Data",
            "No transaction data available."
        )
        return

    data = {}
    for month, trans_type, amount in rows:
        data.setdefault(month, {"Income": 0, "Expense": 0})
        data[month][trans_type] = amount

    months = list(data.keys())
    incomes = [data[m]["Income"] for m in months]
    expenses = [data[m]["Expense"] for m in months]

    x = list(range(len(months)))
    plt.figure(figsize=(10, 6))
    plt.bar(
        [i - 0.2 for i in x],
        incomes,
        width=0.4,
        label="Income"
    )
    plt.bar(
        [i + 0.2 for i in x],
        expenses,
        width=0.4,
        label="Expense"
    )
    plt.xticks(x, months, rotation=45)
    plt.xlabel("Month")
    plt.ylabel("Amount")
    plt.title("Monthly Income vs Expenses")
    plt.legend()
    plt.tight_layout()
    plt.show()


def category_chart():
    cursor.execute(
        """
        SELECT category, SUM(amount)
        FROM transactions
        WHERE username=? AND trans_type='Expense'
        GROUP BY category
        ORDER BY SUM(amount) DESC
        """,
        (current_username,)
    )
    rows = cursor.fetchall()

    if not rows:
        messagebox.showinfo(
            "No Data",
            "No expense data available."
        )
        return

    categories = [row[0] for row in rows]
    amounts = [row[1] for row in rows]

    plt.figure(figsize=(8, 8))
    plt.pie(
        amounts,
        labels=categories,
        autopct="%1.1f%%",
        startangle=90
    )
    plt.title("Expense by Category")
    plt.tight_layout()
    plt.show()


# =========================================================
# PDF REPORT
# =========================================================
def generate_pdf():
    file_path = filedialog.asksaveasfilename(
        title="Save Finance Report",
        defaultextension=".pdf",
        filetypes=[("PDF Files", "*.pdf")]
    )
    if not file_path:
        return

    cursor.execute(
        """
        SELECT trans_type, title, amount, category, date
        FROM transactions
        WHERE username=?
        ORDER BY date DESC, id DESC
        """,
        (current_username,)
    )
    rows = cursor.fetchall()

    if not rows:
        messagebox.showinfo(
            "No Data",
            "No transactions available."
        )
        return

    cursor.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN trans_type='Income'
                THEN amount ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN trans_type='Expense'
                THEN amount ELSE 0 END), 0)
        FROM transactions
        WHERE username=?
        """,
        (current_username,)
    )
    total_income, total_expense = cursor.fetchone()
    balance = total_income - total_expense

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        rightMargin=30,
        leftMargin=30,
        topMargin=30,
        bottomMargin=30
    )

    styles = getSampleStyleSheet()
    story = [
        Paragraph("Personal Finance Report", styles["Title"]),
        Spacer(1, 10),
        Paragraph(
            f"Username: {current_username}",
            styles["Normal"]
        ),
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            styles["Normal"]
        ),
        Spacer(1, 15)
    ]

    summary_data = [
        ["Financial Summary", "Amount"],
        ["Total Income", f"Rs. {total_income:,.2f}"],
        ["Total Expenses", f"Rs. {total_expense:,.2f}"],
        ["Balance", f"Rs. {balance:,.2f}"]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[250, 150]
    )
    summary_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")
        ])
    )
    story.append(summary_table)
    story.append(Spacer(1, 20))

    transaction_data = [
        ["Type", "Title", "Amount", "Category", "Date"]
    ]
    for row in rows:
        transaction_data.append([
            row[0],
            row[1],
            f"Rs. {row[2]:,.2f}",
            row[3],
            row[4]
        ])

    transaction_table = Table(
        transaction_data,
        repeatRows=1,
        colWidths=[70, 120, 80, 100, 80]
    )
    transaction_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8)
        ])
    )
    story.append(transaction_table)

    try:
        doc.build(story)
    except Exception as e:
        messagebox.showerror(
            "PDF Error",
            f"Could not create PDF:\n{e}"
        )
        return

    messagebox.showinfo(
        "PDF Created",
        "PDF finance report created successfully!"
    )


# =========================================================
# DARK MODE / LOGOUT / CLOSE
# =========================================================
def toggle_dark_mode():
    global dark_mode
    dark_mode = not dark_mode
    apply_theme()


def logout():
    global current_username, dashboard

    if not messagebox.askyesno(
        "Logout",
        "Do you want to logout?"
    ):
        return

    current_username = None
    if dashboard is not None:
        dashboard.destroy()
        dashboard = None
    create_login_screen()


def close_application():
    try:
        conn.commit()
        conn.close()
    finally:
        root.destroy()


root.protocol("WM_DELETE_WINDOW", close_application)

create_login_screen()
root.mainloop()
