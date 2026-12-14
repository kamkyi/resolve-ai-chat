from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("orders/", views.order_list, name="order_list"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("refunds/", views.refund_list, name="refund_list"),
    path("refunds/<int:pk>/decide/", views.refund_decide, name="refund_decide"),
    path("conversations/", views.conversation_list, name="conversation_list"),
    path("escalations/", views.escalation_list, name="escalation_list"),
    path("escalations/<int:pk>/", views.escalation_detail, name="escalation_detail"),
    path("escalations/<int:pk>/acknowledge/", views.escalation_acknowledge, name="escalation_acknowledge"),
    path("escalations/<int:pk>/reply/", views.escalation_reply, name="escalation_reply"),
    path("escalations/<int:pk>/call/", views.escalation_call, name="escalation_call"),
    path("escalations/<int:pk>/resolve/", views.escalation_resolve, name="escalation_resolve"),
    path("knowledge/", views.document_list, name="document_list"),
    path("knowledge/new/", views.document_create, name="document_create"),
    path("knowledge/<int:pk>/", views.document_edit, name="document_edit"),
    path("knowledge/<int:pk>/delete/", views.document_delete, name="document_delete"),
    path("knowledge/<int:pk>/reindex/", views.document_reindex, name="document_reindex"),
    path("security/", views.security_events, name="security_events"),
    path("settings/", views.shop_settings, name="shop_settings"),
    path("platform/", views.platform_shops, name="platform_shops"),
    path("platform/shops/new/", views.platform_shop_create, name="platform_shop_create"),
    path("platform/shops/<int:pk>/", views.platform_shop_edit, name="platform_shop_edit"),
]
