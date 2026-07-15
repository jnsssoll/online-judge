"""
교사 계정을 생성하는 커맨드라인 스크립트.

사용법:
    python create_teacher.py <아이디> <비밀번호> <이름>

예:
    python create_teacher.py kimteacher mypassword123 "김정보"

Render 등 클라우드에 배포한 경우, 대시보드의 Shell 탭에서 동일하게 실행하면 됩니다.
"""
import sys

from app import app
from models import db, User


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)

    username, password, name = sys.argv[1], sys.argv[2], sys.argv[3]

    with app.app_context():
        if User.query.filter_by(username=username).first():
            print(f"이미 '{username}' 계정이 존재합니다.")
            sys.exit(1)

        user = User(username=username, name=name, role="teacher")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        print(f"교사 계정이 생성되었습니다: {username} ({name})")


if __name__ == "__main__":
    main()
