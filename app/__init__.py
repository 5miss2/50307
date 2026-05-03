from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from config import config

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = '请先登录以访问此页面。'

def create_app(config_name):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    config[config_name].init_app(app)
    
    db.init_app(app)
    login_manager.init_app(app)
    
    from app.main import main as main_blueprint
    app.register_blueprint(main_blueprint)
    
    from app.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')
    
    from app.anchors import anchors as anchors_blueprint
    app.register_blueprint(anchors_blueprint, url_prefix='/anchors')
    
    from app.gifts import gifts as gifts_blueprint
    app.register_blueprint(gifts_blueprint, url_prefix='/gifts')
    
    from app.rewards import rewards as rewards_blueprint
    app.register_blueprint(rewards_blueprint, url_prefix='/rewards')
    
    from app.earnings import earnings as earnings_blueprint
    app.register_blueprint(earnings_blueprint, url_prefix='/earnings')
    
    from app.settlements import settlements as settlements_blueprint
    app.register_blueprint(settlements_blueprint, url_prefix='/settlements')
    
    from app.withdrawals import withdrawals as withdrawals_blueprint
    app.register_blueprint(withdrawals_blueprint, url_prefix='/withdrawals')
    
    from app.taxes import taxes as taxes_blueprint
    app.register_blueprint(taxes_blueprint, url_prefix='/taxes')
    
    return app
