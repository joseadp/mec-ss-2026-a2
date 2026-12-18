#!/usr/bin/env python
# -*- coding: utf-8 -*-

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from flask import Flask, render_template, g, request, redirect, url_for,  make_response
import logging, psycopg2


app = Flask(__name__)




@app.route("/")
def home():
    return render_template("index.html");



@app.route("/part1.html", methods=['GET'])
def login():


    return render_template("part1.html");


@app.route("/part1_vulnerable", methods=['GET', 'POST'])
def part1_vulnerable():
    logger.info("---- part1_vulnerable ----")

    if request.method == 'GET':
        password = request.args.get('v_password')
        username = request.args.get('v_username')
        remember = request.args.get('v_remember')
    else:
        password = request.form['v_password']
        username = request.form['v_username']
        remember = request.form['v_remember']

    logger.info("v_password  -> " + password);
    logger.info("v_username  -> " + username);
    logger.info("v_remember  -> " + remember);

    conn = get_db()
    cur = conn.cursor()

    query = "SELECT * FROM users WHERE username = '" + username + "' AND password = '" + password + "'"
    logger.info("query -> " + query)

    cur.execute(query)
    row = cur.fetchone()
    conn.close()

    if row:
        return "Login successful. Welcome, " + row[0] + "!"
    else:
        return "Login failed: invalid username or password."


@app.route("/part1_correct", methods=['GET', 'POST'])
def part1_correct():
    if request.method == 'GET':
        password = request.args.get('c_password')
        username = request.args.get('c_username')
        totp_code = request.args.get('c_totp', '')
    else:
        password = request.form['c_password']
        username = request.form['c_username']
        totp_code = request.form.get('c_totp', '')

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT username, password, totp_secret FROM users WHERE username = %s", (username,))
    row = cur.fetchone()
    conn.close()

    ph = PasswordHasher()

    if row:
        stored_hash = row[1]
        totp_secret = row[2]
        try:
            ph.verify(stored_hash, password)
        except VerifyMismatchError:
            return "Login failed: invalid username or password."

        if totp_secret:
            if not totp_code:
                return "Password correct. Enter your 6-digit authenticator code to complete login (c_totp)."
            totp = pyotp.TOTP(totp_secret)
            if not totp.verify(totp_code, valid_window=1):
                return "Login failed: invalid 2FA code."

        return "Login successful. Welcome, " + row[0] + "!"

    return "Login failed: invalid username or password."



@app.route("/part2.html", methods=['GET'])
def part2():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT author, message FROM messages ORDER BY message_id")
    rows = cur.fetchall()
    conn.close()

    return render_template("part2.html", rows=rows)




@app.route("/part2_vulnerable", methods=['GET', 'POST'])
def part2_vulnerable():
    if request.method == 'GET':
        text = request.args.get('v_text')
    else:
        text = request.form['v_text']

    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO messages (author, message) VALUES (%s, %s)", ('Vulnerable', text))
    conn.commit()
    conn.close()

    return redirect(url_for('part2'))




@app.route("/part2_correct", methods=['GET', 'POST'])
def part2_correct():
    if request.method == 'GET':
        text = request.args.get('c_text')
    else:
        text = request.form['c_text']

    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO messages (author, message) VALUES (%s, %s)", ('Correct', text))
    conn.commit()
    conn.close()

    return redirect(url_for('part2'))





@app.route("/part3.html", methods=['GET'])
def part3():


    return render_template("part3.html");



@app.route("/part3_vulnerable", methods=['GET', 'POST'])
def part3_vulnerable():
    args = request.args if request.method == 'GET' else request.form

    name = args.get('v_name', '')
    author = args.get('v_author', '')
    pricemin = args.get('v_pricemin', '')
    pricemax = args.get('v_pricemax', '')
    search_input = args.get('v_search_input', '')
    search_field = args.get('v_search_field', 'any')
    count = args.get('v_sp_c', '10')
    sort = args.get('v_sp_s', '0')

    where = ["1=1"]
    if name:
        where.append("title LIKE '%" + name + "%'")
    if author:
        where.append("authors LIKE '%" + author + "%'")
    if pricemin:
        where.append("price > " + pricemin)
    if pricemax:
        where.append("price < " + pricemax)
    if search_input:
        field = search_field if search_field != 'any' else 'description'
        where.append(field + " LIKE '%" + search_input + "%'")

    sort_sql = "recomendation DESC" if sort == '0' else "book_date DESC"

    query = ("SELECT book_id, title, authors, price, book_date FROM books WHERE "
              + " AND ".join(where) + " ORDER BY " + sort_sql + " LIMIT " + count)
    logger.info("part3_vulnerable query -> " + query)

    conn = get_db()
    cur = conn.cursor()
    error = None
    rows = []
    try:
        cur.execute(query)
        rows = cur.fetchall()
    except Exception as e:
        error = str(e)
    conn.close()

    return render_template("search_results.html", rows=rows, error=error, mode="vulnerable")




@app.route("/part3_correct", methods=['GET', 'POST'])
def part3_correct():
    args = request.args if request.method == 'GET' else request.form

    name = args.get('c_name', '')
    author = args.get('c_author', '')
    pricemin = args.get('c_pricemin', '')
    pricemax = args.get('c_pricemax', '')
    search_input = args.get('c_search_input', '')
    search_field = args.get('c_search_field', 'any')
    count = args.get('c_sp_c', '10')
    sort = args.get('c_sp_s', '0')

    field_whitelist = {
        'title': 'title', 'authors': 'authors', 'desc': 'description',
        'keys': 'keywords', 'notes': 'notes', 'any': 'description',
    }
    sort_whitelist = {'0': 'recomendation DESC', '1': 'book_date DESC'}
    limit_whitelist = {'5', '10', '25', '50', '100'}

    where = ["1=1"]
    params = []
    if name:
        where.append("title ILIKE %s"); params.append('%' + name + '%')
    if author:
        where.append("authors ILIKE %s"); params.append('%' + author + '%')
    if pricemin.replace('.', '', 1).isdigit():
        where.append("price > %s"); params.append(float(pricemin))
    if pricemax.replace('.', '', 1).isdigit():
        where.append("price < %s"); params.append(float(pricemax))
    if search_input:
        field = field_whitelist.get(search_field, 'description')
        where.append(field + " ILIKE %s")
        params.append('%' + search_input + '%')

    sort_sql = sort_whitelist.get(sort, 'recomendation DESC')
    limit = count if count in limit_whitelist else '10'

    query = ("SELECT book_id, title, authors, price, book_date FROM books WHERE "
              + " AND ".join(where) + " ORDER BY " + sort_sql + " LIMIT %s")
    params.append(int(limit))

    conn = get_db()
    cur = conn.cursor()
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    return render_template("search_results.html", rows=rows, error=None, mode="correct")



@app.route("/demo", methods=['GET', 'POST'])
def demo():
    logger.info("\n DEMO \n");

    conn = get_db()
    cur = conn.cursor()

    logger.info("---- users  ----")
    cur.execute("SELECT * FROM users")
    rows = cur.fetchall()

    for row in rows:
        logger.info(row)

    for row in rows:
        logger.info(row)

    logger.info("---- messages ----")
    cur.execute("SELECT * FROM messages")
    rows = cur.fetchall()

    for row in rows:
        logger.info(row)

    logger.info("---- books ----")
    cur.execute("SELECT * FROM books")
    rows = cur.fetchall()

    for row in rows:
        logger.info(row)

    conn.close ()
    logger.info("\n---------------------\n\n")

    return "/demo"


##########################################################
## DATABASE ACCESS
##########################################################

def get_db():
    db = psycopg2.connect(user = "ddss-database-assignment-2",
                password = "ddss-database-assignment-2",
                host = "db",
                port = "5432",
                database = "ddss-database-assignment-2")
    return db




##########################################################
## MAIN
##########################################################
if __name__ == "__main__":
    logging.basicConfig(filename="log_file.log")

    logger = logging.getLogger('logger')
    logger.setLevel(logging.DEBUG)
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)

    # create formatter
    formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(name)s:  %(message)s')

    # add formatter to ch
    ch.setFormatter(formatter)

    # add ch to logger
    logger.addHandler(ch)

    logger.info("\n---------------------\n\n")

    app.run(host="0.0.0.0", debug=True, threaded=True)
