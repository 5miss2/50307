from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app.main import main
from app.models import User, Anchor, Contract, Gift, Reward, Earning, Settlement, Withdrawal, TaxRecord
from app import db
from datetime import datetime, date, timedelta
from sqlalchemy import func

@main.route('/')
@login_required
def index():
    today = date.today()
    
    # 统计数据
    if current_user.role == 'admin' or current_user.role == 'finance':
        total_anchors = Anchor.query.filter_by(status='已签约').count()
        total_gifts = Gift.query.filter_by(is_active=True).count()
        today_rewards = db.session.query(func.sum(Reward.total_value)).filter(
            func.date(Reward.reward_time) == today
        ).scalar() or 0
        
        pending_settlements = Settlement.query.filter_by(status='待处理').count()
        pending_withdrawals = Withdrawal.query.filter_by(status='待审核').count()
        
        recent_rewards = Reward.query.order_by(Reward.reward_time.desc()).limit(10).all()
        recent_settlements = Settlement.query.order_by(Settlement.created_at.desc()).limit(5).all()
        
        return render_template('index.html', 
                              total_anchors=total_anchors,
                              total_gifts=total_gifts,
                              today_rewards=today_rewards,
                              pending_settlements=pending_settlements,
                              pending_withdrawals=pending_withdrawals,
                              recent_rewards=recent_rewards,
                              recent_settlements=recent_settlements)
    else:
        anchor = Anchor.query.filter_by(user_id=current_user.id).first()
        if anchor:
            today_rewards = db.session.query(func.sum(Reward.total_value)).filter(
                Reward.anchor_id == current_user.id,
                func.date(Reward.reward_time) == today
            ).scalar() or 0
            
            total_earnings = db.session.query(func.sum(Earning.net_amount)).filter(
                Earning.anchor_id == current_user.id,
                Earning.is_settled == True
            ).scalar() or 0
            
            pending_withdrawals = Withdrawal.query.filter_by(
                anchor_id=current_user.id,
                status='待审核'
            ).count()
            
            recent_rewards = Reward.query.filter_by(
                anchor_id=current_user.id
            ).order_by(Reward.reward_time.desc()).limit(10).all()
            
            return render_template('index.html',
                                  anchor=anchor,
                                  today_rewards=today_rewards,
                                  total_earnings=total_earnings,
                                  pending_withdrawals=pending_withdrawals,
                                  recent_rewards=recent_rewards)
        else:
            flash('您还没有创建主播档案，请先完善个人信息。', 'warning')
            return redirect(url_for('anchors.edit_profile'))

@main.route('/dashboard')
@login_required
def dashboard():
    return redirect(url_for('main.index'))
