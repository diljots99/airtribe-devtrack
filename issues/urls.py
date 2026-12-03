from django.urls import re_path

from issues import views

# The trailing slash is optional: Django cannot redirect a POST to the slashed
# URL, so /api/issues (no slash) would otherwise fail.
urlpatterns = [
    re_path(r'^reporters/?$', views.reporters, name='reporters'),
    re_path(r'^issues/?$', views.issues, name='issues'),
]
