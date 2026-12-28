import math
import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


def get_holdings(user_id):
    """Return each owned stock symbol and its net share count."""
    return db.execute(
        """
        SELECT symbol,
               SUM(CASE WHEN type = 'buy' THEN shares ELSE -shares END) AS total_shares
        FROM transactions
        WHERE user_id = ?
        GROUP BY symbol
        HAVING total_shares > 0
        ORDER BY symbol
        """,
        user_id,
    )


def parse_positive_integer(raw):
    """Return a positive integer from form text, or None if invalid."""
    if raw is None:
        return None
    raw = raw.strip()
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    value = int(raw)
    if value <= 0:
        return None
    return value


@app.route("/")
@login_required
def index():
    """Show portfolio of stocks"""
    user_id = session["user_id"]
    rows = db.execute("SELECT cash FROM users WHERE id = ?", user_id)
    if len(rows) != 1:
        session.clear()
        return redirect("/login")

    cash = float(rows[0]["cash"])
    holdings = get_holdings(user_id)
    stocks = []
    holdings_total = 0.0

    for holding in holdings:
        symbol = holding["symbol"]
        shares = int(holding["total_shares"])
        quote = lookup(symbol)
        if quote is None:
            price = 0.0
            name = symbol
        else:
            price = float(quote["price"])
            name = quote["name"]
        value = shares * price
        holdings_total += value
        stocks.append(
            {
                "symbol": symbol,
                "name": name,
                "shares": shares,
                "price": price,
                "total": value,
            }
        )

    grand_total = cash + holdings_total
    return render_template(
        "index.html", stocks=stocks, cash=cash, grand_total=grand_total
    )


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""
    if request.method == "POST":
        symbol = (request.form.get("symbol") or "").strip()
        if not symbol:
            return apology("must provide symbol", 400)

        quote = lookup(symbol)
        if quote is None:
            return apology("invalid symbol", 400)

        shares = parse_positive_integer(request.form.get("shares"))
        if shares is None:
            return apology("shares must be a positive integer", 400)

        user_id = session["user_id"]
        rows = db.execute("SELECT cash FROM users WHERE id = ?", user_id)
        if len(rows) != 1:
            session.clear()
            return redirect("/login")

        cash = float(rows[0]["cash"])
        price = float(quote["price"])
        cost = round(price * shares, 2)
        if cost > cash:
            return apology("you cannot afford that many shares", 400)

        new_cash = round(cash - cost, 2)
        db.execute("UPDATE users SET cash = ? WHERE id = ?", new_cash, user_id)
        db.execute(
            "INSERT INTO transactions (user_id, symbol, shares, price, type) "
            "VALUES (?, ?, ?, ?, ?)",
            user_id,
            quote["symbol"],
            shares,
            price,
            "buy",
        )
        flash(f"Bought {shares} share(s) of {quote['symbol']}.")
        return redirect("/")

    return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""
    transactions = db.execute(
        "SELECT symbol, shares, price, type, timestamp FROM transactions "
        "WHERE user_id = ? ORDER BY timestamp DESC, id DESC",
        session["user_id"],
    )
    return render_template("history.html", transactions=transactions)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 403)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method == "POST":
        symbol = (request.form.get("symbol") or "").strip()
        if not symbol:
            return apology("must provide symbol", 400)

        stock = lookup(symbol)
        if stock is None:
            return apology("invalid symbol", 400)
        return render_template("quoted.html", stock=stock)

    return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        confirmation = request.form.get("confirmation") or ""

        if not username:
            return apology("must provide username", 400)
        if not password:
            return apology("must provide password", 400)
        if not confirmation:
            return apology("must confirm password", 400)
        if password != confirmation:
            return apology("passwords do not match", 400)

        try:
            db.execute(
                "INSERT INTO users (username, hash) VALUES (?, ?)",
                username,
                generate_password_hash(password),
            )
        except ValueError:
            return apology("username already exists", 400)

        flash("Account registered. Please log in.")
        return redirect("/login")

    return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    user_id = session["user_id"]

    if request.method == "POST":
        symbol = (request.form.get("symbol") or "").strip()
        if not symbol:
            return apology("must select a stock", 400)

        quote = lookup(symbol)
        if quote is None:
            return apology("invalid symbol", 400)

        shares = parse_positive_integer(request.form.get("shares"))
        if shares is None:
            return apology("shares must be a positive integer", 400)

        owned = 0
        for holding in get_holdings(user_id):
            if holding["symbol"] == quote["symbol"]:
                owned = int(holding["total_shares"])
                break

        if owned <= 0:
            return apology("you do not own any shares of that stock", 400)
        if shares > owned:
            return apology("you do not own that many shares", 400)

        rows = db.execute("SELECT cash FROM users WHERE id = ?", user_id)
        if len(rows) != 1:
            session.clear()
            return redirect("/login")

        cash = float(rows[0]["cash"])
        price = float(quote["price"])
        proceeds = round(price * shares, 2)
        new_cash = round(cash + proceeds, 2)

        db.execute("UPDATE users SET cash = ? WHERE id = ?", new_cash, user_id)
        db.execute(
            "INSERT INTO transactions (user_id, symbol, shares, price, type) "
            "VALUES (?, ?, ?, ?, ?)",
            user_id,
            quote["symbol"],
            shares,
            price,
            "sell",
        )
        flash(f"Sold {shares} share(s) of {quote['symbol']}.")
        return redirect("/")

    stocks = [
        {"symbol": holding["symbol"], "shares": int(holding["total_shares"])}
        for holding in get_holdings(user_id)
    ]
    return render_template("sell.html", stocks=stocks)


@app.route("/password", methods=["GET", "POST"])
@login_required
def password():
    """Allow a logged-in user to change their password."""
    if request.method == "POST":
        current = request.form.get("current_password") or ""
        new = request.form.get("new_password") or ""
        confirmation = request.form.get("confirmation") or ""

        if not current:
            return apology("must provide current password", 400)
        if not new:
            return apology("must provide new password", 400)
        if not confirmation:
            return apology("must confirm new password", 400)
        if new != confirmation:
            return apology("new passwords do not match", 400)

        rows = db.execute(
            "SELECT hash FROM users WHERE id = ?", session["user_id"]
        )
        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], current):
            return apology("invalid current password", 403)

        db.execute(
            "UPDATE users SET hash = ? WHERE id = ?",
            generate_password_hash(new),
            session["user_id"],
        )
        flash("Password changed successfully.")
        return redirect("/")

    return render_template("password.html")


@app.route("/cash", methods=["GET", "POST"])
@login_required
def cash():
    """Allow a logged-in user to add cash to their account."""
    if request.method == "POST":
        raw = (request.form.get("amount") or "").strip()
        try:
            amount = float(raw)
        except ValueError:
            return apology("must provide a positive amount", 400)

        if not math.isfinite(amount) or amount <= 0:
            return apology("must provide a positive amount", 400)
        amount = round(amount, 2)
        if amount <= 0:
            return apology("must provide a positive amount", 400)

        rows = db.execute(
            "SELECT cash FROM users WHERE id = ?", session["user_id"]
        )
        if len(rows) != 1:
            session.clear()
            return redirect("/login")

        new_cash = round(float(rows[0]["cash"]) + amount, 2)
        db.execute(
            "UPDATE users SET cash = ? WHERE id = ?", new_cash, session["user_id"]
        )
        flash(f"Added ${amount:,.2f} to your cash balance.")
        return redirect("/")

    return render_template("cash.html")
