from django.contrib import admin
from .models import ContactForm


class ContactFormAdmin(admin.ModelAdmin):
    readonly_fields = (
        'description',
        'contact_name',
        'contact_email',
        'contact_phone_number',
        'contact_message',
        'date',
    )

    fields = (
        'description',
        'contact_email',
        'date',
        'contact_name',
        'contact_phone_number',
        'contact_message',
        'replied',
    )

    list_display = (
        'contact_name',
        'contact_email',
        'description',
        'date',
        'replied',
    )
    search_fields = ('contact_name', 'contact_email', 'description')
    list_filter = ('replied', 'date')

    ordering = ('-date',)


admin.site.register(ContactForm, ContactFormAdmin)
