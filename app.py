import os
import sqlite3
import uuid
from datetime import datetime
from flask import Flask, request, redirect, url_for, render_template_string, session

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SITE_TITLE = "风会带走心事，也会带来别人的故事"
CATEGORIES = ["开心", "焦虑", "悲伤", "迷茫", "其他"]

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

DB = os.path.join(BASE_DIR, "app.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "wbyksa")
INVITE_CODE = os.getenv("INVITE_CODE", "1224")


@app.errorhandler(413)
def too_large(e):
    return "图片太大了（最大 20MB），请换一张小一点的图或压缩后再传。<br><a href='/new'>返回重新发布</a>", 413


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS posts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nickname TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        approved INTEGER NOT NULL DEFAULT 1,
        image TEXT,
        category TEXT NOT NULL DEFAULT '其他'
    );
    CREATE TABLE IF NOT EXISTS comments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        nickname TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        approved INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY(post_id) REFERENCES posts(id)
    );
    CREATE TABLE IF NOT EXISTS resonances(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        user_token TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(post_id, user_token),
        FOREIGN KEY(post_id) REFERENCES posts(id)
    );
    """)
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(posts)").fetchall()]
    if "image" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN image TEXT")
    if "category" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN category TEXT NOT NULL DEFAULT '其他'")
    conn.commit()
    conn.close()


def get_user_token():
    token = session.get("user_token")
    if not token:
        token = uuid.uuid4().hex
        session["user_token"] = token
    return token


def resonance_count(conn, post_id):
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM resonances WHERE post_id=?",
        (post_id,)
    ).fetchone()
    return row["c"] if row else 0


def has_resonated(conn, post_id, token):
    row = conn.execute(
        "SELECT 1 FROM resonances WHERE post_id=? AND user_token=?",
        (post_id, token)
    ).fetchone()
    return row is not None


BASE_CSS = """
<style>
body{font-family:system-ui,-apple-system,"Microsoft YaHei",sans-serif;max-width:760px;margin:30px auto;padding:0 16px 60px;line-height:1.65;background:#f5f6f8;color:#1f2328}
.card{background:white;border:1px solid #e3e5e8;border-radius:12px;padding:16px;margin:14px 0;box-shadow:0 1px 2px rgba(0,0,0,.03)}
.meta{color:#8a8f98;font-size:13px;margin-bottom:6px}
textarea,input,select{width:100%;box-sizing:border-box;padding:10px;margin:6px 0 12px;border:1px solid #d0d4da;border-radius:8px;font:inherit;background:#fff}
button{background:#2563eb;color:white;border:0;border-radius:8px;padding:10px 16px;cursor:pointer;font:inherit}
button:hover{background:#1d4ed8}
a{color:#2563eb;text-decoration:none}
.content{white-space:pre-wrap;word-break:break-word}
.small{font-size:13px;color:#8a8f98}
img.post-img{max-height:200px;max-width:100%;width:auto;height:auto;object-fit:cover;border-radius:8px;margin-top:8px;display:block;cursor:zoom-in;border:1px solid #eee}
.lightbox{display:none;position:fixed;inset:0;background:rgba(0,0,0,.82);z-index:9999;align-items:center;justify-content:center;padding:20px;cursor:zoom-out}
.lightbox.open{display:flex}
.lightbox img{max-width:95vw;max-height:92vh;border-radius:8px;box-shadow:0 8px 30px rgba(0,0,0,.45);object-fit:contain}
.nav-cats{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 18px}
.nav-cats a{display:inline-block;padding:6px 12px;border-radius:999px;background:#fff;border:1px solid #e3e5e8;font-size:14px;color:#374151}
.nav-cats a.active{background:#2563eb;border-color:#2563eb;color:#fff}
.tag{display:inline-block;font-size:12px;padding:2px 8px;border-radius:999px;margin-left:6px}
.card.cat-开心{border-left:6px solid #fbbf24;background:#fffbeb}
.card.cat-焦虑{border-left:6px solid #a78bfa;background:#f5f3ff}
.card.cat-悲伤{border-left:6px solid #60a5fa;background:#eff6ff}
.card.cat-迷茫{border-left:6px solid #34d399;background:#ecfdf5}
.card.cat-其他{border-left:6px solid #9ca3af;background:#f9fafb}
.tag.tag-开心{background:#fef3c7;color:#92400e}
.tag.tag-焦虑{background:#ede9fe;color:#5b21b6}
.tag.tag-悲伤{background:#dbeafe;color:#1e40af}
.tag.tag-迷茫{background:#d1fae5;color:#065f46}
.tag.tag-其他{background:#f3f4f6;color:#374151}
.resonate-row{margin-top:10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.resonate-btn{display:inline-block;padding:5px 12px;border-radius:999px;border:1px solid #fda4af;background:#fff1f2;color:#be123c;font-size:13px;cursor:pointer;font:inherit}
.resonate-btn:hover{background:#ffe4e6}
.resonate-btn.on{background:#e11d48;border-color:#e11d48;color:#fff}
.resonate-count{font-size:13px;color:#9f1239}
</style>
"""

LIGHTBOX = """
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')">
  <img id="lightboxImg" src="" alt="放大查看">
</div>
<script>
document.addEventListener('click', function (e) {
  if (e.target && e.target.classList && e.target.classList.contains('post-img')) {
    var box = document.getElementById('lightbox');
    var img = document.getElementById('lightboxImg');
    if (box && img) {
      img.src = e.target.src;
      box.classList.add('open');
    }
  }
});
document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape') {
    var box = document.getElementById('lightbox');
    if (box) box.classList.remove('open');
  }
});
</script>
"""


HOME = BASE_CSS + """
<h1>""" + SITE_TITLE + """</h1>
<p class="meta">匿名分享一段经历，其他人可以评论。请勿填写真实姓名、手机号、班级等隐私信息。</p>
<p><a href="/new">+ 分享经历</a> ｜ <a href="/admin">管理员</a></p>
<div class="nav-cats">
  <a href="/" class="{% if not current_cat %}active{% endif %}">全部</a>
  {% for c in categories %}
    <a href="/?cat={{ c }}" class="{% if current_cat == c %}active{% endif %}">{{ c }}</a>
  {% endfor %}
</div>
{% for p in posts %}
  <div class="card cat-{{ p['category'] }}">
    <div class="meta">{{ p['nickname'] }} · {{ p['created_at'] }} <span class="tag tag-{{ p['category'] }}">{{ p['category'] }}</span></div>
    <div class="content">{{ p['content'] }}</div>
    {% if p['image'] %}
      <img class="post-img" src="{{ url_for('static', filename='uploads/' + p['image']) }}">
    {% endif %}
    <div class="resonate-row">
      <form method="post" action="/resonate/{{ p['id'] }}" style="display:inline;margin:0">
        <input type="hidden" name="next" value="{{ request.full_path }}">
        <button type="submit" class="resonate-btn {% if p['resonated'] %}on{% endif %}">
          {% if p['resonated'] %}已共鸣{% else %}共鸣{% endif %}
        </button>
      </form>
      <span class="resonate-count">{{ p['res_count'] }} 人有共鸣</span>
      <a href="/post/{{ p['id'] }}">查看评论</a>
    </div>
  </div>
{% else %}
  <p>这个分类下还没有帖子，来发第一条。</p>
{% endfor %}
""" + LIGHTBOX


NEW = BASE_CSS + """
<h1>分享经历</h1>
<form method="post" enctype="multipart/form-data">
  <label>邀请码</label>
  <input name="code" required placeholder="展示日期">
  <label>匿名昵称</label>
  <input name="nickname" maxlength="20" placeholder="默认匿名">
  <label>选个分类</label>
  <select name="category">
    {% for c in categories %}
      <option value="{{ c }}">{{ c }}</option>
    {% endfor %}
  </select>
  <label>经历内容</label>
  <textarea name="content" rows="7" maxlength="2000"></textarea>
  <label>配图（可选，≤20MB，png/jpg/gif/webp，点图片可放大）</label>
  <input type="file" name="image" accept="image/*">
  <button type="submit">发布</button>
</form>
<p><a href="/">返回首页</a></p>
"""


POST = BASE_CSS + """
<h1>经历详情</h1>
<div class="card cat-{{ post['category'] }}">
  <div class="meta">{{ post['nickname'] }} · {{ post['created_at'] }} <span class="tag tag-{{ post['category'] }}">{{ post['category'] }}</span></div>
  <div class="content">{{ post['content'] }}</div>
  {% if post['image'] %}
    <img class="post-img" src="{{ url_for('static', filename='uploads/' + post['image']) }}">
  {% endif %}
  <div class="resonate-row">
    <form method="post" action="/resonate/{{ post['id'] }}" style="display:inline;margin:0">
      <input type="hidden" name="next" value="/post/{{ post['id'] }}">
      <button type="submit" class="resonate-btn {% if resonated %}on{% endif %}">
        {% if resonated %}已共鸣{% else %}共鸣{% endif %}
      </button>
    </form>
    <span class="resonate-count">{{ res_count }} 人有共鸣</span>
  </div>
</div>

<h2>评论</h2>
{% for c in comments %}
  <div class="card">
    <div class="meta">{{ c['nickname'] }} · {{ c['created_at'] }}</div>
    <div class="content">{{ c['content'] }}</div>
  </div>
{% else %}
  <p>还没有评论。</p>
{% endfor %}

<form method="post">
  <label>昵称</label>
  <input name="nickname" maxlength="20" placeholder="匿名">
  <label>评论</label>
  <textarea name="content" rows="4" maxlength="500" required></textarea>
  <button type="submit">发评论</button>
</form>
<p><a href="/">返回首页</a></p>
""" + LIGHTBOX


LOGIN = BASE_CSS + """
<h1>管理员登录</h1>
<form method="post">
  <label>管理员密码</label>
  <input type="password" name="password" required>
  <button type="submit">进入</button>
</form>
<p><a href="/">返回首页</a></p>
"""


ADMIN = BASE_CSS + """
<h1>管理员后台</h1>
<p><a href="/">返回首页</a> ｜ <a href="/logout">退出登录</a></p>
<h2>帖子</h2>
{% for p in posts %}
  <div class="card cat-{{ p['category'] }}">
    <b>#{{ p['id'] }} {{ p['nickname'] }}</b> · {{ p['category'] }} · approved={{ p['approved'] }} · 共鸣={{ p['res_count'] }}
    <div class="content">{{ p['content'] }}</div>
    {% if p['image'] %}
      <img class="post-img" src="{{ url_for('static', filename='uploads/' + p['image']) }}">
    {% endif %}
    <p>
      <a href="/approve/post/{{ p['id'] }}">通过</a> ｜
      <a href="/delete/post/{{ p['id'] }}">删除</a>
    </p>
  </div>
{% endfor %}
<h2>评论</h2>
{% for c in comments %}
  <div class="card">
    <b>#{{ c['id'] }} 帖子{{ c['post_id'] }} {{ c['nickname'] }}</b> · approved={{ c['approved'] }}
    <div class="content">{{ c['content'] }}</div>
    <p>
      <a href="/approve/comment/{{ c['id'] }}">通过</a> ｜
      <a href="/delete/comment/{{ c['id'] }}">删除</a>
    </p>
  </div>
{% endfor %}
""" + LIGHTBOX


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def save_image(file):
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXT:
        return None
    name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(UPLOAD_FOLDER, name))
    return name


@app.route("/")
def home():
    current_cat = request.args.get("cat", "").strip()
    token = get_user_token()
    conn = db()
    if current_cat and current_cat in CATEGORIES:
        rows = conn.execute(
            "SELECT * FROM posts WHERE approved=1 AND category=? ORDER BY id DESC",
            (current_cat,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM posts WHERE approved=1 ORDER BY id DESC"
        ).fetchall()
        current_cat = ""

    posts = []
    for r in rows:
        d = dict(r)
        d["res_count"] = resonance_count(conn, r["id"])
        d["resonated"] = has_resonated(conn, r["id"], token)
        posts.append(d)

    conn.close()
    return render_template_string(
        HOME,
        posts=posts,
        categories=CATEGORIES,
        current_cat=current_cat
    )


@app.route("/new", methods=["GET", "POST"])
def new_post():
    if request.method == "POST":
        if request.form.get("code", "").strip() != INVITE_CODE:
            return "邀请码是展示日期", 403
        nickname = request.form.get("nickname", "").strip() or "匿名"
        content = request.form.get("content", "").strip()
        category = request.form.get("category", "").strip()
        if category not in CATEGORIES:
            category = "其他"

        file = request.files.get("image")
        if file and file.filename:
            image = save_image(file)
            if image is None:
                return "图片格式不支持，请上传 png/jpg/gif/webp", 400
        else:
            image = None

        if not content and not image:
            return "内容和图片不能都为空", 400

        conn = db()
        conn.execute(
            "INSERT INTO posts(nickname, content, created_at, approved, image, category) VALUES(?,?,?,1,?,?)",
            (nickname[:20], content[:2000], now(), image, category)
        )
        conn.commit()
        conn.close()
        return redirect(url_for("home"))
    return render_template_string(NEW, categories=CATEGORIES)


@app.route("/post/<int:pid>", methods=["GET", "POST"])
def post_detail(pid):
    token = get_user_token()
    conn = db()
    post = conn.execute("SELECT * FROM posts WHERE id=? AND approved=1", (pid,)).fetchone()
    if not post:
        conn.close()
        return "帖子不存在或未通过审核", 404

    if request.method == "POST":
        nickname = request.form.get("nickname", "").strip() or "匿名"
        content = request.form.get("content", "").strip()
        if content:
            conn.execute(
                "INSERT INTO comments(post_id, nickname, content, created_at, approved) VALUES(?,?,?,?,1)",
                (pid, nickname[:20], content[:500], now())
            )
            conn.commit()
        conn.close()
        return redirect(url_for("post_detail", pid=pid))

    comments = conn.execute(
        "SELECT * FROM comments WHERE post_id=? AND approved=1 ORDER BY id ASC",
        (pid,)
    ).fetchall()
    res_count = resonance_count(conn, pid)
    resonated = has_resonated(conn, pid, token)
    conn.close()
    return render_template_string(
        POST,
        post=post,
        comments=comments,
        res_count=res_count,
        resonated=resonated
    )


@app.route("/resonate/<int:pid>", methods=["POST"])
def resonate(pid):
    token = get_user_token()
    conn = db()
    row = conn.execute(
        "SELECT id FROM resonances WHERE post_id=? AND user_token=?",
        (pid, token)
    ).fetchone()
    if row:
        conn.execute("DELETE FROM resonances WHERE id=?", (row["id"],))
    else:
        conn.execute(
            "INSERT INTO resonances(post_id, user_token, created_at) VALUES(?,?,?)",
            (pid, token, now())
        )
    conn.commit()
    conn.close()
    next_url = request.form.get("next") or url_for("home")
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("home"))


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if request.form.get("password", "") == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin"))
        return "密码不对", 403

    if not session.get("admin"):
        return render_template_string(LOGIN)

    conn = db()
    posts_raw = conn.execute("SELECT * FROM posts ORDER BY id DESC").fetchall()
    posts = []
    for r in posts_raw:
        d = dict(r)
        d["res_count"] = resonance_count(conn, r["id"])
        posts.append(d)
    comments = conn.execute("SELECT * FROM comments ORDER BY id DESC").fetchall()
    conn.close()
    return render_template_string(ADMIN, posts=posts, comments=comments)


@app.route("/logout")
def logout():
    session.pop("admin", None)
    return redirect(url_for("home"))


@app.route("/approve/post/<int:pid>")
def approve_post(pid):
    if not session.get("admin"):
        return "无权限", 403
    conn = db()
    conn.execute("UPDATE posts SET approved=1 WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))


@app.route("/delete/post/<int:pid>")
def delete_post(pid):
    if not session.get("admin"):
        return "无权限", 403
    conn = db()
    row = conn.execute("SELECT image FROM posts WHERE id=?", (pid,)).fetchone()
    if row and row["image"]:
        path = os.path.join(UPLOAD_FOLDER, row["image"])
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
    conn.execute("DELETE FROM resonances WHERE post_id=?", (pid,))
    conn.execute("DELETE FROM comments WHERE post_id=?", (pid,))
    conn.execute("DELETE FROM posts WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))


@app.route("/approve/comment/<int:cid>")
def approve_comment(cid):
    if not session.get("admin"):
        return "无权限", 403
    conn = db()
    conn.execute("UPDATE comments SET approved=1 WHERE id=?", (cid,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))


@app.route("/delete/comment/<int:cid>")
def delete_comment(cid):
    if not session.get("admin"):
        return "无权限", 403
    conn = db()
    conn.execute("DELETE FROM comments WHERE id=?", (cid,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)