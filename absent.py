# absent_jwt.py

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
import mysql.connector
from mysql.connector import Error
from typing import Optional
from datetime import date, datetime, timedelta
import openpyxl
import os
import jwt
from passlib.context import CryptContext

# ----------------------------- DB CONFIG -----------------------------
DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = "rishikesh@12345"
DB_NAME = "attendance_db"
DB_PORT = 3306

SECRET_KEY = "your_secret_key_here_change_this"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

# ----------------------------- DB CONNECTION -----------------------------
def get_connection(database=None):
    try:
        return mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=database if database else DB_NAME,
            port=DB_PORT,
            connection_timeout=5
        )
    except Error as e:
        print("DB Connection Error:", e)
        return None


# ----------------------------- SETUP TABLES -----------------------------
def setup_tables():
    try:
        conn = get_connection(database=None)
        cursor = conn.cursor()

        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
        cursor.execute(f"USE {DB_NAME}")

        # Users table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password VARCHAR(255) NOT NULL,
                email VARCHAR(100) NOT NULL
            )
        """)

        # Students table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) NOT NULL,
                batch VARCHAR(20) NOT NULL
            )
        """)

        # Attendance table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id INT NOT NULL,
                date DATE NOT NULL,
                status ENUM('present', 'absent') NOT NULL,
                FOREIGN KEY(student_id) REFERENCES students(id)
            )
        """)

        conn.commit()
        print("Database and tables ready.")

    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


# ----------------------------- FASTAPI APP -----------------------------
app = FastAPI(title="Attendance Management API")


@app.on_event("startup")
def startup_event():
    setup_tables()
    _ensure_initial_admin()


# ----------------------------- BOOTSTRAP ADMIN -----------------------------
def _ensure_initial_admin():
    conn = get_connection()
    if not conn:
        print("Cannot create initial admin: DB connection failed.")
        return

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM users")
        count = cursor.fetchone()[0]

        if count == 0:
            username = "admin"
            plain_pw = "admin123"
            email = "admin@example.com"

            hashed = pwd_context.hash(plain_pw)

            cursor.execute(
                "INSERT INTO users (username, password, email) VALUES (%s, %s, %s)",
                (username, hashed, email)
            )
            conn.commit()

            print("=== Initial admin created ===")
            print(f"username: {username}")
            print(f"password: {plain_pw}")
            print("=============================")

    except Exception as e:
        print("Error ensuring initial admin:", e)
    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


# ----------------------------- REQUEST MODELS -----------------------------
class AddUserReq(BaseModel):
    username: str
    password: str
    email: str


class AddStudentReq(BaseModel):
    name: str
    email: str
    batch: str


class AttendanceReq(BaseModel):
    student_id: int
    status: str = Field(..., pattern="^(present|absent)$")


# ----------------------------- HELPERS -----------------------------
def get_user(username: str) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        return cursor.fetchone()
    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


def get_student(student_id: int):
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM students WHERE id=%s", (student_id,))
        return cursor.fetchone()
    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


def mark_attendance_db(student_id: int, status: str):
    today = date.today()
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM attendance WHERE student_id=%s AND date=%s",
            (student_id, today)
        )
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Attendance already marked for today")

        cursor.execute(
            "INSERT INTO attendance (student_id, date, status) VALUES (%s, %s, %s)",
            (student_id, today, status)
        )
        conn.commit()

    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


# ----------------------------- SIMULATED EMAIL -----------------------------
def send_email(to_email: str, student_name: str, batch: str):
    print("---- EMAIL SIMULATION ----")
    print(f"To: {to_email}")
    print(f"{student_name} is ABSENT in batch {batch}")
    print("---------------------------")


# ----------------------------- JWT HELPERS -----------------------------
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")

        if username is None:
            raise HTTPException(status_code=401, detail="Invalid token")

        return username

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


# ----------------------------- ROUTES -----------------------------
@app.get("/")
def root():
    return {"message": "Attendance API running. Use /docs to test endpoints."}


# LOGIN
@app.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = get_user(form_data.username)

    if not user or not pwd_context.verify(form_data.password, user["password"]):
        raise HTTPException(status_code=400, detail="Invalid username/password")

    token = create_access_token({"sub": user["username"]})

    return {"access_token": token, "token_type": "bearer"}


# CREATE USER
@app.post("/users/add")
def add_user(req: AddUserReq, current_user: str = Depends(get_current_user)):
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute("SELECT 1 FROM users WHERE username=%s", (req.username,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="User already exists")

        hashed = pwd_context.hash(req.password)

        cursor.execute(
            "INSERT INTO users (username, password, email) VALUES (%s, %s, %s)",
            (req.username, hashed, req.email)
        )
        conn.commit()

        return {"message": "User added successfully"}

    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


# ADD STUDENT
@app.post("/students/add")
def add_student(req: AddStudentReq, current_user: str = Depends(get_current_user)):
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO students (name, email, batch) VALUES (%s, %s, %s)",
            (req.name, req.email, req.batch)
        )
        conn.commit()

        return {"message": "Student added successfully"}

    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


# MARK ATTENDANCE
@app.post("/attendance/mark")
def mark_attendance(req: AttendanceReq, current_user: str = Depends(get_current_user)):
    student = get_student(req.student_id)

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    mark_attendance_db(req.student_id, req.status)

    if req.status == "absent":
        send_email(student["email"], student["name"], student["batch"])

    return {"message": f"{student['name']} marked {req.status}"}


# EXPORT ATTENDANCE
@app.get("/attendance/export/{batch}")
def export_attendance(batch: str, current_user: str = Depends(get_current_user)):

    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        today = date.today()

        cursor.execute("SELECT * FROM students WHERE batch=%s", (batch,))
        students = cursor.fetchall()

        if not students:
            raise HTTPException(status_code=404, detail="No students in this batch")

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"{batch}_Attendance"

        ws.append(["Name", "Batch", "Email", "Date", "Status"])

        for s in students:
            cursor.execute(
                "SELECT status FROM attendance WHERE student_id=%s AND date=%s",
                (s["id"], today)
            )
            record = cursor.fetchone()
            status_text = record["status"] if record else "absent"

            ws.append([s["name"], batch, s["email"], str(today), status_text])

        filename = f"attendance_{batch.lower()}.xlsx"
        file_path = os.path.join(os.getcwd(), filename)

        wb.save(file_path)

        return FileResponse(file_path, filename=filename)

    finally:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass


@app.get("/me")
def me(current_user: str = Depends(get_current_user)):
    return {"username": current_user}
