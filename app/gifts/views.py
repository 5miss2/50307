from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.gifts import gifts
from app.models import Gift, Reward
from app import db
from datetime import datetime
from sqlalchemy import func

@gifts.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    pagination = Gift.query.order_by(Gift.sort_order.asc(), Gift.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    gifts_list = pagination.items
    
    return render_template('gifts/list.html',
                          gifts=gifts_list,
                          pagination=pagination)

@gifts.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限创建礼物。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = request.form.get('price', type=float)
        real_value = request.form.get('real_value', type=float)
        image_url = request.form.get('image_url')
        category = request.form.get('category')
        sort_order = request.form.get('sort_order', type=int, default=0)
        is_active = request.form.get('is_active') == 'on'
        
        # 检查礼物名称是否已存在
        if Gift.query.filter_by(name=name).first():
            flash('礼物名称已存在，请使用其他名称。', 'danger')
            return render_template('gifts/create.html')
        
        gift = Gift(
            name=name,
            description=description,
            price=price,
            real_value=real_value,
            image_url=image_url,
            category=category,
            sort_order=sort_order,
            is_active=is_active
        )
        
        try:
            db.session.add(gift)
            db.session.commit()
            flash('礼物创建成功！', 'success')
            return redirect(url_for('gifts.list'))
        except Exception as e:
            db.session.rollback()
            flash(f'礼物创建失败：{str(e)}', 'danger')
    
    return render_template('gifts/create.html')

@gifts.route('/<int:gift_id>')
@login_required
def detail(gift_id):
    gift = Gift.query.get_or_404(gift_id)
    
    # 统计礼物使用情况
    total_rewards = Reward.query.filter_by(gift_id=gift_id).count()
    total_quantity = db.session.query(func.sum(Reward.quantity)).filter(
        Reward.gift_id == gift_id
    ).scalar() or 0
    total_value = db.session.query(func.sum(Reward.total_value)).filter(
        Reward.gift_id == gift_id
    ).scalar() or 0
    
    # 最近使用记录
    recent_rewards = Reward.query.filter_by(
        gift_id=gift_id
    ).order_by(Reward.reward_time.desc()).limit(10).all()
    
    return render_template('gifts/detail.html',
                          gift=gift,
                          total_rewards=total_rewards,
                          total_quantity=total_quantity,
                          total_value=total_value,
                          recent_rewards=recent_rewards)

@gifts.route('/<int:gift_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(gift_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限编辑礼物。', 'danger')
        return redirect(url_for('main.index'))
    
    gift = Gift.query.get_or_404(gift_id)
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = request.form.get('price', type=float)
        real_value = request.form.get('real_value', type=float)
        image_url = request.form.get('image_url')
        category = request.form.get('category')
        sort_order = request.form.get('sort_order', type=int, default=0)
        is_active = request.form.get('is_active') == 'on'
        
        # 检查礼物名称是否已被其他礼物使用
        existing_gift = Gift.query.filter_by(name=name).first()
        if existing_gift and existing_gift.id != gift_id:
            flash('礼物名称已存在，请使用其他名称。', 'danger')
            return render_template('gifts/edit.html', gift=gift)
        
        gift.name = name
        gift.description = description
        gift.price = price
        gift.real_value = real_value
        gift.image_url = image_url
        gift.category = category
        gift.sort_order = sort_order
        gift.is_active = is_active
        
        try:
            db.session.commit()
            flash('礼物信息更新成功！', 'success')
            return redirect(url_for('gifts.detail', gift_id=gift_id))
        except Exception as e:
            db.session.rollback()
            flash(f'更新失败：{str(e)}', 'danger')
    
    return render_template('gifts/edit.html', gift=gift)

@gifts.route('/<int:gift_id>/toggle-status', methods=['POST'])
@login_required
def toggle_status(gift_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限修改礼物状态。', 'danger')
        return redirect(url_for('main.index'))
    
    gift = Gift.query.get_or_404(gift_id)
    gift.is_active = not gift.is_active
    
    try:
        db.session.commit()
        status_text = '启用' if gift.is_active else '禁用'
        flash(f'礼物已{status_text}！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'操作失败：{str(e)}', 'danger')
    
    return redirect(url_for('gifts.detail', gift_id=gift_id))

@gifts.route('/<int:gift_id>/delete', methods=['POST'])
@login_required
def delete(gift_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限删除礼物。', 'danger')
        return redirect(url_for('main.index'))
    
    gift = Gift.query.get_or_404(gift_id)
    
    # 检查是否有相关的打赏记录
    reward_count = Reward.query.filter_by(gift_id=gift_id).count()
    if reward_count > 0:
        flash(f'该礼物已有{reward_count}条打赏记录，无法删除。', 'danger')
        return redirect(url_for('gifts.detail', gift_id=gift_id))
    
    try:
        db.session.delete(gift)
        db.session.commit()
        flash('礼物已删除！', 'success')
        return redirect(url_for('gifts.list'))
    except Exception as e:
        db.session.rollback()
        flash(f'删除失败：{str(e)}', 'danger')
        return redirect(url_for('gifts.detail', gift_id=gift_id))

@gifts.route('/api/list', methods=['GET'])
@login_required
def api_list():
    active_only = request.args.get('active_only', 'true').lower() == 'true'
    
    query = Gift.query
    if active_only:
        query = query.filter_by(is_active=True)
    
    gifts_list = query.order_by(Gift.sort_order.asc(), Gift.name.asc()).all()
    
    result = [{
        'id': g.id,
        'name': g.name,
        'price': g.price,
        'real_value': g.real_value,
        'image_url': g.image_url,
        'category': g.category
    } for g in gifts_list]
    
    return jsonify(result)
