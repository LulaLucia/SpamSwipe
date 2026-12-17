# November 25, 2026 
#Polina P, Meleny S, Lula L
# Modulation for SpamSwipe

import cs304dbi as dbi
from flask import (Flask, render_template, make_response, url_for, request,
                   redirect, flash, session, send_from_directory, jsonify)
from werkzeug.utils import secure_filename


# ==============================================================================
# account/profile helper functions
# ==============================================================================
def create_user(conn, username, name, hashed, email, org):
    '''insert a new user's account information into db'''
    with dbi.cursor(conn) as curs:
        curs.execute('''insert into user
            (uid, username, name, password, email, org_acct)
            values (NULL, %s, %s, %s, %s, %s)''',
            [username, name, hashed, email, org])
        return curs.lastrowid

def get_login_info(conn, username):
    '''gets uid, password for a user from db'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select uid, password
            from user
            where username = %s''', [username])
        return curs.fetchone()

def update_password(conn, uid, newhash):
    '''updates a user's password'''
    with dbi.cursor(conn) as curs:
        curs.execute('''update user
            set password = %s
            where uid = %s''', [newhash, uid])

def get_user_info(conn, uid):
    '''selects a user's information from the db'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select username, name, org_acct, 
            email from user where uid = %s''', [uid])
        user = curs.fetchone()
    return user

def update_user_info(conn, username, name, email, password, org_acct, uid):
    '''update user profile information in db'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''update user
                    set username = %s, name = %s, 
                    email = %s, password = %s, org_acct = %s
                    where uid = %s''', [username, 
                                        name, 
                                        email,
                                        password, 
                                        org_acct, 
                                        uid]
                                        )


# ==============================================================================
# post helper functions
# ==============================================================================
def create_post(conn, title, description, exp_date, public, file_name, uid): 
    '''insert new post information into database '''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''INSERT INTO post
        (title, description, exp_date, public, file_name, uid)
        VALUES (%s, %s, %s, %s, %s, %s)''',
                     [title, description, exp_date, public, file_name, uid]) 
        post_id = curs.lastrowid
    return post_id

def get_post(conn, post_id, uid):
    '''get a user's specific post'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post_id, uid, title, description,
                            exp_date, public, file_name
                            from post 
                            where post_id = %s and uid = %s''',
                            [post_id, uid])
        return curs.fetchone()

def get_posts(conn):
    '''selects all posts & info from db'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
            post.description, post.exp_date, post.public,
            post.file_name, post.uid,
            group_concat(tag.tag_name separator ',') as tags
            from post 
            left join post_tag using (post_id)
            left join tag using (tag_id)
            group by post.post_id''')
        return curs.fetchall()

def get_user_posts(conn, uid):
    '''get all of a user's posts and their information'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
            post.description, post.exp_date, post.public,
            post.file_name, post.uid,
            group_concat(tag.tag_name separator ', ') as tags
            from post
            left join post_tag using (post_id)
            left join tag using (tag_id)
            where post.uid = %s
            group by post.post_id
            order by post.exp_date asc''', [uid])
        return curs.fetchall()

def get_feed_posts(conn,uid):
    '''get unseen, unexpired, private and/or public posts for main feed'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute(''' select post.post_id,
            post.title, post.uid, post.description, 
            user.username, user.org_acct,
            post.exp_date, post.file_name,
            group_concat(tag.tag_name separator ', ') as tags 
            from post
            inner join user on post.uid = user.uid
            left join post_tag using (post_id)
            left join tag using (tag_id)
            where (post.exp_date IS NULL
            OR post.exp_date >= CURDATE())
            and not exists (select 1 from seen
                where post.post_id = seen.post_id
                and seen.uid = %s)
            group by post.post_id
            order by post.post_id desc''', [uid])
        return curs.fetchall()

def update_post(conn, title, description, exp_date, public, post_id, uid):
     '''update post information in db (all except file)'''
     with dbi.dict_cursor(conn) as curs:
        curs.execute('''update post
                    set title = %s, description = %s, 
                    exp_date = %s, public = %s
                    where post_id = %s and uid = %s''', [title, 
                                                         description, 
                                                         exp_date,
                                                         public, 
                                                         post_id, 
                                                         uid]
                                                        )

def delete_post(conn, post_id, uid):
    '''deletes a post from the db, returns rowcount'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''delete from post where
            post_id = %s and uid = %s''', 
            [post_id, uid])
    return curs.rowcount

def get_valid_post(conn, post_id):
    '''checks whether post exists and hasn't expired'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post_id from post
            where post_id = %s
            and (exp_date is null or exp_date >= curdate())
            for update''', [post_id])
        return curs.fetchone()

def get_public_posts(conn):
    """Retrieves public, unexpired posts for logged-out users."""
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
            post.description, post.exp_date, post.file_name,
            user.username, user.org_acct,
            group_concat(tag.tag_name separator ', ') as tags
            from post
            join user on post.uid = user.uid
            left join post_tag using (post_id)
            left join tag using (tag_id)
            where post.public = 1
            and (post.exp_date is null or exp_date >= curdate())
            group by post.post_id
            order by post.post_id desc''')
        return curs.fetchall()

def search_post(conn, search_req):
    """search through post using query"""
    search = f'%{search_req}%'

    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select p.post_id, p.title, p.description, p.exp_date,
        p.file_name, u.username, u.org_acct,
        group_concat(distinct t.tag_name separator ', ') as tags
        from post p
        inner join user u on p.uid = u.uid
        left join post_tag pt on p.post_id = pt.post_id
        left join tag t on pt.tag_id = t.tag_id
        where
            p.title like %s
            or p.description like %s
            or u.username like %s
            or t.tag_name like %s
        group by p.post_id
        order by p.exp_date asc''', [search, search, search, search])
        return curs.fetchall()

def get_public_tag_posts(conn, tag_name):
    '''gets private & public posts with this tag using tag_id'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
            post.description, post.exp_date, post.file_name,
            user.username, user.org_acct,
            group_concat(tag.tag_name separator ', ') as tags
            from post
            join user on post.uid = user.uid
            left join post_tag using (post_id)
            left join tag using (tag_id)
            where post.public = 1
            and (post.exp_date is null or exp_date >= curdate())
            and post.post_id in (
                select post_tag.post_id
                from post_tag
                join tag using (tag_id)
                where tag.tag_name = %s
            )
            group by post.post_id
            order by exp_date asc''', [tag_name])
        return curs.fetchall()

def get_all_tag_posts(conn, tag_name):
    '''gets private & public posts with this tag using tag_id'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
                    post.description, post.exp_date, post.file_name,
                    user.username, user.org_acct,
                    group_concat(tag.tag_name separator ', ') as tags
                    from post
                    join user on post.uid = user.uid
                    left join post_tag using (post_id)
                    left join tag using (tag_id)
                    where (post.exp_date is null or exp_date >= curdate())
                    and post.post_id in (
                        select post_tag.post_id
                        from post_tag
                        join tag using (tag_id)
                        where tag.tag_name = %s
                    )
                    group by post.post_id
                    order by post.exp_date asc''', [tag_name])
        return curs.fetchall()


# ==============================================================================
# tag helper functions
# ==============================================================================
def create_tag(conn, new_tag):
    '''creates a new tag, update existing if it's already in the db
        returns new tag's row id'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''INSERT INTO tag (tag_name)
        values (%s)
        on duplicate key update
        tag_id = last_insert_id(tag_id)''', [new_tag]) 
        return curs.lastrowid

def add_post_tag(conn, post_id, tag_id):
    '''add a tag to a post'''
    with dbi.cursor(conn) as curs:
        curs.execute('''insert into post_tag (post_id, tag_id)
            values (%s, %s)''', [post_id, tag_id])

def get_tag_id(conn, tag_name):
    '''return tag_id for a tag with tag_name'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag_id from tag
            where tag_name = %s''', [tag_name])
        tag = curs.fetchone()

        if tag:
            return tag['tag_id']

        return None

def get_tags(conn):
    '''get all tags'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag_id, tag_name
            from tag
            order by tag_name''')
        return curs.fetchall()

def get_post_tags(conn, post_id):
    '''get the tags from a specific post'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag.tag_id,tag.tag_name
            from tag
            join post_tag using (tag_id)
            where post_id = %s''', [post_id])
        return curs.fetchall()

def remove_post_tags(conn, post_id):
    '''remove tags from a post'''
    with dbi.cursor(conn) as curs:
        curs.execute('''delete from post_tag
        where post_id = %s''', [post_id])

def get_followed_tags(conn, uid):
    '''get all the tags a user follows'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute(''' select tag.tag_id, tag.tag_name 
            from tag
            inner join followed_tags using (tag_id)
            where followed_tags.uid = %s
            order by tag.tag_name asc''', [uid])
        return curs.fetchall()

def remove_followed_tags(conn, uid):
        '''remove a followed tag'''
        with dbi.cursor(conn) as curs:
            curs.execute('''delete from followed_tags where uid = %s''',[uid])

def remove_followed_tag(conn, uid, tag_id):
    '''remove one followed tag - for tag_info pages'''
    with dbi.cursor(conn) as curs:
        curs.execute('''delete from followed_tags
            where uid = %s and tag_id = %s''',
            [uid, tag_id])

def add_followed_tag(conn, uid, tag_id):
    '''follow a new tag'''
    with dbi.cursor(conn) as curs:
        curs.execute('''insert ignore into followed_tags
            (uid, tag_id)
            values (%s, %s)''', [uid, tag_id])

def get_followed_tag_ids(conn, uid):
    '''get the ids of the tags a user follows'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag_id
            from followed_tags
            where uid = %s''', [uid])
        return [row['tag_id'] for row in curs.fetchall()]


# ==============================================================================
# saving, unsaving, and seen/useen helper functions
# ==============================================================================
def unsave_post(conn, post_id, uid):
    '''remove a user's specific saved post'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''delete from saved where
                    post_id = %s and uid = %s''', [post_id, uid])
        return curs.rowcount

def get_saved_posts(conn, uid):
    '''get all of a user's saved posts with post information'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id,
                post.title, post.uid, post.description,
                post.exp_date, post.file_name,
                user.username, user.org_acct,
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
                    order by post.exp_date asc
                    ''', [uid])
        return curs.fetchall()

def get_saved_post_ids(conn, uid):
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post_id
            from saved
            where uid = %s''', [uid])
        return [row['post_id'] for row in curs.fetchall()]

def save_post(conn, uid, post_id):
    '''saves a post if not already saved'''
    with dbi.cursor(conn) as curs:
        curs.execute('''select 1 from saved
            where uid = %s and post_id = %s
            for update''', [uid, post_id])

        already_saved = curs.fetchone() is not None

        if not already_saved:
            curs.execute('''insert ignore into saved(uid, post_id)
                values (%s, %s)''', [uid, post_id])

        return already_saved

def mark_seen(conn, uid, post_id):
    '''marks seen posts as seen'''
    with dbi.cursor(conn) as curs:
        curs.execute('''select 1 from seen
            where uid = %s and post_id = %s
            for update''', [uid, post_id])

        already_seen = curs.fetchone() is not None

        if not already_seen:
            curs.execute('''insert ignore into seen(uid, post_id)
            values (%s, %s)''', [uid, post_id])

        return already_seen
    
# file helper functions
def get_filename(conn, post_id, uid):
    '''gets filename of a user's post'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select file_name from post
                            where post_id = %s and uid = %s''',
                            [post_id, uid])
        return curs.fetchone()

def can_access_image(conn, filename, uid):
    '''checks if a user can access a specific image file'''
    with dbi.cursor(conn) as curs:
        curs.execute('''select post_id from post
            where file_name = %s
            and (public = 1 or %s is not null)''',
            [filename, uid])
        return curs.fetchone() is not None

def get_unseen_posts(conn, uid):
    '''gets posts a user has not yet seen'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''
            SELECT p.post_id, p.title, p.description, p.exp_date, p.file_name, u.username,
            GROUP_CONCAT(DISTINCT t.tag_name) AS tags FROM post p
            JOIN user u ON p.uid = u.uid
            LEFT JOIN post_tag pt ON p.post_id = pt.post_id
            LEFT JOIN tag t ON pt.tag_id = t.tag_id
            WHERE (p.exp_date IS NULL OR p.exp_date >= CURDATE())
            AND NOT EXISTS (
                SELECT 1 FROM seen s WHERE p.post_id = s.post_id AND s.uid = %s
            )
            GROUP BY p.post_id, p.title, p.description, p.exp_date, p.file_name, u.username
            ORDER BY p.post_id DESC
        ''', [uid])
        return curs.fetchall()

def get_unseen_tag_posts(conn, tag_id, uid):
    '''get unseen and unexpired posts for a specific tag'''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''
            SELECT p.post_id, p.title, p.description, p.exp_date, p.file_name FROM post p
            JOIN post_tag pt ON p.post_id = pt.post_id
            WHERE pt.tag_id = %s
            AND (p.exp_date IS NULL OR p.exp_date >= CURDATE())
            AND NOT EXISTS (
                SELECT 1 FROM seen s WHERE p.post_id = s.post_id AND s.uid = %s)
            ORDER BY p.post_id DESC
        ''', [tag_id, uid])
        return curs.fetchall()













