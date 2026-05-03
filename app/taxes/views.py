from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.taxes import taxes
from app.models import TaxRecord, Earning, Settlement, User, Anchor
from app import db
from datetime import datetime, date, timedelta
from sqlalchemy import func

@taxes.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 筛选条件
    anchor_id = request.args.get('anchor_id', type=int)
    tax_type = request.args.get('tax_type')
    status = request.args.get('status')
    tax_period = request.args.get('tax_period')
    
    query = TaxRecord.query
    
    # 权限控制
    if current_user.role not in ['admin', 'finance']:
        query = query.filter_by(anchor_id=current_user.id)
    elif anchor_id:
        query = query.filter_by(anchor_id=anchor_id)
    
    if tax_type:
        query = query.filter_by(tax_type=tax_type)
    
    if status:
        query = query.filter_by(status=status)
    
    if tax_period:
        query = query.filter_by(tax_period=tax_period)
    
    pagination = query.order_by(TaxRecord.tax_period.desc(), TaxRecord.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    tax_records = pagination.items
    
    # 统计数据
    total_tax = db.session.query(func.sum(TaxRecord.tax_amount)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(TaxRecord.tax_amount)).scalar() or 0
    
    # 获取所有主播供筛选
    anchors_list = []
    if current_user.role in ['admin', 'finance']:
        anchors_list = Anchor.query.all()
    
    # 生成最近的税期选项
    periods = generate_periods()
    
    return render_template('taxes/list.html',
                          tax_records=tax_records,
                          pagination=pagination,
                          total_tax=total_tax,
                          anchors=anchors_list,
                          tax_types=['个人所得税', '增值税', '其他'],
                          statuses=['待申报', '已申报', '已缴纳', '已退税'],
                          periods=periods,
                          current_filters={
                              'anchor_id': anchor_id,
                              'tax_type': tax_type,
                              'status': status,
                              'tax_period': tax_period
                          })

@taxes.route('/<int:tax_record_id>')
@login_required
def detail(tax_record_id):
    tax_record = TaxRecord.query.get_or_404(tax_record_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != tax_record.anchor_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    anchor = Anchor.query.filter_by(user_id=tax_record.anchor_id).first()
    user = User.query.get(tax_record.anchor_id)
    
    return render_template('taxes/detail.html',
                          tax_record=tax_record,
                          anchor=anchor,
                          user=user)

@taxes.route('/generate', methods=['GET', 'POST'])
@login_required
def generate():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限生成税务记录。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        tax_period = request.form.get('tax_period')
        tax_type = request.form.get('tax_type', '个人所得税')
        
        if not tax_period:
            flash('请选择税期。', 'danger')
            return render_template('taxes/generate.html', periods=generate_periods())
        
        # 解析税期
        year, month = map(int, tax_period.split('-'))
        
        # 获取该税期内的所有结算
        period_start = date(year, month, 1)
        if month == 12:
            period_end = date(year + 1, 1, 1)
        else:
            period_end = date(year, month + 1, 1)
        
        # 查找该税期内已支付的结算
        settlements = Settlement.query.filter(
            Settlement.status == '已支付',
            Settlement.paid_at >= datetime.combine(period_start, datetime.min.time()),
            Settlement.paid_at < datetime.combine(period_end, datetime.min.time())
        ).all()
        
        if not settlements:
            flash('该税期内没有已支付的结算记录。', 'warning')
            return render_template('taxes/generate.html', periods=generate_periods())
        
        # 按主播分组
        from collections import defaultdict
        anchor_settlements = defaultdict(list)
        for s in settlements:
            anchor_settlements[s.anchor_id].append(s)
        
        generated_records = []
        
        for anchor_id, anchor_settlement_list in anchor_settlements.items():
            # 检查是否已生成该主播该税期的税务记录
            existing = TaxRecord.query.filter_by(
                anchor_id=anchor_id,
                tax_period=tax_period,
                tax_type=tax_type
            ).first()
            
            if existing:
                continue
            
            # 计算总应税收入
            total_taxable = sum(s.total_revenue for s in anchor_settlement_list)
            total_tax_deducted = sum(s.total_deductions for s in anchor_settlement_list)
            
            # 计算税费
            tax_amount = calculate_personal_income_tax(total_taxable)
            
            # 生成税号
            tax_number = f'TAX{datetime.now().strftime("%Y%m%d%H%M%S")}{anchor_id}'
            
            tax_record = TaxRecord(
                anchor_id=anchor_id,
                tax_number=tax_number,
                tax_type=tax_type,
                tax_period=tax_period,
                taxable_income=total_taxable,
                tax_rate=0.2,  # 简化税率
                tax_amount=tax_amount,
                deduction_amount=total_tax_deducted,
                status='待申报'
            )
            
            try:
                db.session.add(tax_record)
                generated_records.append({
                    'anchor_id': anchor_id,
                    'tax_number': tax_number,
                    'taxable_income': total_taxable,
                    'tax_amount': tax_amount
                })
            except Exception as e:
                db.session.rollback()
                flash(f'主播 {anchor_id} 税务记录生成失败：{str(e)}', 'danger')
        
        try:
            db.session.commit()
            flash(f'成功生成 {len(generated_records)} 条税务记录！', 'success')
            return redirect(url_for('taxes.list'))
        except Exception as e:
            db.session.rollback()
            flash(f'税务记录生成失败：{str(e)}', 'danger')
    
    return render_template('taxes/generate.html',
                          periods=generate_periods(),
                          tax_types=['个人所得税', '增值税'])

@taxes.route('/<int:tax_record_id>/declare', methods=['POST'])
@login_required
def declare(tax_record_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行税务申报。', 'danger')
        return redirect(url_for('main.index'))
    
    tax_record = TaxRecord.query.get_or_404(tax_record_id)
    
    if tax_record.status != '待申报':
        flash('只能申报待申报状态的税务记录。', 'warning')
        return redirect(url_for('taxes.detail', tax_record_id=tax_record_id))
    
    declaration_date = request.form.get('declaration_date')
    if declaration_date:
        try:
            declaration_date = datetime.strptime(declaration_date, '%Y-%m-%d').date()
        except ValueError:
            declaration_date = date.today()
    else:
        declaration_date = date.today()
    
    tax_record.status = '已申报'
    tax_record.declaration_date = declaration_date
    
    try:
        db.session.commit()
        flash('税务记录已标记为已申报！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'操作失败：{str(e)}', 'danger')
    
    return redirect(url_for('taxes.detail', tax_record_id=tax_record_id))

@taxes.route('/<int:tax_record_id>/pay', methods=['POST'])
@login_required
def pay(tax_record_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行缴税操作。', 'danger')
        return redirect(url_for('main.index'))
    
    tax_record = TaxRecord.query.get_or_404(tax_record_id)
    
    if tax_record.status != '已申报':
        flash('只能对已申报状态的税务记录执行缴税。', 'warning')
        return redirect(url_for('taxes.detail', tax_record_id=tax_record_id))
    
    payment_date = request.form.get('payment_date')
    tax_certificate = request.form.get('tax_certificate', '')
    notes = request.form.get('notes', '')
    
    if payment_date:
        try:
            payment_date = datetime.strptime(payment_date, '%Y-%m-%d').date()
        except ValueError:
            payment_date = date.today()
    else:
        payment_date = date.today()
    
    tax_record.status = '已缴纳'
    tax_record.payment_date = payment_date
    tax_record.tax_certificate = tax_certificate
    tax_record.notes = notes
    
    try:
        db.session.commit()
        flash('税务记录已标记为已缴纳！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'操作失败：{str(e)}', 'danger')
    
    return redirect(url_for('taxes.detail', tax_record_id=tax_record_id))

@taxes.route('/<int:tax_record_id>/refund', methods=['POST'])
@login_required
def refund(tax_record_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行退税操作。', 'danger')
        return redirect(url_for('main.index'))
    
    tax_record = TaxRecord.query.get_or_404(tax_record_id)
    
    if tax_record.status != '已缴纳':
        flash('只能对已缴纳状态的税务记录执行退税。', 'warning')
        return redirect(url_for('taxes.detail', tax_record_id=tax_record_id))
    
    notes = request.form.get('notes', '')
    
    tax_record.status = '已退税'
    tax_record.notes = notes
    
    try:
        db.session.commit()
        flash('税务记录已标记为已退税！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'操作失败：{str(e)}', 'danger')
    
    return redirect(url_for('taxes.detail', tax_record_id=tax_record_id))

@taxes.route('/statistics')
@login_required
def statistics():
    today = date.today()
    current_period = f'{today.year}-{today.month:02d}'
    last_period = get_last_period(current_period)
    
    # 基础查询
    base_query = TaxRecord.query
    if current_user.role not in ['admin', 'finance']:
        base_query = base_query.filter_by(anchor_id=current_user.id)
    
    # 本期统计
    current_records = base_query.filter_by(tax_period=current_period).all()
    current_taxable = sum(r.taxable_income for r in current_records)
    current_tax = sum(r.tax_amount for r in current_records)
    
    # 上期统计
    last_records = base_query.filter_by(tax_period=last_period).all()
    last_taxable = sum(r.taxable_income for r in last_records)
    last_tax = sum(r.tax_amount for r in last_records)
    
    # 按状态统计
    status_stats = db.session.query(
        TaxRecord.status,
        func.count(TaxRecord.id).label('count'),
        func.sum(TaxRecord.tax_amount).label('total_amount')
    )
    
    if current_user.role not in ['admin', 'finance']:
        status_stats = status_stats.filter_by(anchor_id=current_user.id)
    
    status_stats = status_stats.group_by(TaxRecord.status).all()
    
    # 按税期统计（最近6个月）
    periods = []
    p = current_period
    for _ in range(6):
        periods.append(p)
        p = get_last_period(p)
    periods.reverse()
    
    period_stats = []
    for period in periods:
        records = base_query.filter_by(tax_period=period).all()
        period_stats.append({
            'period': period,
            'taxable': sum(r.taxable_income for r in records),
            'tax': sum(r.tax_amount for r in records)
        })
    
    return render_template('taxes/statistics.html',
                          current_period=current_period,
                          current_taxable=current_taxable,
                          current_tax=current_tax,
                          last_period=last_period,
                          last_taxable=last_taxable,
                          last_tax=last_tax,
                          status_stats=status_stats,
                          period_stats=period_stats)

def generate_periods():
    """生成最近12个月的税期选项"""
    periods = []
    today = date.today()
    for i in range(12):
        year = today.year
        month = today.month - i
        if month <= 0:
            year -= 1
            month += 12
        periods.append(f'{year}-{month:02d}')
    return periods

def get_last_period(period):
    """获取上一个税期"""
    year, month = map(int, period.split('-'))
    month -= 1
    if month <= 0:
        year -= 1
        month = 12
    return f'{year}-{month:02d}'

def calculate_personal_income_tax(income):
    """计算个人所得税（简化版劳务报酬计算）"""
    # 劳务报酬所得计算
    # 每次收入不超过4000元：应纳税所得额 = 收入 - 800
    # 每次收入超过4000元：应纳税所得额 = 收入 * (1 - 20%)
    
    if income <= 800:
        return 0.0
    elif income <= 4000:
        taxable = income - 800
    else:
        taxable = income * (1 - 0.2)
    
    # 税率：20%，但对劳务报酬所得一次收入畸高的，可以实行加成征收
    # 简化处理：统一按20%计算
    return taxable * 0.2
