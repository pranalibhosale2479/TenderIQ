from django.urls import path
from analyzer.views import health, upload_package, package_detail, frontend
urlpatterns = [path('', frontend), path('api/health/', health), path('api/packages/', upload_package), path('api/packages/<int:package_id>/', package_detail)]
