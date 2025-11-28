from flask import Flask, render_template, request, redirect, url_for, session
from Database import get_connection
import random
import smtplib
from email.message import EmailMessage
import os

app = Flask(__name__)
app.secret_key = 'secretnilord'


@app.route('/')
def main():
    return render_template('Main.html')

@app.route('/about')
def about():
    return render_template('About.html')

@app.route('/explore')
def explore():
    return render_template('explore.html')

@app.route('/delivery', methods=['GET', 'POST'])
def delivery():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # If the admin clicked a "Deliver" button
    if request.method == "POST":
        order_id = request.form.get("deliver_id")
        cursor.execute("UPDATE orders SET status='delivered' WHERE order_id=%s", (order_id,))
        conn.commit()

    # Load only completed orders
    cursor.execute("""
        SELECT orders.*, users.username 
        FROM orders 
        JOIN users ON orders.user_id = users.ID
        WHERE orders.status = 'completed'
        ORDER BY order_date DESC
    """)
    orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("delivery.html", orders=orders)


@app.route('/notification')
def notification():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT comment_id, user_id, message, created_at 
        FROM comments
        ORDER BY created_at DESC
    """)
    comments = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("notification.html", comments=comments)

@app.route('/mycomment', methods=['GET', 'POST'])
def mycomment():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        comment = request.form['comment']

        cursor.execute("""
            INSERT INTO comments (user_id, message)
            VALUES (%s, %s)
        """, (user_id, comment))
        conn.commit()

    # Fetch ALL comments for this user
    cursor.execute("""
        SELECT * FROM comments
        WHERE user_id = %s
        ORDER BY comment_id DESC
    """, (user_id,))
    comments = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('mycomment.html', comments=comments)

@app.route('/commenthistory', methods=['GET', 'POST'])
def commenthistory():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Handle deletion
    if request.method == 'POST':
        delete_id = request.form.get('delete_id')
        cursor.execute("DELETE FROM comments WHERE comment_id = %s", (delete_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('commenthistory'))

    # Fetch all comments
    cursor.execute("""
        SELECT c.comment_id, c.message, c.admin_message, c.created_at, c.responded_at,
               u.username
        FROM comments c
        LEFT JOIN users u ON c.user_id = u.ID
        ORDER BY c.created_at DESC
    """)
    comments = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("commenthistory.html", comments=comments)

@app.route('/admincomment')
def admincomment():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch all users so admin can select one to reply to
    cursor.execute("SELECT ID, username, usermail FROM users")
    users = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admincomment.html', users=users)


@app.route('/respondcomment/<int:user_id>', methods=['GET', 'POST'])
def respondcomment(user_id):

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch most recent comment from this user
    cursor.execute("""
        SELECT *
        FROM comments
        WHERE user_id = %s
        ORDER BY comment_id DESC
        LIMIT 1
    """, (user_id,))
    comment = cursor.fetchone()

    # Prevent crash if the user has no comments
    if not comment:
        cursor.close()
        conn.close()
        return "<h3>This user has not made any comments yet.</h3>"

    # Handle admin reply
    if request.method == 'POST':
        admin_reply = request.form['admin_reply']

        cursor.execute("""
            UPDATE comments
            SET admin_message = %s,
                responded_at = NOW()
            WHERE comment_id = %s
        """, (admin_reply, comment['comment_id']))

        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for('commentbox', user_id=user_id))

    cursor.close()
    conn.close()

    return render_template('respondcomment.html', comment=comment, user_id=user_id)

@app.route('/commentbox')
def commentbox():

    # ADMIN MODE → admin clicked a user from dashboard
    selected_user = request.args.get('user_id')

    if selected_user:
        user_id = int(selected_user)
        admin_view = True

    else:
        # USER MODE
        if 'user_id' not in session:
            return redirect(url_for('login'))
        user_id = session['user_id']
        admin_view = False

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM comments
        WHERE user_id = %s
        ORDER BY comment_id DESC
        LIMIT 1
    """, (user_id,))
    comment = cursor.fetchone()

    cursor.close()
    conn.close()

    return render_template(
        'commentbox.html',
        comment=comment,
        user_id=user_id,
        admin_view=admin_view
    )

@app.route('/accepted', methods=['GET', 'POST'])
def accepted():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        order_id = request.form['order_id']

        cursor.execute("""
            UPDATE orders
            SET status = 'completed'
            WHERE order_id = %s
        """, (order_id,))

        conn.commit()

    # fetch all accepted orders only
    cursor.execute("""
        SELECT orders.order_id, orders.userorder, orders.userprice, 
               orders.order_date, users.username
        FROM orders
        JOIN users ON orders.user_id = users.ID
        WHERE orders.status = 'accepted'
    """)
    
    accepted_orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('accepted.html', accepted_orders=accepted_orders)

@app.route('/myorder')
def myorder():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT order_id, userorder, userprice, order_date, status
        FROM orders
        WHERE user_id = %s
        ORDER BY order_date DESC
    """, (user_id,))
    orders = cursor.fetchall()

    # Group by status
    accepted = [o for o in orders if o['status'] == 'accepted']
    pending = [o for o in orders if o['status'] == 'pending']
    rejected = [o for o in orders if o['status'] == 'rejected']
    completed = [o for o in orders if o['status'] == 'completed']
    delivered = [o for o in orders if o['status'] == 'delivered']

    cursor.close()
    conn.close()

    return render_template(
        'myorder.html',
        accepted_orders=accepted,
        pending_orders=pending,
        rejected_orders=rejected,
        completed_orders=completed,
        delivered_orders=delivered     # NEW
    )


@app.route('/completedorder', methods=['GET', 'POST'])
def completedorder():
    if 'adminname' not in session:
        return redirect(url_for('login'))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Handle COMPLETE action
    if request.method == 'POST':
        order_id = request.form.get('order_id')

        cursor.execute("""
            UPDATE orders
            SET status = 'completed'
            WHERE order_id = %s
        """, (order_id,))

        conn.commit()

    # Fetch accepted orders (before completion)
    cursor.execute("""
        SELECT orders.order_id, orders.userorder, orders.userprice,
               orders.order_date, users.username
        FROM orders
        LEFT JOIN users ON orders.user_id = users.ID
        WHERE orders.status = 'accepted'
        ORDER BY orders.order_date DESC
    """)
    
    completed = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('completedorder.html', completed=completed)


@app.route('/order', methods=['GET', 'POST'])
def order():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']

    if request.method == 'POST':
        userorder = request.form.get('userorder')
        userprice = request.form.get('userprice')

        conn = get_connection()
        cursor = conn.cursor()

        sql = """
            INSERT INTO orders (user_id, userorder, userprice)
            VALUES (%s, %s, %s)
        """
        cursor.execute(sql, (user_id, userorder, userprice))
        conn.commit()

        cursor.close()
        conn.close()

        session['latest_order'] = userorder
        session['latest_price'] = userprice

        if "cash" in request.form:
            return redirect(url_for('cashpayment'))
        elif "online" in request.form:
            return redirect(url_for('onlinepayment'))

    # ========== NEW: FETCH DISPLAY TABLES ==========

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM accessories")
    accessories = cursor.fetchall()

    cursor.execute("SELECT * FROM designs")
    designs = cursor.fetchall()

    cursor.execute("SELECT * FROM jewels")
    jewels = cursor.fetchall()

    cursor.execute("SELECT * FROM metals")
    metals = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'order.html',
        accessories=accessories,
        designs=designs,
        jewels=jewels,
        metals=metals
    )

@app.route('/pending', methods=['GET', 'POST'])
def pending():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        order_id = request.form['order_id']
        action = request.form['action']   # 'accept' or 'reject'

        if action == "accept":
            cursor.execute("""
                UPDATE orders SET status = 'accepted'
                WHERE order_id = %s
            """, (order_id,))
        elif action == "reject":
            cursor.execute("""
                UPDATE orders SET status = 'rejected'
                WHERE order_id = %s
            """, (order_id,))

        conn.commit()

    cursor.execute("""
        SELECT orders.order_id, orders.userorder, orders.userprice, orders.order_date,
               users.username
        FROM orders
        JOIN users ON orders.user_id = users.ID
        WHERE orders.status = 'pending'
    """)
    pending_orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('pending.html', pending_orders=pending_orders)

#======payment routes===========
@app.route('/cashpayment')
def cashpayment():
    order = session.get('latest_order')
    price = session.get('latest_price')
    return render_template('cashpayment.html', order=order, price=price)

@app.route('/onlinepayment')
def onlinepayment():
    order = session.get('latest_order')
    price = session.get('latest_price')
    return render_template('onlinepayment.html', order=order, price=price)

@app.route('/admin', methods=['GET', 'POST'])
def admin():

    if request.method == 'POST':
        adminname = request.form['adminname']
        adminpass = request.form['adminpass']

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM admin WHERE adminname = %s AND adminpass = %s",
                       (adminname, adminpass))
        admin = cursor.fetchone()

        cursor.close()
        conn.close()

        if admin:
            session['admin_logged_in'] = True
            session['adminname'] = admin['adminname']
            return redirect(url_for('truedashboard'))
        else:
            error = "Invalid admin username or password."
            return render_template('admin.html', error=error)
        
    return render_template('admin.html')

@app.route('/New', methods=['GET', 'POST'])
def New():
    """
    CREATE — Add a new admin
    """
    if request.method == 'POST':
        adminname = request.form['adminname']
        adminpass = request.form['adminpass']

        conn = get_connection()
        cursor = conn.cursor()

        #======Check if admin already exists=======
        cursor.execute("SELECT adminname FROM admin WHERE adminname = %s", (adminname,))
        exists = cursor.fetchone()

        if exists:
            cursor.close()
            conn.close()
            return "Admin name already exists!", 400

        #=====Insert new admin=====
        cursor.execute(
            "INSERT INTO admin (adminname, adminpass) VALUES (%s, %s)",
            (adminname, adminpass)
        )
        conn.commit()

        cursor.close()
        conn.close()

        return redirect(url_for('truedashboard'))  

    return render_template('New.html')

@app.route('/history', methods=['GET', 'POST'])
def history():
    if request.method == 'POST':
        delete_id = request.form.get('delete_id')

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM orders WHERE order_id = %s", (delete_id,))
        conn.commit()

        cursor.close()
        conn.close()

        return redirect(url_for('history'))

    # Fetch everything including completed
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT orders.order_id, orders.userorder, orders.userprice,
               orders.order_date, orders.status, users.username
        FROM orders
        JOIN users ON orders.user_id = users.ID
        ORDER BY orders.order_date DESC
    """)
    orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('history.html', orders=orders)

#======DASHBOARDS=========
@app.route('/truedashboard')
def truedashboard():
    conn = get_connection()
    cursor = conn.cursor()

    # Total users
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    # Accepted orders
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status='accepted'")
    accepted_orders = cursor.fetchone()[0]

    # Pending orders
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status='pending'")
    pending_orders = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return render_template(
        'truedashboard.html',
        total_users=total_users,
        accepted_orders=accepted_orders,
        pending_orders=pending_orders
    )


@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@app.route('/editdashboard')
def editdashboard():
    return render_template('editdashboard.html')

@app.route('/displaydashboard')
def displaydashboard():
    return render_template('displaydashboard.html')

@app.route('/deletedashboard')
def deletedashboard():
    return render_template('deletedashboard.html')

@app.route('/deleteusers', methods=['GET', 'POST'])
def deleteusers():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        user_id = request.form.get('user_id')

        if user_id:
            cursor.execute("DELETE FROM users WHERE ID = %s", (user_id,))
            conn.commit()

    cursor.execute("SELECT ID, username, userpass, usermail FROM users ORDER BY ID ASC")
    all_users = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('deleteusers.html', users=all_users)

@app.route('/deleteaccessories', methods=['GET', 'POST'])
def deleteaccessories():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        accessory_to_delete = request.form.get('accessory_name')

        if accessory_to_delete:
            cursor.execute("DELETE FROM accessories WHERE accessessories = %s", (accessory_to_delete,))
            conn.commit()

    
    cursor.execute("SELECT accessessories, price FROM accessories ORDER BY accessessories ASC")
    all_accessories = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('deleteaccessories.html', accessories=all_accessories)

@app.route('/deletemetals' , methods=['GET', 'POST'])
def deletemetals():
    """
    DELETE - show metals and allow deleting a metal by its name (Metals).
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        metal_to_delete = request.form.get('metal_name')

        if metal_to_delete:
            cursor.execute("DELETE FROM metals WHERE metals = %s", (metal_to_delete,))
            conn.commit()

    cursor.execute("SELECT metals, price FROM metals ORDER BY metals ASC")
    all_metals = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('deletemetals.html', metals=all_metals)

@app.route('/deletejewels', methods=['GET', 'POST'])
def deletejewels():
    """
    DELETE - show jewels and allow deleting a jewel by its name (Jewels).
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        jewel_to_delete = request.form.get('jewel_name')

        if jewel_to_delete:
            cursor.execute("DELETE FROM jewels WHERE Jewels = %s", (jewel_to_delete,))
            conn.commit()

    cursor.execute("SELECT Jewels, Price FROM jewels ORDER BY Jewels ASC")
    all_jewels = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('deletejewels.html', jewelss=all_jewels)

@app.route('/deletedesigns', methods=['GET', 'POST'])
def deletedesigns():
    """
    DELETE - show designs and allow deleting a design by its name (Design).
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        
        design_to_delete = request.form.get('design_name')
        if design_to_delete:
        
            cursor.execute("DELETE FROM designs WHERE `Design` = %s", (design_to_delete,))
            conn.commit()
            
    cursor.execute("SELECT `Design`, `Price` FROM designs ORDER BY `Design` ASC")
    all_designs = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('deletedesigns.html', designs=all_designs)

@app.route('/editusers')
def editusers():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT ID, username, userpass, usermail FROM users ORDER BY ID ASC")
    users = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('editusers.html', users=users)

@app.route('/update_user/<int:user_id>', methods=['GET', 'POST'])
def update_user(user_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch existing user so form can pre-fill inputs
    cursor.execute("SELECT * FROM users WHERE ID = %s", (user_id,))
    user = cursor.fetchone()

    if request.method == 'POST':
        firstname = request.form['firstname']
        middlename = request.form['middlename']
        lastname = request.form['lastname']
        gender = request.form['gender']
        address = request.form['address']
        birthday = request.form['birthday']
        username = request.form['username']
        usermail = request.form['usermail']
        userpass = request.form['userpass']

        cursor.execute("""
            UPDATE users 
            SET firstname=%s, middlename=%s, lastname=%s, gender=%s,
                address=%s, birthday=%s, username=%s, usermail=%s,
                userpass=%s
            WHERE ID=%s
        """, (firstname, middlename, lastname, gender, address, birthday,
              username, usermail, userpass, user_id))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('editusers'))

    cursor.close()
    conn.close()
    return render_template("update_user.html", user=user)

@app.route('/editaccessories')
def editaccessories():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT accessessories, price FROM accessories ORDER BY accessessories ASC")
    accessories = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('editaccessories.html', accessories=accessories)

@app.route('/update_accessory/<string:name>', methods=['GET', 'POST'])
def update_accessory(name):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        newname = request.form['accessory']
        price = request.form['price']

        cursor.execute("""
            UPDATE accessories SET accessessories=%s, price=%s WHERE accessessories=%s
        """, (newname, price, name))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('editaccessories'))

    cursor.execute("SELECT * FROM accessories WHERE accessessories=%s", (name,))
    acc = cursor.fetchone()
    cursor.close()
    conn.close()
    return render_template('update_accessory.html', accessory=acc)

@app.route('/editmetals')
def editmetals():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT metals, price FROM metals ORDER BY metals ASC")
    metals = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('editmetals.html', metals=metals)

@app.route('/update_metal/<string:name>', methods=['GET', 'POST'])
def update_metal(name):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        newname = request.form['metal']
        price = request.form['price']

        cursor.execute("""
            UPDATE metals SET metals=%s, price=%s WHERE metals=%s
        """, (newname, price, name))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('editmetals'))

    cursor.execute("SELECT * FROM metals WHERE metals=%s", (name,))
    metal = cursor.fetchone()
    cursor.close()
    conn.close()
    return render_template('update_metal.html', metal=metal)

@app.route('/editjewels')
def editjewels():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT Jewels, Price FROM jewels ORDER BY Jewels ASC")
    jewels = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('editjewels.html', jewels=jewels)

@app.route('/update_jewel/<string:name>', methods=['GET', 'POST'])
def update_jewel(name):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        newname = request.form['jewel']
        price = request.form['price']

        cursor.execute("""
            UPDATE jewels SET Jewels=%s, Price=%s WHERE Jewels=%s
        """, (newname, price, name))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('editjewels'))

    cursor.execute("SELECT * FROM jewels WHERE Jewels=%s", (name,))
    jewel = cursor.fetchone()
    cursor.close()
    conn.close()
    return render_template('update_jewel.html', jewel=jewel)

@app.route('/editdesigns')
def editdesigns():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT Design, Price FROM designs ORDER BY Design ASC")
    designs = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('editdesigns.html', designs=designs)

@app.route('/update_design/<string:name>', methods=['GET', 'POST'])
def update_design(name):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        newname = request.form['design']
        price = request.form['price']

        cursor.execute("""
            UPDATE designs SET Design=%s, Price=%s WHERE Design=%s
        """, (newname, price, name))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('editdesigns'))

    cursor.execute("SELECT * FROM designs WHERE Design=%s", (name,))
    design = cursor.fetchone()
    cursor.close()
    conn.close()
    return render_template('update_design.html', design=design)
#=====BOY ANONG ACCESSESSORIES BULOL TYPING MO 
@app.route('/displayaccessories')
def displayaccessories():
    """
    READ — list all accessories
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT accessessories, price
        FROM accessories
        ORDER BY accessessories ASC
    """
    cursor.execute(query)
    all_accessories = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('displayaccessories.html', accessories=all_accessories)

@app.route('/displaymetals')
def displaymetals():
    """
    READ — list all metals
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT metals, price
        FROM metals
        ORDER BY metals ASC
    """
    cursor.execute(query)
    all_metals = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('displaymetals.html', metals=all_metals)

@app.route('/displayjewels')
def displayjewels():
    """
    READ — list all jewels
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT Jewels, Price
        FROM jewels
        ORDER BY Jewels ASC
    """
    cursor.execute(query)
    all_jewels = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('displayjewels.html', jewels=all_jewels)

@app.route('/displaydesigns')
def displaydesigns():
    """
    READ — list all jewels
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT Design, Price
        FROM designs
        ORDER BY Design ASC
    """
    cursor.execute(query)
    all_designs = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('displaydesigns.html', designs=all_designs)

@app.route('/displayusers')
def displayusers():
    """
    READ - list all users including all details
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT 
            ID, firstname, middlename, lastname, gender, address, birthday,
            username, userpass, usermail, register_date
        FROM users 
        ORDER BY ID DESC
    """)

    all_users = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template('displayusers.html', users=all_users)


@app.route('/home')
def home():
    return render_template('Home.html')

@app.route('/metals')
def metals():
    return render_template('metals.html')

@app.route('/designs')
def designs():
    return render_template('designs.html')

@app.route('/jewels')
def jewels():
    return render_template('jewels.html')

@app.route('/addusers', methods=['GET', 'POST'])
def addusers():
    """
    CREATE - add a new user
    """
    if request.method == 'POST':

        firstname = request.form['firstname']
        middlename = request.form['middlename']
        lastname = request.form['lastname']
        gender = request.form['gender']
        address = request.form['address']
        birthday = request.form['birthday']
        username = request.form['username']
        usermail = request.form['usermail']
        userpass = request.form['userpass']

        conn = get_connection()
        cursor = conn.cursor()

        # Check if username OR email already exists
        cursor.execute("SELECT ID FROM users WHERE username = %s OR usermail = %s", 
                       (username, usermail))
        exists = cursor.fetchone()

        if exists:
            cursor.close()
            conn.close()
            return "Username or email already exists!", 400

        # INSERT all fields
        cursor.execute("""
            INSERT INTO users (
                firstname, middlename, lastname, gender, address, birthday,
                username, userpass, usermail
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (firstname, middlename, lastname, gender, address, birthday,
              username, userpass, usermail))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect(url_for('users'))

    return render_template('addusers.html')

@app.route('/addjewels', methods=['GET', 'POST'])
def addjewels():
    """
    CREATE - Add a new jewel
    """
    if request.method == 'POST':
        jewel_name = request.form['jewel_name']
        jewel_price = request.form['jewel_price']

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT Jewels FROM jewels WHERE Jewels = %s", (jewel_name,))
        exists = cursor.fetchone()

        if exists:
            cursor.close()
            conn.close()
            return "This jewel already exists!", 400

        cursor.execute(
            "INSERT INTO jewels (Jewels, Price) VALUES (%s, %s)",
            (jewel_name, jewel_price)
        )

        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for('jewels'))   

    return render_template('addjewels.html')

@app.route('/addmetals', methods=['GET', 'POST'])
def addmetals():
    """
    CREATE - add new metal
    """
    if request.method == 'POST':
        metal = request.form['metals']
        price = request.form['price']

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT metals FROM metals WHERE metals = %s", (metal,))
        exists = cursor.fetchone()

        if exists:
            cursor.close()
            conn.close()
            return "Metal already exists!", 400

        cursor.execute(
            "INSERT INTO metals (metals, price) VALUES (%s, %s)",
            (metal, price)
        )
        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for('metals'))

    return render_template('addmetals.html')

@app.route('/adddesigns', methods=['GET', 'POST'])
def adddesigns():
    """
    CREATE - add a new design
    """
    if request.method == 'POST':
        design = request.form['design']
        price = request.form['price']

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT Design FROM designs WHERE Design = %s", (design,))
        exists = cursor.fetchone()

        if exists:
            cursor.close()
            conn.close()
            return "Design already exists!", 400

        cursor.execute(
            "INSERT INTO designs (Design, Price) VALUES (%s, %s)",
            (design, price)
        )
        conn.commit()

        cursor.close()
        conn.close()

        return redirect(url_for('designs'))
    
    return render_template('adddesigns.html')
    
@app.route('/addaccessories', methods=['GET', 'POST'])
def addaccessories():
    """
    CREATE - add a new accessory
    """
    if request.method == 'POST':
        accessory = request.form['accessory']
        price = request.form['price']

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT accessories FROM accessories WHERE accessories = %s", (accessory,))
        exists = cursor.fetchone()

        if exists:
            cursor.close()
            conn.close()
            return "Accessory already exists!", 400

        cursor.execute(
            "INSERT INTO accessories (accessories, price) VALUES (%s, %s)",
            (accessory, price)
        )
        conn.commit()

        cursor.close()
        conn.close()

        return redirect(url_for('accessories'))

    return render_template('addaccessories.html')

@app.route('/accessories')
def accessories():
    return render_template('accessories.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # Check admin
        cursor.execute("SELECT * FROM admin WHERE adminname = %s", (username,))
        admin = cursor.fetchone()

        if admin and admin['adminpass'] == password:
            session['admin_logged_in'] = True
            session['adminname'] = admin['adminname']
            cursor.close()
            conn.close()
            return redirect(url_for('truedashboard'))

        # Check normal user
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if user and user['userpass'] == password:
            session['user_id'] = user['ID']
            session['username'] = user['username']
            return redirect(url_for('profile'))

        return render_template('login.html', error="Invalid username or password.")

    return render_template('login.html')



@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':

        action = request.form.get("action")

        # Collect all common form fields (used for redisplay)
        form_data = {
            "firstname": request.form.get("firstname"),
            "middlename": request.form.get("middlename"),
            "lastname": request.form.get("lastname"),
            "gender": request.form.get("gender"),
            "address": request.form.get("address"),
            "birthday": request.form.get("birthday"),
            "username": request.form.get("username"),
            "email": request.form.get("email"),
            "password": request.form.get("password"),
            "confirm_password": request.form.get("confirm_password"),
            "Confirm_OTP": request.form.get("Confirm_OTP")
        }

        # ------------------ SEND OTP BUTTON ------------------
        if action == "send_otp":
            email = request.form.get('email')

            if not email:
                return render_template("register.html", error="Email is required!", **form_data)

            otp = generate_otp()
            session['otp'] = otp
            session['reg_email'] = email

            send_email_otp(email, otp)

            return render_template(
                "register.html",
                otp_message="OTP sent! Check your email.",
                **form_data
            )

        # ------------------ SIGN UP BUTTON ------------------
        if action == "signup":
            password = form_data["password"]
            confirm_password = form_data["confirm_password"]
            entered_otp = form_data["Confirm_OTP"]

            # PASSWORD CHECK
            if password != confirm_password:
                return render_template(
                    "register.html",
                    error="Passwords do not match!",
                    **form_data
                )

            # OTP CHECK
            if entered_otp != session.get("otp"):
                return render_template(
                    "register.html",
                    error="Incorrect OTP!",
                    **form_data
                )

            conn = get_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE username = %s OR usermail = %s",
                (form_data["username"], form_data["email"])
            )
            existing_user = cursor.fetchone()

            if existing_user:
                cursor.close()
                conn.close()
                return render_template(
                    "register.html",
                    error="Username or email already exists!",
                    **form_data
                )

            # INSERT USER (OTP VERIFIED)
            cursor.execute("""
                INSERT INTO users 
                (firstname, middlename, lastname, gender, address, birthday, username, usermail, userpass)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                form_data["firstname"],
                form_data["middlename"],
                form_data["lastname"],
                form_data["gender"],
                form_data["address"],
                form_data["birthday"],
                form_data["username"],
                form_data["email"],
                form_data["password"]
            ))

            conn.commit()
            cursor.close()
            conn.close()

            session.pop('otp', None)
            session.pop('reg_email', None)

            return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT ID, firstname, middlename, lastname, gender, address, birthday,
               username, usermail, userpass, register_date
        FROM users
        WHERE ID = %s
    """, (user_id,))
    user = cursor.fetchone()

    cursor.close()
    conn.close()

    return render_template('profile.html', user=user)


# ====LOGOUT ROUTE
@app.route('/logout')
def logout():
    session.clear()          # Remove all session data
    return redirect(url_for('login'))

@app.route('/editprofile', methods=['GET', 'POST'])
def editprofile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        firstname = request.form['firstname']
        middlename = request.form['middlename']
        lastname = request.form['lastname']
        gender = request.form['gender']
        address = request.form['address']
        birthday = request.form['birthday']
        username = request.form['username']
        email = request.form['email']

        cursor.execute("""
            UPDATE users SET
                firstname=%s,
                middlename=%s,
                lastname=%s,
                gender=%s,
                address=%s,
                birthday=%s,
                username=%s,
                usermail=%s
            WHERE ID=%s
        """, (firstname, middlename, lastname, gender, address, birthday, username, email, user_id))

        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for('profile'))

    else:
        cursor.execute("""
            SELECT ID, firstname, middlename, lastname, gender, address, birthday,
                   username, usermail
            FROM users WHERE ID=%s
        """, (user_id,))
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        return render_template('editprofile.html', user=user)


# --------------------- OTP GENERATOR ---------------------
def generate_otp():
    return str(random.randint(100000, 999999))


# --------------------- SEND EMAIL FUNCTION ---------------------
def send_email_otp(receiver_email, otp):

    sender_email = "letsGo91389@gmail.com"
    sender_password = "laws pisd xzks hbbk"  # Gmail App Password

    subject = "Your OTP Code"
    body = f"Your OTP code is: {otp}\nThis will expire in 5 minutes."

    msg = EmailMessage()
    msg["From"] = sender_email
    msg["To"] = receiver_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(sender_email, sender_password)
            smtp.send_message(msg)
        return True

    except Exception as e:
        print("Email error:", e)
        return False


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=int(os.getenv("PORT",5000)))