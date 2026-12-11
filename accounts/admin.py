from django.contrib import admin
from .models import Profile

class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'address', 'location', 'telephone', 'user_group', 'country', 'garage', 'garage_role', 'must_change_password',)
    search_fields = ('location', 'user__username', 'user__groups__name', 'country')
    list_filter = ('user__groups', 'location', 'garage', 'garage_role')

    def user_group(self, obj):
        return " - ".join([t.name for t in obj.user.groups.all().order_by('name')])
    user_group.short_description = 'Grupo'

admin.site.register(Profile, ProfileAdmin)
