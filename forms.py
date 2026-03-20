from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SelectField, DateField, FileField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, Email, Length, Optional
from models import User

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Sign In')

class UserForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    role = SelectField('Role', choices=[
        (User.ROLE_ADMIN, 'Administrator'),
        (User.ROLE_QC_SEALER, 'QC Sealer'),
        (User.ROLE_OFFICE_REVIEWER, 'Office Reviewer'),
        (User.ROLE_VIEWER, 'Viewer (Read-only)')
    ], validators=[DataRequired()])
    submit = SubmitField('Create User')

class SampleForm(FlaskForm):
    product_code = StringField('Product Code', validators=[DataRequired()])
    product_suffix = StringField('Product Suffix', default='.00')
    seal_sample_date = DateField('Seal Sample Date', validators=[DataRequired()], format='%Y-%m-%d')
    engineering_id = StringField('Engineering ID', validators=[DataRequired()])
    batch_code = StringField('Batch Code', validators=[DataRequired()])
    artwork_revision_id = StringField('Artwork Revision ID', validators=[Optional()])
    manual_revision_id = StringField('Instruction Manual Revision ID', validators=[Optional()])
    factory_comments = TextAreaField('Factory Comments', validators=[Optional()])

    # File uploads
    photo_with_packaging = FileField('Photo With Packaging')
    photo_without_packaging = FileField('Photo Without Packaging')

    submit = SubmitField('Create Sample')

class SampleReviewForm(FlaskForm):
    status = SelectField('Status', choices=[
        ('on_hold', 'On Hold'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], validators=[DataRequired()])
    office_comments = TextAreaField('Office Comments', validators=[DataRequired()])
    submit = SubmitField('Update Sample')