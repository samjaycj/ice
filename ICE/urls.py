from django.urls import path
from .views import CRMBBPackageChange

urlpatterns = [
    path('crm_bb_package_change/', CRMBBPackageChange.as_view(), name='crm_bb_package_change'),
]
