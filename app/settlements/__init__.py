from flask import Blueprint

settlements = Blueprint('settlements', __name__)

from app.settlements import views
