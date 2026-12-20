import os
import sqlite3
import uuid
from datetime import datetime
from flask import Flask, request, redirect, url_for, render_template_string, session

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

DB = os.path.join(BASE_DIR, "app.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "fxtsgzhw")
INVITE_CODE = os.getenv("INVITE_CODE", "1224")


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
        image TEXT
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
    """)
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(posts)").fetchall()]
    if "image" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN image TEXT")
    conn.commit()
    conn.close()


BASE_CSS = """
<style>
body{font-family:system-ui,-apple-system,"Microsoft YaHei",sans-serif;max-width:760px;margin:30px auto;padding:0 16px;line-height:1.6;background:#fafafa;color:#222}
.card{background:white;border:1px solid #e5e5e5;border-radius:12px;padding:16px;margin:14px 0}
.meta{color:#777;font-size:13px}
textarea,input{width:100%;box-sizing:border-box;padding:10px;margin:6px 0 12px;border:1px solid #ccc;border-radius:8px;font:inherit}
button{background:#2563eb;color:white;border:0;border-radius:8px;padding:10px 16px;cursor:pointer}
a{color:#2563eb;text-decoration:none}
.content{white-space:pre-wrap}
.small{font-size:13px}
img.post-img{max-width:100%;border-radius:8px;margin-top:8px;display:block}
</style>
"""


HOME = BASE_CSS + """
<h1>（暂定）</h1>
<p class="meta">匿名分享一段经历，其他人可以评论。请勿填写真实姓名、手机号、班级等隐私信息。</p>
<p><a href="/new">+ 分享经历</a> ｜ <a href="/admin">管理员</a></p>
{% for p in posts %}
  <div class="card">
    <div class="meta">{{ p['nickname'] }} · {{ p['created_at'] }}</div>
    <div class="content">{{ p['content'] }}</div>
    {% if p['image'] %}
      <img class="post-img" src="{{ url_for('static', filename='uploads/' + p['image']) }}">
    {% endif %}
    <p><a href="/post/{{ p['id'] }}">查看评论</a></p>
  </div>
{% else %}
  <p>还没有帖子，来发第一条。</p>
{% endfor %}
"""


NEW = BASE_CSS + """
<h1>分享经历</h1>
<form method="post" enctype="multipart/form-data">
  <label>邀请码</label>
  <input name="code" required placeholder="邀请码">
  <label>匿名昵称</label>
  <input name="nickname" maxlength="20" placeholder="不填默认匿名">
  <label>经历内容</label>
  <textarea name="content" rows="7" maxlength="2000"></textarea>
  <label>配图（可选，≤5MB，png/jpg/gif/webp）</label>
  <input type="file" name="image" accept="image/*">
  <button type="submit">发布</button>
</form>
<p><a href="/">返回首页</a></p>
"""


POST = BASE_CSS + """
<h1>经历详情</h1>
<div class="card">
  <div class="meta">{{ post['nickname'] }} · {{ post['created_at'] }}</div>
  <div class="content">{{ post['content'] }}</div>
  {% if post['image'] %}
    <img class="post-img" src="{{ url_for('static', filename='uploads/' + post['image']) }}">
  {% endif %}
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
"""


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
  <div class="card">
    <b>#{{ p['id'] }} {{ p['nickname'] }}</b> · approved={{ p['approved'] }}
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
"""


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
    conn = db()
    posts = conn.execute("SELECT * FROM posts WHERE approved=1 ORDER BY id DESC").fetchall()
    conn.close()
    return render_template_string(HOME, posts=posts)


@app.route("/new", methods=["GET", "POST"])
def new_post():
    if request.method == "POST":
        if request.form.get("code", "").strip() != INVITE_CODE:
            return "邀请码不对，请找老师/组长要。", 403
        nickname = request.form.get("nickname", "").strip() or "匿名同学"
        content = request.form.get("content", "").strip()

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
            "INSERT INTO posts(nickname, content, created_at, approved, image) VALUES(?,?,?,1,?)",
            (nickname[:20], content[:2000], now(), image)
        )
        conn.commit()
        conn.close()
        return redirect(url_for("home"))
    return render_template_string(NEW)


@app.route("/post/<int:pid>", methods=["GET", "POST"])
def post_detail(pid):
    conn = db()
    post = conn.execute("SELECT * FROM posts WHERE id=? AND approved=1", (pid,)).fetchone()
    if not post:
        conn.close()
        return "帖子不存在或未通过审核", 404

    if request.method == "POST":
        nickname = request.form.get("nickname", "").strip() or "匿名同学"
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
    conn.close()
    return render_template_string(POST, post=post, comments=comments)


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
    posts = conn.execute("SELECT * FROM posts ORDER BY id DESC").fetchall()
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
    app.run(debug=True)