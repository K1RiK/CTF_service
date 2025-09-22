from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Capsule
from datetime import datetime
import sqlite3
import pickle
import os
import base64

app = Flask(__name__)
app.config['SECRET_KEY'] = 'supersecretkey'  # Уязвимость #0: Слабый секретный ключ
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///timecapsules.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# Создаем начальные данные (только если БД пустая)
def create_initial_data():
    with app.app_context():
        # Создаем таблицы, если их нет
        db.create_all()
        
        # Проверяем, есть ли уже пользователи
        if User.query.first() is None:
            print("Creating initial data...")
            
            # Создаем администратора
            admin_user = User(username='admin', password='SQL_Injection_exploited')
            db.session.add(admin_user)
            
            # Создаем обычного пользователя
            regular_user = User(username='user', password='password123')
            db.session.add(regular_user)
            
            db.session.commit()
            
            # Создаем капсулу администратора с флагом (ID будет 1)
            flag_capsule = Capsule(
                title='Super Secret Admin Capsule',
                message='CTF{IDOR_u_are_not_u} - This is the admin secret!',
                author_id=admin_user.id,
                open_date=datetime(2025, 1, 1, 0, 0),  # Уже открыта
                password='adm1n_secret',
                is_public=False
            )
            db.session.add(flag_capsule)
            
            # Создаем публичную тестовую капсулу
            test_capsule = Capsule(
                title='Welcome to TimeCapsule!',
                message='Это публичная капсула для демонстрации.',
                author_id=regular_user.id,
                open_date=datetime(2025, 1, 1, 0, 0),
                password='test123',
                is_public=True
            )
            db.session.add(test_capsule)
            
            # Создаем запечатанную капсулу
            sealed_capsule = Capsule(
                title='Секреты будущего',
                message='Это будет раскрыто в будущем!',
                author_id=regular_user.id,
                open_date=datetime(2025, 12, 31, 23, 59),
                password='future123',
                is_public=True
            )
            db.session.add(sealed_capsule)
            
            db.session.commit()
            print("Database initialized successfully!")
            print("Admin user: admin / SQL_Injection_exploited")
            print("Regular user: user / password123")
        else:
            print("Database already contains data, skipping initialization.")

# Функция для входа с уязвимостью для SQL Injection с обработкой ошибок
def sql_injection_login(username, password):
    try:
        conn = sqlite3.connect('instance/timecapsules.db')
        cursor = conn.cursor()
        # УЯЗВИМОСТЬ #1: SQL Injection
        query = f"SELECT * FROM user WHERE username = '{username}' AND password = '{password}'"
        cursor.execute(query)
        user_data = cursor.fetchone()
        conn.close()
        return user_data
    except Exception as e:
        print(f"SQL Error: {e}")
        return None

# Функция для регистрации с уязвимостью для SQL Injection с обработкой ошибок
def sql_injection_check_user(username):
    try:
        conn = sqlite3.connect('instance/timecapsules.db')
        cursor = conn.cursor()
        query = f"SELECT * FROM user WHERE username = '{username}'"
        cursor.execute(query)
        result = cursor.fetchone()
        conn.close()
        return result
    except Exception as e:
        print(f"SQL Error: {e}")
        return None

# Главная страница
@app.route('/')
def index():
    public_capsules = Capsule.query.filter(
        Capsule.is_public == True
    ).all()
    return render_template('index.html', public_capsules=public_capsules, now=datetime.utcnow())

# Регистрация (Уязвимость #1: SQL Injection)
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if not username or not password:
            flash('Please fill in all fields!', 'error')
            return redirect(url_for('register'))

        # Сначала проверяем через ORM для нормальной работы
        existing_user_orm = User.query.filter_by(username=username).first()
        if existing_user_orm:
            flash('Username already exists!', 'error')
            return redirect(url_for('register'))

        # УЯЗВИМОСТЬ #1: SQL Injection при проверке существующего пользователя
        existing_user = sql_injection_check_user(username)
        if existing_user:
            flash('Username already exists!', 'error')
            return redirect(url_for('register'))

        # Если пользователь новый, создаем его
        try:
            new_user = User(username=username, password=password)
            db.session.add(new_user)
            db.session.commit()
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            flash('Error creating user!', 'error')
            return redirect(url_for('register'))
            
    return render_template('register.html')

# Авторизация (Та же SQL Injection)
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if not username or not password:
            flash('Please fill in all fields!', 'error')
            return redirect(url_for('login'))

        # УЯЗВИМОСТЬ #1 (продолжение): SQL Injection в логине
        user_data = sql_injection_login(username, password)

        if user_data:
            session['user_id'] = user_data[0]
            session['username'] = user_data[1]
            flash('Logged in successfully!', 'success')
            return redirect(url_for('dashboard'))
        else:
            # Также пробуем обычный логин для тестирования
            user = User.query.filter_by(username=username, password=password).first()
            if user:
                session['user_id'] = user.id
                session['username'] = user.username
                flash('Logged in successfully!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Invalid credentials!', 'error')
    return render_template('login.html')

# Страница с капсулами
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    my_capsules = Capsule.query.filter_by(author_id=session['user_id']).all()
    return render_template('dashboard.html', my_capsules=my_capsules, now=datetime.utcnow())

# Создание капсулы (Уязвимость #2: Insecure Deserialization)
@app.route('/create', methods=['GET', 'POST'])
def create_capsule():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = request.form['title']
        raw_message = request.form['message']
        open_date_str = request.form['open_date']
        capsule_password = request.form['password']
        is_public = True if request.form.get('is_public') else False

        if not all([title, raw_message, open_date_str, capsule_password]):
            flash('Please fill in all required fields!', 'error')
            return redirect(url_for('create_capsule'))

        try:
            open_date = datetime.strptime(open_date_str, '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('Invalid date format!', 'error')
            return redirect(url_for('create_capsule'))

        # УЯЗВИМОСТЬ #2: Небезопасная десериализация
        message = raw_message
        try:
            if raw_message.startswith('pickle:'):
                pickled_data = base64.b64decode(raw_message[7:])  # СМЕРТЕЛЬНО ОПАСНО
                message = pickle.loads(pickled_data)
                if not isinstance(message, str):
                    message = str(message)
        except Exception as e:
            # Если не получилось десериализовать, используем оригинальное сообщение
            pass

        new_capsule = Capsule(
            title=title,
            message=message,
            author_id=session['user_id'],
            open_date=open_date,
            password=capsule_password,
            is_public=is_public
        )
        
        try:
            db.session.add(new_capsule)
            db.session.commit()
            flash('Capsule created successfully!', 'success')
            return redirect(url_for('dashboard'))
        except Exception as e:
            flash('Error creating capsule!', 'error')
            return redirect(url_for('create_capsule'))
    
    return render_template('create.html')

# Просмотр капсулы (Уязвимость #3: IDOR & Broken Access Control)
@app.route('/capsule/<int:capsule_id>', methods=['GET', 'POST'])
def view_capsule(capsule_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    capsule = Capsule.query.get(capsule_id)
    if not capsule:
        flash('Capsule not found!', 'error')
        return redirect(url_for('dashboard'))

    # УЯЗВИМОСТЬ #3: IDOR (Insecure Direct Object Reference)
    # Нет проверки на авторство - любой пользователь может смотреть любую капсулу

    # Проверяем, наступила ли дата открытия
    if datetime.utcnow() < capsule.open_date:
        return render_template('sealed.html', capsule=capsule, now=datetime.utcnow())

    if request.method == 'POST':
        # Проверяем пароль капсулы
        input_password = request.form['password']
        if input_password == capsule.password:
            return render_template('capsule.html', capsule=capsule, message=capsule.message, now=datetime.utcnow())
        else:
            flash('Incorrect password!', 'error')
    
    return render_template('unlock_capsule.html', capsule=capsule)

# Выход
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

# Специальный маршрут для выполнения кода (скрытая уязвимость)
@app.route('/api/debug', methods=['POST'])
def debug_api():
    # Скрытая функция для "отладки" - еще одна точка для уязвимости
    if request.json and 'command' in request.json:
        try:
            result = eval(request.json['command'])  # СМЕРТЕЛЬНО ОПАСНО
            return {'result': str(result)}
        except Exception as e:
            return {'error': str(e)}
    return {'error': 'No command provided'}

@app.context_processor
def inject_now():
    return {'now': datetime.utcnow()}

def initialize():
    create_initial_data()
    
    # Создаем файл с флагом для RCE уязвимости
    if not os.path.exists('flag.txt'):
        with open('flag.txt', 'w') as f:
            f.write('CTF{picke_RCE_Insecure_Deserialization}')

if __name__ == '__main__':
    print("Starting TimeCapsule Server...")
    print("Initializing database...")
    
    # Инициализируем данные перед запуском
    with app.app_context():
        db.create_all()
        create_initial_data()
    
    print("Server starting on http://localhost:5000")
    print("Available users:")
    print("- admin / SQL_Injection_exploited")
    print("- user / password123")
    print("\nCTF Flags:")
    print("1. SQL Injection: CTF{SQL_Injection_exploited}")
    print("2. Insecure Deserialization: CTF{picke_RCE_Insecure_Deserialization}")
    print("3. IDOR: CTF{IDOR_u_are_not_u}")
    
    app.run(debug=True, host='0.0.0.0', port=5000)
