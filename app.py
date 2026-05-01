import eventlet
eventlet.monkey_patch()
import os
import uuid
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_socketio import SocketIO, emit
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from models import db, User, Incident, Comment, SafeWalk, ChatMessage, Friendship, PrivateMessage, Group, GroupMessage, IncidentConfirmation, EmergencyContact, UserLog, GroupMember
from sms import broadcast_alert
from pdf_export import generate_report_pdf
from flask_mail import Mail, Message
from authlib.integrations.flask_client import OAuth
from flask_apscheduler import APScheduler
from datetime import datetime, timedelta
import json
import socket

load_dotenv()

app = Flask(__name__)
# Allow insecure transport for local OAuth (HTTP instead of HTTPS)
os.environ['AUTHLIB_INSECURE_TRANSPORT'] = '1'


# ─── Google OAuth Setup ─────────────────────────────────────────────────────
oauth = OAuth(app)
google = oauth.register(
    name='google',
    client_id=os.getenv('GOOGLE_CLIENT_ID'),
    client_secret=os.getenv('GOOGLE_CLIENT_SECRET'),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

# ─── Automated Reporting Scheduler ───────────────────────────────────────────
scheduler = APScheduler()

def send_automated_report():
    with app.app_context():
        # Get incidents from the last 7 days
        last_week = datetime.utcnow() - timedelta(days=7)
        incidents = Incident.query.filter(Incident.timestamp >= last_week).all()
        
        if not incidents:
            print("No incidents to report this week.")
            return

        try:
            pdf_buffer = generate_report_pdf(incidents)
            msg = Message("WEEKLY COMMUNITY SAFETY REPORT",
                          recipients=["askitian@gmail.com"])
            msg.body = f"Attached is the automated safety report for the week ending {datetime.utcnow().strftime('%d %B %Y')}."
            msg.attach("weekly_report.pdf", "application/pdf", pdf_buffer.read())
            mail.send(msg)
            print("Automated weekly report sent to askitian@gmail.com")
        except Exception as e:
            print(f"Failed to send automated report: {e}")

app.config['SCHEDULER_API_ENABLED'] = True
scheduler.init_app(app)
scheduler.start()

# Schedule the job for every Monday at 9:00 AM
@scheduler.task('cron', id='weekly_report', day_of_week='mon', hour=9)
def scheduled_task():
    send_automated_report()

# Feature 12: Daily Safety Digest
def send_daily_digest():
    with app.app_context():
        yesterday = datetime.utcnow() - timedelta(days=1)
        incidents = Incident.query.filter(Incident.timestamp >= yesterday).all()
        users = User.query.all()
        
        digest_msg = f"Good morning! Yesterday there were {len(incidents)} incidents reported. Stay vigilant!"
        for user in users:
            socketio.emit('new_alert', {
                'title': "Daily Safety Digest",
                'location': digest_msg,
                'category': 'other',
                'priority': 'low'
            }, room=f"user_{user.id}")

@scheduler.task('cron', id='daily_digest', hour=8)
def daily_digest_task():
    send_daily_digest()

# Feature 2: Safe Walk Timeout Checker
def check_safewalk_timeouts():
    with app.app_context():
        now = datetime.utcnow()
        expired_walks = SafeWalk.query.filter(
            SafeWalk.status == 'active',
            SafeWalk.end_time <= now
        ).all()
        
        for walk in expired_walks:
            walk.status = 'alarmed'
            user = User.query.get(walk.user_id)
            
            # Broadcast to community
            socketio.emit('new_alert', {
                'title': f"EMERGENCY: Safe Walk Timeout - {user.username}",
                'location': f"Last known: {walk.last_lat}, {walk.last_lng}. Destination: {walk.destination}",
                'category': 'medical',
                'priority': 'high',
                'lat': walk.last_lat,
                'lng': walk.last_lng
            })
            
            # Feature 11: Notify Emergency Contacts
            for contact in user.emergency_contacts:
                msg = f"EMERGENCY: {user.username} did not check in from their Safe Walk. Last location: https://maps.google.com/?q={walk.last_lat},{walk.last_lng}"
                socketio.start_background_task(broadcast_alert, msg, [contact.phone])
            
            db.session.commit()

@scheduler.task('interval', id='safewalk_check', minutes=1)
def safewalk_check_task():
    check_safewalk_timeouts()

@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500

def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # doesn't even have to be reachable
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

# ─── Flask Configuration ─────────────────────────────────────────────────────
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'change-this-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///safety.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB max upload

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*", ping_timeout=60000, ping_interval=25000)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Mail Configuration (Use Gmail/SendGrid for real deployment)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_USERNAME')
mail = Mail(app)

# ─── AI Smart Categorization ─────────────────────────────────────────────────

def ai_categorize(text):
    text = text.lower()
    mapping = {
        'theft': ['stole', 'robbery', 'thief', 'burglary', 'stolen', 'shoplift'],
        'fire': ['smoke', 'flame', 'burning', 'explosion', 'fire'],
        'assault': ['fight', 'weapon', 'attack', 'beaten', 'violence', 'gun'],
        'suspicious': ['lurking', 'loitering', 'mask', 'unknown', 'stranger']
    }
    for cat, keywords in mapping.items():
        if any(kw in text for kw in keywords):
            return cat
    return 'other'


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ─── Auth ────────────────────────────────────────────────────────────────────

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        if User.query.filter_by(username=request.form['username']).first():
            flash('Username already exists.', 'error')
            return redirect(url_for('register'))
        user = User(
            username=request.form['username'],
            password=generate_password_hash(request.form['password']),
            full_name=request.form.get('full_name', ''),
            phone=request.form.get('phone', ''),
            address=request.form.get('address', '')
        )
        db.session.add(user)
        db.session.commit()
        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password, request.form['password']):
            remember = True if request.form.get('remember') else False
            login_user(user, remember=remember)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# ─── Profile ──────────────────────────────────────────────────────────────────

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        new_username = request.form['username']
        # Check if username is changed and if new one is already taken
        if new_username != current_user.username:
            if User.query.filter_by(username=new_username).first():
                flash('Username already taken.', 'error')
                return redirect(url_for('profile'))
        
        current_user.username = new_username
        current_user.full_name = request.form['full_name']
        current_user.phone = request.form['phone']
        current_user.address = request.form['address']
        
        # Only update password if a new one is provided
        new_password = request.form.get('password')
        if new_password:
            current_user.password = generate_password_hash(new_password)
            
        # ─── Touchup: Profile Photo Upload ──────────────────────────────────
        file = request.files.get('profile_pic')
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            filename = f"profile_{current_user.id}_{uuid.uuid4().hex[:6]}.{ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            current_user.profile_pic = filename
            
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))
        
    return render_template('profile.html')


# ─── Feature 11: Emergency Contacts ──────────────────────────────────────────

@app.route('/api/emergency_contacts', methods=['POST'])
@login_required
def add_emergency_contact():
    data = request.json
    if EmergencyContact.query.filter_by(user_id=current_user.id).count() >= 3:
        return jsonify({'error': 'Max 3 contacts allowed'}), 400
    
    contact = EmergencyContact(
        user_id=current_user.id,
        name=data['name'],
        phone=data['phone']
    )
    db.session.add(contact)
    db.session.commit()
    return jsonify({'status': 'added'})

@app.route('/api/emergency_contacts/<int:id>', methods=['DELETE'])
@login_required
def delete_emergency_contact(id):
    contact = EmergencyContact.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    db.session.delete(contact)
    db.session.commit()
    return jsonify({'status': 'deleted'})


# ─── Feature 4: ID Verification ──────────────────────────────────────────────

@app.route('/verify_id', methods=['POST'])
@login_required
def upload_id():
    file = request.files.get('id_photo')
    if file and file.filename and allowed_file(file.filename):
        ext = file.filename.rsplit('.', 1)[1].lower()
        filename = f"id_{current_user.id}_{uuid.uuid4().hex[:6]}.{ext}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        current_user.id_card_photo = filename
        current_user.id_status = 'pending'
        db.session.commit()
        flash('ID uploaded successfully! Admin will review it.', 'success')
    return redirect(url_for('profile'))


# ─── Dashboard ───────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def dashboard():
    incidents = Incident.query.order_by(Incident.timestamp.desc()).all()
    open_count = Incident.query.filter_by(status='open').count()
    resolved_count = Incident.query.filter_by(status='resolved').count()
    high_priority = Incident.query.filter_by(priority='high', status='open').count()
    member_count = User.query.count()
    chat_messages = ChatMessage.query.order_by(ChatMessage.timestamp.desc()).limit(50).all()
    # Deep Detail: Count active friend walks for the badge
    active_walks = SafeWalk.query.filter_by(status='active').count()

    top_heroes = User.query.order_by(User.safety_score.desc()).limit(3).all()
    return render_template('dashboard.html', 
                         incidents=incidents, 
                         chat_messages=reversed(chat_messages),
                         open_count=open_count,
                         resolved_count=resolved_count,
                         high_priority=high_priority,
                         member_count=member_count,
                         active_walks=active_walks,
                         top_heroes=top_heroes)


# ─── Report Incident ─────────────────────────────────────────────────────────

@app.route('/report', methods=['GET', 'POST'])
@login_required
def report():
    if request.method == 'POST':
        photo_filename = None
        file = request.files.get('photo')
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            photo_filename = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], photo_filename))

        # AI Suggestion if category not explicitly changed from 'other'
        title = request.form['title']
        description = request.form['description']
        suggested_cat = ai_categorize(title + " " + description)
        category = request.form.get('category') or suggested_cat

        incident = Incident(
            title=title,
            description=description,
            location=request.form['location'],
            latitude=request.form.get('latitude') or None,
            longitude=request.form.get('longitude') or None,
            category=category,
            priority=request.form.get('priority', 'medium'),
            reported_by=current_user.id,
            photo=photo_filename
        )
        
        # ─── Deep Detail: AI Serial Incident Detection ──────────────────────
        # Look for similar incidents in 24hrs within ~1km
        if incident.latitude and incident.longitude:
            yesterday = datetime.utcnow() - timedelta(hours=24)
            similar = Incident.query.filter(
                Incident.category == incident.category,
                Incident.timestamp >= yesterday,
                Incident.id != incident.id
            ).all()
            
            for s in similar:
                if s.latitude and s.longitude:
                    # Simple distance check (approx 0.01 deg ~= 1.1km)
                    if abs(float(s.latitude) - float(incident.latitude)) < 0.01 and \
                       abs(float(s.longitude) - float(incident.longitude)) < 0.01:
                        incident.ai_alert = "CRIME PATTERN DETECTED: Serial activity in this area."
                        break

        db.session.add(incident)
        
        # Feature 14: Log Activity
        log = UserLog(user_id=current_user.id, action=f"Reported incident: {incident.title}")
        db.session.add(log)
        
        db.session.commit()

        # Real-time alert to all connected browser clients
        socketio.emit('new_alert', {
            'id': incident.id,
            'title': incident.title,
            'location': incident.location,
            'category': incident.category,
            'priority': incident.priority
        })

        # Asynchronous SMS broadcast to all members (prevent lag)
        all_users = User.query.all()
        def background_broadcast(users, inc):
            with app.app_context():
                broadcast_alert(users, inc)
        
        socketio.start_background_task(background_broadcast, all_users, incident)
        
        flash(f'Incident reported! Broadcasting alerts to community...', 'success')
        return redirect(url_for('dashboard'))

    return render_template('report.html')


# ─── Incident Detail ──────────────────────────────────────────────────────────

@app.route('/incident/<int:id>')
@login_required
def incident_detail(id):
    incident = Incident.query.get_or_404(id)
    reporter = User.query.get(incident.reported_by)
    comments = Comment.query.filter_by(incident_id=id).order_by(Comment.timestamp.asc()).all()
    return render_template('incident_detail.html', incident=incident, reporter=reporter, comments=comments)


@app.route('/incident/<int:id>/comment', methods=['POST'])
@login_required
def add_comment(id):
    content = request.form.get('content')
    if content:
        comment = Comment(content=content, user_id=current_user.id, incident_id=id)
        db.session.add(comment)
        # Deep Detail: Reputation reward for commenting on verified incidents
        incident = Incident.query.get(id)
        if incident.status == 'verified':
            current_user.safety_score += 2
        db.session.commit()
        flash('Comment added.', 'success')
    return redirect(url_for('incident_detail', id=id))


# ─── Feature 8: Incident Confirmation ────────────────────────────────────────

@app.route('/api/incident/<int:id>/confirm', methods=['POST'])
@login_required
def confirm_incident(id):
    existing = IncidentConfirmation.query.filter_by(user_id=current_user.id, incident_id=id).first()
    if not existing:
        conf = IncidentConfirmation(user_id=current_user.id, incident_id=id)
        db.session.add(conf)
        # Reward reporter
        incident = Incident.query.get(id)
        reporter = User.query.get(incident.reported_by)
        reporter.safety_score += 5
        db.session.commit()
        return jsonify({'status': 'confirmed', 'count': len(incident.confirmations)})
    return jsonify({'error': 'Already confirmed'}), 400


# ─── Safe Walk ───────────────────────────────────────────────────────────────

@app.route('/safewalk', methods=['GET', 'POST'])
@login_required
def safewalk():
    active_walk = SafeWalk.query.filter(
        ((SafeWalk.user_id == current_user.id) | (SafeWalk.companion_id == current_user.id)) & 
        (SafeWalk.status == 'active')
    ).first()
    
    if request.method == 'POST':
        if not active_walk:
            duration = int(request.form.get('duration', 15))
            companion_id = request.form.get('companion_id')
            walk = SafeWalk(
                user_id=current_user.id,
                companion_id=companion_id if companion_id else None,
                destination=request.form.get('destination'),
                end_time=datetime.utcnow() + timedelta(minutes=duration)
            )
            db.session.add(walk)
            
            # Feature 14: Log Activity
            log = UserLog(user_id=current_user.id, action=f"Started Safe Walk to {walk.destination}")
            db.session.add(log)
            
            db.session.commit()
            flash('Safe Walk started. We are monitoring your arrival.', 'success')
        return redirect(url_for('safewalk'))
    
    # Get potential buddies (friends)
    f1 = Friendship.query.filter_by(user_id=current_user.id, status='accepted').all()
    f2 = Friendship.query.filter_by(friend_id=current_user.id, status='accepted').all()
    friend_ids = [f.friend_id for f in f1] + [f.user_id for f in f2]
    friends = User.query.filter(User.id.in_(friend_ids)).all() if friend_ids else []
    
    return render_template('safewalk.html', walk=active_walk, friends=friends)


@app.route('/api/safewalk/heartbeat', methods=['POST'])
@login_required
def safewalk_heartbeat():
    walk = SafeWalk.query.filter(
        ((SafeWalk.user_id == current_user.id) | (SafeWalk.companion_id == current_user.id)) & 
        (SafeWalk.status == 'active')
    ).first()
    
    if walk:
        data = request.json
        walk.last_lat = data.get('lat')
        walk.last_lng = data.get('lng')
        db.session.commit()
        
        # Feature 2: Auto-Alert on Timeout
        if datetime.utcnow() > walk.end_time:
            walk.status = 'alarm'
            db.session.commit()
            
            alert_payload = {
                'id': 'SOS',
                'title': f'EMERGENCY: Safe-Walk Timeout for {User.query.get(walk.user_id).username}!',
                'location': walk.destination or 'Unknown',
                'category': 'safewalk',
                'priority': 'high',
                'lat': walk.last_lat,
                'lng': walk.last_lng
            }
            socketio.emit('new_alert', alert_payload)
            
            # Notify Emergency Contacts
            contacts = EmergencyContact.query.filter_by(user_id=walk.user_id).all()
            from sms import send_sms
            for c in contacts:
                send_sms(c.phone, f"ALERT: Your contact {User.query.get(walk.user_id).username} failed to check in from a Safe Walk! Last position: {walk.last_lat}, {walk.last_lng}")
                
            return jsonify({'status': 'alarmed'})
            
    return jsonify({'status': 'ok'})


@app.route('/safewalk/complete', methods=['POST'])
@login_required
def safewalk_complete():
    walk = SafeWalk.query.filter_by(user_id=current_user.id, status='active').first()
    if walk:
        walk.status = 'completed'
        # Feature 13: Timeline
        current_user.safety_score += 10
        db.session.commit()
        flash('Glad you reached safely!', 'success')
    return redirect(url_for('dashboard'))


# ─── Admin ───────────────────────────────────────────────────────────────────

@app.route('/admin')
@login_required
def admin():
    if current_user.role != 'admin':
        flash('Admin access required.', 'error')
        return redirect(url_for('dashboard'))
    incidents = Incident.query.order_by(Incident.timestamp.desc()).all()
    users = User.query.all()
    return render_template('admin.html', incidents=incidents, users=users)


@app.route('/admin/status/<int:id>/<string:status>')
@login_required
def update_status(id, status):
    if current_user.role != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    incident = Incident.query.get_or_404(id)
    
    if status == 'verified' and incident.status != 'verified':
        incident.reporter.safety_score += 50
    elif status == 'resolved' and incident.status != 'resolved':
        incident.reporter.safety_score += 20
        # Feature 13: Timeline
        incident.resolved_at = datetime.utcnow()
        
    incident.status = status
    db.session.commit()
    
    if status == 'verified':
        try:
            pdf_buffer = generate_report_pdf([incident])
            msg = Message(f"VERIFIED INCIDENT REPORT #{incident.id}",
                          recipients=[os.getenv('POLICE_EMAIL', 'police@example.com')])
            msg.body = f"An incident has been verified in the community: {incident.title}\nLocation: {incident.location}"
            msg.attach(f"report_{incident.id}.pdf", "application/pdf", pdf_buffer.read())
            mail.send(msg)
            flash('Authority notified via email.', 'success')
        except Exception as e:
            print(f"Mail error: {e}")
            flash('Verified, but authority notification failed.', 'warning')
            
    flash(f'Incident #{id} marked as {status}.', 'success')
    return redirect(url_for('admin'))


# ─── Feature 4: ID Approval ──────────────────────────────────────────────────

@app.route('/admin/verify_id/<int:id>/<string:status>')
@login_required
def admin_verify_id(id, status):
    if current_user.role != 'admin': return redirect(url_for('dashboard'))
    user = User.query.get_or_404(id)
    user.id_status = status
    if status == 'approved':
        user.is_verified = True
        user.safety_score += 100
    db.session.commit()
    flash(f"User {user.username} ID status updated to {status}.", 'success')
    return redirect(url_for('admin'))


# ─── Feature 9: Admin Broadcast ──────────────────────────────────────────────

@app.route('/admin/broadcast', methods=['POST'])
@login_required
def admin_broadcast():
    if current_user.role != 'admin': return redirect(url_for('dashboard'))
    msg = request.form.get('message')
    if msg:
        socketio.emit('new_alert', {
            'title': "ADMIN BROADCAST",
            'location': msg,
            'category': 'other',
            'priority': 'high'
        })
        flash('Broadcast sent to all members.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/promote/<int:id>')
@login_required
def promote_user(id):
    if current_user.role != 'admin': return redirect(url_for('dashboard'))
    user = User.query.get_or_404(id)
    user.role = 'admin' if user.role == 'member' else 'member'
    db.session.commit()
    flash(f"{user.username}'s role updated to {user.role}.", 'success')
    return redirect(url_for('admin'))

# Feature 14: Activity History API
@app.route('/api/admin/user_logs/<int:id>')
@login_required
def get_user_logs(id):
    if current_user.role != 'admin': return jsonify({'error': 'Unauthorized'}), 403
    logs = UserLog.query.filter_by(user_id=id).order_by(UserLog.timestamp.desc()).all()
    return jsonify([{
        'action': l.action,
        'time': l.timestamp.strftime('%H:%M, %d %b %Y')
    } for l in logs])


@app.route('/admin/verify_user/<int:id>')
@login_required
def toggle_verify(id):
    if current_user.role != 'admin':
        return redirect(url_for('dashboard'))
    user = User.query.get_or_404(id)
    user.is_verified = not user.is_verified
    db.session.commit()
    status = "Verified" if user.is_verified else "Unverified"
    flash(f"Member {user.username} is now {status}.", 'success')
    return redirect(url_for('admin'))


@app.route('/admin/delete/<int:id>')
@login_required
def delete_incident(id):
    if current_user.role != 'admin':
        return redirect(url_for('dashboard'))
    incident = Incident.query.get_or_404(id)
    if incident.photo:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], incident.photo))
        except Exception:
            pass
    db.session.delete(incident)
    db.session.commit()
    flash(f'Incident #{id} deleted.', 'success')
    return redirect(url_for('admin'))


# ─── PDF Export ──────────────────────────────────────────────────────────────

@app.route('/export/pdf')
@login_required
def export_pdf():
    if current_user.role != 'admin':
        flash('Admin access required.', 'error')
        return redirect(url_for('dashboard'))
    incidents = Incident.query.order_by(Incident.timestamp.desc()).all()
    pdf_buffer = generate_report_pdf(incidents)
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name='community_safety_report.pdf',
        mimetype='application/pdf'
    )

@app.route('/admin/send_weekly_now')
@login_required
def send_weekly_now():
    if current_user.role != 'admin': return redirect(url_for('dashboard'))
    send_automated_report()
    flash('Weekly report generated and sent to askitian@gmail.com', 'success')
    return redirect(url_for('admin'))


# ─── Map Data API ────────────────────────────────────────────────────────────

@app.route('/api/incidents')
@login_required
def api_incidents():
    """JSON endpoint for the Leaflet.js map"""
    incidents = Incident.query.filter(
        Incident.latitude != None,
        Incident.longitude != None
    ).all()
    data = [{
        'id': i.id,
        'title': i.title,
        'category': i.category,
        'location': i.location,
        'priority': i.priority,
        'status': i.status,
        'lat': i.latitude,
        'lng': i.longitude,
        'timestamp': i.timestamp.strftime('%d %b %Y %H:%M')
    } for i in incidents]
    return jsonify(data)


# ─── Panic & Chat Events ───────────────────────────────────────────────────

@app.route('/api/panic', methods=['POST'])
@login_required
def panic_button():
    data = request.json
    lat = data.get('lat')
    lng = data.get('lng')
    
    incident = Incident(
        title="EMERGENCY PANIC ALERT",
        description=f"User {current_user.username} triggered a PANIC button alert!",
        location="GPS Position",
        latitude=lat,
        longitude=lng,
        category='assault',
        priority='high',
        reported_by=current_user.id
    )
    db.session.add(incident)
    db.session.commit()
    
    socketio.emit('new_alert', {
        'id': incident.id,
        'title': incident.title,
        'location': 'Immediate Vicinity',
        'category': 'panic',
        'priority': 'high',
        'lat': lat,
        'lng': lng
    })
    
    return jsonify({'status': 'broadcasted'})

@socketio.on('connect')
def handle_connect():
    if current_user.is_authenticated:
        from flask_socketio import join_room
        join_room(f"user_{current_user.id}")
        print(f"User {current_user.username} joined room user_{current_user.id}")

@socketio.on('send_chat')
def handle_chat(data):
    if not current_user.is_authenticated:
        return
    
    msg = ChatMessage(
        content=data['message'],
        user_id=current_user.id,
        username=current_user.username
    )
    db.session.add(msg)
    db.session.commit()
    
    emit('new_chat', {
        'username': current_user.username,
        'message': data['message'],
        'time': msg.timestamp.strftime('%H:%M')
    }, broadcast=True)


# ─── Messenger & Friends ──────────────────────────────────────────────────────

@app.route('/messenger')
@login_required
def messenger_page():
    # Get all friends (accepted)
    f1 = Friendship.query.filter_by(user_id=current_user.id, status='accepted').all()
    f2 = Friendship.query.filter_by(friend_id=current_user.id, status='accepted').all()
    friend_ids = [f.friend_id for f in f1] + [f.user_id for f in f2]
    friends = User.query.filter(User.id.in_(friend_ids)).all() if friend_ids else []
    
    # Get pending requests
    pending = Friendship.query.filter_by(friend_id=current_user.id, status='pending').all()
    requesters = User.query.filter(User.id.in_([p.user_id for p in pending])).all() if pending else []
    
    return render_template('messenger.html', friends=friends, requesters=requesters)

@app.route('/api/search_users')
@login_required
def search_users():
    query = request.args.get('q', '')
    if len(query) < 2: return jsonify([])
    
    users = User.query.filter(
        User.username.ilike(f'%{query}%'),
        User.id != current_user.id
    ).limit(10).all()
    
    # Check friendship status for each
    results = []
    for u in users:
        rel = Friendship.query.filter(
            ((Friendship.user_id == current_user.id) & (Friendship.friend_id == u.id)) |
            ((Friendship.user_id == u.id) & (Friendship.friend_id == current_user.id))
        ).first()
        status = rel.status if rel else 'none'
        results.append({'id': u.id, 'username': u.username, 'status': status})
        
    return jsonify(results)

@app.route('/api/friend_request', methods=['POST'])
@login_required
def friend_request():
    friend_id = request.json.get('friend_id')
    existing = Friendship.query.filter(
        ((Friendship.user_id == current_user.id) & (Friendship.friend_id == friend_id)) |
        ((Friendship.user_id == friend_id) & (Friendship.friend_id == current_user.id))
    ).first()
    if not existing:
        req = Friendship(user_id=current_user.id, friend_id=friend_id)
        db.session.add(req)
        db.session.commit()
        return jsonify({'status': 'sent'})
    return jsonify({'status': 'exists'})

@app.route('/api/accept_friend', methods=['POST'])
@login_required
def accept_friend():
    requester_id = request.json.get('requester_id')
    rel = Friendship.query.filter_by(user_id=requester_id, friend_id=current_user.id).first()
    if rel:
        rel.status = 'accepted'
        db.session.commit()
    return jsonify({'status': 'accepted'})

@app.route('/api/private_messages/<int:friend_id>')
@login_required
def get_private_messages(friend_id):
    messages = PrivateMessage.query.filter(
        ((PrivateMessage.sender_id == current_user.id) & (PrivateMessage.receiver_id == friend_id)) |
        ((PrivateMessage.sender_id == friend_id) & (PrivateMessage.receiver_id == current_user.id))
    ).order_by(PrivateMessage.timestamp.asc()).all()
    
    return jsonify([{
        'sender_id': m.sender_id,
        'content': m.content,
        'time': m.timestamp.strftime('%H:%M')
    } for m in messages])

# ─── Feature 1: Buddy Tracking API ───────────────────────────────────────────

@app.route('/api/friend_walks')
@login_required
def get_friend_walks():
    f1 = Friendship.query.filter_by(user_id=current_user.id, status='accepted').all()
    f2 = Friendship.query.filter_by(friend_id=current_user.id, status='accepted').all()
    friend_ids = [f.friend_id for f in f1] + [f.user_id for f in f2]
    
    walks = SafeWalk.query.filter(
        SafeWalk.user_id.in_(friend_ids),
        SafeWalk.status == 'active'
    ).all()
    
    return jsonify([{
        'username': User.query.get(w.user_id).username,
        'lat': w.last_lat,
        'lng': w.last_lng,
        'dest': w.destination
    } for w in walks])


@socketio.on('private_msg')
def handle_private_msg(data):
    if not current_user.is_authenticated: return
    
    receiver_id = data['receiver_id']
    msg = PrivateMessage(
        sender_id=current_user.id,
        receiver_id=receiver_id,
        content=data['message']
    )
    db.session.add(msg)
    db.session.commit()
    
    emit('new_private_msg', {
        'sender_id': current_user.id,
        'receiver_id': receiver_id,
        'content': data['message'],
        'time': msg.timestamp.strftime('%H:%M')
    }, broadcast=True)


# ─── Feature 7: Group Chats ──────────────────────────────────────────────────

@app.route('/api/groups', methods=['POST'])
@login_required
def create_group():
    name = request.json.get('name')
    group = Group(name=name)
    db.session.add(group)
    db.session.commit()
    # Add creator as member
    member = GroupMember(group_id=group.id, user_id=current_user.id)
    db.session.add(member)
    db.session.commit()
    return jsonify({'status': 'created', 'id': group.id})

@app.route('/api/groups/<int:id>/join', methods=['POST'])
@login_required
def join_group(id):
    existing = GroupMember.query.filter_by(group_id=id, user_id=current_user.id).first()
    if not existing:
        member = GroupMember(group_id=id, user_id=current_user.id)
        db.session.add(member)
        db.session.commit()
    return jsonify({'status': 'joined'})

@app.route('/api/groups')
@login_required
def get_groups():
    # All groups current user is in
    member_of = GroupMember.query.filter_by(user_id=current_user.id).all()
    group_ids = [m.group_id for m in member_of]
    groups = Group.query.filter(Group.id.in_(group_ids)).all()
    
    # Also all groups for discovery
    all_groups = Group.query.all()
    
    return jsonify({
        'my_groups': [{'id': g.id, 'name': g.name} for g in groups],
        'all_groups': [{'id': g.id, 'name': g.name} for g in all_groups]
    })

@app.route('/api/groups/<int:id>/messages')
@login_required
def get_group_messages(id):
    messages = GroupMessage.query.filter_by(group_id=id).order_by(GroupMessage.timestamp.asc()).all()
    return jsonify([{
        'user_id': m.user_id,
        'username': m.username,
        'content': m.content,
        'time': m.timestamp.strftime('%H:%M')
    } for m in messages])

@socketio.on('group_msg')
def handle_group_msg(data):
    if not current_user.is_authenticated: return
    
    msg = GroupMessage(
        group_id=data['group_id'],
        user_id=current_user.id,
        username=current_user.username,
        content=data['message']
    )
    db.session.add(msg)
    db.session.commit()
    
    emit('new_group_msg', {
        'group_id': data['group_id'],
        'user_id': current_user.id,
        'username': current_user.username,
        'content': data['message'],
        'time': msg.timestamp.strftime('%H:%M')
    }, broadcast=True)


@socketio.on('typing')
def handle_typing(data):
    emit('user_typing', {'username': current_user.username, 'receiver_id': data['receiver_id']}, broadcast=True)

@socketio.on('stop_typing')
def handle_stop_typing(data):
    emit('user_stop_typing', {'username': current_user.username, 'receiver_id': data['receiver_id']}, broadcast=True)

# ─── WebRTC Signaling ────────────────────────────────────────────────────────

@socketio.on('call_user')
def handle_call_user(data):
    # data: { userToCall: friend_id, signalData: offer, from: caller_id, name: caller_name, type: 'video' | 'voice' }
    emit('call_made', {
        'signal': data['signalData'],
        'from': current_user.id,
        'name': current_user.username,
        'type': data['type']
    }, room=f"user_{data['userToCall']}")

@socketio.on('answer_call')
def handle_answer_call(data):
    # data: { signal: answer, to: caller_id }
    emit('call_answered', {
        'signal': data['signal'],
        'from': current_user.id
    }, room=f"user_{data['to']}")

@socketio.on('ice_candidate')
def handle_ice_candidate(data):
    # data: { target: target_id, candidate: candidate }
    emit('ice_candidate', {
        'candidate': data['candidate'],
        'from': current_user.id
    }, room=f"user_{data['target']}")

@socketio.on('end_call')
def handle_end_call(data):
    # data: { to: other_id }
    emit('call_ended', {'from': current_user.id}, room=f"user_{data['to']}")

# ─── Auth ───────────────────────────────────────────────────────────────────


@app.route('/login/google')
def google_login():
    redirect_uri = url_for('google_authorize', _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route('/authorize/google')
def google_authorize():
    try:
        token = google.authorize_access_token()
        user_info = token.get('userinfo')
        
        if not user_info:
            flash('Failed to get user info from Google.', 'error')
            return redirect(url_for('login'))
            
        # Check if user exists
        user = User.query.filter_by(username=user_info['email']).first()
        if not user:
            # Create new user automatically
            user = User(
                username=user_info['email'],
                full_name=user_info['name'],
                password=generate_password_hash(os.urandom(24).hex()), 
                is_verified=True 
            )
            db.session.add(user)
            db.session.commit()
        
        login_user(user)
        flash(f'Welcome, {user.username}!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        flash(f'Google Authentication failed: {str(e)}', 'error')
        return redirect(url_for('login'))


# ─── Run ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Create default admin if none exists
        if not User.query.filter_by(role='admin').first():
            admin_user = User(
                username='admin',
                password=generate_password_hash('admin123'),
                role='admin',
                full_name='Community Admin',
                phone=''
            )
            db.session.add(admin_user)
            db.session.commit()
            print("Default admin created - username: admin | password: admin123")
            print("CHANGE THIS PASSWORD IMMEDIATELY after first login!")
    
    local_ip = get_local_ip()
    print("\n" + "="*50)
    print(" COMM-SAFE NETWORK HOSTING ACTIVE")
    print("="*50)
    print(f" Local Access:   http://127.0.0.1:5000")
    print(f" Network Access: http://{local_ip}:5000")
    print("="*50)
    print("Share the 'Network Access' link with others on your Wi-Fi!\n")
    
    socketio.run(app, debug=True, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)