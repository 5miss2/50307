from flask import Blueprint

anchors = Blueprint('anchors', __name__)

from app.anchors import views
