from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.settlements import settlements
from app.models import Settlement, Earning, Contract, Anchor, User, TaxRecord
from app import db
from datetime import datetime, date, timedelta
from sqlalchemy import func

@settlements.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 筛选条件
    anchor_id = request.args.get('anchor_id', type=int)
    settlement_type = request.args.get('settlement_type')
    status = request.args.get('status')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    query = Settlement.query
    
    # 权限控制
    if current_user.role not in ['admin', 'finance']:
        query = query.filter_by(anchor_id=current_user.id)
    elif anchor_id:
        query = query.filter_by(anchor_id=anchor_id)
    
    if settlement_type:
        query = query.filter_by(settlement_type=settlement_type)
    
    if status:
        query = query.filter_by(status=status)
    
    if start_date:
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d').date()
            query = query.filter(Settlement.period_start >= start)
        except ValueError:
            pass
    
    if end_date:
        try:
            end = datetime.strptime(end_date, '%Y-%m-%d').date()
            query = query.filter(Settlement.period_end <= end)
        except ValueError:
            pass
    
    pagination = query.order_by(Settlement.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    settlements_list = pagination.items
    
    # 统计数据
    total_amount = db.session.query(func.sum(Settlement.net_amount)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(Settlement.net_amount)).scalar() or 0
    
    # 获取所有主播供筛选
    anchors_list = []
    if current_user.role in ['admin', 'finance']:
        anchors_list = Anchor.query.all()
    
    return render_template('settlements/list.html',
                          settlements=settlements_list,
                          pagination=pagination,
                          total_amount=total_amount,
                          anchors=anchors_list,
                          settlement_types=['日结', '周结', '月结'],
                          statuses=['待处理', '已确认', '已支付', '已拒绝'],
                          current_filters={
                              'anchor_id': anchor_id,
                              'settlement_type': settlement_type,
                              'status': status,
                              'start_date': start_date,
                              'end_date': end_date
                          })

@settlements.route('/<int:settlement_id>')
@login_required
def detail(settlement_id):
    settlement = Settlement.query.get_or_404(settlement_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != settlement.anchor_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    anchor = Anchor.query.filter_by(user_id=settlement.anchor_id).first()
    earnings = Earning.query.filter_by(settlement_id=settlement_id).all()
    
    return render_template('settlements/detail.html',
                          settlement=settlement,
                          anchor=anchor,
                          earnings=earnings)

@settlements.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限创建结算。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        anchor_id = request.form.get('anchor_id', type=int)
        settlement_type = request.form.get('settlement_type')
        period_start = request.form.get('period_start')
        period_end = request.form.get('period_end')
        notes = request.form.get('notes')
        
        try:
            period_start = datetime.strptime(period_start, '%Y-%m-%d').date()
            period_end = datetime.strptime(period_end, '%Y-%m-%d').date()
        except ValueError:
            flash('日期格式错误。', 'danger')
            return render_template('settlements/create.html')
        
        # 生成结算单号
        settlement_number = f'SET{datetime.now().strftime("%Y%m%d%H%M%S")}'
        
        # 获取该主播的未结算收益
        earnings = Earning.query.filter_by(
            anchor_id=anchor_id,
            is_settled=False
        ).filter(
            Earning.earning_date >= period_start,
            Earning.earning_date <= period_end
        ).all()
        
        if not earnings:
            flash('该周期内没有未结算的收益。', 'warning')
            return render_template('settlements/create.html')
        
        # 计算结算金额
        total_revenue = sum(e.amount for e in earnings)
        
        # 计算税费（简化计算，实际应根据税法计算）
        tax_amount = calculate_tax(total_revenue)
        total_deductions = tax_amount
        net_amount = total_revenue - total_deductions
        
        # 创建结算记录
        settlement = Settlement(
            anchor_id=anchor_id,
            settlement_number=settlement_number,
            settlement_type=settlement_type,
            period_start=period_start,
            period_end=period_end,
            total_revenue=total_revenue,
            total_deductions=total_deductions,
            net_amount=net_amount,
            status='待处理',
            notes=notes
        )
        
        try:
            db.session.add(settlement)
            db.session.flush()  # 获取settlement.id
            
            # 更新收益记录
            for earning in earnings:
                earning.is_settled = True
                earning.settlement_id = settlement.id
                earning.tax_deducted = calculate_tax(earning.amount)
                earning.net_amount = earning.amount - earning.tax_deducted
            
            db.session.commit()
            flash('结算创建成功！', 'success')
            return redirect(url_for('settlements.detail', settlement_id=settlement.id))
        except Exception as e:
            db.session.rollback()
            flash(f'结算创建失败：{str(e)}', 'danger')
    
    # 获取所有主播
    anchors_list = Anchor.query.filter_by(status='已签约').all()
    
    return render_template('settlements/create.html',
                          anchors=anchors_list,
                          settlement_types=['日结', '周结', '月结'])

@settlements.route('/batch-create', methods=['GET', 'POST'])
@login_required
def batch_create():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行批量结算。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        settlement_type = request.form.get('settlement_type')
        period_start = request.form.get('period_start')
        period_end = request.form.get('period_end')
        
        try:
            period_start = datetime.strptime(period_start, '%Y-%m-%d').date()
            period_end = datetime.strptime(period_end, '%Y-%m-%d').date()
        except ValueError:
            flash('日期格式错误。', 'danger')
            return render_template('settlements/batch_create.html')
        
        # 获取所有有未结算收益的主播
        anchors_with_earnings = db.session.query(
            Earning.anchor_id,
            func.sum(Earning.amount).label('total_amount')
        ).filter_by(
            is_settled=False
        ).filter(
            Earning.earning_date >= period_start,
            Earning.earning_date <= period_end
        ).group_by(Earning.anchor_id).all()
        
        if not anchors_with_earnings:
            flash('该周期内没有需要结算的收益。', 'warning')
            return render_template('settlements/batch_create.html')
        
        created_settlements = []
        
        for anchor_data in anchors_with_earnings:
            anchor_id = anchor_data.anchor_id
            total_revenue = anchor_data.total_amount
            
            # 生成结算单号
            settlement_number = f'SET{datetime.now().strftime("%Y%m%d%H%M%S")}{anchor_id}'
            
            # 计算税费
            tax_amount = calculate_tax(total_revenue)
            total_deductions = tax_amount
            net_amount = total_revenue - total_deductions
            
            # 创建结算记录
            settlement = Settlement(
                anchor_id=anchor_id,
                settlement_number=settlement_number,
                settlement_type=settlement_type,
                period_start=period_start,
                period_end=period_end,
                total_revenue=total_revenue,
                total_deductions=total_deductions,
                net_amount=net_amount,
                status='待处理'
            )
            
            try:
                db.session.add(settlement)
                db.session.flush()
                
                # 更新该主播的收益记录
                earnings = Earning.query.filter_by(
                    anchor_id=anchor_id,
                    is_settled=False
                ).filter(
                    Earning.earning_date >= period_start,
                    Earning.earning_date <= period_end
                ).all()
                
                for earning in earnings:
                    earning.is_settled = True
                    earning.settlement_id = settlement.id
                    earning.tax_deducted = calculate_tax(earning.amount)
                    earning.net_amount = earning.amount - earning.tax_deducted
                
                created_settlements.append({
                    'anchor_id': anchor_id,
                    'settlement_number': settlement_number,
                    'total_revenue': total_revenue,
                    'net_amount': net_amount
                })
            except Exception as e:
                db.session.rollback()
                flash(f'主播 {anchor_id} 结算失败：{str(e)}', 'danger')
        
        try:
            db.session.commit()
            flash(f'成功创建 {len(created_settlements)} 条结算记录！', 'success')
            return redirect(url_for('settlements.list'))
        except Exception as e:
            db.session.rollback()
            flash(f'批量结算失败：{str(e)}', 'danger')
    
    return render_template('settlements/batch_create.html',
                          settlement_types=['日结', '周结', '月结'])

@settlements.route('/<int:settlement_id>/confirm', methods=['POST'])
@login_required
def confirm(settlement_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限确认结算。', 'danger')
        return redirect(url_for('main.index'))
    
    settlement = Settlement.query.get_or_404(settlement_id)
    
    if settlement.status != '待处理':
        flash('只能确认待处理状态的结算。', 'warning')
        return redirect(url_for('settlements.detail', settlement_id=settlement_id))
    
    settlement.status = '已确认'
    settlement.confirmed_by = current_user.id
    settlement.confirmed_at = datetime.utcnow()
    
    try:
        db.session.commit()
        flash('结算已确认！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'确认失败：{str(e)}', 'danger')
    
    return redirect(url_for('settlements.detail', settlement_id=settlement_id))

@settlements.route('/<int:settlement_id>/pay', methods=['GET', 'POST'])
@login_required
def pay(settlement_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行支付。', 'danger')
        return redirect(url_for('main.index'))
    
    settlement = Settlement.query.get_or_404(settlement_id)
    
    if settlement.status != '已确认':
        flash('只能支付已确认状态的结算。', 'warning')
        return redirect(url_for('settlements.detail', settlement_id=settlement_id))
    
    if request.method == 'POST':
        payment_method = request.form.get('payment_method')
        transaction_id = request.form.get('transaction_id')
        notes = request.form.get('notes')
        
        settlement.status = '已支付'
        settlement.payment_method = payment_method
        settlement.transaction_id = transaction_id
        settlement.paid_at = datetime.utcnow()
        settlement.notes = notes
        
        try:
            db.session.commit()
            flash('结算已支付！', 'success')
            return redirect(url_for('settlements.detail', settlement_id=settlement_id))
        except Exception as e:
            db.session.rollback()
            flash(f'支付失败：{str(e)}', 'danger')
    
    anchor = Anchor.query.filter_by(user_id=settlement.anchor_id).first()
    user = User.query.get(settlement.anchor_id)
    
    return render_template('settlements/pay.html',
                          settlement=settlement,
                          anchor=anchor,
                          user=user,
                          payment_methods=['银行转账', '支付宝', '微信支付'])

@settlements.route('/<int:settlement_id>/reject', methods=['POST'])
@login_required
def reject(settlement_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限拒绝结算。', 'danger')
        return redirect(url_for('main.index'))
    
    settlement = Settlement.query.get_or_404(settlement_id)
    
    if settlement.status != '待处理':
        flash('只能拒绝待处理状态的结算。', 'warning')
        return redirect(url_for('settlements.detail', settlement_id=settlement_id))
    
    settlement.status = '已拒绝'
    settlement.confirmed_by = current_user.id
    settlement.confirmed_at = datetime.utcnow()
    
    try:
        # 回滚收益状态
        earnings = Earning.query.filter_by(settlement_id=settlement_id).all()
        for earning in earnings:
            earning.is_settled = False
            earning.settlement_id = None
            earning.tax_deducted = 0.0
            earning.net_amount = earning.amount
        
        db.session.commit()
        flash('结算已拒绝，收益状态已回滚。', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'拒绝失败：{str(e)}', 'danger')
    
    return redirect(url_for('settlements.detail', settlement_id=settlement_id))

def calculate_tax(amount):
    """简化的个人所得税计算"""
    # 简化计算：800以下免税，800-4000部分按20%，4000以上按20%减征20%
    if amount <= 800:
        return 0.0
    elif amount <= 4000:
        return (amount - 800) * 0.2
    else:
        return amount * (1 - 0.2) * 0.2
