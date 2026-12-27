from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "created_at",
        "updated_at",
    )

    search_fields = ("title", "content")

    list_filter = ("created_at",)

    readonly_fields = ("created_at", "updated_at")

    ordering = ("-created_at",)

    list_per_page = 20


admin.site.site_header = "Roshan Document Intelligence"
admin.site.site_title = "Roshan Admin"
admin.site.index_title = "Document Management"
