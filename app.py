# app.py - Сервисный центр для шеринговых самокатов
import os
from flask import Flask, render_template_string, request, redirect, url_for, abort
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///service.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# === Модели ===

class Technician(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), default="technician")  # technician, inspector

class Scooter(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    serial_number = db.Column(db.String(50), unique=True, nullable=False)
    model = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(30), default="Принят на приёмке")
    current_technician_id = db.Column(db.Integer, db.ForeignKey('technician.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())

    current_technician = db.relationship('Technician', foreign_keys=[current_technician_id])
    log_entries = db.relationship('RepairLog', backref='scooter', lazy=True)

class RepairLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    scooter_id = db.Column(db.Integer, db.ForeignKey('scooter.id'), nullable=False)
    technician_id = db.Column(db.Integer, db.ForeignKey('technician.id'), nullable=False)
    action = db.Column(db.String(50), nullable=False)  # "приём", "взят в работу", "сдан на проверку", "доработка", "выпущен"
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())

    technician = db.relationship('Technician', backref='actions')

# === Создаём таблицы при запуске ===
with app.app_context():
    db.create_all()

    # Создадим тестовых техников, если их нет
    if Technician.query.count() == 0:
        inspector = Technician(name="Мастер-приёмщик", role="inspector")
        tech1 = Technician(name="Иван Петров", role="technician")
        tech2 = Technician(name="Алексей Сидоров", role="technician")
        db.session.add_all([inspector, tech1, tech2])
        db.session.commit()

# === HTML Шаблоны ===

INDEX = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>🔧 Сервис самокатов</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
        
<body>
    <div class="container mt-4">
        <h1>🔧 Сервисный центр (шеринг)</h1>
        <hr>

                <h3>Добавить самокат (по приёму)</h3>
        <div class="mb-4">
            <button type="button" class="btn btn-outline-secondary mb-2" onclick="startCamera()">📷 Сканировать QR-код</button>
            <div id="qr-reader" style="width: 100%; max-width: 500px; display: none;"></div>
            <div id="qr-result" class="alert alert-info mt-2" style="display: none;">
                Найден QR: <strong><span id="qr-text"></span></strong>
            </div>
        </div>

        <form id="addScooterForm" method="POST" action="/scooter/add" class="mb-4">
            <div class="row g-3">
                <div class="col-md-4">
                    <input type="text" name="serial_number" id="serial_number" class="form-control" placeholder="Серийный номер (QR)" required>
                </div>
                <div class="col-md-4">
                    <input type="text" name="model" class="form-control" placeholder="Модель" required>
                </div>
                <div class="col-md-4">
                    <button type="submit" class="btn btn-primary">➕ Принять на приёмке</button>
                </div>
            </div>
        </form>


        <h3>Текущие самокаты</h3>
        <table class="table table-striped">
            <thead>
                <tr>
                    <th>Самокат</th>
                    <th>Модель</th>
                    <th>Статус</th>
                    <th>Техник</th>
                    <th>Последнее действие</th>
                    <th>Действия</th>
                </tr>
            </thead>
            <tbody>
                {% for s in scooters %}
                <tr>
                    <td><strong>{{ s.serial_number }}</strong></td>
                    <td>{{ s.model }}</td>
                    <td>
                        <span class="badge 
                            {% if s.status == 'Готов к эксплуатации' %}bg-success
                            {% elif s.status == 'На проверке' or s.status == 'Принят на приёмке' %}bg-warning text-dark
                            {% elif s.status == 'Требует доработки' %}bg-danger
                            {% else %}bg-info text-dark
                            {% endif %}">
                            {{ s.status }}
                        </span>
                    </td>
                    <td>{{ s.current_technician.name if s.current_technician else '—' }}</td>
                    <td>{{ s.log_entries[-1].created_at.strftime('%d.%m %H:%M') if s.log_entries else '—' }}</td>
                    <td>
                        {% if s.status == 'Принят на приёмке' %}
                            <a href="/work/start/{{ s.id }}" class="btn btn-sm btn-info">🔧 Взять в работу</a>
                        {% elif s.status == 'В ремонте' %}
                            <a href="/work/submit/{{ s.id }}" class="btn btn-sm btn-warning">📤 Сдать на проверку</a>
                        {% elif s.status == 'На проверке' %}
                            <a href="/work/approve/{{ s.id }}" class="btn btn-sm btn-success">✅ Выпустить</a>
                            <a href="/work/return/{{ s.id }}" class="btn btn-sm btn-danger">❌ Вернуть на доработку</a>
                        {% elif s.status == 'Требует доработки' %}
                            <a href="/work/start/{{ s.id }}" class="btn btn-sm btn-info">🔧 Исправить</a>
                        {% endif %}
                    </td>
                </tr>
                {% else %}
                <tr><td colspan="6">Нет самокатов. Принимайте первый.</td></tr>
                {% endfor %}
            </tbody>
        </table>

        <h3>Техники</h3>
        <div class="list-group mb-4">
            {% for t in technicians %}
            <div class="list-group-item">
                <strong>{{ t.name }}</strong>
                <span class="badge bg-secondary float-end">{{ t.role }}</span>
            </div>
            {% endfor %}
        </div>
    </div>
        <!-- Скрипт для QR-сканера -->
        <script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
        <script>
            function startCamera() {
                const reader = new Html5Qrcode("qr-reader");
                const resultDiv = document.getElementById("qr-result");
                const resultText = document.getElementById("qr-text");
                const serialInput = document.getElementById("serial_number");

                const qrReader = document.getElementById("qr-reader");
                qrReader.style.display = "block";

                Html5Qrcode.getCameras().then(devices => {
                    if (devices && devices.length > 0) {
                        const cameraId = devices[0].id;
                        reader.start(
                            cameraId,
                            { fps: 10, qrbox: 250 },
                            qrCodeMessage => {
                                resultDiv.style.display = "block";
                                resultText.innerText = qrCodeMessage;
                                serialInput.value = qrCodeMessage;
                                reader.stop().then(() => {
                                    qrReader.style.display = "none";
                                });
                            },
                            errorMessage => {
                                console.log("Ошибка сканирования:", errorMessage);
                            }
                        );
                    } else {
                        alert("Камера не найдена");
                    }
                }).catch(err => {
                    console.error("Ошибка камеры:", err);
                    alert("Не удалось получить доступ к камере");
                });
            }
        </script>
</body>
</html>
"""

# === Маршруты ===

@app.route('/')
def index():
    scooters = Scooter.query.all()
    technicians = Technician.query.all()
    return render_template_string(INDEX, scooters=scooters, technicians=technicians)

@app.route('/scooter/add', methods=['POST'])
def add_scooter():
    serial = request.form['serial_number'].strip()
    model = request.form['model'].strip()

    existing = Scooter.query.filter_by(serial_number=serial).first()
    if existing:
        return f"<p>Самокат с номером {serial} уже в системе. <a href='/'>Назад</a></p>"

    scooter = Scooter(serial_number=serial, model=model, status="Принят на приёмке")
    db.session.add(scooter)
    db.session.commit()

    # Запись в журнал: приём
    log = RepairLog(
        scooter_id=scooter.id,
        technician_id=Technician.query.filter_by(role="inspector").first().id,
        action="приём",
        notes="Самокат принят на приёмке"
    )
    db.session.add(log)
    db.session.commit()

    return redirect('/')

@app.route('/work/start/<int:scooter_id>')
def start_work(scooter_id):
    scooter = Scooter.query.get_or_404(scooter_id)
    if scooter.status in ['Принят на приёмке', 'Требует доработки']:
        return render_template_string("""
        <h3>🔧 Взять самокат в работу</h3>
        <form method="POST" action="/work/start/save/{{ scooter_id }}">
            <p><strong>{{ scooter.serial_number }}</strong> — {{ scooter.model }}</p>
            <div class="mb-3">
                <label>Техник</label>
                <select name="technician_id" class="form-control" required>
                    {% for t in technicians if t.role == 'technician' %}
                    <option value="{{ t.id }}">{{ t.name }}</option>
                    {% endfor %}
                </select>
            </div>
            <button type="submit" class="btn btn-success">Взять в работу</button>
            <a href="/" class="btn btn-secondary">Отмена</a>
        </form>
        """, scooter=scooter, scooter_id=scooter_id, technicians=Technician.query.all())
    return redirect('/')



@app.route('/work/start/save/<int:scooter_id>', methods=['POST'])
def save_start_work(scooter_id):
    scooter = Scooter.query.get_or_404(scooter_id)
    tech_id = int(request.form['technician_id'])

    scooter.status = "В ремонте"
    scooter.current_technician_id = tech_id
    db.session.commit()

    log = RepairLog(
        scooter_id=scooter.id,
        technician_id=tech_id,
        action="взят в работу",
        notes="Техник начал ремонт"
    )
    db.session.add(log)
    db.session.commit()

    return redirect('/')

@app.route('/work/submit/<int:scooter_id>')
def submit_for_check(scooter_id):
    scooter = Scooter.query.get_or_404(scooter_id)
    if scooter.status == "В ремонте":
        scooter.status = "На проверке"
        db.session.commit()

        log = RepairLog(
            scooter_id=scooter.id,
            technician_id=scooter.current_technician_id,
            action="сдан на проверку",
            notes="Ожидает тестирования"
        )
        db.session.add(log)
        db.session.commit()
    return redirect('/')

@app.route('/work/approve/<int:scooter_id>')
def approve(scooter_id):
    scooter = Scooter.query.get_or_404(scooter_id)
    if scooter.status == "На проверке":
        scooter.status = "Готов к эксплуатации"
        scooter.current_technician_id = None
        db.session.commit()

        inspector_id = Technician.query.filter_by(role="inspector").first().id
        log = RepairLog(
            scooter_id=scooter.id,
            technician_id=inspector_id,
            action="выпущен",
            notes="Прошёл финальную проверку"
        )
        db.session.add(log)
        db.session.commit()
    return redirect('/')

@app.route('/work/return/<int:scooter_id>')
def return_for_fix(scooter_id):
    scooter = Scooter.query.get_or_404(scooter_id)
    if scooter.status == "На проверке":
        scooter.status = "Требует доработки"
        # current_technician остаётся тем же
        db.session.commit()

        inspector_id = Technician.query.filter_by(role="inspector").first().id
        log = RepairLog(
            scooter_id=scooter.id,
            technician_id=inspector_id,
            action="доработка",
            notes="Требует исправления: [указать в реальности]"
        )
        db.session.add(log)
        db.session.commit()
    return redirect('/')

@app.route('/scooter/log/<int:scooter_id>')
def scooter_log(scooter_id):
    scooter = Scooter.query.get_or_404(scooter_id)
    log = sorted(scooter.log_entries, key=lambda x: x.created_at, reverse=True)
    return render_template_string("""
    <div class="container mt-4">
        <h3>История самоката {{ scooter.serial_number }}</h3>
        <a href="/" class="btn btn-secondary mb-3">← Назад</a>
        <table class="table table-bordered">
            <thead>
                <tr>
                    <th>Дата</th>
                    <th>Действие</th>
                    <th>Техник</th>
                    <th>Комментарий</th>
                </tr>
            </thead>
            <tbody>
                {% for entry in log %}
                <tr>
                    <td>{{ entry.created_at.strftime('%d.%m.%Y %H:%M') }}</td>
                    <td>{{ entry.action }}</td>
                    <td>{{ entry.technician.name }}</td>
                    <td>{{ entry.notes }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
    """, scooter=scooter, log=log)

# === Запуск сервера ===
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
