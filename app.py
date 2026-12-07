import os, sqlite3, secrets
from datetime import datetime
from functools import wraps
from flask import Flask, g, request, redirect, url_for, session, flash, render_template, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "landze.db")
UPLOAD_DIR = os.path.join(APP_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR
ALLOWED = {"pdf", "png", "jpg", "jpeg", "doc", "docx", "xls", "xlsx"}

ROLES = ["Administrateur", "Huissier", "Secrétariat", "Comptable", "Client"]

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, username TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL, role TEXT NOT NULL, email TEXT, active INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS clients(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT, email TEXT, address TEXT
    );
    CREATE TABLE IF NOT EXISTS cases(
      id INTEGER PRIMARY KEY AUTOINCREMENT, reference TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
      client_id INTEGER, opposing_party TEXT, court TEXT, case_type TEXT, status TEXT DEFAULT 'Ouvert',
      opening_date TEXT, description TEXT, assigned_to INTEGER,
      FOREIGN KEY(client_id) REFERENCES clients(id), FOREIGN KEY(assigned_to) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS acts(
      id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, act_type TEXT NOT NULL,
      recipient TEXT, act_date TEXT, status TEXT DEFAULT 'À préparer', notes TEXT,
      FOREIGN KEY(case_id) REFERENCES cases(id)
    );
    CREATE TABLE IF NOT EXISTS missions(
      id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, title TEXT NOT NULL,
      location TEXT, scheduled_date TEXT, assigned_to INTEGER, status TEXT DEFAULT 'À faire', notes TEXT,
      FOREIGN KEY(case_id) REFERENCES cases(id), FOREIGN KEY(assigned_to) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS transactions(
      id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, kind TEXT NOT NULL,
      description TEXT, amount REAL NOT NULL, payment_date TEXT, payment_method TEXT,
      FOREIGN KEY(case_id) REFERENCES cases(id)
    );
    CREATE TABLE IF NOT EXISTS documents(
      id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, filename TEXT NOT NULL,
      stored_name TEXT NOT NULL, category TEXT, uploaded_at TEXT,
      FOREIGN KEY(case_id) REFERENCES cases(id)
    );
    CREATE TABLE IF NOT EXISTS audit(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT, created_at TEXT
    );
    """)
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count == 0:
        seeds = [
          ("Maître Edgard Landze","maitre","Landze@2026!","Administrateur","maitre@landze-legal.cg"),
          ("Secrétariat","secretariat","Secretariat@2026!","Secrétariat","secretariat@landze-legal.cg"),
          ("Huissier collaborateur","huissier","Huissier@2026!","Huissier","huissier@landze-legal.cg"),
          ("Comptabilité","comptable","Comptable@2026!","Comptable","compta@landze-legal.cg"),
          ("Compte client démo","client","Client@2026!","Client","client@example.com")
        ]
        conn.executemany("INSERT INTO users(name,username,password,role,email) VALUES(?,?,?,?,?)",
          [(n,u,generate_password_hash(p),r,e) for n,u,p,r,e in seeds])
        conn.execute("INSERT INTO clients(name,phone,email,address) VALUES(?,?,?,?)",
                     ("Client Démonstration","+242 06 000 00 00","client@example.com","Brazzaville"))
    conn.commit()
    conn.close()

def current_user():
    if "user_id" not in session: return None
    return db().execute("SELECT * FROM users WHERE id=? AND active=1",(session["user_id"],)).fetchone()

def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not current_user(): return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper

def roles_required(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            u=current_user()
            if not u: return redirect(url_for("login"))
            if u["role"] not in roles: abort(403)
            return f(*a, **kw)
        return wrapper
    return deco

def log(action):
    u=current_user()
    if u: db().execute("INSERT INTO audit(user_id,action,created_at) VALUES(?,?,?)",
                       (u["id"],action,datetime.now().isoformat(timespec="minutes"))); db().commit()

@app.context_processor
def inject():
    return {"user":current_user(), "now":datetime.now(), "roles":ROLES}

@app.route("/")
def home():
    if not current_user(): return redirect(url_for("login"))
    return redirect(url_for("dashboard"))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        u=db().execute("SELECT * FROM users WHERE username=? AND active=1",(request.form.get("username",""),)).fetchone()
        if u and check_password_hash(u["password"],request.form.get("password","")):
            session.clear(); session["user_id"]=u["id"]; log("Connexion"); return redirect(url_for("dashboard"))
        flash("Identifiants incorrects.","error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    conn=db()
    stats={
      "cases":conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0],
      "open":conn.execute("SELECT COUNT(*) FROM cases WHERE status!='Clôturé'").fetchone()[0],
      "acts":conn.execute("SELECT COUNT(*) FROM acts WHERE status!='Exécuté'").fetchone()[0],
      "missions":conn.execute("SELECT COUNT(*) FROM missions WHERE status='À faire'").fetchone()[0],
      "income":conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Encaissement'").fetchone()[0],
      "expense":conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Décaissement'").fetchone()[0]
    }
    recent=conn.execute("""SELECT c.*, cl.name client_name FROM cases c LEFT JOIN clients cl ON cl.id=c.client_id ORDER BY c.id DESC LIMIT 6""").fetchall()
    return render_template("dashboard.html",stats=stats,recent=recent)

@app.route("/clients", methods=["GET","POST"])
@roles_required("Administrateur","Secrétariat","Huissier")
def clients():
    if request.method=="POST":
        db().execute("INSERT INTO clients(name,phone,email,address) VALUES(?,?,?,?)",
          (request.form["name"],request.form.get("phone"),request.form.get("email"),request.form.get("address")))
        db().commit(); log("Création client"); flash("Client enregistré.")
        return redirect(url_for("clients"))
    rows=db().execute("SELECT * FROM clients ORDER BY name").fetchall()
    return render_template("clients.html",rows=rows)

@app.route("/cases", methods=["GET","POST"])
@login_required
def cases():
    u=current_user()
    if request.method=="POST":
        if u["role"] not in ["Administrateur","Secrétariat","Huissier"]: abort(403)
        ref=request.form.get("reference") or "LAND-"+datetime.now().strftime("%y%m%d%H%M%S")
        db().execute("""INSERT INTO cases(reference,title,client_id,opposing_party,court,case_type,status,opening_date,description,assigned_to)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",(ref,request.form["title"],request.form.get("client_id") or None,
        request.form.get("opposing_party"),request.form.get("court"),request.form.get("case_type"),
        request.form.get("status","Ouvert"),request.form.get("opening_date"),request.form.get("description"),
        request.form.get("assigned_to") or None))
        db().commit(); log("Création dossier "+ref); flash("Dossier créé.")
        return redirect(url_for("cases"))
    sql="""SELECT c.*,cl.name client_name,u.name assigned_name FROM cases c
      LEFT JOIN clients cl ON cl.id=c.client_id LEFT JOIN users u ON u.id=c.assigned_to"""
    args=[]
    if u["role"]=="Client":
        sql+=" WHERE c.client_id=(SELECT id FROM clients WHERE email=?)"; args=[u["email"]]
    sql+=" ORDER BY c.id DESC"
    rows=db().execute(sql,args).fetchall()
    return render_template("cases.html",rows=rows,clients=db().execute("SELECT * FROM clients").fetchall(),
      staff=db().execute("SELECT * FROM users WHERE role!='Client' AND active=1").fetchall(),readonly=u["role"]=="Client")

@app.route("/cases/<int:case_id>")
@login_required
def case_detail(case_id):
    u=current_user()
    c=db().execute("""SELECT c.*,cl.name client_name FROM cases c LEFT JOIN clients cl ON cl.id=c.client_id WHERE c.id=?""",(case_id,)).fetchone()
    if not c: abort(404)
    if u["role"]=="Client":
        client=db().execute("SELECT id FROM clients WHERE email=?",(u["email"],)).fetchone()
        if not client or c["client_id"]!=client["id"]: abort(403)
    acts=db().execute("SELECT * FROM acts WHERE case_id=? ORDER BY id DESC",(case_id,)).fetchall()
    missions=db().execute("SELECT * FROM missions WHERE case_id=? ORDER BY id DESC",(case_id,)).fetchall()
    docs=db().execute("SELECT * FROM documents WHERE case_id=? ORDER BY id DESC",(case_id,)).fetchall()
    tx=db().execute("SELECT * FROM transactions WHERE case_id=? ORDER BY id DESC",(case_id,)).fetchall()
    return render_template("case_detail.html",c=c,acts=acts,missions=missions,docs=docs,tx=tx)

@app.route("/acts", methods=["GET","POST"])
@roles_required("Administrateur","Huissier","Secrétariat")
def acts():
    if request.method=="POST":
        db().execute("INSERT INTO acts(case_id,act_type,recipient,act_date,status,notes) VALUES(?,?,?,?,?,?)",
          (request.form.get("case_id") or None,request.form["act_type"],request.form.get("recipient"),
           request.form.get("act_date"),request.form.get("status"),request.form.get("notes")))
        db().commit(); log("Création acte"); flash("Acte enregistré.")
        return redirect(url_for("acts"))
    rows=db().execute("""SELECT a.*,c.reference FROM acts a LEFT JOIN cases c ON c.id=a.case_id ORDER BY a.id DESC""").fetchall()
    return render_template("acts.html",rows=rows,cases=db().execute("SELECT id,reference,title FROM cases").fetchall())

@app.route("/missions", methods=["GET","POST"])
@roles_required("Administrateur","Huissier","Secrétariat")
def missions():
    if request.method=="POST":
        db().execute("""INSERT INTO missions(case_id,title,location,scheduled_date,assigned_to,status,notes)
        VALUES(?,?,?,?,?,?,?)""",(request.form.get("case_id") or None,request.form["title"],request.form.get("location"),
        request.form.get("scheduled_date"),request.form.get("assigned_to") or None,request.form.get("status"),request.form.get("notes")))
        db().commit(); log("Création mission"); flash("Mission enregistrée.")
        return redirect(url_for("missions"))
    rows=db().execute("""SELECT m.*,c.reference,u.name assigned_name FROM missions m
       LEFT JOIN cases c ON c.id=m.case_id LEFT JOIN users u ON u.id=m.assigned_to ORDER BY m.id DESC""").fetchall()
    return render_template("missions.html",rows=rows,cases=db().execute("SELECT id,reference FROM cases").fetchall(),
       staff=db().execute("SELECT * FROM users WHERE role!='Client' AND active=1").fetchall())

@app.route("/finance", methods=["GET","POST"])
@roles_required("Administrateur","Comptable")
def finance():
    if request.method=="POST":
        db().execute("""INSERT INTO transactions(case_id,kind,description,amount,payment_date,payment_method)
        VALUES(?,?,?,?,?,?)""",(request.form.get("case_id") or None,request.form["kind"],request.form["description"],
        float(request.form["amount"]),request.form.get("payment_date"),request.form.get("payment_method")))
        db().commit(); log("Opération de caisse"); flash("Opération enregistrée.")
        return redirect(url_for("finance"))
    rows=db().execute("SELECT t.*,c.reference FROM transactions t LEFT JOIN cases c ON c.id=t.case_id ORDER BY t.id DESC").fetchall()
    totals=db().execute("""SELECT kind,COALESCE(SUM(amount),0) total FROM transactions GROUP BY kind""").fetchall()
    return render_template("finance.html",rows=rows,cases=db().execute("SELECT id,reference FROM cases").fetchall(),totals={r["kind"]:r["total"] for r in totals})



@app.route("/staff", methods=["GET", "POST"])
@roles_required("Administrateur")
def staff():

    if request.method == "POST":

        action = request.form.get("action", "create")

        # IDENTIFIER L'UTILISATEUR CONCERNE
        if action in ("disable", "enable", "edit"):

            try:
                user_id = int(request.form.get("user_id", "0"))
            except (TypeError, ValueError):
                flash("Identifiant utilisateur invalide.", "error")
                return redirect(url_for("staff"))

            target = db().execute(
                "SELECT id, name, username, role, active FROM users WHERE id=?",
                (user_id,)
            ).fetchone()

            if not target:
                flash("Utilisateur introuvable.", "error")
                return redirect(url_for("staff"))

            # MODIFICATION D'UN COMPTE
            if action == "edit":

                name = request.form.get("name", "").strip()
                username = request.form.get("username", "").strip()
                email = request.form.get("email", "").strip()
                role = request.form.get("role", "").strip()

                if not name or not username:
                    flash("Le nom et l'identifiant sont obligatoires.", "error")

                elif role not in ROLES or role == "Client":
                    flash("Profil utilisateur invalide.", "error")

                elif user_id == session["user_id"] and role != target["role"]:
                    flash("Vous ne pouvez pas modifier votre propre profil d'accès.", "error")

                else:
                    admins = db().execute(
                        "SELECT COUNT(*) FROM users WHERE role='Administrateur' AND active=1"
                    ).fetchone()[0]

                    if target["active"] and target["role"] == "Administrateur" and role != "Administrateur" and admins <= 1:
                        flash("Impossible de retirer le dernier administrateur actif.", "error")
                    else:
                        try:
                            db().execute(
                                """UPDATE users
                                   SET name=?, username=?, email=?, role=?
                                   WHERE id=?""",
                                (name, username, email, role, user_id)
                            )
                            db().commit()
                            log("Modification du compte : " + username)
                            flash("Informations du collaborateur modifiées.")

                        except sqlite3.IntegrityError:
                            db().rollback()
                            flash("Cet identifiant est déjà utilisé.", "error")

                return redirect(url_for("staff"))

            # DESACTIVER UN COMPTE
            if action == "disable":

                if user_id == session["user_id"]:
                    flash("Vous ne pouvez pas désactiver votre propre compte.", "error")

                elif target["role"] == "Administrateur":
                    admins = db().execute(
                        "SELECT COUNT(*) FROM users WHERE role='Administrateur' AND active=1"
                    ).fetchone()[0]

                    if admins <= 1:
                        flash("Impossible de désactiver le dernier administrateur actif.", "error")
                    else:
                        db().execute("UPDATE users SET active=0 WHERE id=?", (user_id,))
                        db().commit()
                        log("Désactivation du compte : " + target["name"])
                        flash("Compte désactivé.")

                else:
                    db().execute("UPDATE users SET active=0 WHERE id=?", (user_id,))
                    db().commit()
                    log("Désactivation du compte : " + target["name"])
                    flash("Compte désactivé.")

                return redirect(url_for("staff"))

            # REACTIVER UN COMPTE
            if action == "enable":
                db().execute("UPDATE users SET active=1 WHERE id=?", (user_id,))
                db().commit()
                log("Réactivation du compte : " + target["name"])
                flash("Compte réactivé.")

                return redirect(url_for("staff"))

        # CREATION D'UN COMPTE
        if action == "create":

            try:
                name = request.form["name"].strip()
                username = request.form["username"].strip()
                password = request.form["password"]
                role = request.form["role"]

                if not name or not username or len(password) < 10:
                    flash("Vérifiez les informations et le mot de passe (10 caractères minimum).", "error")

                elif role not in ROLES or role == "Client":
                    flash("Profil utilisateur invalide.", "error")

                else:
                    db().execute(
                        """INSERT INTO users(name,username,password,role,email)
                           VALUES(?,?,?,?,?)""",
                        (
                            name,
                            username,
                            generate_password_hash(password),
                            role,
                            request.form.get("email", "").strip()
                        )
                    )

                    db().commit()
                    log("Création d'un compte utilisateur")
                    flash("Compte utilisateur créé.")

            except sqlite3.IntegrityError:
                db().rollback()
                flash("Ce nom d'utilisateur existe déjà.", "error")

            except KeyError:
                flash("Certains champs obligatoires sont manquants.", "error")

            return redirect(url_for("staff"))

    rows = db().execute(
        "SELECT id,name,username,role,email,active FROM users ORDER BY id"
    ).fetchall()

    return render_template("staff.html", rows=rows)

@app.route("/archives", methods=["GET","POST"])
@roles_required("Administrateur","Huissier","Secrétariat")
def archives():
    if request.method=="POST":
        f=request.files.get("file")
        if not f or not f.filename: flash("Sélectionnez un fichier.","error"); return redirect(url_for("archives"))
        ext=f.filename.rsplit(".",1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED: flash("Format non autorisé.","error"); return redirect(url_for("archives"))
        stored=secrets.token_hex(12)+"."+ext
        f.save(os.path.join(UPLOAD_DIR,stored))
        db().execute("INSERT INTO documents(case_id,filename,stored_name,category,uploaded_at) VALUES(?,?,?,?,?)",
          (request.form.get("case_id") or None,secure_filename(f.filename),stored,request.form.get("category"),
           datetime.now().isoformat(timespec="minutes")))
        db().commit(); log("Ajout archive"); flash("Document archivé.")
        return redirect(url_for("archives"))
    rows=db().execute("""SELECT d.*,c.reference FROM documents d LEFT JOIN cases c ON c.id=d.case_id ORDER BY d.id DESC""").fetchall()
    return render_template("archives.html",rows=rows,cases=db().execute("SELECT id,reference FROM cases").fetchall())

@app.route("/uploads/<path:name>")
@login_required
def uploaded_file(name):
    row=db().execute("SELECT * FROM documents WHERE stored_name=?",(name,)).fetchone()
    if not row: abort(404)
    u=current_user()
    if u["role"]=="Client":
        c=db().execute("SELECT client_id FROM cases WHERE id=?",(row["case_id"],)).fetchone()
        client=db().execute("SELECT id FROM clients WHERE email=?",(u["email"],)).fetchone()
        if not c or not client or c["client_id"]!=client["id"]: abort(403)
    return send_from_directory(UPLOAD_DIR,name,as_attachment=True,download_name=row["filename"])

@app.route("/profile", methods=["GET","POST"])
@login_required
def profile():
    if request.method=="POST":
        if request.form.get("password"):
            db().execute("UPDATE users SET password=? WHERE id=?",(generate_password_hash(request.form["password"]),session["user_id"]))
            db().commit(); flash("Mot de passe modifié.")
        return redirect(url_for("profile"))
    return render_template("profile.html",u=current_user())

@app.errorhandler(403)
def forbidden(e): return render_template("error.html",code=403,message="Accès non autorisé."),403
@app.errorhandler(404)
def missing(e): return render_template("error.html",code=404,message="Page ou élément introuvable."),404

init_db()
if __name__ == "__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=os.environ.get("FLASK_DEBUG")=="1")
