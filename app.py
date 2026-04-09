from flask import Flask, render_template, request, redirect, session
from pymongo import MongoClient
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import pandas as pd
from sklearn.ensemble import IsolationForest

app = Flask(__name__)
app.secret_key = "supersecretkey"

# ---------------- MONGODB ----------------
client = MongoClient("mongodb://localhost:27017/")
db = client["hackathon_db"]

users_col = db["students"]
logs_col = db["logs"]

# ---------------- ML MODEL ----------------
def detect_anomaly():
    logs = list(logs_col.find())

    if len(logs) < 5:
        return []

    df = pd.DataFrame(logs)

    df['time'] = pd.to_datetime(df['time'])
    df['hour'] = df['time'].dt.hour
    df['time_diff'] = df['time'].diff().dt.total_seconds().fillna(0)
    df['failed'] = df['status'].apply(lambda x: 1 if x == 'invalid_login' else 0)

    model = IsolationForest(contamination=0.2)
    df['anomaly'] = model.fit_predict(df[['hour', 'time_diff', 'failed']])

    anomalies = df[(df['anomaly'] == -1) & (df['failed'] == 1)]

    return anomalies.to_dict(orient='records')

# ---------------- ROUTES ----------------
@app.route('/')
def home():
    return render_template("login.html", error="")

# REGISTER PAGE
@app.route('/register')
def register():
    return render_template("register.html", msg="")

# REGISTER USER
@app.route('/register_user', methods=['POST'])
def register_user():
    username = request.form['username']
    password = generate_password_hash(request.form['password'])

    # Check existing user
    if users_col.find_one({"username": username}):
        return render_template("register.html", msg="User already exists!")

    users_col.insert_one({
        "username": username,
        "password": password
    })

    return render_template("login.html", error="Registered Successfully! Please Login")

# LOGIN
@app.route('/login', methods=['POST'])
def login():
    username = request.form['username']
    password = request.form['password']
    ip = request.remote_addr
    time = datetime.now()

    # ✅ ADMIN LOGIN
    if username == "kutty" and password == "123":
        session['admin'] = True

        logs_col.insert_one({
            "username": username,
            "time": time,
            "status": "admin_login",
            "ip": ip
        })

        return redirect('/admin')

    # ✅ STUDENT LOGIN
    user = users_col.find_one({"username": username})

    if user and check_password_hash(user['password'], password):
        session['student'] = username

        logs_col.insert_one({
            "username": username,
            "time": time,
            "status": "student_login",
            "ip": ip
        })

        return redirect('/student')

    # ❌ INVALID LOGIN
    logs_col.insert_one({
        "username": username,
        "time": time,
        "status": "invalid_login",
        "ip": ip
    })

    return render_template("login.html", error="Invalid Details")

# ADMIN DASHBOARD
@app.route('/admin')
def admin():
    if not session.get('admin'):
        return redirect('/')

    logs = list(logs_col.find().sort("time", -1))

    # ✅ FIX ObjectId
    for log in logs:
        log['_id'] = str(log['_id'])

    anomalies = detect_anomaly()

    # ✅ FIX ObjectId in anomalies ALSO
    for a in anomalies:
        if '_id' in a:
            a['_id'] = str(a['_id'])

    return render_template("admin.html", logs=logs, anomalies=anomalies)
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

# STUDENT PAGE
@app.route('/student')
def student():
    return render_template("student.html")

if __name__ == '__main__':
    app.run(debug=True)