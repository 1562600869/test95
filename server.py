#!/usr/bin/env python3
import os
import json
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
from datetime import datetime
from xml.sax.saxutils import escape

from config import PER_PAGE, RSS_COUNT
from database import init_db, get_db, search_articles
from auth import login, logout, check_session

class BlogHandler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())

    def send_html(self, content, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(content.encode())

    def send_file(self, path, content_type):
        if not os.path.exists(path):
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.end_headers()
        with open(path, 'rb') as f:
            self.wfile.write(f.read())

    def get_cookie(self, name):
        cookies = self.headers.get('Cookie', '')
        for cookie in cookies.split(';'):
            cookie = cookie.strip()
            if cookie.startswith(name + '='):
                return cookie[len(name) + 1:]
        return None

    def is_authenticated(self):
        token = self.get_cookie('session')
        return check_session(token)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == '/':
            self.send_file('templates/index.html', 'text/html')
        elif path == '/admin':
            self.send_file('admin/index.html', 'text/html')
        elif path == '/admin/login':
            self.send_file('admin/login.html', 'text/html')
        elif path.startswith('/static/'):
            content_type = 'text/css' if path.endswith('.css') else 'application/javascript'
            self.send_file(path[1:], content_type)
        elif path == '/api/articles':
            self.get_articles(query)
        elif path == '/api/articles/all':
            self.get_all_articles()
        elif path.startswith('/api/article/'):
            self.get_article(path.split('/')[-1])
        elif path == '/api/tags':
            self.get_tags()
        elif path == '/feed.xml':
            self.get_rss()
        elif path == '/search':
            self.send_file('templates/search.html', 'text/html')
        elif path == '/api/search':
            self.do_search(query)
        elif path == '/api/comments/pending':
            self.get_pending_comments()
        elif path == '/api/auth/check':
            self.send_json({'authenticated': self.is_authenticated()})
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode()
        data = parse_qs(body)

        if path == '/api/auth/login':
            self.do_login(data)
        elif path == '/api/auth/logout':
            self.do_logout()
        elif path == '/api/article':
            self.create_article(data)
        elif path.startswith('/api/article/'):
            self.update_article(path.split('/')[-1], data)
        elif path == '/api/comment':
            self.create_comment(data)
        elif path.startswith('/api/comment/'):
            self.approve_comment(path.split('/')[-1])
        else:
            self.send_response(404)
            self.end_headers()

    def do_DELETE(self):
        if not self.is_authenticated():
            self.send_json({'error': 'Unauthorized'}, 401)
            return

        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith('/api/article/'):
            self.delete_article(path.split('/')[-1])
        elif path.startswith('/api/comment/'):
            self.delete_comment(path.split('/')[-1])
        else:
            self.send_response(404)
            self.end_headers()

    def do_login(self, data):
        username = data.get('username', [''])[0]
        password = data.get('password', [''])[0]
        token = login(username, password)
        if token:
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Set-Cookie', f'session={token}; Path=/; HttpOnly; Max-Age=1800')
            self.end_headers()
            self.wfile.write(json.dumps({'success': True}).encode())
        else:
            self.send_json({'error': 'Invalid credentials'}, 401)

    def do_logout(self):
        token = self.get_cookie('session')
        logout(token)
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Set-Cookie', 'session=; Path=/; HttpOnly; Max-Age=0')
        self.end_headers()
        self.wfile.write(json.dumps({'success': True}).encode())

    def get_articles(self, query):
        page = int(query.get('page', [1])[0])
        tag = query.get('tag', [None])[0]
        
        conn = get_db()
        c = conn.cursor()
        
        where_clause = "WHERE status = 'published'"
        params = []
        
        if tag:
            where_clause += " AND tags LIKE ?"
            params.append(f'%{tag}%')
        
        offset = (page - 1) * PER_PAGE
        c.execute(f'''
            SELECT * FROM articles {where_clause}
            ORDER BY created_at DESC LIMIT ? OFFSET ?
        ''', params + [PER_PAGE, offset])
        
        articles = [dict(row) for row in c.fetchall()]
        
        c.execute(f'SELECT COUNT(*) as count FROM articles {where_clause}', params)
        total = c.fetchone()['count']
        
        conn.close()
        
        self.send_json({
            'articles': articles,
            'total': total,
            'page': page,
            'pages': (total + PER_PAGE - 1) // PER_PAGE
        })

    def get_all_articles(self):
        if not self.is_authenticated():
            self.send_json({'error': 'Unauthorized'}, 401)
            return

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM articles ORDER BY created_at DESC')
        articles = [dict(row) for row in c.fetchall()]
        conn.close()
        self.send_json({'articles': articles})

    def get_article(self, article_id):
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM articles WHERE id = ?', (article_id,))
        article = c.fetchone()
        
        if not article:
            conn.close()
            self.send_json({'error': 'Not found'}, 404)
            return
        
        article = dict(article)
        
        c.execute('''
            SELECT * FROM comments WHERE article_id = ? AND status = 'approved'
            ORDER BY created_at ASC
        ''', (article_id,))
        comments = [dict(row) for row in c.fetchall()]
        
        conn.close()
        
        self.send_json({
            'article': article,
            'comments': comments
        })

    def get_tags(self):
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT tags FROM articles WHERE status = 'published'")
        all_tags = []
        for row in c.fetchall():
            tags = row['tags'].split(',')
            all_tags.extend([t.strip() for t in tags if t.strip()])
        
        tag_counts = {}
        for tag in all_tags:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
        
        conn.close()
        self.send_json({'tags': tag_counts})

    def get_rss(self):
        conn = get_db()
        c = conn.cursor()
        c.execute('''
            SELECT * FROM articles WHERE status = 'published'
            ORDER BY created_at DESC LIMIT ?
        ''', (RSS_COUNT,))
        articles = [dict(row) for row in c.fetchall()]
        conn.close()

        rss_items = []
        for article in articles:
            rss_items.append(f'''    <item>
      <title>{escape(article['title'])}</title>
      <description>{escape(article['content'][:200] + '...')}</description>
      <pubDate>{article['created_at']}</pubDate>
      <guid>https://blog.example.com/article/{article['id']}</guid>
    </item>''')

        rss = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>My Blog</title>
    <description>A personal blog</description>
    <link>https://blog.example.com/</link>
{chr(10).join(rss_items)}
  </channel>
</rss>'''

        self.send_response(200)
        self.send_header('Content-Type', 'application/rss+xml; charset=utf-8')
        self.end_headers()
        self.wfile.write(rss.encode())

    def do_search(self, query):
        q = query.get('q', [''])[0]
        if not q:
            self.send_json({'articles': []})
            return
        articles = search_articles(q)
        self.send_json({'articles': articles})

    def get_pending_comments(self):
        if not self.is_authenticated():
            self.send_json({'error': 'Unauthorized'}, 401)
            return

        conn = get_db()
        c = conn.cursor()
        c.execute('''
            SELECT c.*, a.title as article_title FROM comments c
            JOIN articles a ON c.article_id = a.id
            WHERE c.status = 'pending'
            ORDER BY c.created_at DESC
        ''')
        comments = [dict(row) for row in c.fetchall()]
        conn.close()
        self.send_json({'comments': comments})

    def create_article(self, data):
        if not self.is_authenticated():
            self.send_json({'error': 'Unauthorized'}, 401)
            return

        title = data.get('title', [''])[0]
        content = data.get('content', [''])[0]
        tags = data.get('tags', [''])[0]
        status = data.get('status', ['draft'])[0]

        now = datetime.now().isoformat()
        conn = get_db()
        c = conn.cursor()
        c.execute(
            'INSERT INTO articles (title, content, tags, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
            (title, content, tags, status, now, now)
        )
        article_id = c.lastrowid
        c.execute(
            'INSERT INTO articles_fts (rowid, title, content) VALUES (?, ?, ?)',
            (article_id, title, content)
        )
        conn.commit()
        conn.close()

        self.send_json({'success': True, 'id': article_id})

    def update_article(self, article_id, data):
        if not self.is_authenticated():
            self.send_json({'error': 'Unauthorized'}, 401)
            return

        title = data.get('title', [''])[0]
        content = data.get('content', [''])[0]
        tags = data.get('tags', [''])[0]
        status = data.get('status', ['draft'])[0]

        now = datetime.now().isoformat()
        conn = get_db()
        c = conn.cursor()
        c.execute(
            'UPDATE articles SET title = ?, content = ?, tags = ?, status = ?, updated_at = ? WHERE id = ?',
            (title, content, tags, status, now, article_id)
        )
        c.execute(
            'UPDATE articles_fts SET title = ?, content = ? WHERE rowid = ?',
            (title, content, article_id)
        )
        conn.commit()
        conn.close()

        self.send_json({'success': True})

    def delete_article(self, article_id):
        conn = get_db()
        c = conn.cursor()
        c.execute('DELETE FROM articles_fts WHERE rowid = ?', (article_id,))
        c.execute('DELETE FROM comments WHERE article_id = ?', (article_id,))
        c.execute('DELETE FROM articles WHERE id = ?', (article_id,))
        conn.commit()
        conn.close()
        self.send_json({'success': True})

    def create_comment(self, data):
        article_id = data.get('article_id', [''])[0]
        nickname = data.get('nickname', [''])[0]
        content = data.get('content', [''])[0]

        now = datetime.now().isoformat()
        conn = get_db()
        c = conn.cursor()
        c.execute(
            'INSERT INTO comments (article_id, nickname, content, status, created_at) VALUES (?, ?, ?, ?, ?)',
            (article_id, nickname, content, 'pending', now)
        )
        conn.commit()
        conn.close()

        self.send_json({'success': True})

    def approve_comment(self, comment_id):
        if not self.is_authenticated():
            self.send_json({'error': 'Unauthorized'}, 401)
            return

        conn = get_db()
        c = conn.cursor()
        c.execute(
            'UPDATE comments SET status = ? WHERE id = ?',
            ('approved', comment_id)
        )
        conn.commit()
        conn.close()

        self.send_json({'success': True})

    def delete_comment(self, comment_id):
        conn = get_db()
        c = conn.cursor()
        c.execute('DELETE FROM comments WHERE id = ?', (comment_id,))
        conn.commit()
        conn.close()
        self.send_json({'success': True})

if __name__ == '__main__':
    init_db()
    server = HTTPServer(('127.0.0.1', 8000), BlogHandler)
    print('Blog server running at http://127.0.0.1:8000')
    print('Admin username: admin')
    print('Admin password: admin123')
    server.serve_forever()
