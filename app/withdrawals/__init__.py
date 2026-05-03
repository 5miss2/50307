from flask import Blueprint

withdrawals = Blueprint('withdrawals', __name__)

from app.withdrawals import views
