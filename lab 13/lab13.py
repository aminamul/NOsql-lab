
import getpass
from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError
from pprint import pprint

# ==========================================
# ЛАБОРАТОРНАЯ РАБОТА №13
# Настройка ролей и проверка минимальных привилегий
# Вариант №1: Деканат
# MongoDB + Python
# ==========================================

HOST = "localhost"
PORT = 27017
DB_NAME = "university_lab13"

print("=" * 65)
print("ЛАБОРАТОРНАЯ РАБОТА №13")
print("НАСТРОЙКА РОЛЕЙ И ПРОВЕРКА МИНИМАЛЬНЫХ ПРИВИЛЕГИЙ")
print("Вариант №1 — Деканат")
print("=" * 65)

# ==========================================
# 1. ПОДКЛЮЧЕНИЕ АДМИНИСТРАТОРА
# ==========================================

print("\n[1] Подключение администратора MongoDB")

admin_user = input("Логин администратора MongoDB [admin]: ").strip() or "admin"
admin_password = getpass.getpass("Пароль администратора: ")

try:
    admin_client = MongoClient(
        HOST,
        PORT,
        username=admin_user,
        password=admin_password,
        authSource="admin",
        serverSelectionTimeoutMS=5000
    )

    admin_client.admin.command("ping")
    print("[OK] Подключение администратора успешно!")

except PyMongoError as error:
    print("[ОШИБКА] Не удалось подключиться к MongoDB.")
    print("Проверь MongoDB, логин, пароль и наличие прав администратора.")
    print(error)
    raise SystemExit

db = admin_client[DB_NAME]

# ==========================================
# 2. СОЗДАНИЕ КОЛЛЕКЦИЙ И ТЕСТОВЫХ ДАННЫХ
# ==========================================

print("\n[2] Создание учебной базы и коллекций")

collections = ["students", "grades", "audit_events"]

for collection in collections:
    if collection not in db.list_collection_names():
        db.create_collection(collection)
        print(f"[OK] Создана коллекция: {collection}")
    else:
        print(f"[INFO] Коллекция уже существует: {collection}")

# 10 синтетических студентов
students_data = [
    {"studentId": 1001, "name": "Aidar", "group": "IS-31"},
    {"studentId": 1002, "name": "Dana", "group": "IS-32"},
    {"studentId": 1003, "name": "Arman", "group": "IS-31"},
    {"studentId": 1004, "name": "Amina", "group": "IS-32"},
    {"studentId": 1005, "name": "Dias", "group": "IS-33"},
    {"studentId": 1006, "name": "Alina", "group": "IS-31"},
    {"studentId": 1007, "name": "Maksat", "group": "IS-33"},
    {"studentId": 1008, "name": "Samat", "group": "IS-32"},
    {"studentId": 1009, "name": "Madina", "group": "IS-31"},
    {"studentId": 1010, "name": "Askar", "group": "IS-33"}
]

for student in students_data:
    db.students.update_one(
        {"studentId": student["studentId"]},
        {"$set": student},
        upsert=True
    )

# Защищённые оценки
grades_data = [
    {"studentId": 1001, "course": "NoSQL", "grade": 90},
    {"studentId": 1002, "course": "Database", "grade": 85},
    {"studentId": 1003, "course": "Python", "grade": 95}
]

for grade in grades_data:
    db.grades.update_one(
        {"studentId": grade["studentId"]},
        {"$set": grade},
        upsert=True
    )

# Журнал событий
db.audit_events.update_one(
    {"event": "initialization"},
    {"$set": {
        "event": "initialization",
        "source": "lab13",
        "status": "database_created"
    }},
    upsert=True
)

print("[OK] Добавлено 10 тестовых студентов.")
print("[OK] Подготовлена защищённая коллекция grades.")
print("[OK] Подготовлен журнал audit_events.")

# ==========================================
# 3. СОЗДАНИЕ ПОЛЬЗОВАТЕЛЬСКИХ РОЛЕЙ
# ==========================================

print("\n[3] Создание ролей RBAC")

roles = {
    "viewer": [
        {
            "resource": {
                "db": DB_NAME,
                "collection": "students"
            },
            "actions": ["find"]
        }
    ],

    "editor": [
        {
            "resource": {
                "db": DB_NAME,
                "collection": "students"
            },
            "actions": ["find", "insert", "update"]
        }
    ],

    "auditor": [
        {
            "resource": {
                "db": DB_NAME,
                "collection": "audit_events"
            },
            "actions": ["find"]
        }
    ]
}

for role_name, privileges in roles.items():
    role_info = db.command({"rolesInfo": role_name})

    if role_info.get("roles"):
        db.command({
            "updateRole": role_name,
            "privileges": privileges,
            "roles": []
        })
        print(f"[OK] Обновлена роль: {role_name}")
    else:
        db.command({
            "createRole": role_name,
            "privileges": privileges,
            "roles": []
        })
        print(f"[OK] Создана роль: {role_name}")

# ==========================================
# 4. СОЗДАНИЕ ПОЛЬЗОВАТЕЛЕЙ
# ==========================================

print("\n[4] Создание пользователей")

users = [
    ("viewer13", "viewer"),
    ("editor13", "editor"),
    ("auditor13", "auditor")
]

user_passwords = {}

for username, role_name in users:
    print(f"\nНастройка пользователя: {username}")
    password = getpass.getpass("Введите пароль: ")
    password_repeat = getpass.getpass("Повторите пароль: ")

    if not password or password != password_repeat:
        print("[ОШИБКА] Пароли пустые или не совпадают.")
        raise SystemExit

    user_passwords[username] = password

    user_info = db.command({"usersInfo": username})

    if user_info.get("users"):
        db.command({
            "updateUser": username,
            "pwd": password,
            "roles": [
                {"role": role_name, "db": DB_NAME}
            ]
        })
        print(f"[OK] Пользователь {username} обновлён.")
    else:
        db.command({
            "createUser": username,
            "pwd": password,
            "roles": [
                {"role": role_name, "db": DB_NAME}
            ]
        })
        print(f"[OK] Пользователь {username} создан.")

# ==========================================
# 5. МАТРИЦА ДОСТУПА
# ==========================================

print("\n[5] Матрица разграничения доступа")

print("""
+-----------+-----------+-----------+-------------+
| Роль      | students  | grades    | audit_events|
+-----------+-----------+-----------+-------------+
| viewer    | Чтение    | Запрещено | Запрещено   |
| editor    | Запись    | Запрещено | Запрещено   |
| auditor   | Запрещено | Запрещено | Чтение      |
+-----------+-----------+-----------+-------------+

Примечание:
editor имеет право find, insert и update.
Право remove намеренно не предоставляется.
""")

# ==========================================
# 6. ФУНКЦИЯ ПРОВЕРКИ ДОСТУПА
# ==========================================

print("\n[6] Начало проверки разрешений")

results = {
    "allowed": 0,
    "denied": 0,
    "failed": 0
}


def check_test(client, username, description, operation, expected):
    print(f"\nПользователь: {username}")
    print(f"Тест: {description}")

    try:
        operation(client[DB_NAME])

        if expected == "allow":
            print("[PASS] Операция разрешена, как и ожидалось.")
            results["allowed"] += 1
        else:
            print("[FAIL] Операция неожиданно разрешена!")
            results["failed"] += 1

    except OperationFailure as error:
        if error.code == 13 and expected == "deny":
            print("[PASS] Получен Unauthorized — доступ запрещён.")
            results["denied"] += 1
        else:
            print("[FAIL] Неожиданная ошибка:", error)
            results["failed"] += 1

    except PyMongoError as error:
        print("[FAIL] Ошибка MongoDB:", error)
        results["failed"] += 1


# ==========================================
# 7. ПОДКЛЮЧЕНИЕ ПОЛЬЗОВАТЕЛЕЙ И ТЕСТЫ
# ==========================================

clients = {}

for username, role_name in users:
    clients[username] = MongoClient(
        HOST,
        PORT,
        username=username,
        password=user_passwords[username],
        authSource=DB_NAME,
        serverSelectionTimeoutMS=5000
    )

    clients[username].admin.command("ping")

# ---------- VIEWER ----------

viewer = clients["viewer13"]

check_test(
    viewer, "viewer13",
    "Чтение студентов — разрешено",
    lambda d: d.students.find_one({"studentId": 1001}),
    "allow"
)

check_test(
    viewer, "viewer13",
    "Чтение списка студентов — разрешено",
    lambda d: list(d.students.find().limit(3)),
    "allow"
)

check_test(
    viewer, "viewer13",
    "Добавление студента — запрещено",
    lambda d: d.students.insert_one({
        "studentId": 9001,
        "name": "Test",
        "group": "IS-31"
    }),
    "deny"
)

check_test(
    viewer, "viewer13",
    "Чтение оценок — запрещено",
    lambda d: d.grades.find_one(),
    "deny"
)

# ---------- EDITOR ----------

editor = clients["editor13"]

check_test(
    editor, "editor13",
    "Чтение студентов — разрешено",
    lambda d: d.students.find_one({"studentId": 1001}),
    "allow"
)

check_test(
    editor, "editor13",
    "Добавление студента — разрешено",
    lambda d: d.students.insert_one({
        "studentId": 9001,
        "name": "TestEditor",
        "group": "IS-31"
    }),
    "allow"
)

check_test(
    editor, "editor13",
    "Изменение данных студента — разрешено",
    lambda d: d.students.update_one(
        {"studentId": 9001},
        {"$set": {"group": "IS-32"}}
    ),
    "allow"
)

check_test(
    editor, "editor13",
    "Удаление студента — запрещено",
    lambda d: d.students.delete_one({"studentId": 9001}),
    "deny"
)

check_test(
    editor, "editor13",
    "Чтение оценок — запрещено",
    lambda d: d.grades.find_one(),
    "deny"
)

# ---------- AUDITOR ----------

auditor = clients["auditor13"]

check_test(
    auditor, "auditor13",
    "Чтение журнала событий — разрешено",
    lambda d: d.audit_events.find_one(),
    "allow"
)

check_test(
    auditor, "auditor13",
    "Чтение списка событий — разрешено",
    lambda d: list(d.audit_events.find()),
    "allow"
)

check_test(
    auditor, "auditor13",
    "Добавление события — запрещено",
    lambda d: d.audit_events.insert_one({
        "event": "unauthorized_test"
    }),
    "deny"
)

check_test(
    auditor, "auditor13",
    "Чтение студентов — запрещено",
    lambda d: d.students.find_one(),
    "deny"
)

# ==========================================
# 8. ИТОГИ ТЕСТИРОВАНИЯ
# ==========================================

print("\n" + "=" * 65)
print("ИТОГОВЫЕ РЕЗУЛЬТАТЫ ЛАБОРАТОРНОЙ РАБОТЫ №13")
print("=" * 65)

print(f"Разрешённые операции: {results['allowed']}")
print(f"Запрещённые операции: {results['denied']}")
print(f"Ошибки тестирования: {results['failed']}")

total = sum(results.values())

print(f"Всего выполнено проверок: {total}")

if results["failed"] == 0 and total >= 8:
    print("\n[УСПЕХ] Проверки завершены успешно!")
    print("Принцип минимальных привилегий реализован.")
else:
    print("\n[ВНИМАНИЕ] Не все проверки завершились успешно.")
    print("Проверь настройки ролей и подключения.")

# ==========================================
# 9. ПРОСМОТР РЕЗУЛЬТАТОВ И ЗАКРЫТИЕ
# ==========================================

print("\n[9] Проверка количества документов")

print("Количество студентов:", db.students.count_documents({}))
print("Количество оценок:", db.grades.count_documents({}))
print("Количество событий:", db.audit_events.count_documents({}))

print("\nПользовательские роли:")
pprint(db.command({"rolesInfo": 1})["roles"])

for client in clients.values():
    client.close()

admin_client.close()

print("\nВсе подключения закрыты.")
print("ЛАБОРАТОРНАЯ РАБОТА №13 ЗАВЕРШЕНА.")
