from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False, default='viewer')
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)

    # Role constants
    ROLE_ADMIN = 'admin'
    ROLE_QC_SEALER = 'qc_sealer'
    ROLE_OFFICE_REVIEWER = 'office_reviewer'
    ROLE_VIEWER = 'viewer'

    VALID_ROLES = [ROLE_ADMIN, ROLE_QC_SEALER, ROLE_OFFICE_REVIEWER, ROLE_VIEWER]

    def set_password(self, password):
        """Hash and set user password."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Verify password."""
        return check_password_hash(self.password_hash, password)

    def has_role(self, role):
        """Check if user has specific role."""
        return self.role == role

    def can_create_sample(self):
        """Check if user can create samples (admin or qc_sealer)."""
        return self.role in [self.ROLE_ADMIN, self.ROLE_QC_SEALER]

    def can_review_sample(self):
        """Check if user can review samples (admin or office_reviewer)."""
        return self.role in [self.ROLE_ADMIN, self.ROLE_OFFICE_REVIEWER]

    def can_manage_users(self):
        """Check if user can manage other users (admin only)."""
        return self.role == self.ROLE_ADMIN

    def __repr__(self):
        return f'<User {self.username} ({self.role})>'


class Sample(db.Model):
    __tablename__ = 'samples'

    id = db.Column(db.Integer, primary_key=True)

    # Product Information
    product_code = db.Column(db.String(100), nullable=False, index=True)
    product_suffix = db.Column(db.String(20), default='.00')

    # Seal Information
    seal_sample_date = db.Column(db.Date, nullable=False)
    engineering_id = db.Column(db.String(100), nullable=False)
    sealed_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    batch_code = db.Column(db.String(100), nullable=False)

    # Revision IDs
    artwork_revision_id = db.Column(db.String(100))
    manual_revision_id = db.Column(db.String(100))

    # Workflow Status
    current_location = db.Column(db.String(50), default='factory')
    status = db.Column(db.String(50), default='pending')
    qr_code_status = db.Column(db.String(50), default='not_generated')

    # Comments
    factory_comments = db.Column(db.Text)
    office_comments = db.Column(db.Text)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('users.id'))

    # Status constants
    STATUS_PENDING = 'pending'
    STATUS_ON_HOLD = 'on_hold'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'

    LOCATION_FACTORY = 'factory'
    LOCATION_OFFICE = 'office'
    LOCATION_ARCHIVED = 'archived'

    QR_STATUS_NOT_GENERATED = 'not_generated'
    QR_STATUS_GENERATED = 'generated'
    QR_STATUS_PRINTED = 'printed'
    QR_STATUS_SCANNED = 'scanned'

    # Relationships
    sealer = db.relationship('User', foreign_keys=[sealed_by], backref='sealed_samples')
    reviewer = db.relationship('User', foreign_keys=[reviewed_by], backref='reviewed_samples')
    attachments = db.relationship('SampleAttachment', backref='sample', lazy=True, cascade='all, delete-orphan')

    def is_editable(self):
        """Check if sample can still be edited."""
        return self.status == self.STATUS_PENDING

    def get_full_product_code(self):
        """Get full product code with suffix."""
        return f"{self.product_code}{self.product_suffix}"

    def __repr__(self):
        return f'<Sample {self.get_full_product_code()} - {self.status}>'


class SampleAttachment(db.Model):
    __tablename__ = 'sample_attachments'

    id = db.Column(db.Integer, primary_key=True)
    sample_id = db.Column(db.Integer, db.ForeignKey('samples.id'), nullable=False)
    attachment_type = db.Column(db.String(50), nullable=False)  # 'with_packaging', 'without_packaging', 'other'
    filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'))

    uploader = db.relationship('User', backref='uploads')

    def __repr__(self):
        return f'<SampleAttachment {self.attachment_type} for sample {self.sample_id}>'

class AuditLog(db.Model):
    """Audit log for tracking all sample changes."""
    __tablename__ = 'audit_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    sample_id = db.Column(db.Integer, db.ForeignKey('samples.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    action = db.Column(db.String(50), nullable=False)  # 'created', 'updated', 'reviewed', 'moved'
    field_name = db.Column(db.String(100))  # Which field changed (optional)
    old_value = db.Column(db.Text)  # Previous value
    new_value = db.Column(db.Text)  # New value
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    ip_address = db.Column(db.String(45))
    
    # Relationships
    sample = db.relationship('Sample', backref='audit_logs')
    user = db.relationship('User', backref='audit_entries')
    
    def __repr__(self):
        return f'<AuditLog {self.action} on sample {self.sample_id} by {self.user_id}>'


def log_sample_action(sample_id, user_id, action, field_name=None, old_value=None, new_value=None, ip_address=None):
    """Helper function to create audit log entry."""
    log = AuditLog(
        sample_id=sample_id,
        user_id=user_id,
        action=action,
        field_name=field_name,
        old_value=str(old_value) if old_value is not None else None,
        new_value=str(new_value) if new_value is not None else None,
        ip_address=ip_address
    )
    db.session.add(log)
