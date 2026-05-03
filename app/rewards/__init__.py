from flask import Blueprint

rewards = Blueprint('rewards', __name__)

from app.rewards import views
