"""Root URLs: everything lives under /api/ in the issues app."""
from django.urls import include, path

urlpatterns = [
    path('api/', include('issues.urls')),
]
