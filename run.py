import os
from app import create_app, db
from app.models import User, Anchor, Contract, Gift, Reward, Earning, Settlement, Withdrawal, TaxRecord
from flask_migrate import Migrate
from datetime import datetime, date, timedelta
import click

app = create_app(os.getenv('FLASK_CONFIG') or 'default')
migrate = Migrate(app, db)

@app.shell_context_processor
def make_shell_context():
    return dict(db=db, 
                User=User, 
                Anchor=Anchor, 
                Contract=Contract,
                Gift=Gift,
                Reward=Reward,
                Earning=Earning,
                Settlement=Settlement,
                Withdrawal=Withdrawal,
                TaxRecord=TaxRecord)

@app.cli.command()
def init_db():
    """Initialize the database."""
    db.create_all()
    click.echo('Initialized the database.')

@app.cli.command()
def create_admin():
    """Create an admin user."""
    admin = User.query.filter_by(username='admin').first()
    if admin:
        click.echo('Admin user already exists.')
        return
    
    admin = User(
        username='admin',
        email='admin@example.com',
        password='admin123',
        role='admin',
        real_name='系统管理员',
        is_active=True
    )
    
    finance = User(
        username='finance',
        email='finance@example.com',
        password='finance123',
        role='finance',
        real_name='财务人员',
        is_active=True
    )
    
    db.session.add(admin)
    db.session.add(finance)
    db.session.commit()
    
    click.echo('Created admin user: admin / admin123')
    click.echo('Created finance user: finance / finance123')

@app.cli.command()
def seed_data():
    """Seed the database with sample data."""
    # 检查是否已有数据
    if Gift.query.count() > 0:
        click.echo('Sample data already exists.')
        return
    
    # 创建示例礼物
    gifts = [
        Gift(name='小心心', description='送给主播的小小心意', price=10.0, real_value=1.0, category='普通礼物', is_active=True, sort_order=1),
        Gift(name='棒棒糖', description='甜甜的棒棒糖', price=50.0, real_value=5.0, category='普通礼物', is_active=True, sort_order=2),
        Gift(name='火箭', description='超级火箭，引爆直播间', price=5000.0, real_value=500.0, category='豪华礼物', is_active=True, sort_order=3),
        Gift(name='游艇', description='豪华游艇，彰显身份', price=10000.0, real_value=1000.0, category='豪华礼物', is_active=True, sort_order=4),
        Gift(name='飞机', description='私人飞机，炫酷特效', price=2000.0, real_value=200.0, category='特效礼物', is_active=True, sort_order=5),
        Gift(name='皇冠', description='尊贵皇冠，直播间王者', price=50000.0, real_value=5000.0, category='特效礼物', is_active=True, sort_order=6),
    ]
    
    for gift in gifts:
        db.session.add(gift)
    
    db.session.commit()
    click.echo('Created sample gifts.')

@app.cli.command()
@click.option('--host', default='0.0.0.0', help='The host to bind to')
@click.option('--port', default=5000, help='The port to bind to')
@click.option('--debug', is_flag=True, help='Run in debug mode')
def runserver(host, port, debug):
    """Run the development server."""
    app.run(host=host, port=port, debug=debug)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
