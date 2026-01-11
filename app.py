# -------------------------------
# Import required libraries
# -------------------------------
from flask import Flask, render_template, request, session, jsonify
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date   # Used to calculate age (18+ check)


# -------------------------------
# Flask application setup
# -------------------------------
app = Flask(__name__)

# Secret key is required for session management (login/logout)
app.secret_key = "mslr_secret_key"


# -------------------------------
# Database connection helper
# -------------------------------
def get_db_connection():
    """
    Creates and returns a connection to the SQLite database.
    row_factory allows accessing columns by name.
    """
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


# -------------------------------
# Database initialization
# -------------------------------
def init_db():
    """
    Creates all required tables if they do not exist
    and inserts valid SCC codes.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # Table storing valid SCC codes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS valid_scc (
        scc TEXT PRIMARY KEY
    )
    """)

    # Table storing voter details
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS voters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE,
        fullname TEXT,
        dob TEXT,
        password TEXT,
        scc TEXT UNIQUE
    )
    """)

    # Table storing referendums
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS referendums (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        description TEXT,
        status TEXT
    )
    """)

    # Table storing voting options (Yes / No)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS options (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        referendum_id INTEGER,
        option_text TEXT
    )
    """)

    # Table storing votes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS votes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        referendum_id INTEGER,
        voter_email TEXT,
        option_id INTEGER,
        UNIQUE (referendum_id, voter_email)
    )
    """)

    # Predefined valid SCC codes (20 total)
    scc_codes = [
        "1AZN0FXJVM","JOV50TOSYR","SDUBJ5IOYB","YFUVLYBQZR",
        "IGBQET8OOY","R2ZHBUYO2V","Z9HOC1LF4X","9IJKHGHJK4",
        "N5J53QK9FO","ZDN06T01V9","4XRDN9O4AW","921664ML8D",
        "A546AKU16A","V0GB2G690L","12EOU5RGVX","0IXYCAH8UW",
        "GKJ3K1YBGE","46HJV9KH1F","S6K3AV3IVR","IKKSZYJTSH"
    ]

    # Insert SCC codes into database (ignore duplicates)
    for code in scc_codes:
        cursor.execute(
            "INSERT OR IGNORE INTO valid_scc (scc) VALUES (?)",
            (code,)
        )

    conn.commit()
    conn.close()


# -------------------------------
# Home page
# -------------------------------
@app.route("/")
def home():
    return render_template("home.html")


# -------------------------------
# Voter Registration
# -------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"]
        fullname = request.form["fullname"]
        dob_str = request.form["dob"]
        password = generate_password_hash(request.form["password"])
        scc = request.form["scc"]

        # Calculate age (18+ check)
        dob = date.fromisoformat(dob_str)
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

        if age < 18:
            return "Error: You must be at least 18 years old to register."

        conn = get_db_connection()
        cursor = conn.cursor()

        # Validate SCC code
        cursor.execute("SELECT * FROM valid_scc WHERE scc = ?", (scc,))
        if not cursor.fetchone():
            conn.close()
            return "Error: Invalid SCC code"

        # Ensure SCC is not reused
        cursor.execute("SELECT * FROM voters WHERE scc = ?", (scc,))
        if cursor.fetchone():
            conn.close()
            return "Error: SCC already used"

        # Ensure email is unique
        cursor.execute("SELECT * FROM voters WHERE email = ?", (email,))
        if cursor.fetchone():
            conn.close()
            return "Error: Email already registered"

        # Insert voter into database
        cursor.execute("""
            INSERT INTO voters (email, fullname, dob, password, scc)
            VALUES (?, ?, ?, ?, ?)
        """, (email, fullname, dob_str, password, scc))

        conn.commit()
        conn.close()

        return "Registration successful!"

    return render_template("register.html")


# -------------------------------
# Voter Login
# -------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM voters WHERE email = ?", (email,))
        user = cursor.fetchone()
        conn.close()

        if user is None or not check_password_hash(user["password"], password):
            return "Error: Invalid email or password"

        # Store voter session
        session["user_email"] = email
        return "Login successful!"

    return render_template("login.html")


# -------------------------------
# Admin Login
# -------------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        # Hardcoded admin credentials
        if email == "ec@referendum.gov.sr" and password == "Shangrilavote&2025@":
            session["admin"] = True
            return render_template("admin_dashboard.html")

        return "Error: Invalid admin credentials"

    return render_template("admin_login.html")


# -------------------------------
# Admin Logout
# -------------------------------
@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return "Admin logged out successfully!"


# -------------------------------
# Voter Logout
# -------------------------------
@app.route("/logout")
def logout():
    session.pop("user_email", None)
    return "User logged out successfully!"


# -------------------------------
# Admin Dashboard
# -------------------------------
@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin"):
        return "Access denied. Admins only."

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM referendums")
    referendums = cursor.fetchall()
    conn.close()

    return render_template("admin_dashboard.html", referendums=referendums)


# -------------------------------
# Admin View Results
# -------------------------------
@app.route("/admin/results/<int:ref_id>")
def admin_results(ref_id):
    if not session.get("admin"):
        return "Access denied. Admins only."

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT title FROM referendums WHERE id = ?", (ref_id,))
    referendum = cursor.fetchone()

    cursor.execute("""
        SELECT options.option_text, COUNT(votes.id) as vote_count
        FROM options
        LEFT JOIN votes ON options.id = votes.option_id
        WHERE options.referendum_id = ?
        GROUP BY options.option_text
    """, (ref_id,))

    results = cursor.fetchall()
    conn.close()

    return render_template("results.html", referendum=referendum, results=results)


# -------------------------------
# Admin Create Referendum
# -------------------------------
@app.route("/admin/create", methods=["GET", "POST"])
def create_referendum():
    if not session.get("admin"):
        return "Access denied"

    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]

        # ✅ Get 4 options entered by admin
        option1 = request.form["option1"]
        option2 = request.form["option2"]
        option3 = request.form["option3"]
        option4 = request.form["option4"]

        conn = get_db_connection()
        cursor = conn.cursor()

        # Insert referendum
        cursor.execute(
            "INSERT INTO referendums (title, description, status) VALUES (?, ?, ?)",
            (title, description, "closed")
        )

        ref_id = cursor.lastrowid

        # Insert admin-defined options
        cursor.execute(
            "INSERT INTO options (referendum_id, option_text) VALUES (?, ?)",
            (ref_id, option1)
        )
        cursor.execute(
            "INSERT INTO options (referendum_id, option_text) VALUES (?, ?)",
            (ref_id, option2)
        )
        cursor.execute(
            "INSERT INTO options (referendum_id, option_text) VALUES (?, ?)",
            (ref_id, option3)
        )
        cursor.execute(
            "INSERT INTO options (referendum_id, option_text) VALUES (?, ?)",
            (ref_id, option4)
        )

        conn.commit()
        conn.close()

        return "Referendum created successfully!"

    return render_template("create_referendum.html")



# -------------------------------
# Open / Close Referendum
# -------------------------------
@app.route("/admin/open/<int:ref_id>")
def open_referendum(ref_id):
    if not session.get("admin"):
        return "Access denied"

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE referendums SET status = 'open' WHERE id = ?", (ref_id,))
    conn.commit()
    conn.close()

    return "Referendum opened successfully!"


@app.route("/admin/close/<int:ref_id>")
def close_referendum(ref_id):
    if not session.get("admin"):
        return "Access denied"

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE referendums SET status = 'closed' WHERE id = ?", (ref_id,))
    conn.commit()
    conn.close()

    return "Referendum closed successfully!"


# -------------------------------
# Voter Dashboard
# -------------------------------
@app.route("/dashboard")
def dashboard():
    if "user_email" not in session:
        return "Access denied. Please login first."

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM referendums WHERE status = 'open'")
    referendums = cursor.fetchall()

    referendums_with_options = []

    for ref in referendums:
        cursor.execute(
            "SELECT option_text FROM options WHERE referendum_id = ?",
            (ref["id"],)
        )
        options = [row["option_text"] for row in cursor.fetchall()]

        referendums_with_options.append({
            "id": ref["id"],
            "title": ref["title"],
            "description": ref["description"],
            "options": options
        })

    conn.close()

    return render_template(
        "dashboard.html",
        referendums=referendums_with_options
    )


# -------------------------------
# Voting Route (with auto-close at 50%)
# -------------------------------
@app.route("/vote/<int:ref_id>", methods=["POST"])
def vote(ref_id):
    if "user_email" not in session:
        return "Access denied. Please login first."

    selected_option = request.form["option"]
    voter_email = session["user_email"]

    conn = get_db_connection()
    cursor = conn.cursor()

    # Prevent duplicate voting
    cursor.execute(
        "SELECT * FROM votes WHERE referendum_id = ? AND voter_email = ?",
        (ref_id, voter_email)
    )
    if cursor.fetchone():
        conn.close()
        return "You have already voted in this referendum."

    # Fetch selected option ID
    cursor.execute(
        "SELECT id FROM options WHERE referendum_id = ? AND option_text = ?",
        (ref_id, selected_option)
    )
    option = cursor.fetchone()

    # Insert vote
    cursor.execute(
        "INSERT INTO votes (referendum_id, voter_email, option_id) VALUES (?, ?, ?)",
        (ref_id, voter_email, option["id"])
    )

    # Auto-close referendum at 50% participation
    cursor.execute("SELECT COUNT(*) FROM voters")
    total_voters = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM votes WHERE referendum_id = ?", (ref_id,))
    votes_cast = cursor.fetchone()[0]

    if votes_cast >= (total_voters / 2):
        cursor.execute(
            "UPDATE referendums SET status = 'closed' WHERE id = ?",
            (ref_id,)
        )

    conn.commit()
    conn.close()

    return "Vote submitted successfully!"


# -------------------------------
# REST API: List Referendums
# -------------------------------
@app.route("/mslr/referendums", methods=["GET"])
def api_referendums():
    status = request.args.get("status")

    conn = get_db_connection()
    cursor = conn.cursor()

    if status:
        cursor.execute(
            "SELECT id, title, description, status FROM referendums WHERE status = ?",
            (status,)
        )
    else:
        cursor.execute("SELECT id, title, description, status FROM referendums")

    rows = cursor.fetchall()
    conn.close()

    return jsonify([
        {
            "id": row["id"],
            "title": row["title"],
            "description": row["description"],
            "status": row["status"]
        }
        for row in rows
    ])


# -------------------------------
# REST API: Single Referendum
# -------------------------------
@app.route("/mslr/referendum/<int:ref_id>", methods=["GET"])
def api_referendum(ref_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT id, title, description, status FROM referendums WHERE id = ?",
        (ref_id,)
    )
    ref = cursor.fetchone()

    if not ref:
        conn.close()
        return jsonify({"error": "Referendum not found"}), 404

    cursor.execute(
        "SELECT option_text FROM options WHERE referendum_id = ?",
        (ref_id,)
    )
    options = [row["option_text"] for row in cursor.fetchall()]
    conn.close()

    return jsonify({
        "id": ref["id"],
        "title": ref["title"],
        "description": ref["description"],
        "status": ref["status"],
        "options": options
    })


# -------------------------------
# Application entry point
# -------------------------------
if __name__ == "__main__":
    init_db()
    app.run(debug=True)
