from django.urls import path
from .views import AssetListCreateView, AssetSearchView

urlpatterns = [
    path("", AssetListCreateView.as_view(), name="asset-list-create"),
    path("search/", AssetSearchView.as_view(), name="asset-search"),
]
