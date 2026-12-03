from flask import Flask, render_template, request,redirect,Response
import csv
from datetime import datetime
import sqlite3
import io

app = Flask(__name__)
def create_database():
    conn = sqlite3.connect("expenses.db")

    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            description TEXT
        )
    """)

    conn.commit()
    conn.close()
def migrate_csv_data():
    conn = sqlite3.connect("expenses.db")
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM expenses")
    count = cursor.fetchone()[0]

    if count == 0:
        try:
            with open("expenses.csv", "r") as file:
                reader = csv.reader(file)

                for row in reader:
                    if len(row) == 4:
                        cursor.execute("""
                            INSERT INTO expenses
                            (date, category, amount, description)
                            VALUES (?, ?, ?, ?)
                        """, row)

            conn.commit()

        except FileNotFoundError:
            pass

    conn.close()


migrate_csv_data()

create_database()




@app.route("/")
def home():
    conn = sqlite3.connect("expenses.db")
    cursor = conn.cursor()

    # Total expenses
    cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses")
    total = cursor.fetchone()[0]

    # Total transactions
    cursor.execute("SELECT COUNT(*) FROM expenses")
    transaction_count = cursor.fetchone()[0]

    # Average expense
    cursor.execute("SELECT COALESCE(AVG(amount), 0) FROM expenses")
    average_expense = cursor.fetchone()[0]

    # Highest expense
    cursor.execute("SELECT COALESCE(MAX(amount), 0) FROM expenses")
    highest_expense = cursor.fetchone()[0]

    # This month's expenses
    current_month = datetime.now().strftime("%Y-%m")

    cursor.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE date LIKE ?",
        (current_month + "%",)
    )
    monthly_total = cursor.fetchone()[0]

    # Category-wise expenses
    cursor.execute("""
        SELECT category, SUM(amount)
        FROM expenses
        GROUP BY category
    """)
    category_data = cursor.fetchall()

    # Monthly spending analytics
    cursor.execute("""
        SELECT strftime('%Y-%m', date), SUM(amount)
        FROM expenses
        GROUP BY strftime('%Y-%m', date)
        ORDER BY strftime('%Y-%m', date)
    """)
    monthly_data = cursor.fetchall()

    conn.close()

    return render_template(
        "index.html",
        total=total,
        transaction_count=transaction_count,
        monthly_total=monthly_total,
        category_data=category_data,
        monthly_data=monthly_data,
        average_expense=average_expense,
        highest_expense=highest_expense
    )



@app.route("/add", methods=["POST"])
def add_expense():
    date = request.form.get("date", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()

    try:
        amount = float(request.form.get("amount", ""))
        datetime.strptime(date, "%Y-%m-%d")
    except (ValueError, TypeError):
        return "Invalid date or amount. Please enter valid details.", 400

    allowed_categories = [
        "Food", "Travel", "Shopping",
        "Education", "Bills", "Other"
    ]

    if amount <= 0 or category not in allowed_categories or not description:
        return "Invalid expense details.", 400

    conn = sqlite3.connect("expenses.db")
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO expenses (date, category, amount, description)
        VALUES (?, ?, ?, ?)
    """, (date, category, amount, description))

    conn.commit()
    conn.close()

    return redirect("/")




@app.route("/expenses")
def show_expenses():
    conn = sqlite3.connect("expenses.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    category = request.args.get("category", "")
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")
    search = request.args.get("search", "")

    query = "SELECT * FROM expenses WHERE 1=1"
    params = []

    if category:
        query += " AND category = ?"
        params.append(category)

    if date_from:
        query += " AND date >= ?"
        params.append(date_from)

    if date_to:
        query += " AND date <= ?"
        params.append(date_to)

    if search:
        query += " AND (description LIKE ? OR category LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])

    query += " ORDER BY date DESC, id DESC"

    cursor.execute(query, params)
    expenses = cursor.fetchall()

    total_query = "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE 1=1"
    cursor.execute(total_query + query[query.index(" WHERE 1=1") + 10:query.index(" ORDER BY")], params)
    total = cursor.fetchone()[0]

    conn.close()

    return render_template(
        "expenses.html",
        expenses=expenses,
        total=total,
        selected_category=category,
        date_from=date_from,
        date_to=date_to,
        search=search
    )

@app.route("/delete/<int:expense_id>", methods=["POST"])
def delete_expense(expense_id):
    conn = sqlite3.connect("expenses.db")
    cursor = conn.cursor()

    cursor.execute(
        "DELETE FROM expenses WHERE id = ?",
        (expense_id,)
    )

    conn.commit()
    conn.close()

    return redirect("/expenses")

@app.route("/export")
def export_expenses():

    conn = sqlite3.connect("expenses.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT date, category, amount, description
        FROM expenses
        ORDER BY date DESC
    """)

    expenses = cursor.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Date", "Category", "Amount", "Description"])
    writer.writerows(expenses)

    response = Response(
        output.getvalue(),
        mimetype="text/csv"
    )

    response.headers["Content-Disposition"] = "attachment; filename=ExpensePro_Transactions.csv"

    return response



@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
def edit_expense(expense_id):

    conn = sqlite3.connect("expenses.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM expenses WHERE id = ?",
        (expense_id,)
    )
    expense = cursor.fetchone()

    if expense is None:
        conn.close()
        return "Expense not found", 404

    if request.method == "POST":

        date = request.form.get("date", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()

        try:
            amount = float(request.form.get("amount", ""))
            datetime.strptime(date, "%Y-%m-%d")
        except (ValueError, TypeError):
            conn.close()
            return "Invalid date or amount.", 400

        allowed_categories = [
            "Food", "Travel", "Shopping",
            "Education", "Bills", "Other"
        ]

        if amount <= 0 or category not in allowed_categories or not description:
            conn.close()
            return "Invalid expense details.", 400

        cursor.execute("""
            UPDATE expenses
            SET date = ?, category = ?, amount = ?, description = ?
            WHERE id = ?
        """, (date, category, amount, description, expense_id))

        conn.commit()
        conn.close()

        return redirect("/expenses")

    conn.close()

    return render_template("edit_expense.html", expense=expense)


if __name__ == "__main__":
    app.run(debug=True)