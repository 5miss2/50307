from flask import Blueprint

taxes = Blueprint('taxes', __name__)

from app.taxes import views
