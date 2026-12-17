# November 25, 2026 
#Polina P, Meleny S, Lula L
#

import os
# Flask root application to define flask instance and define routes
import uuid
# for generating unique file names so files with the same name are allowed

from flask import (Flask, render_template, make_response, url_for, request,
                   redirect, flash, session, send_from_directory, jsonify)
from werkzeug.utils import secure_filename

from passlib.context import CryptContext
from datetime import datetime, timedelta, date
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
    '''create main home feed that displays unseen posts
        depending on whether or not the user is logged in'''
    if session.get('logged_in'):
        uid = session.get('uid')
        conn = dbi.connect()
        curs = dbi.dict_cursor(conn)
        curs.execute('''
            SELECT p.post_id, p.title, p.description, p.exp_date, p.file_name, u.username,
            GROUP_CONCAT(DISTINCT t.tag_name) AS tags FROM post p
            JOIN user u ON p.uid = u.uid
            LEFT JOIN post_tag pt ON p.post_id = pt.post_id
            LEFT JOIN tag t ON pt.tag_id = t.tag_id
            WHERE (p.exp_date IS NULL OR p.exp_date >= CURDATE())
              AND NOT EXISTS (SELECT 1 FROM seen s WHERE p.post_id = s.post_id AND s.uid = %s )
            GROUP BY p.post_id, p.title, p.description, p.exp_date, p.file_name, u.username
            ORDER BY p.post_id DESC ''', [uid])
        post = curs.fetchall()
        curs.execute('''
            SELECT t.tag_id, t.tag_name FROM followed_tags ft
            JOIN tag t ON ft.tag_id = t.tag_id WHERE ft.uid = %s
            ORDER BY t.tag_name ASC
        ''', [uid])
        followedtags = curs.fetchall()

        feeds = {'Main': post}
        for tag in followedtags:
            curs.execute('''
                SELECT p.post_id, p.title, p.description, p.exp_date, p.file_name FROM post p
                JOIN post_tag pt ON p.post_id = pt.post_id 
                WHERE pt.tag_id = %s
                AND (p.exp_date IS NULL OR p.exp_date >= CURDATE())
                AND NOT EXISTS (
                    SELECT 1 FROM seen s WHERE p.post_id = s.post_id AND s.uid = %s)
                ORDER BY p.post_id DESC
            ''', [tag['tag_id'], uid])
            feeds[tag['tag_name']] = curs.fetchall()
        return render_template('main.html', page_title='Home', username=session.get('username'), post=post, followedtags=followedtags, feeds=feeds)
    else:
        conn = dbi.connect()
        curs = dbi.dict_cursor(conn)
        curs.execute('''
            SELECT p.post_id, p.title, p.description, p.exp_date, p.file_name, u.username,
            GROUP_CONCAT(DISTINCT t.tag_name) AS tags FROM post p
            JOIN user u ON p.uid = u.uid
            LEFT JOIN post_tag pt ON p.post_id = pt.post_id
            LEFT JOIN tag t ON pt.tag_id = t.tag_id
            WHERE p.public = 1
              AND (p.exp_date IS NULL OR p.exp_date >= CURDATE())
            GROUP BY p.post_id, p.title, p.description, p.exp_date, p.file_name, u.username
            ORDER BY p.post_id DESC
        ''')
        post = curs.fetchall()
        feeds = {'Main': post}
        return render_template('main.html', page_title='Home', username=None, post=post, followedtags=[], feeds=feeds)

@app.route('/search/')
def search_post():
    if not session.get('logged_in'):
        flash('Please log in first.')
        return redirect(url_for('login_page'))

    search_req = request.args.get('query', '').strip()

    with dbi.connect() as conn:
        posts = query.search_post(conn, search_req)

    return render_template('search.html', page_title = "Search Results", posts = posts, search_req = search_req)

@app.route('/save_search_post/', methods = ['POST'])
def save_search_post():
    """Allows user to save post on the search page"""
    uid = session.get('uid')
    post_id = request.form.get('post_id')

    with dbi.connect() as conn:
        query.save_post(conn, uid, post_id)
        conn.commit()

    flash('Post saved!')
    return redirect(request.referrer)

@app.route('/about/')
def about():
    """Displays about us page"""
    return render_template('about.html', page_title='About Us')

@app.route('/followtags/', methods = ['GET','POST'])
def followtags():
    """Displays follow tags page 
        with form to select/deselect tags to follow"""
    if not session.get('logged_in'):
        flash('Please log in first.')
        return redirect(url_for('login_page'))
    uid = session['uid']

    with dbi.connect() as conn:
        if request.method == 'POST':
            tag_ids = request.form.getlist('tag_id')

            # reset tag follows
            query.remove_followed_tags(conn,uid)

            # follow all selected tags
            for tag_id in tag_ids:
                query.add_followed_tag(conn, uid, tag_id) 

            conn.commit()
            flash('Tags followed')

        # return the tag information for the followed tags
        tags = query.get_tags(conn)
        followed = query.get_followed_tag_ids(conn, uid)

    return render_template('followtags.html', page_title='Follow Tags', 
                           tags = tags, followed = followed)

@app.route('/tag_info/<tag_name>', methods=['GET', 'POST'])
def tag_info(tag_name):
    """Checks if user is logged in &
        shows public & private posts with specific tag,
        only public if not logged in.
        Lets logged in users follow this tag.
        """
    following = False
    saved_ids = []
    
    with dbi.connect() as conn:
        if session.get('logged_in'):
            uid = session['uid']
            tag_id = query.get_tag_id(conn, tag_name)
            saved_ids = query.get_saved_post_ids(conn, uid)

            if request.method == 'POST':
                action = request.form.get('action')

                if action == 'follow':
                    query.add_followed_tag(conn, uid, tag_id)
                    conn.commit()
                    flash('Tag followed')

                elif action == 'unfollow':
                    query.remove_followed_tag(conn, uid, tag_id)
                    conn.commit()
                    flash('Tag unfollowed')

                elif action == 'save':
                    post_id = request.form.get('post_id', type=int)
                    if post_id is not None and query.get_valid_post(conn, post_id):
                        query.save_post(conn, uid, post_id)
                        conn.commit()
                        flash('Post saved!')

                elif action == 'unsave':
                    post_id = request.form.get('post_id', type=int)
                    if post_id is not None:
                        query.unsave_post(conn, post_id, uid)
                        conn.commit()
                        flash('Post unsaved!')
                    
                return redirect(url_for('tag_info', tag_name=tag_name))

            followed = query.get_followed_tag_ids(conn, uid)
            following = tag_id in followed

            posts = query.get_all_tag_posts(conn, tag_name)

        else:
            posts = query.get_public_tag_posts(conn, tag_name)

    return render_template('tag_info.html', 
                           page_title = tag_name,
                           tag_name=tag_name,
                           posts=posts,
                           following=following,
                           saved_ids = saved_ids)

@app.route('/profile/')
def profile(): 
    """Checks if user is logged in. 
        Gets the logged in users account information 
        and any post they have created. 
        Displays them on profile page."""
    if not session.get('logged_in'):
       flash("Please log in first.")
       return redirect(url_for('login_page'))

    uid = session.get('uid')

    with dbi.connect() as conn:
    
        # user info
        user = query.get_user_info(conn, uid)

        # get user's posts 
        post = query.get_user_posts(conn, uid)

        # get the tags the user follows
        tags = query.get_followed_tags(conn, uid)

    return render_template('profile.html', page_title='Profile', 
                           user = user, post = post, tags = tags)

@app.route('/editprofile/', methods = ['GET', 'POST'])
def editprofile():
    """Allows user to edit profile information"""
    if not session.get('logged_in'):
        flash('Please log in first.')
        return redirect(url_for('login_page'))

    uid = session.get('uid')

    with dbi.connect() as conn:
        # check if post exists, get post info
        profile = query.get_user_info(conn, uid)

        if profile is None:
            flash('Profile not found.')
            return redirect(url_for('profile'))

        if request.method == 'POST':
            # fetch updated information
            username = request.form.get('new-username')
            name = request.form.get('new-name')
            email = request.form.get('new-email')
            password1 = request.form.get('new-password1')
            password2 = request.form.get('new-password2')
            if request.form.get('new-org'):
                org_acct = 1
            else:
                org_acct = 0

            if not email.lower().endswith('@wellesley.edu'):
                flash('student email is required')
                return redirect(url_for('editprofile'))

            if password1 != password2:
                flash('Passwords do not match.')
                return redirect(url_for('editprofile'))

            hashed = pwd_context.hash(password1)
            
            # update profile info
            query.update_user_info(conn, username, name, email, hashed, org_acct, uid)

            conn.commit()

            session['username'] = username

            flash('Profile updated successfully!')
            return redirect(url_for('profile'))
        

    return render_template('editprofile.html', page_title='Edit Profile', profile = profile)

@app.route('/signup/', methods = ["POST"])
def signup():
    """Retrieves form form information where user created account. 
        Ensures all values are correct, 
        and that username is not already in db,
        if so returns to login page to try again. 
        If all information is valid:
        inserts into db, creates session, and redirects to home page"""
    username = request.form.get("username").strip()
    password1 = request.form.get("password1")
    password2 = request.form.get("password2")
    name = request.form.get("name").strip()
    email = request.form.get("email").strip()
    # establish whether or not it as an org account
    if request.form.get('org'):
        org = 1
    else:
        org = 0

    # make sure there is an input for username
    if username == '':
        flash('username is required')
        print("redirecting 2 from signup")
        return redirect(url_for('login_page'))
   
    # make sure there is an input for password
    if password1 == '':
        flash('password is required')
        print("redirecting 3 from signup")
        return redirect(url_for('login_page'))

    # make sure user is signing up with a proper wellesley email
    if not email.lower().endswith('@wellesley.edu'):
        flash('student email is required')
        print("redirecting 4 from signup")
        return redirect(url_for('login_page'))

    # make sure there is an input for name
    if name == '':
        flash('name is required')
        print("redirecting 5 from signup")
        return redirect(url_for('login_page'))

    # check if both passwords match
    if password1 != password2:
        flash("passwords do not match")
        print("redirecting 6 from signup")
        return redirect(url_for("login_page"))

    hashed = pwd_context.hash(password1)

    with dbi.connect() as conn:
        try:
            # create a user account
            uid = query.create_user(conn, username, name, 
                                    hashed, email, org)
            conn.commit()
    
        except IntegrityError as err:
            # rollback if username is taken
            conn.rollback()
            flash('That username is taken: {}'.format(repr(err)))
            print("redirecting 7 from signup dbi")
            return redirect(url_for('login_page'))
            
        session['username'] = username
        session['uid'] = uid
        session['logged_in'] = True
        return redirect(url_for('index'))

@app.route('/login/', methods = ["POST"])
def login():
    """Gets values from form and checks if user exists in the db, 
    if information is not correct redirects to try again or sign up. 
    If information is correct, creates session."""
    username = request.form.get("username", "").strip()
    password = request.form.get("password")

    if not username or not password:
        flash('Username and password are required.')
        print("redirecting 8 from login")
        return redirect(url_for('login_page'))
    
    with dbi.connect() as conn:
        row = query.get_login_info(conn, username)
                
        if row is None:
            flash('Login incorrect. Try again or sign up.')
            return redirect(url_for('login_page'))

        stored = row['password']
        okay, newhash = pwd_context.verify_and_update(password, stored)

        if okay:
            if newhash is not None:
                query.update_password(conn, row['uid'], newhash)
                conn.commit() 

            print("They matched!")
            flash("Successfuly logged in as " + username)
            session['username'] = username
            session['uid'] = row['uid']
            session['logged_in'] = True
            print("session after: ", session)
            return redirect(url_for('index'))

        else:
            flash("Login incorrect. Try again or register")
            print("redirecting 9 from login")
            return redirect(url_for('login_page'))

@app.route('/login_page/')
def login_page():
    """Once user is logged in and has a session 
        redirects them to home page """
    if session.get('logged_in'):
        return redirect(url_for('index'))

    return render_template('login.html', page_title='Welcome / Log In')

@app.route('/logout/')
def logout():
    """Clears session and logs user out"""
    session.clear()

    flash('Logged out successfully.')
    return redirect(url_for('login_page'))

@app.route('/post/', methods = ['GET', 'POST'])
def create_post():
    '''uploads post information into db and processes files'''

    #checks if logged in
    if not session.get('logged_in'):
      flash("Please log in first.")
      return redirect(url_for('login_page'))
    
    # retrieves new post information
    if request.method == 'POST': 
        title = request.form.get('title')
        description = request.form.get('description')
        tags = request.form.getlist('tag')
        exp_date = request.form.get('exp_date')
        public = request.form.get('visibility') == 'public'

        if not exp_date or exp_date < date.today().isoformat():
            flash('Expiration date must be today or later.')
            return redirect(url_for('create_post'))

        uid = session.get('uid')

        if uid is None:
            flash('Please log in first.')
            return redirect(url_for('login_page'))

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

        try:
            f.save(pathname)
            os.chmod(pathname, 0o444)

            # make tag posts with existing or new tags
            # or no tags
            with dbi.connect() as conn:

                tag_ids = set()

                for tag in tags:
                    tag = tag.strip().lower()

                    if tag:
                        tag_id = query.create_tag(conn, tag)
                        tag_ids.add (tag_id)

                # create post without tags
                post_id = query.create_post(conn, title, description, 
                                            exp_date, public, 
                                            file_name, uid)
                # add tags to post
                for tag_id in tag_ids:
                    query.add_post_tag(conn, post_id, tag_id)

                conn.commit()

        except Exception:
            #remove uploaded file if posting fails
            if os.path.exists(pathname):
                os.remove(pathname)

            raise

        flash('Post uploaded successfully.')
        return redirect(url_for('profile'))
         
    with dbi.connect() as conn:
        tags = query.get_tags(conn)

    return render_template('create_post.html', 
                           page_title = 'Create a Post',
                           tags=tags,
                           today=date.today().isoformat())

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    """Displays file"""
    uid = session.get('uid')

    with dbi.connect() as conn:
        # checks if user can access an image (public/private)
        allowed = query.can_access_image(conn, filename, uid)

    if not allowed:
        return 'Image not found', 404

    # return file
    return send_from_directory(
        app.config['UPLOADS'], filename
    )

@app.route('/edit/<int:post_id>', methods = ['GET', 'POST'])
def edit_post(post_id):
    """Checks if user is logged in, if not redirects. 
        Allows user to edit their own post, and updates db."""
    if not session.get('logged_in'):
        flash('Please log in first.')
        return redirect(url_for('login_page'))

    uid = session.get('uid')

    with dbi.connect() as conn:
        # check if post exists, get post info
        post = query.get_post(conn, post_id, uid)

        if post is None:
            flash('Post not found.')
            return redirect(url_for('profile'))

        # get tag info if post exists
        tags = query.get_tags(conn)
        post_tags = query.get_post_tags(conn, post_id)

        if request.method == 'POST':
            # fetch updated information
            title = request.form.get('title')
            description = request.form.get('description')
            exp_date = request.form.get('exp_date')
            public = request.form.get('visibility') == 'public'
            selected_tags = request.form.getlist('tag')

            # check if new date is valid
            if not exp_date or exp_date < date.today().isoformat():
                flash('Expiration date must be today or later.')
                return redirect(url_for('edit_post', post_id=post_id))

            tag_ids = set()

            # get ids of selected existing tags
            for tag in selected_tags:
                tag = tag.strip().lower()

                if tag:
                    tag_id = query.get_tag_id(conn, tag)

                    if tag_id is None:
                        tag_id = query.create_tag(conn, tag)

                    tag_ids.add(tag_id)

            # update post
            query.update_post(conn, title, description,
                              exp_date, public, post_id, uid)

            # remove previous tag associations in db
            query.remove_post_tags(conn, post_id)

            # insert updated tag associations in db
            for tag_id in tag_ids:
                query.add_post_tag(conn, post_id, tag_id)

            conn.commit()

            flash('Post updated successfully!')
            return redirect(url_for('profile'))

    return render_template('edit_post.html', page_title='Edit Post', 
                           post=post, tags=tags, post_tags=post_tags,
                           today=date.today().isoformat())


@app.route('/delete/<int:post_id>', methods=['POST'])
def delete_post(post_id):
    """Checks that user is logged in, if not redirects. 
        Allows user to delete their own post and removes it from db."""
    if not session.get('logged_in'):
            flash('Please log in first.')
            return redirect(url_for('login_page'))
    
    uid = session.get('uid')
    
    with dbi.connect() as conn:
        # get filename before deleting post
        post = query.get_filename(conn, post_id, uid)

        if post is None:
            flash('Post not found.')
            return redirect(url_for('profile'))

        # delete post from db
        deleted = query.delete_post(conn, post_id, uid)

        if deleted == 0:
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
    """Checks that user is logged in, if not redirects. 
        Allows user to unsave saved post 
        and removes from their saved table and page."""
    if not session.get('logged_in'):
            flash('Please log in first.')
            return redirect(url_for('login_page'))
    
    uid = session.get('uid')

    # unsave post if exists and is saved
    with dbi.connect() as conn:
        deleted = query.unsave_post(conn, post_id, uid)
        
        if deleted == 0:
            flash('Post not found.')

        else:
            conn.commit()
            flash('Post unsaved successfully!')
    
        return redirect(url_for('saved_posts'))
    
@app.route('/saved/', methods = ['GET'])
def saved_posts():
    """Checks if user is logged in, if not redirects. 
        Gets all post user has saved."""
    #checks if logged in
    if not session.get('logged_in'):
        flash("Please log in first.")
        return redirect(url_for('login_page'))
    
    uid = session.get('uid')

    with dbi.connect() as conn:
        
        #get user info
        user = query.get_user_info(conn, uid)
    
        #get saved posts
        savedpost = query.get_saved_posts(conn, uid)
    
    return render_template('saved_posts.html', page_title='Saved Posts', 
                           user = user, savedpost = savedpost)

@app.route('/savepost/', methods = ['POST'])
def savepost():
    '''saves a post and marks as seen'''
    if not session.get('logged_in'):
        return jsonify({'error': 'Please log in first'}), 401
    
    uid = session.get('uid')
    data = request.get_json(silent=True) or {}
    postid = data.get('post_id') or request.form.get('post_id')

    if not postid:
        return jsonify({'error': 'Missing post_id'}), 400

    with dbi.connect() as conn:
        #check if post exists and hasn't expired
        post = query.get_valid_post(conn, postid)

        if post is None:
            return jsonify({'error': 'Post not found or expired'}), 404

        #save post and marked seen
        already_saved = query.save_post(conn, uid, postid)
        query.mark_seen(conn, uid, postid)

        conn.commit()

    return jsonify({
        'status': 'saved',
        'already_saved': already_saved,
        'post_id': postid
    })

@app.route('/rejected/', methods = ['POST'])
def rejected():
    '''marks a post as seen without saving'''
    if not session.get('logged_in'):
        return jsonify({'error': 'Please log in first'}), 401

    uid = session.get('uid')
    data = request.get_json(silent=True) or {}
    postid = data.get('post_id') or request.form.get('post_id')

    if not postid:
        return jsonify({'error': 'Missing post_id'}), 400
    
    with dbi.connect() as conn:
        #check if user can access the post
        post = query.get_valid_post(conn, postid)

        if post is None:
            return jsonify({'error': 'Post not found or expired'}), 404

        already_seen = query.mark_seen(conn, uid, postid)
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
