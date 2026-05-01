from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timedelta

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='member')  # 'admin' or 'member'
    phone = db.Column(db.String(20))
    full_name = db.Column(db.String(120))
    address = db.Column(db.String(200))
    joined = db.Column(db.DateTime, default=datetime.utcnow)
    profile_pic = db.Column(db.String(300), nullable=True)
    is_verified = db.Column(db.Boolean, default=False)
    id_card_photo = db.Column(db.String(300), nullable=True) # Feature 4: ID Verification
    id_status = db.Column(db.String(20), default='none')     # none, pending, approved, rejected
    safety_score = db.Column(db.Integer, default=100)
    incidents = db.relationship('Incident', backref='reporter', lazy=True, cascade="all, delete-orphan")
    comments = db.relationship('Comment', backref='author', lazy=True, cascade="all, delete-orphan")
    safewalks = db.relationship('SafeWalk', backref='user', lazy=True, cascade="all, delete-orphan", foreign_keys='SafeWalk.user_id')
    emergency_contacts = db.relationship('EmergencyContact', backref='user', lazy=True, cascade="all, delete-orphan")
    
    # Social relationships
    friendships_sent = db.relationship('Friendship', foreign_keys='Friendship.user_id', cascade="all, delete-orphan")
    friendships_received = db.relationship('Friendship', foreign_keys='Friendship.friend_id', cascade="all, delete-orphan")
    messages_sent = db.relationship('PrivateMessage', foreign_keys='PrivateMessage.sender_id', cascade="all, delete-orphan")
    messages_received = db.relationship('PrivateMessage', foreign_keys='PrivateMessage.receiver_id', cascade="all, delete-orphan")
    groups = db.relationship('GroupMember', backref='user', lazy=True, cascade="all, delete-orphan")

class Incident(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(200), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    category = db.Column(db.String(50))   # theft, fire, assault, suspicious, road_accident, medical
    status = db.Column(db.String(20), default='open')  # open, verified, resolved
    priority = db.Column(db.String(20), default='medium')  # low, medium, high
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True) # Feature 13: Timeline
    reported_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    photo = db.Column(db.String(300), nullable=True)
    ai_alert = db.Column(db.String(100), nullable=True)
    comments = db.relationship('Comment', backref='incident', lazy=True, cascade="all, delete-orphan")
    confirmations = db.relationship('IncidentConfirmation', backref='incident', lazy=True, cascade="all, delete-orphan")

class IncidentConfirmation(db.Model): # Feature 8: Upvote Confirmation
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    incident_id = db.Column(db.Integer, db.ForeignKey('incident.id'))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    incident_id = db.Column(db.Integer, db.ForeignKey('incident.id'), nullable=False)

class EmergencyContact(db.Model): # Feature 11: Emergency Contacts
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)

class SafeWalk(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    companion_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True) # Feature 15: Buddy System
    destination = db.Column(db.String(200))
    start_time = db.Column(db.DateTime, default=datetime.utcnow)
    end_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='active')
    last_lat = db.Column(db.Float)
    last_lng = db.Column(db.Float)
    
    companion = db.relationship('User', foreign_keys=[companion_id])

class Group(db.Model): # Feature 7: Group Chats
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    members = db.relationship('GroupMember', backref='group', lazy=True, cascade="all, delete-orphan")
    messages = db.relationship('GroupMessage', backref='group', lazy=True, cascade="all, delete-orphan")

class GroupMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

class GroupMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    username = db.Column(db.String(80))

class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    username = db.Column(db.String(80))

class Friendship(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    friend_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    status = db.Column(db.String(20), default='pending')
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class PrivateMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    receiver_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)

class UserLog(db.Model): # Feature 14: Activity Logging
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(200), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)