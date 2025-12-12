from fastapi import FastAPI, HTTPException
import mysql.connector

app = FastAPI()

# --- Database Setup ---
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="your_password",
        database="bank"
    )

# --- Helper function ---
def get_account_from_db(account_holder):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM accounts WHERE account_holder = %s", (account_holder,))
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        return row
    except Exception as e:
        print("DB Error:", e)
        return None

# --- HOME PAGE ---
@app.get("/")
def home():
    return {"message": "Welcome to Bank API 🚀"}

# --- CREATE ACCOUNT ---
@app.post("/create-account")
def create_account(account_holder: str, initial_balance: float):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO accounts (account_holder, balance) VALUES (%s, %s)", 
                       (account_holder, initial_balance))
        conn.commit()
        cursor.close()
        conn.close()
        return {"message": "Account created successfully!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- CHECK BALANCE ---
@app.get("/balance/{account_holder}")
def check_balance(account_holder: str):
    data = get_account_from_db(account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"account_holder": account_holder, "balance": float(data["balance"])}

# --- DEPOSIT ---
@app.post("/deposit")
def deposit(account_holder: str, amount: float):
    data = get_account_from_db(account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")

    new_balance = float(data["balance"]) + amount

    try:
        conn = get_db_connection();
        cursor = conn.cursor()
        cursor.execute("UPDATE accounts SET balance = %s WHERE account_holder = %s",
                       (new_balance, account_holder))
        conn.commit()
        cursor.close()
        conn.close()
        return {"message": "Amount deposited!", "new_balance": new_balance}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- WITHDRAW ---
@app.post("/withdraw")
def withdraw(account_holder: str, amount: float):
    data = get_account_from_db(account_holder)
    if not data:
        raise HTTPException(status_code=404, detail="Account not found")

    balance = float(data["balance"])
    if balance < amount:
        raise HTTPException(status_code=400, detail="Insufficient balance")

    new_balance = balance - amount

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE accounts SET balance = %s WHERE account_holder = %s",
                       (new_balance, account_holder))
        conn.commit()
        cursor.close()
        conn.close()
        return {"message": "Withdrawal successful!", "new_balance": new_balance}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
