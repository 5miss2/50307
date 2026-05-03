from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from app.anchors import anchors
from app.models import User, Anchor, Contract
from app import db
from datetime import datetime, date
from sqlalchemy import func

@anchors.route('/')
@login_required
def list():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    pagination = Anchor.query.order_by(Anchor.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    anchors_list = pagination.items
    
    return render_template('anchors/list.html', 
                          anchors=anchors_list,
                          pagination=pagination)

@anchors.route('/<int:anchor_id>')
@login_required
def detail(anchor_id):
    anchor = Anchor.query.get_or_404(anchor_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != anchor.user_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    contracts = Contract.query.filter_by(anchor_id=anchor.user_id).order_by(Contract.created_at.desc()).all()
    
    return render_template('anchors/detail.html', 
                          anchor=anchor,
                          contracts=contracts)

@anchors.route('/edit-profile', methods=['GET', 'POST'])
@login_required
def edit_profile():
    anchor = Anchor.query.filter_by(user_id=current_user.id).first()
    
    if not anchor:
        anchor = Anchor(
            user_id=current_user.id,
            anchor_name=current_user.username,
            status='未签约'
        )
        db.session.add(anchor)
        db.session.commit()
    
    if request.method == 'POST':
        anchor.anchor_name = request.form.get('anchor_name')
        anchor.platform_id = request.form.get('platform_id')
        anchor.room_id = request.form.get('room_id')
        anchor.category = request.form.get('category')
        
        try:
            db.session.commit()
            flash('主播档案更新成功！', 'success')
            return redirect(url_for('anchors.detail', anchor_id=anchor.id))
        except Exception as e:
            db.session.rollback()
            flash(f'更新失败：{str(e)}', 'danger')
    
    return render_template('anchors/edit_profile.html', anchor=anchor)

@anchors.route('/contracts')
@login_required
def contracts():
    if current_user.role in ['admin', 'finance']:
        page = request.args.get('page', 1, type=int)
        per_page = 20
        
        pagination = Contract.query.order_by(Contract.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        contracts_list = pagination.items
        
        return render_template('anchors/contracts_list.html',
                              contracts=contracts_list,
                              pagination=pagination)
    else:
        contracts_list = Contract.query.filter_by(
            anchor_id=current_user.id
        ).order_by(Contract.created_at.desc()).all()
        
        return render_template('anchors/my_contracts.html',
                              contracts=contracts_list)

@anchors.route('/contracts/create', methods=['GET', 'POST'])
@login_required
def create_contract():
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限创建合同。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        anchor_id = request.form.get('anchor_id', type=int)
        contract_number = request.form.get('contract_number')
        contract_type = request.form.get('contract_type')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        revenue_share_rate = request.form.get('revenue_share_rate', type=float)
        base_salary = request.form.get('base_salary', type=float, default=0.0)
        bonus_terms = request.form.get('bonus_terms')
        
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        except ValueError:
            flash('日期格式错误，请使用YYYY-MM-DD格式。', 'danger')
            return render_template('anchors/create_contract.html')
        
        contract = Contract(
            anchor_id=anchor_id,
            contract_number=contract_number,
            contract_type=contract_type,
            start_date=start_date,
            end_date=end_date,
            revenue_share_rate=revenue_share_rate,
            base_salary=base_salary,
            bonus_terms=bonus_terms,
            status='待审批',
            approval_status='待审批'
        )
        
        try:
            db.session.add(contract)
            
            db.session.commit()
            flash('合同创建成功！请等待审批。', 'success')
            return redirect(url_for('anchors.contract_detail', contract_id=contract.id))
        except Exception as e:
            db.session.rollback()
            flash(f'合同创建失败：{str(e)}', 'danger')
    
    # 获取所有主播
    anchors_list = Anchor.query.all()
    return render_template('anchors/create_contract.html', anchors=anchors_list)

@anchors.route('/contracts/<int:contract_id>')
@login_required
def contract_detail(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    
    if current_user.role not in ['admin', 'finance'] and current_user.id != contract.anchor_id:
        flash('您没有权限访问此页面。', 'danger')
        return redirect(url_for('main.index'))
    
    anchor = Anchor.query.filter_by(user_id=contract.anchor_id).first()
    
    return render_template('anchors/contract_detail.html',
                          contract=contract,
                          anchor=anchor)

@anchors.route('/contracts/<int:contract_id>/approve', methods=['POST'])
@login_required
def approve_contract(contract_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限审批合同。', 'danger')
        return redirect(url_for('main.index'))
    
    contract = Contract.query.get_or_404(contract_id)
    
    if contract.approval_status != '待审批':
        flash('该合同已审批，无法再次审批。', 'warning')
        return redirect(url_for('anchors.contract_detail', contract_id=contract_id))
    
    contract.approval_status = '已通过'
    contract.status = '已生效'
    contract.approved_by = current_user.id
    contract.approved_at = datetime.utcnow()
    
    # 更新主播状态
    anchor = Anchor.query.filter_by(user_id=contract.anchor_id).first()
    if anchor:
        anchor.status = '已签约'
        anchor.join_date = contract.start_date
    
    try:
        db.session.commit()
        flash('合同审批通过！主播状态已更新为已签约。', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'审批失败：{str(e)}', 'danger')
    
    return redirect(url_for('anchors.contract_detail', contract_id=contract_id))

@anchors.route('/contracts/<int:contract_id>/terminate', methods=['POST'])
@login_required
def terminate_contract(contract_id):
    if current_user.role not in ['admin', 'finance']:
        flash('您没有权限终止合同。', 'danger')
        return redirect(url_for('main.index'))
    
    contract = Contract.query.get_or_404(contract_id)
    
    contract.status = '已终止'
    
    # 更新主播状态
    anchor = Anchor.query.filter_by(user_id=contract.anchor_id).first()
    if anchor:
        anchor.status = '已解约'
        anchor.exit_date = date.today()
    
    try:
        db.session.commit()
        flash('合同已终止！', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'终止失败：{str(e)}', 'danger')
    
    return redirect(url_for('anchors.contract_detail', contract_id=contract_id))

@anchors.route('/api/search', methods=['GET'])
@login_required
def api_search():
    if current_user.role not in ['admin', 'finance']:
        return jsonify({'error': '无权限'}), 403
    
    query = request.args.get('q', '')
    
    if query:
        anchors_list = Anchor.query.filter(
            Anchor.anchor_name.contains(query) |
            Anchor.platform_id.contains(query)
        ).limit(10).all()
        
        result = [{'id': a.id, 'user_id': a.user_id, 'anchor_name': a.anchor_name, 'platform_id': a.platform_id} for a in anchors_list]
        return jsonify(result)
    
    return jsonify([])
