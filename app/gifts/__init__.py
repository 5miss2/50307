from flask import Blueprint

gifts = Blueprint('gifts', __name__)

from app.gifts import views
