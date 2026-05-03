from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.earnings import earnings
from app.models import Earning, Reward, Contract, Anchor, User
from app import db
from datetime import datetime, date, timedelta
from sqlalchemy import func

@earnings.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 筛选条件
    anchor_id = request.args.get('anchor_id', type=int)
    earning_type = request.args.get('earning_type')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    is_settled = request.args.get('is_settled')
    
    query = Earning.query
    
    # 权限控制
    if current_user.role not in ['admin', 'finance']:
        query = query.filter_by(anchor_id=current_user.id)
    elif anchor_id:
        query = query.filter_by(anchor_id=anchor_id)
    
    if earning_type:
        query = query.filter_by(earning_type=earning_type)
    
    if start_date:
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d').date()
            query = query.filter(Earning.earning_date >= start)
        except ValueError:
            pass
    
    if end_date:
        try:
            end = datetime.strptime(end_date, '%Y-%m-%d').date()
            query = query.filter(Earning.earning_date <= end)
        except ValueError:
            pass
    
    if is_settled is not None and is_settled != '':
        query = query.filter_by(is_settled=is_settled == 'true')
    
    pagination = query.order_by(Earning.earning_date.desc(), Earning.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    earnings_list = pagination.items
    
    # 统计数据
    total_amount = db.session.query(func.sum(Earning.amount)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(Earning.amount)).scalar() or 0
    
    total_net = db.session.query(func.sum(Earning.net_amount)).filter(
        query.whereclause
    ).scalar() or 0 if query.whereclause else db.session.query(func.sum(Earning.net_amount)).scalar() or 0
    
    # 获取所有主播供筛选
    anchors_list = []
    if current_user.role in ['admin', 'finance']:
        anchors_list = Anchor.query.all()
    
    return render_template('earnings/list.html',
                          earnings=earnings_list,
                          pagination=pagination,
                          total_amount=total_amount,
                          total_net=total_net,
                          anchors=anchors_list,
                          earning_types=['打赏分成', '底薪', '奖金', '其他'],
                          current_filters={
                              'anchor_id': anchor_id,
                              'earning_type': earning_type,
                              'start_date': start_date,
                              'end_date': end_date,
                              'is_settled': is_settled
                          })

@earnings.route('/<int:earning_id>')
@login_required
def detail(earning_id):
    earning = Earning.query.get_or_404(earning_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != earning.anchor_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    anchor = Anchor.query.filter_by(user_id=earning.anchor_id).first()
    
    return render_template('earnings/detail.html',
                          earning=earning,
                          anchor=anchor)

@earnings.route('/calculate', methods=['GET', 'POST'])
@login_required
def calculate():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限执行收益计算。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        anchor_id = request.form.get('anchor_id', type=int)
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        earning_type = request.form.get('earning_type', '打赏分成')
        
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d')
            end = datetime.strptime(end_date, '%Y-%m-%d')
            end = end + timedelta(days=1)
        except ValueError:
            flash('日期格式错误。', 'danger')
            return render_template('earnings/calculate.html')
        
        # 获取主播的合同
        contract = Contract.query.filter_by(
            anchor_id=anchor_id,
            status='已生效'
        ).first()
        
        if not contract:
            flash('该主播没有有效的合同。', 'danger')
            return render_template('earnings/calculate.html')
        
        # 计算打赏分成
        rewards = Reward.query.filter(
            Reward.anchor_id == anchor_id,
            Reward.reward_time >= start,
            Reward.reward_time < end,
            Reward.is_settled == False
        ).all()
        
        total_reward_value = sum(r.total_value for r in rewards)
        share_amount = total_reward_value * contract.revenue_share_rate
        
        # 创建收益记录
        earning = Earning(
            anchor_id=anchor_id,
            earning_type=earning_type,
            amount=share_amount,
            description=f'{start_date}至{end_date}打赏分成',
            earning_date=date.today(),
            is_settled=False,
            tax_deducted=0.0,
            net_amount=share_amount
        )
        
        try:
            db.session.add(earning)
            
            # 标记打赏为已处理
            for reward in rewards:
                reward.is_settled = True
            
            db.session.commit()
            flash(f'收益计算成功！金额：¥{share_amount:.2f}', 'success')
            return redirect(url_for('earnings.detail', earning_id=earning.id))
        except Exception as e:
            db.session.rollback()
            flash(f'收益计算失败：{str(e)}', 'danger')
    
    # 获取所有主播
    anchors_list = Anchor.query.filter_by(status='已签约').all()
    
    return render_template('earnings/calculate.html',
                          anchors=anchors_list)

@earnings.route('/batch-calculate', methods=['POST'])
@login_required
def batch_calculate():
    if current_user.role not in ['admin', 'finance']:
        return jsonify({'success': False, 'message': '无权限'}), 403
    
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')
    
    try:
        start = datetime.strptime(start_date, '%Y-%m-%d')
        end = datetime.strptime(end_date, '%Y-%m-%d')
        end = end + timedelta(days=1)
    except ValueError:
        return jsonify({'success': False, 'message': '日期格式错误'}), 400
    
    # 获取所有有有效合同的主播
    contracts = Contract.query.filter_by(status='已生效').all()
    
    results = []
    for contract in contracts:
        # 计算打赏分成
        rewards = Reward.query.filter(
            Reward.anchor_id == contract.anchor_id,
            Reward.reward_time >= start,
            Reward.reward_time < end,
            Reward.is_settled == False
        ).all()
        
        if not rewards:
            continue
        
        total_reward_value = sum(r.total_value for r in rewards)
        share_amount = total_reward_value * contract.revenue_share_rate
        
        try:
            # 创建收益记录
            earning = Earning(
                anchor_id=contract.anchor_id,
                earning_type='打赏分成',
                amount=share_amount,
                description=f'{start_date}至{end_date}打赏分成',
                earning_date=date.today(),
                is_settled=False,
                tax_deducted=0.0,
                net_amount=share_amount
            )
            
            db.session.add(earning)
            
            # 标记打赏为已处理
            for reward in rewards:
                reward.is_settled = True
            
            results.append({
                'anchor_id': contract.anchor_id,
                'amount': share_amount,
                'status': 'success'
            })
        except Exception as e:
            results.append({
                'anchor_id': contract.anchor_id,
                'error': str(e),
                'status': 'failed'
            })
    
    try:
        db.session.commit()
        return jsonify({
            'success': True,
            'message': f'成功计算 {len([r for r in results if r["status"] == "success"])} 位主播的收益',
            'results': results
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500

@earnings.route('/add-bonus', methods=['GET', 'POST'])
@login_required
def add_bonus():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限添加奖金。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        anchor_id = request.form.get('anchor_id', type=int)
        amount = request.form.get('amount', type=float)
        description = request.form.get('description')
        earning_date = request.form.get('earning_date')
        
        try:
            earning_date = datetime.strptime(earning_date, '%Y-%m-%d').date()
        except ValueError:
            earning_date = date.today()
        
        earning = Earning(
            anchor_id=anchor_id,
            earning_type='奖金',
            amount=amount,
            description=description,
            earning_date=earning_date,
            is_settled=False,
            tax_deducted=0.0,
            net_amount=amount
        )
        
        try:
            db.session.add(earning)
            db.session.commit()
            flash('奖金添加成功！', 'success')
            return redirect(url_for('earnings.detail', earning_id=earning.id))
        except Exception as e:
            db.session.rollback()
            flash(f'奖金添加失败：{str(e)}', 'danger')
    
    # 获取所有主播
    anchors_list = Anchor.query.filter_by(status='已签约').all()
    
    return render_template('earnings/add_bonus.html',
                          anchors=anchors_list)
