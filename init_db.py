from run import app, db
from app.models import User, Anchor, Gift
from datetime import datetime

def init_database():
    print("Creating database tables...")
    with app.app_context():
        db.create_all()
        print("Database tables created successfully!")
        
        # 创建管理员用户
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(
                username='admin',
                email='admin@example.com',
                password='admin123',
                role='admin',
                real_name='系统管理员',
                is_active=True
            )
            db.session.add(admin)
            print("Created admin user: admin / admin123")
        
        # 创建财务用户
        finance = User.query.filter_by(username='finance').first()
        if not finance:
            finance = User(
                username='finance',
                email='finance@example.com',
                password='finance123',
                role='finance',
                real_name='财务人员',
                is_active=True
            )
            db.session.add(finance)
            print("Created finance user: finance / finance123")
        
        # 创建示例主播用户
        anchor1 = User.query.filter_by(username='主播小明').first()
        if not anchor1:
            anchor1 = User(
                username='主播小明',
                email='xiaoming@example.com',
                password='123456',
                role='anchor',
                real_name='张明',
                phone='13800138001',
                is_active=True
            )
            db.session.add(anchor1)
            db.session.flush()
            
            anchor_profile1 = Anchor(
                user_id=anchor1.id,
                anchor_name='主播小明',
                platform_id='ANCHOR001',
                room_id='ROOM001',
                category='娱乐',
                level='金牌',
                status='已签约'
            )
            db.session.add(anchor_profile1)
            print("Created anchor user: 主播小明 / 123456")
        
        # 创建示例礼物
        if Gift.query.count() == 0:
            gifts = [
                Gift(name='小心心', description='送给主播的小小心意', price=10.0, real_value=1.0, category='普通礼物', is_active=True, sort_order=1),
                Gift(name='棒棒糖', description='甜甜的棒棒糖', price=50.0, real_value=5.0, category='普通礼物', is_active=True, sort_order=2),
                Gift(name='火箭', description='超级火箭，引爆直播间', price=5000.0, real_value=500.0, category='豪华礼物', is_active=True, sort_order=3),
                Gift(name='游艇', description='豪华游艇，彰显身份', price=10000.0, real_value=1000.0, category='豪华礼物', is_active=True, sort_order=4),
                Gift(name='飞机', description='私人飞机，炫酷特效', price=2000.0, real_value=200.0, category='特效礼物', is_active=True, sort_order=5),
            ]
            for gift in gifts:
                db.session.add(gift)
            print("Created sample gifts")
        
        db.session.commit()
        print("All data created successfully!")
        print("\n" + "="*50)
        print("系统初始化完成！")
        print("="*50)
        print("\n默认账户：")
        print("  管理员: admin / admin123")
        print("  财务: finance / finance123")
        print("  主播: 主播小明 / 123456")
        print("\n请运行 python run.py 启动系统")

if __name__ == '__main__':
    init_database()
