# November 25, 2026 
#Polina P, Meleny S, Lula L

import os
# Flask root application to define flask instance and define routes
import uuid
# for generating unique file names so files with the same name are allowed

from flask import (Flask, render_template, make_response, url_for, request,
                   redirect, flash, session, send_from_directory, jsonify)
from werkzeug.utils import secure_filename

from passlib.context import CryptContext
from datetime import datetime, timedelta
from pymysql import IntegrityError

import secrets
import cs304dbi as dbi
import query

app = Flask(__name__)

pwd_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    default="argon2",
    deprecated=["bcrypt"],

    bcrypt__rounds=12,
    bcrypt__ident="2b",
    bcrypt__truncate_error=True,

    argon2__memory_cost=65536,  # 64 MB
    argon2__time_cost=3,
    argon2__parallelism=4,
)

# we need a secret_key to use flash() and sessions
#app.secret_key = secrets.token_hex()
app.secret_key = 'secretekey'

# configure DBI
dsn = dbi.conf('mlpteam_db')

# This gets us better error messages for certain common request errors
app.config['TRAP_BAD_REQUEST_ERRORS'] = True

# new for file upload
app.config['UPLOADS'] = '/students/mlpteam/uploads/'
app.config['MAX_CONTENT_LENGTH'] = 5*1024*1024 # 5 MB

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

@app.route('/')
def index():
    if session.get('logged_in'):
        uid = session.get('uid')

        with dbi.connect() as conn:
            post = query.get_feed_posts(conn, uid)

        return render_template('main.html', page_title='Home', 
                               username=session.get('username'), 
                               post = post)
    else: 
        return redirect(url_for('login_page'))

@app.route('/about/')
def about():
    """Displays about us page"""
    return render_template('about.html', page_title='About Us')

@app.route('/followtags/', methods = ['GET','POST'])
def followtags():
    """Displays temp follow tags page"""
    uid = session['uid']
    if request.method == 'POST':
        tag_ids = request.form.getlist('tag_id')

        conn = dbi.connect()
        curs = dbi.cursor(conn)

        curs.execute('''delete from followed_tags where uid = %s''',[uid])
        for tag in tag_ids:
            curs.execute('''insert ignore into followed_tags values(%s,%s)''',[uid,tag])
        conn.commit()
        flash('Tags followed')
        

    conn = dbi.connect()
    curs = dbi.dict_cursor(conn)
    curs.execute('''SELECT * from tag''')
    tags = curs.fetchall() 

    curs.execute('''select tag_id from followed_tags where uid = %s''',[uid])
    followed = [row['tag_id'] for row in curs.fetchall()]

    return render_template('followtags.html', page_title='Follow Tags', tags = tags, followed = followed)

@app.route('/profile/')
def profile(): 
    """Checks if user is logged in. Gets the logged in users account information and any post they have created. Displays them on profile page."""
    #checks if logged in
    if not session.get('logged_in'):
       flash("Please log in first")
       return redirect(url_for('index'))

    uid = session.get('uid')
    conn = dbi.connect()
    curs = dbi.dict_cursor(conn)
    
    #user info
    curs.execute('''select username, name, org_acct, email from user where uid = %s''', [uid])
    user = curs.fetchone()

    # user's posts
    post = query.get_user_posts(conn, uid)

    #get followed tags
    curs.execute('''select tag_name
            from tag
            inner join followed_tags on tag.tag_id = followed_tags.tag_id
            where uid = %s''', [uid])
    tags = curs.fetchall()

    return render_template('profile.html', page_title='Profile', user = user, post = post, tags = tags)

@app.route('/signup/', methods = ["POST"])
def signup():
    """Retrieves form form information where user created account. Ensures all values are correct, and that username is not already in db,
    if so returns to login page to try again. If all information is valid, inserts into db, creates session, and redirects to home page"""
    username = request.form.get("username").strip()
    password1 = request.form.get("password1")
    password2 = request.form.get("password2")
    name = request.form.get("name").strip()
    email = request.form.get("email").strip()
    if request.form.get('org'):
        org = 1
    else:
        org = 0

    if username == '':
        flash('username is required')
        print("redirecting 2 from signup")
        return redirect(url_for('login_page'))

    if password1 == '':
        flash('password is required')
        print("redirecting 3 from signup")
        return redirect(url_for('login_page'))

    if email == '' or ("@wellesley.edu" not in email):
        flash('student email is required')
        print("redirecting 4 from signup")
        return redirect(url_for('login_page'))

    if name == '':
        flash('name is required')
        print("redirecting 5 from signup")
        return redirect(url_for('login_page'))

    if password1 != password2:
        flash("passwords do not match")
        print("redirecting 6 from signup")
        return redirect(url_for("login_page"))
    
    hashed = pwd_context.hash(password1)
    print(hashed)

    with dbi.connect() as conn:
        with dbi.cursor(conn) as curs:

            try:
                curs.execute('''INSERT INTO user(uid, username, name, password, email, org_acct) VALUES(NULL, %s, %s, %s, %s, %s)''', [username, name, hashed, email, org])
                conn.commit()
                uid = curs.lastrowid
            except IntegrityError as err:
                flash('That username is taken: {}'.format(repr(err)))
                print("redirecting 7 from signup dbi")
                return redirect(url_for('login_page'))
            
            session['username'] = username
            session['uid'] = uid
            session['logged_in'] = True

            resp = make_response(redirect(url_for('index')))
            resp.set_cookie('logged_in', "True", expires = datetime.now()+timedelta(days=30))
            return resp

@app.route('/login/', methods = ["POST"])
def login():
    """Gets values from form and checks if user exists in the db, if information is not correct redirects to try again or sign up. 
    If information is correct, creates session."""
    username = request.form.get("username").strip()
    password = request.form.get("password")

    if not username or not password:
        flash('Username and password are required.')
        print("redirecting 8 from login")
        return redirect(url_for('login_page'))
    
    with dbi.connect() as conn:
        with dbi.cursor(conn) as curs:
            curs.execute('''SELECT uid, password FROM user WHERE username = %s''', [username])
            row = curs.fetchone()
                
            if row is None:
                flash('Login incorrect. Try again or sign up.')
                return redirect(url_for('index'))

            stored = row[1]
            okay, newhash = pwd_context.verify_and_update(password, stored)

            if okay:
                print("They matched!")
                flash("Successfuly logged in as " +username)
                session['username'] = username
                session['uid'] = row[0]
                session['logged_in'] = True
                print("session after: ", session)
                return redirect(url_for('index'))

                if newhash is not None:
                    curs.execute('''update user set password = %s where uid = %s''', [newhash, row['uid']])
                    conn.commit()
                resp = make_response(redirect(url_for('index')))
                resp.set_cookie('logged_in', "True", expires=datetime.now() + timedelta(days=30))
                return resp

            else:
                flash("Login incorrect. Try again or register")
                print("redirecting 9 from login")
                return redirect(url_for('login_page'))

@app.route('/login_page/')
def login_page():
    """Once user is logged in and has a session redirects them to home page """
    if session.get('logged_in'):
        return redirect(url_for('index'))

    return render_template('login.html', page_title='Welcome / Log In')

@app.route('/logout/')
def logout():
    """Clears session and logs user out"""
    session.clear()

    print("redirecting 10 from logout")
    resp = make_response(redirect(url_for('login_page')))
    resp.set_cookie('logged_in', '', expires=0)

    flash('Logged out successfully.')
    return resp

@app.route('/post/', methods = ['GET', 'POST'])
def create_post():
    '''uploads post information into db and processes files'''

    #checks if logged in
    if not session.get('logged_in'):
      flash("Please log in first")
      return redirect(url_for('index'))
    
    # retrieves new post information
    if request.method == 'POST': 
         title = request.form.get('title')
         description = request.form.get('description')
         tags = request.form.getlist('tag')
         new_tag = request.form.get('new_tag', '')
         exp_date = request.form.get('exp_date')
         public = request.form.get('visibility') == 'public'

         uid = session.get('uid')

         if uid is None:
             return redirect(url_for('login'))

        # get uploaded file
         f = request.files.get('file_name')

         if f is None or f.filename == '':
                flash('Please select a file.')
                return redirect(url_for('create_post'))

         original_name = secure_filename(f.filename)
         extension = original_name.rsplit('.', 1)[-1].lower()

         if '.' not in original_name or extension not in ALLOWED_EXTENSIONS:
                flash('Invalid file type.')
                return redirect(url_for('create_post'))

        # generate a unique file name 
         file_name = str(uuid.uuid4()) + "." + extension

        # save file
         pathname = os.path.join(app.config['UPLOADS'], file_name)
         f.save(pathname)
         os.chmod(pathname, 0o444)

        # make tag posts with existing or new tags
        # or no tags
         with dbi.connect() as conn:

            tag_ids = set()

            for tag in tags:
                if tag.strip():
                    tag_id = query.get_tag_id(conn, tag.strip())

                    if tag_id is None:
                        tag_id = query.create_tag(conn, tag.strip())

                    tag_ids.add(tag_id)

            for tag in new_tag.split(','):
                if tag.strip():
                    tag_id = query.create_tag(conn, tag.strip())
                    tag_ids.add(tag_id)

            post_id = query.create_post(conn, title, description, exp_date,
                                        public, file_name, uid)

            for tag_id in tag_ids:
                query.add_post_tag(conn, post_id, tag_id)

            conn.commit()

            flash('Post uploaded successfully.')
            return redirect(url_for('profile'))
         
    with dbi.connect() as conn:
        tags = query.get_tags(conn)

    return render_template('create_post.html', 
                           page_title = 'Create a Post',
                           tags=tags)
    
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    """Displays file"""
    return send_from_directory(
        app.config['UPLOADS'], filename
    )

@app.route('/edit/<int:post_id>', methods = ['GET', 'POST'])
def edit_post(post_id):
    """Checks if user is logged in, if not redirects. Allows user to edit their own post, and updates db."""
    if not session.get('logged_in'):
        flash('Please log in first.')
        return redirect(url_for('index'))

    uid = session.get('uid')

    with dbi.connect() as conn:
        with dbi.dict_cursor(conn) as curs:

            curs.execute('''select post_id, uid, title, description,
                            exp_date, public, file_name
                            from post 
                            where post_id = %s and uid = %s''',
                            [post_id, uid])

            post = curs.fetchone()

            if post is None:
                flash('Post not found.')
                return redirect(url_for('profile'))

            tags = query.get_tags(conn)
            post_tags = query.get_post_tags(conn, post_id)

            if request.method == 'POST':
                title = request.form.get('title')
                description = request.form.get('description')
                exp_date = request.form.get('exp_date')
                public = request.form.get('visibility') == 'public'
                tags = request.form.getlist('tag')

                tag_ids = set()

                # get ids of selected existing tags
                for tag in tags:
                    if tag.strip():
                        tag_id = query.get_tag_id(conn, tag.strip())

                        if tag_id is None:
                            tag_id = query.create_tag(conn, tag.strip())

                        tag_ids.add(tag_id)

                curs.execute('''update post
                set title = %s, description = %s, 
                exp_date = %s, public = %s
                where post_id = %s and uid = %s''', [title, description, exp_date,
                                                        public, post_id, uid]
                                                    )

                # remove previous tag associations in db
                query.remove_post_tags(conn, post_id)

                # insert updated tag associations in db
                for tag_id in tag_ids:
                    query.add_post_tag(conn, post_id, tag_id)

                conn.commit()

                flash('Post updated successfully!')
                return redirect(url_for('profile'))

    return render_template('edit_post.html', page_title='Edit Post', post=post, tags=tags, post_tags=post_tags)


@app.route('/delete/<int:post_id>', methods=['POST'])
def delete_post(post_id):
    """Checks that user is logged in, if not redirects. Allows user to delete their own post and removes it from db."""
    if not session.get('logged_in'):
            flash('Please log in first.')
            return redirect(url_for('index'))
    
    uid = session.get('uid')
    
    with dbi.connect() as conn:
        with dbi.dict_cursor(conn) as curs:

                # get filename before deleting post
                curs.execute('''select file_name from post
                    where post_id = %s and uid = %s''',
                    [post_id, uid])

                post = curs.fetchone()

                if post is None:
                    flash('Post not found.')
                    return redirect(url_for('profile'))

                # delete post from db
                curs.execute('''delete from post where
                post_id = %s and uid = %s''', 
                [post_id, uid])

                if curs.rowcount == 0:
                    flash('Post not found.')
                    return redirect(url_for('profile'))

                conn.commit()

                # delete image from uploads folder
                if post['file_name']:
                    pathname = os.path.join(app.config['UPLOADS'],
                                            post['file_name'])

                    try:
                        os.remove(pathname)
                    except OSError:
                        app.logger.warning('Could not delete uploaded file.')

                flash('Post deleted successfully')

                return redirect(url_for('profile'))


@app.route('/unsave/<int:post_id>', methods=['POST'])
def unsave_post(post_id):
    """Checks that user is logged in, if not redirects. Allows user to unsave saved post and removes from their saved table and page."""
    if not session.get('logged_in'):
            flash('Please log in first.')
            return redirect(url_for('index'))
    
    uid = session.get('uid')
    
    with dbi.connect() as conn:
        with dbi.dict_cursor(conn) as curs:
    
                curs.execute('''delete from saved where
                post_id = %s and uid = %s''', [post_id, uid])

                if curs.rowcount == 0:
                    flash('Post not found.')

                else:
                    conn.commit()
                    flash('Post unsaved successfully!')
    
        return redirect(url_for('saved_posts'))
    
@app.route('/saved/', methods = ['GET'])
def saved_posts():
    """Checks if user is logged in, if not redirects. Gets all post user has saved."""
    #checks if logged in
    if not session.get('logged_in'):
        flash("Please log in first")
        return redirect(url_for('index'))
    
    uid = session.get('uid')
    conn = dbi.connect()
    curs = dbi.dict_cursor(conn)
        
    #user info
    curs.execute('''select username, name, org_acct, email from user where uid = %s''', [uid])
    user = curs.fetchone()
    
    #posts
    curs.execute('''select post.post_id,
            post.title, post.uid, post.description,
            post.exp_date, post.file_name, user.username,
            group_concat(tag.tag_name separator ', ') as tags
            from post 
            inner join user on post.uid = user.uid
                inner join saved
                    on post.post_id = saved.post_id
                left join post_tag
                    on post.post_id = post_tag.post_id
                left join tag
                    on post_tag.tag_id = tag.tag_id
                where saved.uid = %s
                group by post.post_id
                ''', [uid])
    savedpost = curs.fetchall()
    
    return render_template('saved_posts.html', page_title='Saved Posts', user = user, savedpost = savedpost)

@app.route('/savepost/', methods = ['POST'])
def savepost():
    if not session.get('logged_in'):
        return jsonify({'error': 'Please log in first'}), 401
    
    uid = session.get('uid')
    data = request.get_json(silent=True) or {}
    postid = data.get('post_id') or request.form.get('post_id')
    if not postid:
        return jsonify({'error': 'Missing post_id'}), 400

    with dbi.connect() as conn:
        curs = dbi.dict_cursor(conn)
    #stops from user saving post twice, prob wont be needed in final version
        curs.execute('''
            SELECT post_id FROM post
            WHERE post_id = %s AND (exp_date IS NULL OR exp_date >= CURDATE())
            FOR UPDATE
        ''', [postid])
        if curs.fetchone() is None:
            return jsonify({'error': 'Post not found or expired'}), 404

        curs.execute('''SELECT 1 FROM saved WHERE uid = %s AND post_id = %s FOR UPDATE''', [uid, postid])
        already_saved = curs.fetchone() is not None
        if not already_saved:
            curs.execute('''INSERT IGNORE INTO saved(uid, post_id) VALUES (%s, %s)''', [uid, postid])

        curs.execute('''SELECT 1 FROM seen WHERE uid = %s AND post_id = %s FOR UPDATE''', [uid, postid])
        if curs.fetchone() is None:
            curs.execute('''INSERT IGNORE INTO seen(uid, post_id) VALUES (%s, %s)''', [uid, postid])

        conn.commit()

    return jsonify({
        'status': 'saved',
        'already_saved': already_saved,
        'post_id': postid
    })

@app.route('/rejected/', methods = ['POST'])
def rejected():
    if not session.get('logged_in'):
        return jsonify({'error': 'Please log in first'}), 401

    uid = session.get('uid')
    data = request.get_json(silent=True) or {}
    postid = data.get('post_id') or request.form.get('post_id')
    if not postid:
        return jsonify({'error': 'Missing post_id'}), 400
    
    with dbi.connect() as conn:
        curs = dbi.dict_cursor(conn)

        curs.execute('''SELECT 1 FROM seen WHERE uid = %s AND post_id = %s FOR UPDATE''', [uid, postid])
        already_seen = curs.fetchone() is not None
        if not already_seen:
            curs.execute('''INSERT IGNORE INTO seen(uid, post_id) VALUES (%s, %s)''', [uid, postid])

        conn.commit()

    return jsonify({
        'status': 'rejected',
        'already_seen': already_seen,
        'post_id': postid
    })

if __name__ == '__main__':
    import sys, os
    if len(sys.argv) > 1:
        # arg, if any, is the desired port number
        port = int(sys.argv[1])
        assert(port>1024)
    else:
        port = os.getuid()
    app.debug = True
    app.run('0.0.0.0',port)
