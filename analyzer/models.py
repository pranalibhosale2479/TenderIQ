from django.db import models
class TenderPackage(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=24, default='processing')
    result = models.JSONField(default=dict)
    error = models.TextField(blank=True)
