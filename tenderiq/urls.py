from django.urls import path
from django.views.generic import RedirectView
from analyzer.views import health, upload_package, package_detail, frontend, source_document
urlpatterns = [path('', frontend), path('api/health/', health), path('api/packages/', upload_package), path('api/packages/<int:package_id>/', package_detail), path('api/sources/<str:document_id>/', source_document)]
