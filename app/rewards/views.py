from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.rewards import rewards
from app.models import Reward, Gift, Anchor, User
from app import db
from datetime import datetime, date, timedelta
from sqlalchemy import func

@rewards.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 筛选条件
    anchor_id = request.args.get('anchor_id', type=int)
    gift_id = request.args.get('gift_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    is_settled = request.args.get('is_settled')
    
    query = Reward.query
    
    # 权限控制
    if current_user.role not in ['admin', 'finance']:
        query = query.filter_by(anchor_id=current_user.id)
    elif anchor_id:
        query = query.filter_by(anchor_id=anchor_id)
    
    if gift_id:
        query = query.filter_by(gift_id=gift_id)
    
    if start_date:
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(Reward.reward_time >= start)
        except ValueError:
            pass
    
    if end_date:
        try:
            end = datetime.strptime(end_date, '%Y-%m-%d')
            end = end + timedelta(days=1)
            query = query.filter(Reward.reward_time < end)
        except ValueError:
            pass
    
    if is_settled is not None and is_settled != '':
        query = query.filter_by(is_settled=is_settled == 'true')
    
    pagination = query.order_by(Reward.reward_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    rewards_list = pagination.items
    
    # 统计数据
    total_value = db.session.query(func.sum(Reward.total_value)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(Reward.total_value)).scalar() or 0
    
    total_quantity = db.session.query(func.sum(Reward.quantity)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(Reward.quantity)).scalar() or 0
    
    # 获取所有主播和礼物供筛选
    anchors_list = []
    gifts_list = []
    if current_user.role in ['admin', 'finance']:
        anchors_list = Anchor.query.all()
        gifts_list = Gift.query.filter_by(is_active=True).all()
    
    return render_template('rewards/list.html',
                          rewards=rewards_list,
                          pagination=pagination,
                          total_value=total_value,
                          total_quantity=total_quantity,
                          anchors=anchors_list,
                          gifts=gifts_list,
                          current_filters={
                              'anchor_id': anchor_id,
                              'gift_id': gift_id,
                              'start_date': start_date,
                              'end_date': end_date,
                              'is_settled': is_settled
                          })

@rewards.route('/<int:reward_id>')
@login_required
def detail(reward_id):
    reward = Reward.query.get_or_404(reward_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != reward.anchor_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    anchor = Anchor.query.filter_by(user_id=reward.anchor_id).first()
    gift = Gift.query.get(reward.gift_id)
    
    return render_template('rewards/detail.html',
                          reward=reward,
                          anchor=anchor,
                          gift=gift)

@rewards.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限创建打赏记录。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        anchor_id = request.form.get('anchor_id', type=int)
        gift_id = request.form.get('gift_id', type=int)
        user_id = request.form.get('user_id', type=int)
        user_name = request.form.get('user_name')
        quantity = request.form.get('quantity', type=int, default=1)
        stream_id = request.form.get('stream_id')
        stream_title = request.form.get('stream_title')
        reward_time = request.form.get('reward_time')
        
        # 获取礼物信息
        gift = Gift.query.get(gift_id)
        if not gift:
            flash('礼物不存在。', 'danger')
            return render_template('rewards/create.html')
        
        # 计算总价值
        total_value = gift.real_value * quantity
        
        # 解析打赏时间
        if reward_time:
            try:
                reward_time = datetime.strptime(reward_time, '%Y-%m-%d %H:%M:%S')
            except ValueError:
                reward_time = datetime.utcnow()
        else:
            reward_time = datetime.utcnow()
        
        reward = Reward(
            anchor_id=anchor_id,
            gift_id=gift_id,
            user_id=user_id,
            user_name=user_name,
            quantity=quantity,
            total_value=total_value,
            stream_id=stream_id,
            stream_title=stream_title,
            reward_time=reward_time,
            is_settled=False
        )
        
        try:
            db.session.add(reward)
            db.session.commit()
            flash('打赏记录创建成功！', 'success')
            return redirect(url_for('rewards.list'))
        except Exception as e:
            db.session.rollback()
            flash(f'打赏记录创建失败：{str(e)}', 'danger')
    
    # 获取所有主播和礼物
    anchors_list = Anchor.query.filter_by(status='已签约').all()
    gifts_list = Gift.query.filter_by(is_active=True).all()
    
    return render_template('rewards/create.html',
                          anchors=anchors_list,
                          gifts=gifts_list)

@rewards.route('/statistics')
@login_required
def statistics():
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = date(today.year, today.month, 1)
    
    # 基础查询
    base_query = Reward.query
    if current_user.role not in ['admin', 'finance']:
        base_query = base_query.filter_by(anchor_id=current_user.id)
    
    # 今日统计
    today_rewards = base_query.filter(
        func.date(Reward.reward_time) == today
    ).all()
    today_value = sum(r.total_value for r in today_rewards)
    today_quantity = sum(r.quantity for r in today_rewards)
    
    # 本周统计
    week_rewards = base_query.filter(
        func.date(Reward.reward_time) >= week_start
    ).all()
    week_value = sum(r.total_value for r in week_rewards)
    week_quantity = sum(r.quantity for r in week_rewards)
    
    # 本月统计
    month_rewards = base_query.filter(
        func.date(Reward.reward_time) >= month_start
    ).all()
    month_value = sum(r.total_value for r in month_rewards)
    month_quantity = sum(r.quantity for r in month_rewards)
    
    # 按礼物统计
    gift_stats = db.session.query(
        Gift.name,
        Gift.category,
        func.count(Reward.id).label('count'),
        func.sum(Reward.quantity).label('total_quantity'),
        func.sum(Reward.total_value).label('total_value')
    ).join(Gift, Reward.gift_id == Gift.id)
    
    if current_user.role not in ['admin', 'finance']:
        gift_stats = gift_stats.filter(Reward.anchor_id == current_user.id)
    
    gift_stats = gift_stats.group_by(Gift.id).order_by(
        func.sum(Reward.total_value).desc()
    ).limit(10).all()
    
    # 按日期统计（最近7天）
    date_stats = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        day_rewards = base_query.filter(
            func.date(Reward.reward_time) == d
        ).all()
        date_stats.append({
            'date': d,
            'value': sum(r.total_value for r in day_rewards),
            'quantity': sum(r.quantity for r in day_rewards)
        })
    
    return render_template('rewards/statistics.html',
                          today_value=today_value,
                          today_quantity=today_quantity,
                          week_value=week_value,
                          week_quantity=week_quantity,
                          month_value=month_value,
                          month_quantity=month_quantity,
                          gift_stats=gift_stats,
                          date_stats=date_stats)
