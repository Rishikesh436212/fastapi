from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import mysql.connector
from mysql.connector import Error
from typing import Optional

# ----------------------------- DB Config -----------------------------
DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = "rishikesh@12345"
DB_NAME = "dummy"
DB_PORT = 3306

def get_connection():
    """Return a live MySQL connection or None on failure."""
    try:
        return mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            port=DB_PORT,
            connection_timeout=5
        )
    except Error as e:
        # print for developer visibility; API will return HTTP errors when used
        print("DB Error (get_connection):", e)
        return None

# ----------------------------- Setup Table -----------------------------
def setup_table():
    """Create database and accounts table if not exist."""
    # First connect without specifying DB to ensure DB exists
    try:
        conn = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            port=DB_PORT,
            connection_timeout=5
        )
    except Error as e:
        print("DB Error (setup_table - initial connect):", e)
        return

    try:
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
        cursor.execute(f"USE {DB_NAME}")
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INT AUTO_INCREMENT PRIMARY KEY,
            account_holder VARCHAR(100) UNIQUE NOT NULL,
            pin VARCHAR(10) NOT NULL,
            balance DECIMAL(15,2) DEFAULT 0
        )
        """)
        conn.commit()
    except Error as e:
        print("DB Error (setup_table):", e)
    finally:
        try:
            cursor.close()
        except:
            pass
        conn.close()

# Ensure DB and table exist when module is imported
setup_table()

# ----------------------------- BankAccount Class -----------------------------
class BankAccount:
    def __init__(self, holder: str, pin: str, balance: float = 0.0):
        self.holder = holder
        self.__pin = pin
        self.__balance = float(balance)

    def verify_pin(self, pin: str) -> bool:
        return self.__pin == pin

    def deposit(self, amount: float) -> str:
        if amount <= 0:
            return "Invalid deposit amount"
        self.__balance += amount
        return f"Deposited ₹{amount:.2f}. New balance ₹{self.__balance:.2f}"

    def withdraw(self, amount: float) -> str:
        if amount <= 0:
            return "Invalid withdrawal amount"
        if amount > self.__balance:
            return "Insufficient balance"
        self.__balance -= amount
        return f"Withdrawn ₹{amount:.2f}. Remaining balance ₹{self.__balance:.2f}"

    def get_balance(self) -> float:
        return self.__balance

# ----------------------------- FastAPI App -----------------------------
app = FastAPI(title="Simple Bank API")

# ----------------------------- Request Schemas -----------------------------
class CreateAccountReq(BaseModel):
    account_holder: str = Field(..., min_length=1)
    # Pydantic v2: use pattern= (not regex)
    pin: str = Field(..., min_length=4, max_length=4, pattern=r"^\d{4}$")
    initial_balance: float = Field(0.0, ge=0.0)

class LoginReq(BaseModel):
    account_holder: str
    pin: str

class AmountReq(BaseModel):
    account_holder: str
    pin: str
    amount: float

# ----------------------------- Helpers -----------------------------
def get_account_from_db(name: str) -> Optional[dict]:
    """Return account row as dict or None. Raises HTTPException on DB failure."""
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="DB connection failed")
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM accounts WHERE account_holder=%s", (name,))
        data = cursor.fetchone()
        return data
    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        try:
            cursor.close()
        except:
            pass
        conn.close()

def update_balance_in_db(name: str, balance: float):
    """Update account balance; raises HTTPException on DB failure."""
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="DB connection failed")
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE accounts SET balance=%s WHERE account_holder=%s", (balance, name))
        conn.commit()
    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        try:
            cursor.close()
        except:
            pass
        conn.close()

# ----------------------------- Routes -----------------------------
@app.get("/")
def root():
    return {"message": "Bank API running. Open /docs to test endpoints."}

# Create account
@app.post("/create-account")
def create_account(req: CreateAccountReq):
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="DB connection failed")
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM accounts WHERE account_holder=%s", (req.account_holder,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Account already exists")
        cursor.execute(
            "INSERT INTO accounts (account_holder, pin, balance) VALUES (%s, %s, %s)",
            (req.account_holder, req.pin, req.initial_balance)
        )
        conn.commit()
        return {"message": "Account created successfully"}
    except Error as e:
        # If unique constraint fails, return friendly message
        if getattr(e, "errno", None) in (1062,):  # duplicate entry
            raise HTTPException(status_code=400, detail="Account already exists")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        try:
            cursor.close()
        except:
            pass
        conn.close()

# Login
@app.post("/login")
def login(req: LoginReq):
    data = get_account_from_db(req.account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")
    acc = BankAccount(data['account_holder'], data['pin'], float(data['balance']))
    if not acc.verify_pin(req.pin):
        raise HTTPException(status_code=400, detail="Incorrect PIN")
    return {"message": f"Welcome {req.account_holder}"}

# Deposit (requires PIN)
@app.post("/deposit")
def deposit(req: AmountReq):
    if req.amount <= 0:
        raise HTTPException(status_code=400, detail="Deposit amount must be > 0")
    data = get_account_from_db(req.account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")
    acc = BankAccount(data['account_holder'], data['pin'], float(data['balance']))
    if not acc.verify_pin(req.pin):
        raise HTTPException(status_code=400, detail="Incorrect PIN")
    msg = acc.deposit(req.amount)
    update_balance_in_db(req.account_holder, acc.get_balance())
    return {"message": msg, "balance": acc.get_balance()}

# Withdraw (requires PIN)
@app.post("/withdraw")
def withdraw(req: AmountReq):
    if req.amount <= 0:
        raise HTTPException(status_code=400, detail="Withdrawal amount must be > 0")
    data = get_account_from_db(req.account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")
    acc = BankAccount(data['account_holder'], data['pin'], float(data['balance']))
    if not acc.verify_pin(req.pin):
        raise HTTPException(status_code=400, detail="Incorrect PIN")
    msg = acc.withdraw(req.amount)
    # If insufficient funds, return message without DB update
    if msg.startswith("Insufficient"):
        return {"message": msg, "balance": acc.get_balance()}
    update_balance_in_db(req.account_holder, acc.get_balance())
    return {"message": msg, "balance": acc.get_balance()}

# Check balance
@app.get("/balance/{account_holder}")
def balance(account_holder: str):
    data = get_account_from_db(account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"account_holder": account_holder, "balance": float(data["balance"])}
