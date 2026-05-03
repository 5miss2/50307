from flask import Blueprint

earnings = Blueprint('earnings', __name__)

from app.earnings import views
