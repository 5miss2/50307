from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app.auth import auth
from app.models import User, Anchor
from app import db
from datetime import datetime

@auth.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember', False)
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.verify_password(password):
            if not user.is_active:
                flash('您的账户已被禁用，请联系管理员。', 'danger')
                return render_template('auth/login.html')
            
            login_user(user, remember=remember)
            next_page = request.args.get('next')
            
            if not next_page or not next_page.startswith('/'):
                next_page = url_for('main.index')
            
            flash(f'欢迎回来，{user.username}！', 'success')
            return redirect(next_page)
        else:
            flash('用户名或密码错误。', 'danger')
    
    return render_template('auth/login.html')

@auth.route('/logout')
@login_required
def logout():
    logout_user()
    flash('您已成功注销。', 'info')
    return redirect(url_for('auth.login'))

@auth.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        password2 = request.form.get('password2')
        real_name = request.form.get('real_name')
        phone = request.form.get('phone')
        
        # 验证输入
        if password != password2:
            flash('两次输入的密码不一致。', 'danger')
            return render_template('auth/register.html')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在，请选择其他用户名。', 'danger')
            return render_template('auth/register.html')
        
        if User.query.filter_by(email=email).first():
            flash('邮箱已被注册，请使用其他邮箱。', 'danger')
            return render_template('auth/register.html')
        
        # 创建新用户
        user = User(
            username=username,
            email=email,
            password=password,
            real_name=real_name,
            phone=phone,
            role='anchor'
        )
        
        try:
            db.session.add(user)
            db.session.commit()
            
            # 创建主播档案
            anchor = Anchor(
                user_id=user.id,
                anchor_name=username,
                status='未签约'
            )
            db.session.add(anchor)
            db.session.commit()
            
            flash('注册成功！您现在可以登录了。', 'success')
            return redirect(url_for('auth.login'))
        except Exception as e:
            db.session.rollback()
            flash(f'注册失败：{str(e)}', 'danger')
    
    return render_template('auth/register.html')

@auth.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        current_user.real_name = request.form.get('real_name')
        current_user.email = request.form.get('email')
        current_user.phone = request.form.get('phone')
        current_user.id_card = request.form.get('id_card')
        current_user.bank_account = request.form.get('bank_account')
        current_user.bank_name = request.form.get('bank_name')
        
        try:
            db.session.commit()
            flash('个人信息更新成功！', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'更新失败：{str(e)}', 'danger')
    
    return render_template('auth/profile.html', user=current_user)

@auth.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        old_password = request.form.get('old_password')
        new_password = request.form.get('new_password')
        new_password2 = request.form.get('new_password2')
        
        if not current_user.verify_password(old_password):
            flash('原密码错误。', 'danger')
            return render_template('auth/change_password.html')
        
        if new_password != new_password2:
            flash('两次输入的新密码不一致。', 'danger')
            return render_template('auth/change_password.html')
        
        current_user.password = new_password
        try:
            db.session.commit()
            flash('密码修改成功！', 'success')
            return redirect(url_for('auth.profile'))
        except Exception as e:
            db.session.rollback()
            flash(f'密码修改失败：{str(e)}', 'danger')
    
    return render_template('auth/change_password.html')
