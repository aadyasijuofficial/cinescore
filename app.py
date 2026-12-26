import sqlite3
from datetime import date, timedelta
from pathlib import Path
import json, os, threading, time, traceback, urllib.parse, urllib.request
from werkzeug.exceptions import HTTPException
from flask import Flask, g, jsonify, render_template, request, abort

DB = Path(__file__).parent / "reviews.db"
PER_PAGE = 5
MAX_CHARS = 3000
app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

MOVIES = [
 ("Inception", 2010, "A thief who steals secrets from dreams is offered one last job: planting an idea."),
 ("Interstellar", 2014, "Explorers travel through a wormhole in search of a new home for humanity."),
 ("The Dark Knight", 2008, "Batman faces the Joker, a criminal mastermind who pushes Gotham into chaos."),
 ("Parasite", 2019, "A poor family schemes its way into the lives of a wealthy household."),
 ("Spirited Away", 2001, "A girl wanders into a spirit world and must work to free her parents."),
 ("The Matrix", 1999, "A hacker discovers that reality is a simulation and joins the resistance."),
 ("Gladiator", 2000, "A betrayed Roman general returns as a gladiator to avenge his family."),
 ("Coco", 2017, "A boy enters the Land of the Dead to uncover his family's musical past."),
]

SEED = {
 "Inception": [("Maya R.","Brilliant movie. The dream layers kept me hooked, and the ending left me thinking for days. Loved every minute of it."),
  ("Daniel K.","Visually stunning and very clever, with a great soundtrack. Easily one of the best films I have seen."),
  ("Priya S.","Way too confusing for me. I lost track of which dream we were in and felt bored halfway through."),
  ("Tom W.","The concept is great but the dialogue is heavy on explanations. Good, not perfect.")],
 "Interstellar": [("Arjun P.","Emotional and breathtaking. The docking scene and the music gave me goosebumps, a truly wonderful experience."),
  ("Lena F.","Beautiful visuals and a heartfelt father-daughter story. I cried more than once."),
  ("Chris M.","Far too long and the science talk dragged. The last act felt silly and disappointing."),
  ("Sara J.","Amazing space scenes, but some parts of the plot were hard to follow.")],
 "The Dark Knight": [("Rohit B.","Heath Ledger is phenomenal as the Joker. A thrilling, intense and perfectly paced superhero film."),
  ("Emily T.","One of the greatest sequels ever made. Dark, smart and unforgettable."),
  ("Greg H.","Too dark and too long for my taste. The story became messy near the end."),
  ("Nina D.","Great acting and action, though the second half felt a little rushed.")],
 "Parasite": [("Hana L.","A masterpiece. Funny, tense and shocking, with excellent acting from the whole cast. Highly recommended."),
  ("Victor A.","Sharp social commentary wrapped in a gripping thriller. I loved it."),
  ("Dave C.","I did not enjoy it. Slow start and a violent ending that felt unpleasant."),
  ("Isha N.","Clever and well made, although the tone shifts were a bit jarring for me.")],
 "Spirited Away": [("Yuki T.","Magical and charming. The animation is gorgeous and the story is full of heart. A wonderful film for all ages."),
  ("Oliver B.","Beautiful, imaginative and moving. I enjoyed every scene."),
  ("Karen V.","Strange and confusing. I could not connect with the characters and got bored."),
  ("Ravi M.","Lovely artwork, but the pacing was uneven in places.")],
 "The Matrix": [("Jason L.","Groundbreaking action and a fantastic story. The fight scenes are still amazing today."),
  ("Anita G.","Exciting, stylish and thought-provoking. I loved the whole idea."),
  ("Mark S.","Overrated. The acting felt stiff and the philosophy talk was pretentious."),
  ("Zoe P.","Great effects and a cool concept, but the middle part slowed down.")],
 "Gladiator": [("Hugo E.","Epic and powerful. Russell Crowe is superb, and the arena battles are thrilling. A fantastic movie."),
  ("Fatima Z.","Gripping revenge story with a moving ending. I really enjoyed it."),
  ("Paul N.","Predictable plot and too much violence. I found it dull and overlong."),
  ("Leah O.","Strong performances and great scenery, but the story is quite familiar.")],
 "Coco": [("Sofia M.","Heartwarming and colourful. The music is lovely, and the ending made me cry happy tears. Wonderful for the whole family."),
  ("Ben Y.","Gorgeous animation and a touching message about family. I loved it."),
  ("Rita K.","Cute but predictable. I expected more from the story and felt let down."),
  ("Sam A.","Beautiful songs and visuals, though the plot is fairly simple.")],
}

def seed_reviews(c):
    """Add the sample reviews to every seeded movie that doesn't have them yet."""
    for mid, title in c.execute("SELECT id,title FROM movies").fetchall():
        items = SEED.get(title, [])
        if not items or c.execute("SELECT 1 FROM reviews WHERE movie_id=? AND author=?", (mid, items[0][0])).fetchone():
            continue
        from sentiment import analyze
        print(f"Adding sample reviews for {title}...")
        for author, text in items:
            r = analyze(text)
            c.execute("INSERT INTO reviews(movie_id,text,stars,sentiment,positive,author) VALUES(?,?,?,?,?,?)",
                      (mid, text, r["stars"], r["sentiment"], r["positive"], author))

# ---------- Automatic "now playing" updates from TMDB (free API key) ----------
IMG = "https://image.tmdb.org/t/p/w500"
BIG = "https://image.tmdb.org/t/p/w1280"
SYNC_HOURS = 6

def tmdb_key():
    k = os.environ.get("TMDB_API_KEY")
    f = Path(__file__).parent / "tmdb_key.txt"
    if not k and f.exists(): k = f.read_text().strip()
    return k if k and not k.upper().startswith("PASTE") else None

def tmdb(path, **params):
    url = f"https://api.themoviedb.org/3/{path}?" + urllib.parse.urlencode({"api_key": tmdb_key(), **params})
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)

def sync_movies():
    c = sqlite3.connect(DB)
    try:
        for page in (1, 2):
            for m in tmdb("movie/now_playing", page=page, language="en-US")["results"]:
                if not (m.get("poster_path") and m.get("overview") and m.get("release_date")): continue
                year, poster = int(m["release_date"][:4]), IMG + m["poster_path"]
                back = BIG + m["backdrop_path"] if m.get("backdrop_path") else None
                row = c.execute("SELECT id FROM movies WHERE tmdb_id=? OR (lower(title)=lower(?) AND year=?)",
                                (m["id"], m["title"], year)).fetchone()
                if row:
                    c.execute("UPDATE movies SET tmdb_id=?, released=?, poster_url=COALESCE(poster_url,?), backdrop_url=COALESCE(backdrop_url,?) WHERE id=?",
                              (m["id"], m["release_date"], poster, back, row[0]))
                else:
                    c.execute("INSERT INTO movies(title,year,description,poster_url,backdrop_url,tmdb_id,released) VALUES(?,?,?,?,?,?,?)",
                              (m["title"], year, m["overview"], poster, back, m["id"], m["release_date"]))
        for mid, title, year in c.execute("SELECT id,title,year FROM movies WHERE poster_url IS NULL OR backdrop_url IS NULL").fetchall():
            res = tmdb("search/movie", query=title, year=year)["results"]
            if res:
                p, b = res[0].get("poster_path"), res[0].get("backdrop_path")
                c.execute("UPDATE movies SET poster_url=COALESCE(poster_url,?), backdrop_url=COALESCE(backdrop_url,?) WHERE id=?",
                          (IMG + p if p else None, BIG + b if b else None, mid))
        c.commit()
    finally:
        c.close()

def sync_loop():
    while True:
        try: sync_movies(); print("Movie list updated from TMDB.")
        except Exception as e: print("Movie update failed (will retry later):", e)
        time.sleep(SYNC_HOURS * 3600)

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db

@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        code, msg = e.code, e.description
    else:
        traceback.print_exc(); code, msg = 500, f"Server error: {type(e).__name__}: {e}"
    if request.path.startswith("/api/"):
        return jsonify(error=msg), code
    return (e if isinstance(e, HTTPException) else (msg, 500))

@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d: d.close()

def init_db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS movies(id INTEGER PRIMARY KEY, title TEXT, year INT, description TEXT, poster_url TEXT);
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, movie_id INT, text TEXT, stars INT,
        sentiment TEXT, positive REAL, created TEXT DEFAULT CURRENT_TIMESTAMP);""")
    if "author" not in [r[1] for r in c.execute("PRAGMA table_info(reviews)")]:
        c.execute("ALTER TABLE reviews ADD COLUMN author TEXT DEFAULT 'Guest'")
    cols = [r[1] for r in c.execute("PRAGMA table_info(movies)")]
    for col, typ in (("tmdb_id", "INT"), ("released", "TEXT"), ("backdrop_url", "TEXT")):
        if col not in cols: c.execute(f"ALTER TABLE movies ADD COLUMN {col} {typ}")
    if not c.execute("SELECT 1 FROM movies").fetchone():
        c.executemany("INSERT INTO movies(title,year,description) VALUES(?,?,?)", MOVIES)
    seed_reviews(c)
    c.commit(); c.close()

import re
POSTERS = Path(__file__).parent / "static" / "posters"

def poster_for(title):
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    for ext in ("jpg", "jpeg", "png", "webp"):
        if (POSTERS / f"{slug}.{ext}").exists():
            return f"/static/posters/{slug}.{ext}"
    return None

def with_rating(rows):
    out = []
    for m in rows:
        s = db().execute("SELECT AVG(stars) a, COUNT(*) n FROM reviews WHERE movie_id=?", (m["id"],)).fetchone()
        out.append({**dict(m), "poster_url": poster_for(m["title"]) or m["poster_url"], "hue": sum(map(ord, m["title"])) % 360, "is_new": bool(m["released"]) and m["released"] >= str(date.today() - timedelta(days=45)), "avg": round(s["a"], 1) if s["a"] else None, "count": s["n"]})
    return out

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    order = "ORDER BY COALESCE(released, year||'-01-01') DESC"
    if q:
        res = with_rating(db().execute(f"SELECT * FROM movies WHERE title LIKE ? {order}", (f"%{q}%",)).fetchall())
        return render_template("index.html", q=q, results=res)
    allm = with_rating(db().execute(f"SELECT * FROM movies {order}").fetchall())
    rated = sorted([m for m in allm if m["count"]], key=lambda m: (m["avg"], m["count"]), reverse=True)
    rows = [("row-new", "New Releases", allm[:15], False),
            ("row-top", "Top 10 on CineScore", rated[:10], True),
            ("row-most", "Most Reviewed", sorted(rated, key=lambda m: m["count"], reverse=True)[:15], False),
            ("row-classics", "Classics & Favourites", [m for m in allm if m["year"] <= 2012][:15], False)]
    featured = ([m for m in allm if m["backdrop_url"]] or allm)[:5]
    return render_template("index.html", q=q, rows=[r for r in rows if r[2]], featured=featured)

@app.route("/movie/<int:mid>")
def movie(mid):
    m = db().execute("SELECT * FROM movies WHERE id=?", (mid,)).fetchone() or abort(404)
    page = max(1, request.args.get("page", 1, type=int))
    reviews = db().execute("SELECT * FROM reviews WHERE movie_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                           (mid, PER_PAGE, (page - 1) * PER_PAGE)).fetchall()
    m = with_rating([m])[0]
    dist = {r["stars"]: r["n"] for r in db().execute(
        "SELECT stars, COUNT(*) n FROM reviews WHERE movie_id=? GROUP BY stars", (mid,))}
    return render_template("movie.html", m=m, reviews=reviews, page=page, dist=dist,
                           has_more=m["count"] > page * PER_PAGE)

@app.route("/sync")
def run_sync():
    """Visit /sync to download posters/backdrops/new releases now and see any error."""
    if not tmdb_key():
        return jsonify(ok=False, error="No TMDB key found in tmdb_key.txt"), 400
    try:
        sync_movies()
    except Exception as e:
        return jsonify(ok=False, error=f"{type(e).__name__}: {e}"), 500
    row = db().execute("SELECT COUNT(*) n, SUM(backdrop_url IS NOT NULL) b, SUM(poster_url IS NOT NULL) p FROM movies").fetchone()
    return jsonify(ok=True, movies=row["n"], with_backdrop=row["b"], with_poster=row["p"],
                   message="Done. Refresh the homepage.")

@app.post("/api/predict")
def predict():
    from sentiment import analyze
    text = (request.get_json(silent=True) or {}).get("text", "").strip()
    if not text: return jsonify(error="Write a review first."), 400
    return jsonify(analyze(text[:MAX_CHARS]))

@app.post("/api/movies/<int:mid>/reviews")
def submit(mid):
    text = (request.get_json(silent=True) or {}).get("text", "").strip()
    if not text: return jsonify(error="Please write a review before submitting."), 400
    if len(text) > MAX_CHARS: return jsonify(error=f"Reviews are limited to {MAX_CHARS} characters."), 400
    if not db().execute("SELECT 1 FROM movies WHERE id=?", (mid,)).fetchone(): abort(404)
    from sentiment import analyze
    r = analyze(text)
    db().execute("INSERT INTO reviews(movie_id,text,stars,sentiment,positive) VALUES(?,?,?,?,?)",
                 (mid, text, r["stars"], r["sentiment"], r["positive"]))
    db().commit()
    s = db().execute("SELECT AVG(stars) a, COUNT(*) n FROM reviews WHERE movie_id=?", (mid,)).fetchone()
    return jsonify(message="Review submitted.", stars=r["stars"], sentiment=r["sentiment"],
                   avg=round(s["a"], 1), count=s["n"])

if __name__ == "__main__":
    init_db()
    if tmdb_key(): threading.Thread(target=sync_loop, daemon=True).start()
    else: print("No TMDB key found: movie list will not auto-update (see tmdb_key.txt).")
    app.run(debug=False, port=8080)
