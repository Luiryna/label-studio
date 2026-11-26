from core.permissions import ViewClassPermission, has_project_role_permission
from organizations.roles import OrganizationRole
from rest_framework.permissions import SAFE_METHODS, BasePermission


class HasObjectPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        if request.user.project_access_role == OrganizationRole.ADMIN:
            return True
        get_required = getattr(view, 'get_permission_required', None)
        required = get_required() if get_required else getattr(view, 'permission_required', None)
        method = 'GET' if request.method == 'HEAD' else request.method
        if isinstance(required, ViewClassPermission):
            required = getattr(required, method, None)
        return has_project_role_permission(request.user, required)

    def has_object_permission(self, request, view, obj):
        return obj.has_permission(request.user)


class OrganizationAdminOnly(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.project_access_role == OrganizationRole.ADMIN


class SelfOrOrganizationAdmin(OrganizationAdminOnly):
    def has_permission(self, request, view):
        if super().has_permission(request, view):
            return True
        user = request.user
        return user.is_authenticated and str(user.pk) == str(view.kwargs.get('pk'))


class MemberHasOwnerPermission(OrganizationAdminOnly):
    def has_object_permission(self, request, view, obj):
        if request.method not in SAFE_METHODS and not request.user.own_organization:
            return False

        return obj.has_permission(request.user)
