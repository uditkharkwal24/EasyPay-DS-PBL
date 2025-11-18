
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import csv, os
from werkzeug.security import generate_password_hash, check_password_hash
from collections import deque
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'change_this_secret' 

USERS_FILE = 'users.csv'
TX_FILE = 'transactions.csv'

users = {}                  
deposit_queue = deque()     
withdraw_stack = []     

class TxNode:
    def __init__(self, tx):
        self.tx = tx
        self.next = None

class TxLinkedList:
    def __init__(self):
        self.head = None
    def append(self, tx):
        node = TxNode(tx)
        if not self.head:
            self.head = node
        else:
            cur = self.head
            while cur.next:
                cur = cur.next
            cur.next = node
    def to_list(self):
        out = []
        cur = self.head
        while cur:
            out.append(cur.tx)
            cur = cur.next
        return out

def load_users():
    users.clear()
    if not os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['email','name','password_hash','balance'])
    with open(USERS_FILE, newline='') as f:
        reader = csv.DictReader(f)
        for r in reader:
            users[r['email']] = {
                'name': r['name'],
                'password_hash': r['password_hash'],
                'balance': float(r['balance'])
            }

def save_user(email):
    with open(USERS_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['email','name','password_hash','balance'])
        for e,info in users.items():
            writer.writerow([e, info['name'], info['password_hash'], f"{info['balance']:.2f}"])

def append_tx(tx):
    if not os.path.exists(TX_FILE):
        with open(TX_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['id','email','type','amount','date'])
    with open(TX_FILE, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([tx['id'], tx['email'], tx['type'], f"{tx['amount']:.2f}", tx['date']])

def load_transactions_for_user(email):
    ll = TxLinkedList()
    if not os.path.exists(TX_FILE):
        with open(TX_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['id','email','type','amount','date'])
    with open(TX_FILE, newline='') as f:
        reader = csv.DictReader(f)
        for r in reader:
            if r['email'] == email:
                ll.append({
                    'id': r['id'],
                    'email': r['email'],
                    'type': r['type'],
                    'amount': float(r['amount']),
                    'date': r['date']
                })
    return ll

def next_tx_id():
    if not os.path.exists(TX_FILE):
        return '1'
    with open(TX_FILE, newline='') as f:
        reader = csv.reader(f)
        rows = list(reader)
        if len(rows) <= 1:
            return '1'
        last = rows[-1][0]
        try:
            return str(int(last) + 1)
        except:
            return str(len(rows))


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup', methods=['GET','POST'])
def signup():
    if 'email' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']
        if email in users:
            flash('Email already registered', 'error')
            return redirect(url_for('signup'))
        pw_hash = generate_password_hash(password)
        users[email] = {'name': name, 'password_hash': pw_hash, 'balance': 0.0}
        save_user(email)
        flash('Account created. Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if 'email' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']
        user = users.get(email)
        if user and check_password_hash(user['password_hash'], password):
            session['email'] = email
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'error')
        return redirect(url_for('login'))
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'email' not in session:
        return redirect(url_for('login'))
    email = session['email']
    user = users[email]
    tx_ll = load_transactions_for_user(email)
    txs = tx_ll.to_list()
    return render_template('dashboard.html', name=user['name'], balance=f"{user['balance']:.2f}", txs=txs)

@app.route('/profile')
def profile():
    if 'email' not in session:
        return redirect(url_for('login'))

    email = session['email']
    user = users.get(email, {})

    balance_str = f"{user.get('balance', 0.0):.2f}"

    return render_template('profile.html', name=user.get('name', ''), balance=balance_str)

@app.route('/deposit', methods=['POST'])
def deposit():
    if 'email' not in session:
        return redirect(url_for('login'))
    try:
        amount = float(request.form['amount'])
    except:
        flash('Invalid amount', 'error')
        return redirect(url_for('dashboard'))
    email = session['email']
    deposit_queue.append({'email': email, 'amount': amount, 'date': datetime.now().isoformat()})
    users[email]['balance'] += amount
    save_user(email)
    tx = {'id': next_tx_id(), 'email': email, 'type': 'deposit', 'amount': amount, 'date': datetime.now().isoformat()}
    append_tx(tx)
    flash('Deposit successful', 'success')
    return redirect(url_for('dashboard'))

@app.route('/withdraw', methods=['POST'])
def withdraw():
    if 'email' not in session:
        return redirect(url_for('login'))
    try:
        amount = float(request.form['amount'])
    except:
        flash('Invalid amount', 'error')
        return redirect(url_for('dashboard'))
    email = session['email']
    if users[email]['balance'] < amount:
        flash('Insufficient balance', 'error')
        return redirect(url_for('dashboard'))
    withdraw_stack.append({'email': email, 'amount': amount, 'date': datetime.now().isoformat()})
    users[email]['balance'] -= amount
    save_user(email)
    tx = {'id': next_tx_id(), 'email': email, 'type': 'withdraw', 'amount': amount, 'date': datetime.now().isoformat()}
    append_tx(tx)
    flash('Withdrawal successful', 'success')
    return redirect(url_for('dashboard'))

@app.route('/transfer', methods=['POST'])
def transfer():
    if 'email' not in session:
        return redirect(url_for('login'))

    sender = session['email']
    to_email = request.form['to_email'].strip().lower()

    if to_email not in users:
        flash('Recipient does not exist', 'error')
        return redirect(url_for('dashboard'))

    if to_email == sender:
        flash('You cannot transfer to yourself', 'error')
        return redirect(url_for('dashboard'))

    try:
        amount = float(request.form['amount'])
    except:
        flash('Invalid amount', 'error')
        return redirect(url_for('dashboard'))

    if users[sender]['balance'] < amount:
        flash('Insufficient balance', 'error')
        return redirect(url_for('dashboard'))

    users[sender]['balance'] -= amount
    users[to_email]['balance'] += amount

    save_user(sender)
    save_user(to_email)

    tx_out = {
        'id': next_tx_id(),
        'email': sender,
        'type': 'transfer_out',
        'amount': amount,
        'date': datetime.now().isoformat()
    }
    append_tx(tx_out)

    tx_in = {
        'id': next_tx_id(),
        'email': to_email,
        'type': 'transfer_in',
        'amount': amount,
        'date': datetime.now().isoformat()
    }
    append_tx(tx_in)

    flash('Transfer successful', 'success')
    return redirect(url_for('dashboard'))


@app.route('/logout')
def logout():
    session.pop('email', None)
    flash('Logged out', 'info')
    return redirect(url_for('login'))

@app.route('/delete_account', methods=['POST'])
def delete_account():
    if 'email' not in session:
        flash('Login required', 'error')
        return redirect(url_for('login'))

    user_email = session['email']

    if user_email in users:
        users.pop(user_email, None)
    else:
        flash('User not found', 'error')
        return redirect(url_for('dashboard'))
    try:
        with open(USERS_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['email','name','password_hash','balance'])
            for e, info in users.items():
                writer.writerow([e, info['name'], info['password_hash'], f"{info['balance']:.2f}"])
    except Exception as e:
        flash('Error updating user file: ' + str(e), 'error')
        return redirect(url_for('dashboard'))

    try:
        if not os.path.exists(TX_FILE):
            pass
        else:
            kept = []
            with open(TX_FILE, newline='') as f:
                reader = csv.DictReader(f)
                for r in reader:
                    if r.get('email') != user_email:
                        kept.append(r)

            with open(TX_FILE, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['id','email','type','amount','date'])
                for r in kept:
                    writer.writerow([r['id'], r['email'], r['type'], r['amount'], r['date']])
    except Exception as e:
        flash('Error updating transactions file: ' + str(e), 'error')
        return redirect(url_for('dashboard'))

    try:
        global deposit_queue, withdraw_stack
        deposit_queue = deque([d for d in deposit_queue if d.get('email') != user_email])
        withdraw_stack = [w for w in withdraw_stack if w.get('email') != user_email]
    except Exception:
        pass

    session.pop('email', None)
    flash('Your account and transactions have been deleted.', 'success')
    return redirect(url_for('signup'))


if __name__ == '__main__':
    load_users()
    app.run(debug=True)
