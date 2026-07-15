import json
import os
from datetime import datetime
from functools import wraps
from io import StringIO
import csv

from flask import (
    Flask, render_template, request, redirect, url_for, session, flash, Response
)

from models import db, User, ClassRoom, Problem, ProblemAssignment, Submission, gen_join_code
from gemini_grader import grade_submission

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///judge.db"
).replace("postgres://", "postgresql://", 1)  # Render의 postgres:// URL 호환
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

with app.app_context():
    db.create_all()


# ---------- 인증 헬퍼 ----------

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return db.session.get(User, uid)


def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                flash("로그인이 필요합니다.", "error")
                return redirect(url_for("login"))
            if role and user.role != role:
                flash("접근 권한이 없습니다.", "error")
                return redirect(url_for("index"))
            return f(*args, **kwargs)
        return wrapped
    return decorator


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


# ---------- 공통 ----------

@app.route("/")
def index():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    if user.role == "teacher":
        return redirect(url_for("teacher_dashboard"))
    return redirect(url_for("student_dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session["user_id"] = user.id
            return redirect(url_for("index"))
        flash("아이디 또는 비밀번호가 올바르지 않습니다.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    """학생 회원가입: 학급 참여 코드로 가입"""
    if request.method == "POST":
        join_code = request.form["join_code"].strip().upper()
        username = request.form["username"].strip()
        password = request.form["password"]
        name = request.form["name"].strip()

        classroom = ClassRoom.query.filter_by(join_code=join_code).first()
        if not classroom:
            flash("참여 코드가 올바르지 않습니다. 선생님께 확인해주세요.", "error")
            return render_template("register.html")
        if User.query.filter_by(username=username).first():
            flash("이미 사용 중인 아이디입니다.", "error")
            return render_template("register.html")
        if not username or not password or not name:
            flash("모든 항목을 입력해주세요.", "error")
            return render_template("register.html")

        user = User(username=username, name=name, role="student", class_id=classroom.id)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f"{classroom.name}에 가입되었습니다! 로그인해주세요.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


# ---------- 교사 ----------

@app.route("/teacher")
@login_required("teacher")
def teacher_dashboard():
    user = current_user()
    classes = ClassRoom.query.filter_by(teacher_id=user.id).order_by(ClassRoom.created_at.desc()).all()
    problems = Problem.query.filter_by(teacher_id=user.id).order_by(Problem.created_at.desc()).all()
    return render_template("teacher_dashboard.html", classes=classes, problems=problems)


@app.route("/teacher/classes/new", methods=["POST"])
@login_required("teacher")
def new_class():
    name = request.form["name"].strip()
    if name:
        c = ClassRoom(name=name, teacher_id=current_user().id, join_code=gen_join_code())
        db.session.add(c)
        db.session.commit()
        flash(f"'{name}' 학급이 생성되었습니다. 참여 코드: {c.join_code}", "success")
    return redirect(url_for("teacher_dashboard"))


@app.route("/teacher/classes/<int:class_id>")
@login_required("teacher")
def class_detail(class_id):
    classroom = ClassRoom.query.get_or_404(class_id)
    if classroom.teacher_id != current_user().id:
        flash("접근 권한이 없습니다.", "error")
        return redirect(url_for("teacher_dashboard"))
    students = User.query.filter_by(class_id=class_id, role="student").order_by(User.name).all()

    assigned_problem_ids = [a.problem_id for a in classroom.assignments]
    assigned_problems = Problem.query.filter(Problem.id.in_(assigned_problem_ids)).all() if assigned_problem_ids else []

    # 학생별 x 문제별 최고 점수 집계
    grid = {}
    for s in students:
        grid[s.id] = {}
        for p in assigned_problems:
            best = (
                Submission.query.filter_by(student_id=s.id, problem_id=p.id)
                .order_by(Submission.submitted_at.desc())
                .first()
            )
            grid[s.id][p.id] = best

    all_problems = Problem.query.filter_by(teacher_id=current_user().id).order_by(Problem.created_at.desc()).all()
    return render_template(
        "class_detail.html",
        classroom=classroom,
        students=students,
        assigned_problems=assigned_problems,
        all_problems=all_problems,
        grid=grid,
    )


@app.route("/teacher/classes/<int:class_id>/assign", methods=["POST"])
@login_required("teacher")
def assign_problem(class_id):
    classroom = ClassRoom.query.get_or_404(class_id)
    if classroom.teacher_id != current_user().id:
        return redirect(url_for("teacher_dashboard"))
    problem_id = int(request.form["problem_id"])
    exists = ProblemAssignment.query.filter_by(class_id=class_id, problem_id=problem_id).first()
    if not exists:
        db.session.add(ProblemAssignment(class_id=class_id, problem_id=problem_id))
        db.session.commit()
        flash("문제가 배정되었습니다.", "success")
    return redirect(url_for("class_detail", class_id=class_id))


@app.route("/teacher/classes/<int:class_id>/export.csv")
@login_required("teacher")
def export_grades(class_id):
    classroom = ClassRoom.query.get_or_404(class_id)
    if classroom.teacher_id != current_user().id:
        return redirect(url_for("teacher_dashboard"))
    students = User.query.filter_by(class_id=class_id, role="student").order_by(User.name).all()
    assigned_problem_ids = [a.problem_id for a in classroom.assignments]
    problems = Problem.query.filter(Problem.id.in_(assigned_problem_ids)).all() if assigned_problem_ids else []

    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["이름", "아이디"] + [p.title for p in problems] + ["합계"])
    for s in students:
        row = [s.name, s.username]
        total = 0
        for p in problems:
            sub = (
                Submission.query.filter_by(student_id=s.id, problem_id=p.id)
                .order_by(Submission.submitted_at.desc())
                .first()
            )
            score = sub.final_score if sub and sub.final_score is not None else ""
            row.append(score)
            if isinstance(score, int):
                total += score
        row.append(total)
        writer.writerow(row)

    output = buf.getvalue()
    buf.close()

    from urllib.parse import quote
    # HTTP 헤더는 ASCII만 허용되므로, 한글 파일명은 RFC 5987 형식(filename*)으로 인코딩합니다.
    safe_name = quote(f"{classroom.name}_grades.csv")
    return Response(
        "\ufeff" + output,  # BOM for Excel 한글 깨짐 방지
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=grades.csv; filename*=UTF-8''{safe_name}"
        },
    )


@app.route("/teacher/problems/new", methods=["GET", "POST"])
@login_required("teacher")
def new_problem():
    if request.method == "POST":
        p = Problem(
            teacher_id=current_user().id,
            title=request.form["title"].strip(),
            description=request.form["description"].strip(),
            sample_input=request.form.get("sample_input", "").strip(),
            sample_output=request.form.get("sample_output", "").strip(),
            model_answer=request.form.get("model_answer", "").strip(),
            rubric=request.form.get("rubric", "").strip(),
            max_score=int(request.form.get("max_score") or 100),
        )
        db.session.add(p)
        db.session.commit()
        flash("문제가 생성되었습니다.", "success")
        return redirect(url_for("teacher_dashboard"))
    return render_template("problem_form.html")


@app.route("/teacher/problems/<int:problem_id>")
@login_required("teacher")
def problem_submissions(problem_id):
    problem = Problem.query.get_or_404(problem_id)
    if problem.teacher_id != current_user().id:
        flash("접근 권한이 없습니다.", "error")
        return redirect(url_for("teacher_dashboard"))
    submissions = (
        Submission.query.filter_by(problem_id=problem_id)
        .order_by(Submission.submitted_at.desc())
        .all()
    )
    return render_template("problem_submissions.html", problem=problem, submissions=submissions)


@app.route("/teacher/submissions/<int:sub_id>/override", methods=["POST"])
@login_required("teacher")
def override_score(sub_id):
    sub = Submission.query.get_or_404(sub_id)
    if sub.problem.teacher_id != current_user().id:
        return redirect(url_for("teacher_dashboard"))
    score = request.form.get("teacher_score")
    sub.teacher_score = int(score) if score not in (None, "") else None
    sub.teacher_comment = request.form.get("teacher_comment", "").strip()
    db.session.commit()
    flash("점수가 수정되었습니다.", "success")
    return redirect(url_for("problem_submissions", problem_id=sub.problem_id))


# ---------- 학생 ----------

@app.route("/student")
@login_required("student")
def student_dashboard():
    user = current_user()
    if not user.class_id:
        return render_template("student_dashboard.html", problems=[], classroom=None)
    classroom = ClassRoom.query.get(user.class_id)
    assigned_problem_ids = [a.problem_id for a in classroom.assignments] if classroom else []
    problems = Problem.query.filter(Problem.id.in_(assigned_problem_ids), Problem.is_active == True).all() if assigned_problem_ids else []

    # 각 문제별 최고 점수 붙이기 (SQLite/Postgres 모두 호환되도록 파이썬에서 계산)
    for p in problems:
        subs = Submission.query.filter_by(student_id=user.id, problem_id=p.id).all()
        p.best_submission = max(subs, key=lambda s: (s.final_score is not None, s.final_score or -1), default=None)

    return render_template("student_dashboard.html", problems=problems, classroom=classroom)


@app.route("/student/problems/<int:problem_id>")
@login_required("student")
def problem_detail(problem_id):
    user = current_user()
    problem = Problem.query.get_or_404(problem_id)
    my_submissions = (
        Submission.query.filter_by(problem_id=problem_id, student_id=user.id)
        .order_by(Submission.submitted_at.desc())
        .all()
    )
    return render_template("problem_detail.html", problem=problem, submissions=my_submissions)


@app.route("/student/problems/<int:problem_id>/submit", methods=["POST"])
@login_required("student")
def submit_code(problem_id):
    user = current_user()
    problem = Problem.query.get_or_404(problem_id)
    code = request.form.get("code", "")
    if not code.strip():
        flash("코드를 입력해주세요.", "error")
        return redirect(url_for("problem_detail", problem_id=problem_id))

    result = grade_submission(problem, code)

    sub = Submission(
        problem_id=problem_id,
        student_id=user.id,
        code=code,
        ai_verdict=result.get("verdict"),
        ai_score=result.get("score"),
        ai_feedback=result.get("correctness_check"),
        ai_strengths=json.dumps(result.get("strengths", []), ensure_ascii=False),
        ai_improvements=json.dumps(result.get("improvements", []), ensure_ascii=False),
        ai_style_feedback=result.get("style_feedback"),
        ai_raw=result.get("raw") or result.get("error"),
    )
    db.session.add(sub)
    db.session.commit()

    if result.get("error"):
        flash(f"채점 중 오류가 발생했습니다: {result['error']}", "error")

    return redirect(url_for("submission_result", sub_id=sub.id))


@app.route("/student/submissions/<int:sub_id>")
@login_required("student")
def submission_result(sub_id):
    sub = Submission.query.get_or_404(sub_id)
    if sub.student_id != current_user().id:
        flash("접근 권한이 없습니다.", "error")
        return redirect(url_for("student_dashboard"))
    strengths = json.loads(sub.ai_strengths) if sub.ai_strengths else []
    improvements = json.loads(sub.ai_improvements) if sub.ai_improvements else []
    return render_template(
        "submission_result.html", sub=sub, strengths=strengths, improvements=improvements
    )


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
