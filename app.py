from flask import Flask, render_template, request, redirect, url_for, flash, session, abort, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import qrcode
from io import BytesIO
import base64

from config import Config
from models import db, User, Sample, SampleAttachment, log_sample_action
from forms import LoginForm, UserForm, SampleForm, SampleReviewForm

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.context_processor
def inject_roles():
    return {
        'ROLE_ADMIN': User.ROLE_ADMIN,
        'ROLE_QC_SEALER': User.ROLE_QC_SEALER,
        'ROLE_OFFICE_REVIEWER': User.ROLE_OFFICE_REVIEWER,
        'ROLE_VIEWER': User.ROLE_VIEWER
    }


# AUTH ROUTES

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data) and user.is_active:
            login_user(user, remember=True)
            user.last_login = datetime.utcnow()
            db.session.commit()
            flash(f'Welcome, {user.username}!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# MAIN ROUTES

@app.route('/')
@app.route('/dashboard')
@login_required
def dashboard():
    stats = {
        'total': Sample.query.count(),
        'pending': Sample.query.filter_by(status=Sample.STATUS_PENDING).count(),
        'on_hold': Sample.query.filter_by(status=Sample.STATUS_ON_HOLD).count(),
        'approved': Sample.query.filter_by(status=Sample.STATUS_APPROVED).count(),
        'rejected': Sample.query.filter_by(status=Sample.STATUS_REJECTED).count(),
        'at_factory': Sample.query.filter_by(current_location=Sample.LOCATION_FACTORY).count(),
        'at_office': Sample.query.filter_by(current_location=Sample.LOCATION_OFFICE).count(),
    }
    recent_samples = Sample.query.order_by(Sample.created_at.desc()).limit(10).all()
    return render_template('dashboard.html', stats=stats, samples=recent_samples)


# SAMPLE ROUTES

@app.route('/samples')
@login_required
def samples_list():
    status_filter = request.args.get('status')
    location_filter = request.args.get('location')
    query = Sample.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if location_filter:
        query = query.filter_by(current_location=location_filter)
    samples = query.order_by(Sample.created_at.desc()).all()
    return render_template('samples_list.html', samples=samples, 
                          status_filter=status_filter, location_filter=location_filter)


@app.route('/samples/create', methods=['GET', 'POST'])
@login_required
def sample_create():
    if not current_user.can_create_sample():
        abort(403)
    form = SampleForm()
    if form.validate_on_submit():
        sample = Sample(
            product_code=form.product_code.data,
            product_suffix=form.product_suffix.data or '.00',
            seal_sample_date=form.seal_sample_date.data,
            engineering_id=form.engineering_id.data,
            sealed_by=current_user.id,
            batch_code=form.batch_code.data,
            artwork_revision_id=form.artwork_revision_id.data,
            manual_revision_id=form.manual_revision_id.data,
            factory_comments=form.factory_comments.data,
            current_location=Sample.LOCATION_FACTORY,
            status=Sample.STATUS_PENDING,
            qr_code_status=Sample.QR_STATUS_NOT_GENERATED
        )
        db.session.add(sample)
        db.session.flush()
        
        upload_dir = app.config['UPLOAD_FOLDER']
        if form.photo_with_packaging.data:
            file = form.photo_with_packaging.data
            filename = secure_filename(f"sample_{sample.id}_with_pkg_{file.filename}")
            filepath = os.path.join(upload_dir, filename)
            file.save(filepath)
            attachment = SampleAttachment(
                sample_id=sample.id, attachment_type='with_packaging',
                filename=file.filename, file_path=filepath, uploaded_by=current_user.id
            )
            db.session.add(attachment)
        
        if form.photo_without_packaging.data:
            file = form.photo_without_packaging.data
            filename = secure_filename(f"sample_{sample.id}_no_pkg_{file.filename}")
            filepath = os.path.join(upload_dir, filename)
            file.save(filepath)
            attachment = SampleAttachment(
                sample_id=sample.id, attachment_type='without_packaging',
                filename=file.filename, file_path=filepath, uploaded_by=current_user.id
            )
            db.session.add(attachment)
        
        db.session.commit()
        flash('Sample created successfully!', 'success')
        return redirect(url_for('sample_detail', id=sample.id))
    return render_template('sample_form.html', form=form, title='Create Sample')


@app.route('/samples/<int:id>')
@login_required
def sample_detail(id):
    sample = Sample.query.get_or_404(id)
    return render_template('sample_detail.html', sample=sample)


@app.route('/samples/<int:id>/review', methods=['GET', 'POST'])
@login_required
def sample_review(id):
    if not current_user.can_review_sample():
        abort(403)
    sample = Sample.query.get_or_404(id)
    if sample.status != Sample.STATUS_PENDING:
        flash('This sample has already been reviewed.', 'warning')
        return redirect(url_for('sample_detail', id=sample.id))
    form = SampleReviewForm()
    if form.validate_on_submit():
        sample.status = form.status.data
        sample.office_comments = form.office_comments.data
        sample.reviewed_by = current_user.id
        sample.reviewed_at = datetime.utcnow()
        if sample.status == Sample.STATUS_APPROVED:
            sample.current_location = Sample.LOCATION_OFFICE
        db.session.commit()
        flash(f"Sample marked as {sample.status.replace('_', ' ').upper()}!", 'success')
        return redirect(url_for('sample_detail', id=sample.id))
    return render_template('sample_review.html', form=form, sample=sample)


@app.route('/samples/<int:id>/qr')
@login_required
def sample_qr(id):
    sample = Sample.query.get_or_404(id)
    qr = qrcode.QRCode(version=1, box_size=10, border=2)
    qr.add_data(f"SAMPLE:{sample.id}:{sample.get_full_product_code()}")
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    qr_base64 = base64.b64encode(buffer.getvalue()).decode()
    if sample.qr_code_status == Sample.QR_STATUS_NOT_GENERATED:
        sample.qr_code_status = Sample.QR_STATUS_GENERATED
        db.session.commit()
    return render_template('sample_qr.html', sample=sample, qr_code=qr_base64)


# USER MANAGEMENT

@app.route('/users')
@login_required
def users_list():
    if not current_user.can_manage_users():
        abort(403)
    users = User.query.all()
    return render_template('users_list.html', users=users)


@app.route('/users/create', methods=['GET', 'POST'])
@login_required
def user_create():
    if not current_user.can_manage_users():
        abort(403)
    form = UserForm()
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already exists.', 'danger')
        elif User.query.filter_by(email=form.email.data).first():
            flash('Email already exists.', 'danger')
        else:
            user = User(username=form.username.data, email=form.email.data, role=form.role.data)
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            flash(f"User '{user.username}' created successfully!", 'success')
            return redirect(url_for('users_list'))
    return render_template('user_form.html', form=form, title='Create User')


@app.route('/users/<int:id>/toggle', methods=['POST'])
@login_required
def user_toggle_active(id):
    if not current_user.can_manage_users():
        abort(403)
    user = User.query.get_or_404(id)
    if user.id == current_user.id:
        flash('Cannot deactivate yourself.', 'danger')
    else:
        user.is_active = not user.is_active
        db.session.commit()
        status = 'activated' if user.is_active else 'deactivated'
        flash(f"User '{user.username}' {status}.", 'success')
    return redirect(url_for('users_list'))


# UTILS

@app.route('/uploads/<path:filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/init-db')
def init_db():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin', email='admin@example.com', role=User.ROLE_ADMIN)
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            return 'Initialized database with admin user (admin / admin123)'
        return 'Database already initialized'


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)


# ==================== EXPORT ROUTES ====================

@app.route('/samples/export/csv')
@login_required
def export_csv():
    """Export samples to CSV."""
    from enhancements import generate_search_csv_response
    return generate_search_csv_response()


@app.route('/samples/export/excel')
@login_required
def export_excel():
    """Export samples to Excel."""
    from enhancements import generate_search_excel_response
    return generate_search_excel_response()


# ==================== ADVANCED SEARCH ROUTE ====================

@app.route('/samples/search')
@login_required
def samples_search():
    """Advanced sample search with multiple filters."""
    from enhancements import search_samples
    
    query = request.args.get('q', '').strip()
    status = request.args.get('status')
    location = request.args.get('location')
    date_from = request.args.get('date_from')
    date_from = datetime.strptime(date_from, '%Y-%m-%d').date() if date_from else None
    date_to = request.args.get('date_to')
    date_to = datetime.strptime(date_to, '%Y-%m-%d').date() if date_to else None
    
    samples = search_samples(
        query=query,
        status=status,
        location=location,
        date_from=date_from,
        date_to=date_to
    )
    
    return render_template('samples_list.html', 
                          samples=samples,
                          search_query=query,
                          status_filter=status,
                          location_filter=location,
                          date_from=date_from,
                          date_to=date_to)


# ==================== AUDIT LOG ROUTES ====================

@app.route('/samples/<int:id>/history')
@login_required
def sample_history(id):
    """View audit log history for a sample."""
    sample = Sample.query.get_or_404(id)
    from models import AuditLog
    logs = AuditLog.query.filter_by(sample_id=id).order_by(AuditLog.timestamp.desc()).all()
    return render_template('sample_history.html', sample=sample, logs=logs)


