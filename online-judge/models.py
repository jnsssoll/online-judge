import secrets
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def gen_join_code():
    return secrets.token_hex(3).upper()  # 6자리 코드, 예: A1B2C3


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(64), nullable=False)
    role = db.Column(db.String(16), nullable=False)  # 'teacher' or 'student'
    class_id = db.Column(db.Integer, db.ForeignKey("class_room.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    submissions = db.relationship("Submission", backref="student", lazy=True)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class ClassRoom(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)  # 예: "2학년 3반"
    join_code = db.Column(db.String(12), unique=True, nullable=False, default=gen_join_code)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    students = db.relationship(
        "User", backref="class_room", lazy=True, foreign_keys="User.class_id"
    )
    teacher = db.relationship("User", foreign_keys=[teacher_id])


class Problem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(128), nullable=False)
    description = db.Column(db.Text, nullable=False)
    sample_input = db.Column(db.Text, nullable=True)
    sample_output = db.Column(db.Text, nullable=True)
    model_answer = db.Column(db.Text, nullable=True)  # 교사용 모범답안 (선택, AI 참고자료)
    rubric = db.Column(db.Text, nullable=True)  # 채점 기준 (선택)
    max_score = db.Column(db.Integer, default=100)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    assignments = db.relationship("ProblemAssignment", backref="problem", lazy=True, cascade="all, delete-orphan")
    submissions = db.relationship("Submission", backref="problem", lazy=True, cascade="all, delete-orphan")


class ProblemAssignment(db.Model):
    """문제를 특정 학급에 배정 (한 문제를 여러 반에 낼 수 있음)"""
    id = db.Column(db.Integer, primary_key=True)
    problem_id = db.Column(db.Integer, db.ForeignKey("problem.id"), nullable=False)
    class_id = db.Column(db.Integer, db.ForeignKey("class_room.id"), nullable=False)
    due_date = db.Column(db.DateTime, nullable=True)

    class_room = db.relationship("ClassRoom", backref="assignments")


class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    problem_id = db.Column(db.Integer, db.ForeignKey("problem.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    code = db.Column(db.Text, nullable=False)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)

    ai_verdict = db.Column(db.String(16), nullable=True)  # 정답 / 부분정답 / 오답 / 오류
    ai_score = db.Column(db.Integer, nullable=True)
    ai_feedback = db.Column(db.Text, nullable=True)  # 사람이 읽는 종합 피드백
    ai_strengths = db.Column(db.Text, nullable=True)  # JSON 문자열 리스트
    ai_improvements = db.Column(db.Text, nullable=True)  # JSON 문자열 리스트
    ai_style_feedback = db.Column(db.Text, nullable=True)
    ai_raw = db.Column(db.Text, nullable=True)  # 원본 응답 백업

    teacher_score = db.Column(db.Integer, nullable=True)  # 교사가 점수를 수정한 경우
    teacher_comment = db.Column(db.Text, nullable=True)

    @property
    def final_score(self):
        return self.teacher_score if self.teacher_score is not None else self.ai_score
