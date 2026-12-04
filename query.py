# November 25, 2026 
#Polina P, Meleny S, Lula L
# Modulation for SpamSwipe

import cs304dbi as dbi
from flask import (Flask, render_template, make_response, url_for, request,
                   redirect, flash, session, send_from_directory, jsonify)
from werkzeug.utils import secure_filename

# post helper functions
def create_post(conn, title, description, exp_date, public, file_name, uid): 
    ''' insert new post information into database '''
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''INSERT INTO post
        (title, description, exp_date, public, file_name, uid)
        VALUES (%s, %s, %s, %s, %s, %s)''',
                     [title, description, exp_date, public, file_name, uid]) 
        post_id = curs.lastrowid
    return post_id

def get_posts(conn):
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
         post.description, post.exp_date, post.public,
          post.file_name, post.uid,
           group_concat(tag.tag_name separator ',') as tags
            from post left join post_tag using (post_id)
             left join tag using (tag_id)
              group by post.post_id;''')
        return curs.fetchall()

def get_user_posts(conn, uid):
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select post.post_id, post.title,
            post.description, post.exp_date, post.public,
            post.file_name, post.uid,
            group_concat(tag.tag_name separator ', ') as tags
            from post
            left join post_tag using (post_id)
            left join tag using (tag_id)
            where post.uid = %s
            group by post.post_id''', [uid])
        return curs.fetchall()

def get_feed_posts(conn,uid):
    with dbi.dict_cursor(conn) as curs:
        curs.execute(''' select post.post_id,
            post.title, post.description,
            post.exp_date, post.file_name,
            group_concat(tag.tag_name separator ', ') as tags
            from post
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

# tag helper functions
def create_tag(conn, new_tag):
    with dbi.dict_cursor(conn) as curs:
        # create a new tag, update existing if it already does

        curs.execute('''INSERT INTO tag (tag_name)
        values (%s)
        on duplicate key update
        tag_id = last_insert_id(tag_id)''', [new_tag]) 
        return curs.lastrowid

def add_post_tag(conn, post_id, tag_id):
    with dbi.cursor(conn) as curs:
        curs.execute('''insert into post_tag (post_id, tag_id)
            values (%s, %s)''', [post_id, tag_id])

def get_tag_id(conn, tag_name):
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag_id from tag
            where tag_name = %s''', [tag_name])
        tag = curs.fetchone()

        if tag:
            return tag['tag_id']

        return None

def get_tags(conn):
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag_id, tag_name
            from tag
            order by tag_name''')
        return curs.fetchall()

def get_post_tags(conn, post_id):
    with dbi.dict_cursor(conn) as curs:
        curs.execute('''select tag.tag_id,tag.tag_name
            from tag
            join post_tag using (tag_id)
            where post_id = %s''', [post_id])
        return curs.fetchall()

def remove_post_tags(conn, post_id):
    with dbi.cursor(conn) as curs:
        curs.execute('''delete from post_tag
        where post_id = %s''', [post_id])

def get_followed_tags(conn, uid):
    with dbi.dict_cursor(conn) as curs:
        curs.execute(''' select tag_name 
            from tag
            inner join followed_tags using (tag_id)
            where followed_tags.uid = %s''', [uid])

        
        return curs.fetchall()










