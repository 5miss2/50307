from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.withdrawals import withdrawals
from app.models import Withdrawal, Settlement, User, Anchor, TaxRecord
from app import db
from datetime import datetime, date, timedelta
from sqlalchemy import func

@withdrawals.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 筛选条件
    anchor_id = request.args.get('anchor_id', type=int)
    status = request.args.get('status')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    query = Withdrawal.query
    
    # 权限控制
    if current_user.role not in ['admin', 'finance']:
        query = query.filter_by(anchor_id=current_user.id)
    elif anchor_id:
        query = query.filter_by(anchor_id=anchor_id)
    
    if status:
        query = query.filter_by(status=status)
    
    if start_date:
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(Withdrawal.request_time >= start)
        except ValueError:
            pass
    
    if end_date:
        try:
            end = datetime.strptime(end_date, '%Y-%m-%d')
            end = end + timedelta(days=1)
            query = query.filter(Withdrawal.request_time < end)
        except ValueError:
            pass
    
    pagination = query.order_by(Withdrawal.request_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    withdrawals_list = pagination.items
    
    # 统计数据
    total_amount = db.session.query(func.sum(Withdrawal.actual_amount)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(Withdrawal.actual_amount)).scalar() or 0
    
    # 获取所有主播供筛选
    anchors_list = []
    if current_user.role in ['admin', 'finance']:
        anchors_list = Anchor.query.all()
    
    return render_template('withdrawals/list.html',
                          withdrawals=withdrawals_list,
                          pagination=pagination,
                          total_amount=total_amount,
                          anchors=anchors_list,
                          statuses=['待审核', '已通过', '已拒绝', '已转账', '转账失败'],
                          current_filters={
                              'anchor_id': anchor_id,
                              'status': status,
                              'start_date': start_date,
                              'end_date': end_date
                          })

@withdrawals.route('/<int:withdrawal_id>')
@login_required
def detail(withdrawal_id):
    withdrawal = Withdrawal.query.get_or_404(withdrawal_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != withdrawal.anchor_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    anchor = Anchor.query.filter_by(user_id=withdrawal.anchor_id).first()
    user = User.query.get(withdrawal.anchor_id)
    
    return render_template('withdrawals/detail.html',
                          withdrawal=withdrawal,
                          anchor=anchor,
                          user=user)

@withdrawals.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    # 计算可提现金额
    # 已支付的结算金额 - 已提现金额
    paid_settlements = Settlement.query.filter_by(
        anchor_id=current_user.id,
        status='已支付'
    ).all()
    total_settled = sum(s.net_amount for s in paid_settlements)
    
    # 已提现金额
    completed_withdrawals = Withdrawal.query.filter(
        Withdrawal.anchor_id == current_user.id,
        Withdrawal.status.in_(['已通过', '已转账'])
    ).all()
    total_withdrawn = sum(w.actual_amount for w in completed_withdrawals)
    
    available_balance = total_settled - total_withdrawn
    
    if request.method == 'POST':
        amount = request.form.get('amount', type=float)
        bank_account = request.form.get('bank_account')
        bank_name = request.form.get('bank_name')
        bank_branch = request.form.get('bank_branch')
        
        # 验证
        if amount <= 0:
            flash('提现金额必须大于0。', 'danger')
            return render_template('withdrawals/create.html',
                                  available_balance=available_balance)
        
        if amount > available_balance:
            flash(f'提现金额不能超过可提现余额（¥{available_balance:.2f}）。', 'danger')
            return render_template('withdrawals/create.html',
                                  available_balance=available_balance)
        
        # 最小提现金额
        if amount < 100:
            flash('最小提现金额为¥100。', 'danger')
            return render_template('withdrawals/create.html',
                                  available_balance=available_balance)
        
        # 生成提现单号
        withdrawal_number = f'WD{datetime.now().strftime("%Y%m%d%H%M%S")}'
        
        # 计算税费（简化处理）
        tax_amount = calculate_withdrawal_tax(amount)
        actual_amount = amount - tax_amount
        
        withdrawal = Withdrawal(
            anchor_id=current_user.id,
            withdrawal_number=withdrawal_number,
            amount=amount,
            tax_amount=tax_amount,
            actual_amount=actual_amount,
            bank_account=bank_account,
            bank_name=bank_name,
            bank_branch=bank_branch,
            status='待审核'
        )
        
        try:
            db.session.add(withdrawal)
            db.session.commit()
            flash('提现申请已提交！', 'success')
            return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal.id))
        except Exception as e:
            db.session.rollback()
            flash(f'提现申请提交失败：{str(e)}', 'danger')
    
    # 预填银行信息
    bank_account = current_user.bank_account or ''
    bank_name = current_user.bank_name or ''
    
    return render_template('withdrawals/create.html',
                          available_balance=available_balance,
                          bank_account=bank_account,
                          bank_name=bank_name)

@withdrawals.route('/<int:withdrawal_id>/approve', methods=['POST'])
@login_required
def approve(withdrawal_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限审核提现申请。', 'danger')
        return redirect(url_for('main.index'))
    
    withdrawal = Withdrawal.query.get_or_404(withdrawal_id)
    
    if withdrawal.status != '待审核':
        flash('只能审核待审核状态的提现申请。', 'warning')
        return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
    
    review_notes = request.form.get('review_notes', '')
    
    withdrawal.status = '已通过'
    withdrawal.review_time = datetime.utcnow()
    withdrawal.reviewed_by = current_user.id
    withdrawal.review_notes = review_notes
    
    try:
        db.session.commit()
        flash('提现申请已通过！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'审核失败：{str(e)}', 'danger')
    
    return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))

@withdrawals.route('/<int:withdrawal_id>/reject', methods=['POST'])
@login_required
def reject(withdrawal_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限审核提现申请。', 'danger')
        return redirect(url_for('main.index'))
    
    withdrawal = Withdrawal.query.get_or_404(withdrawal_id)
    
    if withdrawal.status != '待审核':
        flash('只能审核待审核状态的提现申请。', 'warning')
        return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
    
    review_notes = request.form.get('review_notes', '')
    
    if not review_notes:
        flash('拒绝提现申请需要填写拒绝原因。', 'danger')
        return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
    
    withdrawal.status = '已拒绝'
    withdrawal.review_time = datetime.utcnow()
    withdrawal.reviewed_by = current_user.id
    withdrawal.review_notes = review_notes
    
    try:
        db.session.commit()
        flash('提现申请已拒绝。', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'操作失败：{str(e)}', 'danger')
    
    return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))

@withdrawals.route('/<int:withdrawal_id>/transfer', methods=['GET', 'POST'])
@login_required
def transfer(withdrawal_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行转账操作。', 'danger')
        return redirect(url_for('main.index'))
    
    withdrawal = Withdrawal.query.get_or_404(withdrawal_id)
    
    if withdrawal.status != '已通过':
        flash('只能对已通过审核的提现申请执行转账。', 'warning')
        return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
    
    if request.method == 'POST':
        transaction_id = request.form.get('transaction_id')
        notes = request.form.get('notes', '')
        
        if not transaction_id:
            flash('请输入交易流水号。', 'danger')
            return render_template('withdrawals/transfer.html', withdrawal=withdrawal)
        
        withdrawal.status = '已转账'
        withdrawal.transfer_time = datetime.utcnow()
        withdrawal.transaction_id = transaction_id
        
        try:
            db.session.commit()
            flash('转账确认成功！', 'success')
            return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
        except Exception as e:
            db.session.rollback()
            flash(f'操作失败：{str(e)}', 'danger')
    
    return render_template('withdrawals/transfer.html', withdrawal=withdrawal)

@withdrawals.route('/<int:withdrawal_id>/mark-failed', methods=['POST'])
@login_required
def mark_failed(withdrawal_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('main.index'))
    
    withdrawal = Withdrawal.query.get_or_404(withdrawal_id)
    
    if withdrawal.status != '已转账':
        flash('只能对已转账状态的提现申请标记失败。', 'warning')
        return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
    
    fail_reason = request.form.get('fail_reason', '')
    
    if not fail_reason:
        flash('请输入失败原因。', 'danger')
        return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))
    
    withdrawal.status = '转账失败'
    withdrawal.fail_reason = fail_reason
    
    try:
        db.session.commit()
        flash('已标记为转账失败。', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'操作失败：{str(e)}', 'danger')
    
    return redirect(url_for('withdrawals.detail', withdrawal_id=withdrawal_id))

@withdrawals.route('/balance')
@login_required
def balance():
    # 计算可提现余额
    paid_settlements = Settlement.query.filter_by(
        anchor_id=current_user.id,
        status='已支付'
    ).all()
    total_settled = sum(s.net_amount for s in paid_settlements)
    
    # 已提现金额
    completed_withdrawals = Withdrawal.query.filter(
        Withdrawal.anchor_id == current_user.id,
        Withdrawal.status.in_(['已通过', '已转账'])
    ).all()
    total_withdrawn = sum(w.actual_amount for w in completed_withdrawals)
    
    # 待审核金额
    pending_withdrawals = Withdrawal.query.filter_by(
        anchor_id=current_user.id,
        status='待审核'
    ).all()
    pending_amount = sum(w.amount for w in pending_withdrawals)
    
    available_balance = total_settled - total_withdrawn - pending_amount
    
    # 最近的结算记录
    recent_settlements = Settlement.query.filter_by(
        anchor_id=current_user.id,
        status='已支付'
    ).order_by(Settlement.paid_at.desc()).limit(5).all()
    
    # 最近的提现记录
    recent_withdrawals = Withdrawal.query.filter_by(
        anchor_id=current_user.id
    ).order_by(Withdrawal.request_time.desc()).limit(5).all()
    
    return render_template('withdrawals/balance.html',
                          total_settled=total_settled,
                          total_withdrawn=total_withdrawn,
                          pending_amount=pending_amount,
                          available_balance=available_balance,
                          recent_settlements=recent_settlements,
                          recent_withdrawals=recent_withdrawals)

def calculate_withdrawal_tax(amount):
    """简化的提现税费计算"""
    # 简化处理：假设税率为20%，800以下免税
    if amount <= 800:
        return 0.0
    return (amount - 800) * 0.2
