cp ~/*.json /tmp/ 
chmod 644 /tmp/*.json

#2

INSERT INTO таблица SELECT * FROM json_populate_recordset(
    null::таблица,
    pg_read_file('/tmp/таблица.json')::json
);

#3

SELECT
    oi.order_id,
    SUM(
        (oi.quantity * COALESCE((
            SELECT SUM(s.norm_quantity * c.price)
            FROM specifications s
            JOIN components c ON s.component_id = c.component_id
            WHERE s.product_id = oi.product_id
        ), 0))
        +
        (oi.quantity * COALESCE((
            SELECT SUM(po.norm_quantity * o.price)
            FROM product_operations po
            JOIN operations o ON po.operation_id = o.operation_id
            WHERE po.product_id = oi.product_id
        ), 0))
    ) AS total_order_price
FROM order_items oi
WHERE oi.order_id = НОМЕР ЗАКАЗА
GROUP BY oi.order_id
ORDER BY oi.order_id;

#4 main

import hashlib, os, random
from pathlib import Path
from contextlib import closing
import psycopg2, streamlit as st

DB = dict(host=os.getenv("DB_HOST", "localhost"), port=int(os.getenv("DB_PORT", "5432")),
          dbname=os.getenv("DB_NAME", "demo"), user=os.getenv("DB_USER", "postgres"),
          password=os.getenv("DB_PASSWORD", "87654321"))
s = st.session_state
st.title("Вход в систему")

def sql(q, p=()):
    try:
        with closing(psycopg2.connect(**DB)) as c, c, c.cursor() as cur:
            cur.execute(q, p)
            return cur.fetchall() if cur.description else []
    except psycopg2.Error:
        st.error("Ошибка базы данных. Проверьте подключение и повторите действие.")
        st.stop()

def ph(password): return "sha256:" + hashlib.sha256(password.encode()).hexdigest()

def puzzle():
    if not all((Path(__file__).parent / "images" / f"{n}.png").is_file() for n in (1, 2, 3, 4)):
        st.error("Не найдены фрагменты капчи 1.png–4.png в папке images."); st.stop()
    if "tiles" not in s:
        s.tiles = random.sample([1, 2, 3, 4], 4)
        if s.tiles == [1, 2, 3, 4]: s.tiles = [2, 1, 3, 4]
    st.write("Соберите изображение в порядке 1–2–3–4")
    cols = st.columns(2)
    for i, tile in enumerate(s.tiles):
        cols[i % 2].image(str(Path(__file__).parent / "images" / f"{tile}.png"), width=160)
    a = st.selectbox("Первая позиция", [1, 2, 3, 4]) - 1
    b = st.selectbox("Вторая позиция", [1, 2, 3, 4]) - 1
    if st.button("Поменять"):
        s.tiles[a], s.tiles[b] = s.tiles[b], s.tiles[a]
        st.rerun()

if "message" in s: st.success(s.pop("message"))
if "user" not in s:
    puzzle()
    with st.form("login"):
        login = st.text_input("Логин *").strip()
        password = st.text_input("Пароль *", type="password")
        if st.form_submit_button("Войти"):
            if not login or not password: st.warning("Заполните логин и пароль.")
            else:
                row = sql("SELECT password_hash,is_blocked FROM users WHERE login=%s", (login,))
                if not row: st.error("Вы ввели неверный логин или пароль. Пожалуйста проверьте ещё раз введенные данные")
                elif row[0][1]: st.error("Вы заблокированы. Обратитесь к администратору")
                elif s.tiles == [1, 2, 3, 4] and row[0][0] == ph(password):
                    sql("UPDATE users SET failed_attempts=0 WHERE login=%s", (login,))
                    s.user, s.message = login, "Вы успешно авторизовались"
                    st.rerun()
                else:
                    sql("UPDATE users SET failed_attempts=failed_attempts+1, is_blocked=failed_attempts+1>=3 WHERE login=%s", (login,))
                    s.pop("tiles")
                    st.error("Неверный пароль или капча. Проверьте данные и повторите вход.")
    st.stop()

login = s.user
role = sql("SELECT role FROM users WHERE login=%s", (login,))[0][0]
st.write(f"Вы вошли как {login}. Роль: {role}")
if st.button("Выйти"): s.clear(); st.rerun()

if role == "admin":
    st.subheader("Управление пользователями")
    st.table(sql("SELECT login,role,is_blocked FROM users ORDER BY login"))
    with st.form("users"):
        action = st.radio("Действие", ["Добавить", "Изменить", "Разблокировать"])
        target = st.text_input("Логин пользователя *").strip()
        new_password = st.text_input("Новый пароль", type="password")
        new_role = st.selectbox("Роль", ["user", "admin"])
        if st.form_submit_button("Выполнить"):
            if not target: st.warning("Укажите логин пользователя.")
            else:
                exists = bool(sql("SELECT 1 FROM users WHERE login=%s", (target,)))
                if action == "Добавить" and exists: st.error("Такой пользователь уже есть. Укажите другой логин.")
                elif action == "Добавить" and not new_password: st.warning("Укажите пароль нового пользователя.")
                elif action != "Добавить" and not exists: st.warning("Пользователь не найден. Проверьте логин.")
                elif action == "Добавить":
                    sql("INSERT INTO users(login,password_hash,role) VALUES(%s,%s,%s)", (target, ph(new_password), new_role))
                    s.message = "Пользователь добавлен"; st.rerun()
                elif action == "Разблокировать":
                    sql("UPDATE users SET is_blocked=FALSE,failed_attempts=0 WHERE login=%s", (target,))
                    s.message = "Пользователь разблокирован"; st.rerun()
                elif target == login and new_role != "admin": st.warning("Нельзя снять свою роль администратора.")
                else:
                    sql("UPDATE users SET role=%s WHERE login=%s", (new_role, target))
                    if new_password: sql("UPDATE users SET password_hash=%s WHERE login=%s", (ph(new_password), target))
                    s.message = "Данные пользователя изменены"; st.rerun()
#ЗАПУСК streamlit run main.py

#5 api

#ДОП ТАБЛИЦЫ: users (login vch, password_hash vch, role vch, is_blocked vch, failed_attempts int), notes(id int, title text nn, content text nn, id_user vch FK, created_at date nn)

import os
from contextlib import closing

import psycopg2
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

DB = dict(host=os.getenv(“API_DB_HOST”, “localhost”),
          port=int(os.getenv(“API_DB_PORT”, “5432”)),
          dbname=os.getenv(“API_DB_NAME”, “demo”),
          user=os.getenv(“API_DB_USER”, “postgres”),
          password=os.getenv(“API_DB_PASSWORD”, “ВАШ_ПАРОЛЬ”),
          connect_timeout=3)
app = FastAPI(title=”API заметок”)

@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=400, content={“error”: “Некорректный запрос”})

@app.get(“/notes”)
def get_notes(login: str | None = None, limit: int = 50):
    if not 1 <= limit <= 200:
        return JSONResponse(status_code=400, content={“error”: “Неверный limit”})
    try:
        with closing(psycopg2.connect(**DB)) as conn, conn.cursor() as cur:
            cur.execute(“””SELECT n.id, n.title || ‘ – ‘ || u.login, n.content,
                                  to_char(n.created_at, ‘DD.MM.YYYY’)
                           FROM notes n JOIN users u ON u.login = n.id_user
                           WHERE (%s::text IS NULL OR u.login = %s)
                           ORDER BY n.id LIMIT %s”””, (login, login, limit))
            return [dict(zip((“id”, “title_user”, “content”, “formatted_date”), row))
                    for row in cur.fetchall()]
    except Exception:
        return JSONResponse(status_code=500, content={“error”: “Ошибка базы данных”})
#ЗАПУСК python -m venv venv
	#pip install -r requirements.txt
	#export API_DB_PASSWORD = ‘87654321’
	#python -m uvicorn api:app –host 127.0.0.1 –port 8000
#requirements.txt
#streamlit
#fastapi
#uvicorn
#psycopg2-binary