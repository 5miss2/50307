from datetime import datetime, date
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True)
    email = db.Column(db.String(120), unique=True, index=True)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), default='anchor')  # admin, anchor, finance
    real_name = db.Column(db.String(64))
    id_card = db.Column(db.String(18))
    phone = db.Column(db.String(20))
    bank_account = db.Column(db.String(30))
    bank_name = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    # 关系
    anchor_profile = db.relationship('Anchor', backref='user', uselist=False)
    contracts = db.relationship('Contract', foreign_keys='Contract.anchor_id', backref='anchor', lazy='dynamic')
    approved_contracts = db.relationship('Contract', foreign_keys='Contract.approved_by', backref='approver', lazy='dynamic')
    rewards = db.relationship('Reward', backref='anchor', lazy='dynamic')
    earnings = db.relationship('Earning', backref='anchor', lazy='dynamic')
    settlements = db.relationship('Settlement', foreign_keys='Settlement.anchor_id', backref='anchor', lazy='dynamic')
    confirmed_settlements = db.relationship('Settlement', foreign_keys='Settlement.confirmed_by', backref='confirmer', lazy='dynamic')
    withdrawals = db.relationship('Withdrawal', foreign_keys='Withdrawal.anchor_id', backref='anchor', lazy='dynamic')
    reviewed_withdrawals = db.relationship('Withdrawal', foreign_keys='Withdrawal.reviewed_by', backref='reviewer', lazy='dynamic')
    tax_records = db.relationship('TaxRecord', backref='anchor', lazy='dynamic')
    
    @property
    def password(self):
        raise AttributeError('password is not a readable attribute')
    
    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<User {self.username}>'

class Anchor(db.Model):
    __tablename__ = 'anchors'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True)
    anchor_name = db.Column(db.String(64))
    platform_id = db.Column(db.String(64), unique=True)
    room_id = db.Column(db.String(64))
    category = db.Column(db.String(50))  # 主播分类：游戏、娱乐、教育等
    level = db.Column(db.String(20), default='普通')  # 普通、金牌、钻石等
    status = db.Column(db.String(20), default='未签约')  # 未签约、已签约、已解约
    join_date = db.Column(db.Date)
    exit_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Anchor {self.anchor_name}>'

class Contract(db.Model):
    __tablename__ = 'contracts'
    
    id = db.Column(db.Integer, primary_key=True)
    anchor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    contract_number = db.Column(db.String(64), unique=True)
    contract_type = db.Column(db.String(50))  # 独家合约、非独家合约
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    revenue_share_rate = db.Column(db.Float, default=0.5)  # 主播分成比例，默认50%
    base_salary = db.Column(db.Float, default=0.0)  # 底薪
    bonus_terms = db.Column(db.Text)  # 奖金条款
    status = db.Column(db.String(20), default='待审批')  # 待审批、已生效、已终止、已过期
    approval_status = db.Column(db.String(20), default='待审批')  # 待审批、已通过、已拒绝
    approved_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    approved_at = db.Column(db.DateTime)
    contract_file = db.Column(db.String(255))  # 合同文件路径
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Contract {self.contract_number}>'

class Gift(db.Model):
    __tablename__ = 'gifts'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)  # 礼物单价（虚拟币）
    real_value = db.Column(db.Float, nullable=False)  # 实际价值（人民币）
    image_url = db.Column(db.String(255))
    category = db.Column(db.String(50))  # 普通礼物、豪华礼物、特效礼物
    is_active = db.Column(db.Boolean, default=True)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    rewards = db.relationship('Reward', backref='gift', lazy='dynamic')
    
    def __repr__(self):
        return f'<Gift {self.name}>'

class Reward(db.Model):
    __tablename__ = 'rewards'
    
    id = db.Column(db.Integer, primary_key=True)
    anchor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    gift_id = db.Column(db.Integer, db.ForeignKey('gifts.id'))
    user_id = db.Column(db.Integer)  # 打赏用户ID（来自直播平台）
    user_name = db.Column(db.String(64))  # 打赏用户名
    quantity = db.Column(db.Integer, default=1)
    total_value = db.Column(db.Float, nullable=False)  # 总价值（人民币）
    stream_id = db.Column(db.String(64))  # 直播场次ID
    stream_title = db.Column(db.String(255))  # 直播标题
    reward_time = db.Column(db.DateTime, default=datetime.utcnow)
    is_settled = db.Column(db.Boolean, default=False)  # 是否已结算
    settlement_id = db.Column(db.Integer, db.ForeignKey('settlements.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Reward {self.id} - {self.total_value}>'

class Earning(db.Model):
    __tablename__ = 'earnings'
    
    id = db.Column(db.Integer, primary_key=True)
    anchor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    earning_type = db.Column(db.String(50))  # 打赏分成、底薪、奖金、其他
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(255))
    related_id = db.Column(db.Integer)  # 关联的记录ID（如打赏ID、合同ID等）
    earning_date = db.Column(db.Date, default=date.today)
    is_settled = db.Column(db.Boolean, default=False)  # 是否已结算
    settlement_id = db.Column(db.Integer, db.ForeignKey('settlements.id'))
    tax_deducted = db.Column(db.Float, default=0.0)  # 已扣税额
    net_amount = db.Column(db.Float, default=0.0)  # 税后金额
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Earning {self.id} - {self.amount}>'

class Settlement(db.Model):
    __tablename__ = 'settlements'
    
    id = db.Column(db.Integer, primary_key=True)
    anchor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    settlement_number = db.Column(db.String(64), unique=True)
    settlement_type = db.Column(db.String(20))  # 日结、周结、月结
    period_start = db.Column(db.Date)
    period_end = db.Column(db.Date)
    total_revenue = db.Column(db.Float, default=0.0)  # 总收益
    total_deductions = db.Column(db.Float, default=0.0)  # 总扣款（税、平台分成等）
    net_amount = db.Column(db.Float, default=0.0)  # 实际结算金额
    status = db.Column(db.String(20), default='待处理')  # 待处理、已确认、已支付、已拒绝
    confirmed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    confirmed_at = db.Column(db.DateTime)
    paid_at = db.Column(db.DateTime)
    payment_method = db.Column(db.String(50))  # 银行转账、支付宝、微信等
    transaction_id = db.Column(db.String(128))  # 交易流水号
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    rewards = db.relationship('Reward', backref='settlement', lazy='dynamic')
    earnings = db.relationship('Earning', backref='settlement', lazy='dynamic')
    
    def __repr__(self):
        return f'<Settlement {self.settlement_number}>'

class Withdrawal(db.Model):
    __tablename__ = 'withdrawals'
    
    id = db.Column(db.Integer, primary_key=True)
    anchor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    withdrawal_number = db.Column(db.String(64), unique=True)
    amount = db.Column(db.Float, nullable=False)  # 提现金额
    tax_amount = db.Column(db.Float, default=0.0)  # 扣税金额
    actual_amount = db.Column(db.Float, default=0.0)  # 实际到账金额
    bank_account = db.Column(db.String(30))
    bank_name = db.Column(db.String(64))
    bank_branch = db.Column(db.String(64))
    status = db.Column(db.String(20), default='待审核')  # 待审核、已通过、已拒绝、已转账、转账失败
    request_time = db.Column(db.DateTime, default=datetime.utcnow)
    review_time = db.Column(db.DateTime)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    review_notes = db.Column(db.Text)
    transfer_time = db.Column(db.DateTime)
    transaction_id = db.Column(db.String(128))
    fail_reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Withdrawal {self.withdrawal_number}>'

class TaxRecord(db.Model):
    __tablename__ = 'tax_records'
    
    id = db.Column(db.Integer, primary_key=True)
    anchor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    tax_number = db.Column(db.String(64), unique=True)
    tax_type = db.Column(db.String(50))  # 个人所得税、增值税等
    tax_period = db.Column(db.String(20))  # 所属期：如2024年1月
    taxable_income = db.Column(db.Float, default=0.0)  # 应税收入
    tax_rate = db.Column(db.Float, default=0.0)  # 税率
    tax_amount = db.Column(db.Float, default=0.0)  # 应缴税额
    deduction_amount = db.Column(db.Float, default=0.0)  # 已扣税额
    status = db.Column(db.String(20), default='待申报')  # 待申报、已申报、已缴纳、已退税
    declaration_date = db.Column(db.Date)
    payment_date = db.Column(db.Date)
    tax_certificate = db.Column(db.String(255))  # 完税证明文件路径
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<TaxRecord {self.tax_number}>'

class SystemSetting(db.Model):
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(128), unique=True, nullable=False)
    value = db.Column(db.Text)
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<SystemSetting {self.key}>'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))
