import sqlite3
import os
from datetime import datetime

DB_PATH = 'blog.db'

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    if os.path.exists(DB_PATH):
        return
    
    conn = get_db()
    c = conn.cursor()
    
    c.execute('''
        CREATE TABLE articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            tags TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL
        )
    ''')
    
    c.execute('''
        CREATE VIRTUAL TABLE articles_fts USING fts5(title, content, content_rowid)
    ''')
    
    c.execute('''
        CREATE TABLE comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL,
            nickname TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TIMESTAMP NOT NULL,
            FOREIGN KEY (article_id) REFERENCES articles (id)
        )
    ''')
    
    c.execute('''
        CREATE INDEX idx_articles_status ON articles(status)
    ''')
    c.execute('''
        CREATE INDEX idx_articles_created ON articles(created_at DESC)
    ''')
    c.execute('''
        CREATE INDEX idx_comments_status ON comments(status)
    ''')
    
    sample_article = {
        'title': '欢迎来到我的博客',
        'content': '''# 欢迎来到我的博客

这是第一篇示例文章。

## 功能特点

- **Markdown 支持** - 使用简单的 Markdown 语法
- **代码高亮** - 支持代码块
- **标签分类** - 可以给文章打标签

```python
print("Hello, World!")
```

希望你喜欢这个博客系统！''',
        'tags': '博客,介绍',
        'status': 'published'
    }
    
    now = datetime.now().isoformat()
    c.execute(
        'INSERT INTO articles (title, content, tags, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
        (sample_article['title'], sample_article['content'], sample_article['tags'], sample_article['status'], now, now)
    )
    
    article_id = c.lastrowid
    c.execute(
        'INSERT INTO articles_fts (rowid, title, content) VALUES (?, ?, ?)',
        (article_id, sample_article['title'], sample_article['content'])
    )
    
    conn.commit()
    conn.close()

def search_articles(query):
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        SELECT a.* FROM articles a
        JOIN articles_fts fts ON a.id = fts.rowid
        WHERE articles_fts MATCH ? AND a.status = 'published'
        ORDER BY rank
    ''', (query,))
    articles = [dict(row) for row in c.fetchall()]
    conn.close()
    return articles
