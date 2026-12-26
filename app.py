from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
import csv
import io
from flask import Response
from pathlib import Path
from datetime import date
app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-to-a-long-random-secret"
app.secret_key = "change-this-demo-secret"
DB_PATH = Path(__file__).with_name("campus.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            year INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            attendance_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('Present','Absent')),
            UNIQUE(student_id, attendance_date),
            FOREIGN KEY(student_id) REFERENCES students(id)
        );
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS faculty (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            faculty_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            email TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            faculty TEXT NOT NULL,
            section TEXT NOT NULL,
            day TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        author TEXT NOT NULL,
        isbn TEXT UNIQUE,
        category TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1,
        available INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS book_issues (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        issue_date TEXT NOT NULL,
        due_date TEXT NOT NULL,
        return_date TEXT,
        status TEXT NOT NULL DEFAULT 'Issued',
        FOREIGN KEY (book_id) REFERENCES books(id),
        FOREIGN KEY (student_id) REFERENCES students(id)
        );
        """)
        count = db.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if count == 0:
            db.executemany(
                "INSERT INTO students (roll_no, name, department, year) VALUES (?, ?, ?, ?)",
                [
                    ("CSE001", "Aarav", "CSE", 3),
                    ("CSE002", "Diya", "CSE", 2),
                    ("ECE001", "Rohan", "ECE", 3),
                ],
            )
            db.execute(
                "INSERT INTO notices (title, message, created_at) VALUES (?, ?, ?)",
                ("Welcome", "Welcome to the Smart Campus demo.", date.today().isoformat()),
            )

@app.route("/")
def dashboard():
    with get_db() as db:
        total_students = db.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]

        total_faculty = db.execute(
            "SELECT COUNT(*) FROM faculty"
        ).fetchone()[0]

        total_timetable = db.execute(
            "SELECT COUNT(*) FROM timetable"
        ).fetchone()[0]
        
        total_books = db.execute(
            "SELECT COUNT(*) FROM books"
        ).fetchone()[0]

        available_books = db.execute(
            "SELECT COALESCE(SUM(available), 0) FROM books"
        ).fetchone()[0]

        currently_issued = db.execute(
             "SELECT COUNT(*) FROM book_issues WHERE status='Issued'"
        ).fetchone()[0]
        low_stock_books = db.execute(
             "SELECT * FROM books WHERE available <= 2 ORDER BY available ASC, title"
        ).fetchall()
        overdue_books = db.execute(
           """
           SELECT
             book_issues.id,
             book_issues.due_date,
             students.name AS student_name,
             books.title AS book_title
          FROM book_issues
          JOIN students ON book_issues.student_id = students.id
          JOIN books ON book_issues.book_id = books.id
          WHERE book_issues.status = 'Issued'
          AND book_issues.due_date < ?
          ORDER BY book_issues.due_date
          """,
    (date.today().isoformat(),)
).fetchall()

        today = date.today().isoformat()

        present_today = db.execute(
            "SELECT COUNT(*) FROM attendance WHERE attendance_date=? AND status='Present'",
            (today,)
        ).fetchone()[0]

        absent_today = db.execute(
            "SELECT COUNT(*) FROM attendance WHERE attendance_date=? AND status='Absent'",
            (today,)
        ).fetchone()[0]
        total_marked_today = present_today + absent_today

        attendance_percentage = (
           round((present_today / total_marked_today) * 100, 1)
        if total_marked_today > 0 else 0
)
        notices = db.execute(
            "SELECT * FROM notices ORDER BY id DESC LIMIT 5"
        ).fetchall()

    return render_template(
        "dashboard.html",
        total_students=total_students,
        total_faculty=total_faculty,
        total_books=total_books,
        available_books=available_books,
        currently_issued=currently_issued,
        low_stock_books=low_stock_books,
        overdue_books=overdue_books,
        attendance_percentage=attendance_percentage,
        total_timetable=total_timetable,
        present_today=present_today,
        absent_today=absent_today,
        notices=notices,
        today=today
    )

@app.route("/students", methods=["GET", "POST"])
def students():
    with get_db() as db:
        if request.method == "POST":
            roll_no = request.form.get("roll_no", "").strip().upper()
            name = request.form.get("name", "").strip()
            department = request.form.get("department", "").strip().upper()

            try:
                year = int(request.form.get("year", ""))

                if not all([roll_no, name, department]) or year not in range(1, 6):
                    raise ValueError

                db.execute(
                    "INSERT INTO students (roll_no, name, department, year) VALUES (?, ?, ?, ?)",
                    (roll_no, name, department, year),
                )
                flash("Student added successfully.", "success")

            except sqlite3.IntegrityError:
                flash("That roll number already exists.", "error")

            except ValueError:
                flash("Enter valid details. Year must be between 1 and 5.", "error")

            return redirect(url_for("students"))
        search = request.args.get("search", "").strip()
        print("SEARCH VALUE:", search)
        if search:
            rows = db.execute(
                """SELECT * FROM students
                WHERE name LIKE ? OR roll_no LIKE ?
                ORDER BY department, roll_no""",
                (f"%{search}%", f"%{search}%")
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM students ORDER BY department, roll_no"
            ).fetchall()
        return render_template("students.html", students=rows)
@app.route("/attendance", methods=["GET", "POST"])
def attendance():
    selected_date = request.values.get(
        "attendance_date", date.today().isoformat()
    )

    search = request.args.get("search", "").strip()

    with get_db() as db:

        if request.method == "POST":
            for student in db.execute("SELECT id FROM students").fetchall():
                sid = str(student["id"])
                status = request.form.get(f"status_{sid}")

                if status in ("Present", "Absent"):
                    db.execute("""
                        INSERT INTO attendance
                        (student_id, attendance_date, status)
                        VALUES (?, ?, ?)
                        ON CONFLICT(student_id, attendance_date)
                        DO UPDATE SET status=excluded.status
                    """, (student["id"], selected_date, status))

            flash("Attendance saved.", "success")
            return redirect(url_for(
                "attendance", attendance_date=selected_date
            ))

        if search:
            rows = db.execute("""
                SELECT s.id, s.roll_no, s.name, a.status
                FROM students s
                LEFT JOIN attendance a
                ON a.student_id=s.id AND a.attendance_date=?
                WHERE s.name LIKE ? OR s.roll_no LIKE ?
                ORDER BY s.roll_no
            """, (selected_date, f"%{search}%", f"%{search}%")).fetchall()
        else:
            rows = db.execute("""
                SELECT s.id, s.roll_no, s.name, a.status
                FROM students s
                LEFT JOIN attendance a
                ON a.student_id=s.id AND a.attendance_date=?
                ORDER BY s.roll_no
            """, (selected_date,)).fetchall()

        total_students = db.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]

        present_count = db.execute(
            "SELECT COUNT(*) FROM attendance WHERE attendance_date=? AND status='Present'",
            (selected_date,)
        ).fetchone()[0]

        absent_count = db.execute(
            "SELECT COUNT(*) FROM attendance WHERE attendance_date=? AND status='Absent'",
            (selected_date,)
        ).fetchone()[0]

        attendance_percentage = (
            round((present_count / total_students) * 100, 1)
            if total_students > 0 else 0
        )

        return render_template(
            "attendance.html",
            students=rows,
            selected_date=selected_date,
            total_students=total_students,
            present_count=present_count,
            absent_count=absent_count,
            attendance_percentage=attendance_percentage
        )
@app.route("/download_attendance")
def download_attendance():
    selected_date = request.args.get(
        "attendance_date", date.today().isoformat()
    )

    with get_db() as db:
        rows = db.execute("""
            SELECT s.roll_no, s.name, a.attendance_date, a.status
            FROM students s
            LEFT JOIN attendance a
            ON s.id = a.student_id
            AND a.attendance_date = ?
            ORDER BY s.roll_no
        """, (selected_date,)).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Roll Number", "Student Name", "Date", "Status"])

    for row in rows:
        writer.writerow([
            row["roll_no"],
            row["name"],
            selected_date,
            row["status"] or "Not Marked"
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            f"attachment; filename=attendance_{selected_date}.csv"
        }
    )
@app.route("/notices", methods=["GET", "POST"])
def notices():
    with get_db() as db:
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            message = request.form.get("message", "").strip()
            if title and message:
                db.execute(
                    "INSERT INTO notices (title, message, created_at) VALUES (?, ?, ?)",
                    (title, message, date.today().isoformat()),
                )
                flash("Notice published.", "success")
            else:
                flash("Please enter both title and message.", "error")
            return redirect(url_for("notices"))
        rows = db.execute("SELECT * FROM notices ORDER BY id DESC").fetchall()
    return render_template("notices.html", notices=rows)
@app.route("/notices/delete/<int:notice_id>", methods=["POST"])
def delete_notice(notice_id):
    with get_db() as db:
        db.execute(
            "DELETE FROM notices WHERE id = ?",
            (notice_id,)
        )
    flash("Notice deleted successfully.", "success")
    return redirect(url_for("notices"))
@app.route("/notices/edit/<int:notice_id>", methods=["GET", "POST"])
def edit_notice(notice_id):
    with get_db() as db:
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            message = request.form.get("message", "").strip()

            if title and message:
                db.execute(
                    "UPDATE notices SET title = ?, message = ? WHERE id = ?",
                    (title, message, notice_id)
                )
                flash("Notice updated successfully.", "success")
                return redirect(url_for("notices"))

            flash("Please enter both title and message.", "error")

        notice = db.execute(
            "SELECT * FROM notices WHERE id = ?",
            (notice_id,)
        ).fetchone()

    if notice is None:
        flash("Notice not found.", "error")
        return redirect(url_for("notices"))

    return render_template("edit_notice.html", notice=notice)
@app.route("/library", methods=["GET", "POST"])
def library():
    with get_db() as db:
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()
            isbn = request.form.get("isbn", "").strip() or None
            category = request.form.get("category", "").strip()
            quantity = request.form.get("quantity", type=int)

            if title and author and category and quantity and quantity > 0:
                try:
                    db.execute(
                        """
                        INSERT INTO books
                        (title, author, isbn, category, quantity, available)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (title, author, isbn, category, quantity, quantity)
                    )
                    flash("Book added successfully.", "success")
                except sqlite3.IntegrityError:
                    flash("This ISBN already exists.", "error")
            else:
                flash("Please enter valid book details.", "error")

            return redirect(url_for("library"))

        search = request.args.get("search", "").strip()

        if search:
            books = db.execute(
               """
               SELECT * FROM books
               WHERE title LIKE ? OR author LIKE ?
               ORDER BY id DESC
               """,
              (f"%{search}%", f"%{search}%")
            ).fetchall()
        else:
             books = db.execute(
                "SELECT * FROM books ORDER BY id DESC"
       ).fetchall()

    return render_template("library.html", books=books)
@app.route("/library/delete/<int:book_id>", methods=["POST"])
def delete_book(book_id):
    with get_db() as db:
        db.execute(
            "DELETE FROM books WHERE id = ?",
            (book_id,)
        )

    flash("Book deleted successfully.", "success")
    return redirect(url_for("library"))
@app.route("/library/edit/<int:book_id>", methods=["GET", "POST"])
def edit_book(book_id):
    with get_db() as db:
        book = db.execute(
            "SELECT * FROM books WHERE id = ?",
            (book_id,)
        ).fetchone()

        if book is None:
            flash("Book not found.", "error")
            return redirect(url_for("library"))

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()
            isbn = request.form.get("isbn", "").strip() or None
            category = request.form.get("category", "").strip()
            quantity = request.form.get("quantity", type=int)

            if not title or not author or not category or quantity is None or quantity < 1:
                flash("Please enter valid book details.", "error")
                return render_template("edit_book.html", book=book)

            try:
                issued = book["quantity"] - book["available"]

                if quantity < issued:
                    flash("Quantity cannot be less than issued books.", "error")
                    return render_template("edit_book.html", book=book)

                db.execute(
                    """
                    UPDATE books
                    SET title = ?, author = ?, isbn = ?,
                        category = ?, quantity = ?, available = ?
                    WHERE id = ?
                    """,
                    (title, author, isbn, category, quantity,
                     quantity - issued, book_id)
                )

                flash("Book updated successfully.", "success")
                return redirect(url_for("library"))

            except sqlite3.IntegrityError:
                flash("This ISBN already exists.", "error")

    return render_template("edit_book.html", book=book)
@app.route("/library/issue", methods=["GET", "POST"])
def issue_book():
    with get_db() as db:
        if request.method == "POST":
            student_id = request.form.get("student_id", type=int)
            book_id = request.form.get("book_id", type=int)
            due_date = request.form.get("due_date", "").strip()

            student = db.execute(
                "SELECT id FROM students WHERE id = ?",
                (student_id,)
            ).fetchone()

            book = db.execute(
                "SELECT * FROM books WHERE id = ?",
                (book_id,)
            ).fetchone()

            if not student or not book or not due_date:
                flash("Please select a valid student, book and due date.", "error")
                return redirect(url_for("issue_book"))

            if book["available"] < 1:
                flash("This book is not available.", "error")
                return redirect(url_for("issue_book"))

            db.execute(
                """
                INSERT INTO book_issues
                (book_id, student_id, issue_date, due_date, status)
                VALUES (?, ?, ?, ?, 'Issued')
                """,
                (book_id, student_id, date.today().isoformat(), due_date)
            )
           
            db.execute(
                "UPDATE books SET available = available - 1 WHERE id = ?",
                (book_id,)
            )
            db.commit()

            flash("Book issued successfully.", "success")
            return redirect(url_for("issue_book"))

        students = db.execute(
            "SELECT * FROM students ORDER BY name"
        ).fetchall()

        books = db.execute(
            "SELECT * FROM books WHERE available > 0 ORDER BY title"
        ).fetchall()
        print("BOOKS FOUND:", len(books))
        print("BOOK DATA:", [dict(book) for book in books])

        return render_template(
        "issue_book.html",
        students=students,
        books=books
    )
@app.route("/issued-books")
def issued_books():
    with get_db() as db:
        issues = db.execute("""
            SELECT
                book_issues.id,
                book_issues.issue_date,
                book_issues.due_date,
                book_issues.return_date,
                book_issues.status,
                students.name AS student_name,
                students.roll_no,
                books.title AS book_title
            FROM book_issues
            JOIN students ON book_issues.student_id = students.id
            JOIN books ON book_issues.book_id = books.id
            ORDER BY book_issues.id DESC
        """).fetchall()

    re