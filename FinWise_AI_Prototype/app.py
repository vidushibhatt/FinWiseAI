import os, sqlite3, csv, io
from datetime import datetime, date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, make_response
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "finwise.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS entries(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('income','expense','commitment')),
            title TEXT NOT NULL, category TEXT NOT NULL, amount REAL NOT NULL,
            frequency TEXT NOT NULL DEFAULT 'monthly', entry_date TEXT NOT NULL,
            note TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS goals(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            title TEXT NOT NULL, target REAL NOT NULL, saved REAL NOT NULL DEFAULT 0,
            target_date TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS scenarios(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            title TEXT NOT NULL, cost_type TEXT NOT NULL, amount REAL NOT NULL,
            duration INTEGER DEFAULT 1, frequency TEXT DEFAULT 'monthly',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)

init_db()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("signin"))
        return fn(*args, **kwargs)
    return wrapped

def monthly_amount(amount, frequency):
    factors = {"weekly": 52/12, "monthly": 1, "yearly": 1/12, "one-time": 0}
    return float(amount) * factors.get(frequency, 1)

def finance_snapshot(user_id):
    with db() as con:
        rows = con.execute("SELECT * FROM entries WHERE user_id=?", (user_id,)).fetchall()
        goals = con.execute("SELECT * FROM goals WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()
    totals = {"income": 0.0, "expense": 0.0, "commitment": 0.0}
    categories = {}
    for r in rows:
        if r["frequency"] == "one-time":
            continue
        m = monthly_amount(r["amount"], r["frequency"])
        totals[r["kind"]] += m
        if r["kind"] in ("expense", "commitment"):
            categories[r["category"]] = categories.get(r["category"], 0) + m
    balance = totals["income"] - totals["expense"] - totals["commitment"]
    outflow = totals["expense"] + totals["commitment"]
    savings_rate = (max(balance, 0) / totals["income"] * 100) if totals["income"] else 0
    return rows, goals, totals, balance, outflow, categories, savings_rate

def money(n):
    return "₹{:,.0f}".format(float(n or 0))

@app.context_processor
def inject_globals():
    return {"money": money, "current_year": datetime.now().year}

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("landing.html")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name","").strip()
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email and a password with at least 8 characters.", "error")
            return render_template("auth.html", mode="signup")
        try:
            with db() as con:
                cur = con.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                                  (name,email,generate_password_hash(password)))
                session["user_id"] = cur.lastrowid
                session["user_name"] = name
            flash("Your FinWise space is ready. Start with your monthly numbers.", "success")
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("An account with this email already exists. Please sign in.", "error")
    return render_template("auth.html", mode="signup")

@app.route("/signin", methods=["GET", "POST"])
def signin():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("auth.html", mode="signin")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/dashboard")
@login_required
def dashboard():
    rows, goals, totals, balance, outflow, categories, savings_rate = finance_snapshot(session["user_id"])
    recent = sorted(rows, key=lambda r: (r["entry_date"], r["id"]), reverse=True)[:5]
    max_cat = max(categories.values(), default=1)
    category_data = [{"name":k,"amount":v,"width":min(100,v/max_cat*100)} for k,v in sorted(categories.items(), key=lambda x:x[1], reverse=True)[:5]]
    goal_data = [{"id":g["id"],"title":g["title"],"target":g["target"],"saved":g["saved"],
                  "progress":min(100, g["saved"]/g["target"]*100 if g["target"] else 0)} for g in goals]
    health = "Strong" if savings_rate >= 20 else ("Building" if savings_rate >= 5 else "Needs attention")
    return render_template("dashboard.html", totals=totals, balance=balance, outflow=outflow,
        savings_rate=savings_rate, health=health, recent=recent, categories=category_data,
        goals=goal_data, entry_count=len(rows))

@app.route("/transactions", methods=["GET","POST"])
@login_required
def transactions():
    uid = session["user_id"]
    if request.method == "POST":
        kind = request.form.get("kind")
        title = request.form.get("title","").strip()
        category = request.form.get("category","Other").strip()
        freq = request.form.get("frequency","monthly")
        entry_date = request.form.get("entry_date") or date.today().isoformat()
        note = request.form.get("note","").strip()
        try:
            amount = float(request.form.get("amount",""))
            if kind not in ("income","expense","commitment") or amount < 0 or not title:
                raise ValueError()
            with db() as con:
                con.execute("""INSERT INTO entries(user_id,kind,title,category,amount,frequency,entry_date,note)
                               VALUES(?,?,?,?,?,?,?,?)""",
                            (uid,kind,title,category,amount,freq,entry_date,note))
            flash("Money entry saved.", "success")
        except (ValueError, TypeError):
            flash("Check the title and enter a valid non-negative amount.", "error")
        return redirect(url_for("transactions"))
    with db() as con:
        items = con.execute("SELECT * FROM entries WHERE user_id=? ORDER BY entry_date DESC,id DESC", (uid,)).fetchall()
    return render_template("transactions.html", items=items)

@app.route("/delete-entry/<int:item_id>", methods=["POST"])
@login_required
def delete_entry(item_id):
    with db() as con:
        con.execute("DELETE FROM entries WHERE id=? AND user_id=?", (item_id,session["user_id"]))
    flash("Entry deleted.", "success")
    return redirect(url_for("transactions"))

@app.route("/goals", methods=["GET","POST"])
@login_required
def goals():
    uid = session["user_id"]
    if request.method == "POST":
        action = request.form.get("action","create")
        try:
            if action == "add":
                gid = int(request.form.get("goal_id"))
                amount = float(request.form.get("add_amount",""))
                if amount <= 0: raise ValueError()
                with db() as con:
                    con.execute("UPDATE goals SET saved=saved+? WHERE id=? AND user_id=?", (amount,gid,uid))
                flash("Progress added to your goal.", "success")
            else:
                title = request.form.get("title","").strip()
                target = float(request.form.get("target",""))
                saved = float(request.form.get("saved","0") or 0)
                target_date = request.form.get("target_date") or None
                if not title or target <= 0 or saved < 0: raise ValueError()
                with db() as con:
                    con.execute("INSERT INTO goals(user_id,title,target,saved,target_date) VALUES(?,?,?,?,?)",
                                (uid,title,target,saved,target_date))
                flash("Savings goal created.", "success")
        except (ValueError, TypeError):
            flash("Please check the goal details and amounts.", "error")
        return redirect(url_for("goals"))
    with db() as con:
        items = con.execute("SELECT * FROM goals WHERE user_id=? ORDER BY id DESC",(uid,)).fetchall()
    return render_template("goals.html", goals=items)

@app.route("/delete-goal/<int:goal_id>", methods=["POST"])
@login_required
def delete_goal(goal_id):
    with db() as con:
        con.execute("DELETE FROM goals WHERE id=? AND user_id=?", (goal_id,session["user_id"]))
    flash("Goal removed.", "success")
    return redirect(url_for("goals"))

@app.route("/decision-lab", methods=["GET","POST"])
@login_required
def decision_lab():
    uid = session["user_id"]
    _, _, totals, balance, outflow, _, _ = finance_snapshot(uid)
    result = None
    if request.method == "POST":
        title = request.form.get("title","A new decision").strip() or "A new decision"
        cost_type = request.form.get("cost_type","monthly")
        freq = request.form.get("frequency","monthly")
        try:
            amount = float(request.form.get("amount",""))
            duration = int(request.form.get("duration","1"))
            if amount < 0 or duration < 1: raise ValueError()
            if cost_type == "one-time":
                monthly_impact = amount / duration
                assumption = f"One-time cost spread over {duration} months for comparison only."
            else:
                monthly_impact = monthly_amount(amount, freq)
                assumption = f"{freq.title()} recurring cost normalized to a monthly estimate."
            after = balance - monthly_impact
            result = {"title":title,"amount":amount,"monthly_impact":monthly_impact,
                      "baseline":balance,"after":after,"difference":-monthly_impact,
                      "assumption":assumption,"duration":duration}
            if request.form.get("save") == "yes":
                with db() as con:
                    con.execute("INSERT INTO scenarios(user_id,title,cost_type,amount,duration,frequency) VALUES(?,?,?,?,?,?)",
                                (uid,title,cost_type,amount,duration,freq))
                flash("Scenario saved to your Decision Journal.", "success")
        except (ValueError, TypeError):
            flash("Enter a valid amount and duration.", "error")
    with db() as con:
        saved = con.execute("SELECT * FROM scenarios WHERE user_id=? ORDER BY id DESC",(uid,)).fetchall()
    return render_template("decision_lab.html", balance=balance, result=result, saved=saved)

@app.route("/delete-scenario/<int:sid>", methods=["POST"])
@login_required
def delete_scenario(sid):
    with db() as con:
        con.execute("DELETE FROM scenarios WHERE id=? AND user_id=?", (sid,session["user_id"]))
    return redirect(url_for("decision_lab"))

@app.route("/insights")
@login_required
def insights():
    _, goals, totals, balance, outflow, categories, savings_rate = finance_snapshot(session["user_id"])
    safe_balance = max(balance,0)
    goal_total = sum(max(g["target"]-g["saved"],0) for g in goals)
    monthly_goal = sum((max(g["target"]-g["saved"],0) / 6) for g in goals)
    runway = (safe_balance / outflow) if outflow > 0 else 0
    insights_list = []
    if balance < 0:
        insights_list.append(("Cash-flow gap","Your current monthly outflow is higher than recorded income. Review flexible categories first.","warning"))
    elif savings_rate >= 20:
        insights_list.append(("Healthy saving rhythm",f"Your estimated monthly surplus is {money(balance)}. Keep your goal contributions consistent.","good"))
    else:
        insights_list.append(("Build a buffer","Try setting a small, repeatable savings target before increasing discretionary spending.","tip"))
    if categories:
        top = max(categories, key=categories.get)
        insights_list.append(("Largest recorded outflow",f"{top} is currently your largest expense/commitment category at {money(categories[top])} per month.","tip"))
    if goals:
        insights_list.append(("Goal runway",f"Your remaining goal amount is {money(goal_total)}. A six-month pace would mean about {money(monthly_goal)} per month.","tip"))
    return render_template("insights.html", totals=totals, balance=balance, savings_rate=savings_rate,
                           runway=runway, insights=insights_list, goal_total=goal_total)

@app.route("/export")
@login_required
def export():
    with db() as con:
        rows = con.execute("SELECT entry_date,kind,title,category,amount,frequency,note FROM entries WHERE user_id=? ORDER BY entry_date DESC",
                           (session["user_id"],)).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date","Type","Title","Category","Amount_INR","Frequency","Note"])
    writer.writerows([tuple(r) for r in rows])
    response = make_response("\\ufeff" + output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=finwise_transactions.csv"
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response

@app.route("/api/snapshot")
@login_required
def api_snapshot():
    _, _, totals, balance, outflow, categories, rate = finance_snapshot(session["user_id"])
    return jsonify({"income":totals["income"],"expenses":totals["expense"],"commitments":totals["commitment"],
                    "balance":balance,"outflow":outflow,"savings_rate":rate,"categories":categories})

if __name__ == "__main__":
    app.run(debug=True)
