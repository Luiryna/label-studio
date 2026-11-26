from django.utils.functional import cached_property
from organizations.models import OrganizationMember
from organizations.roles import OrganizationRole, get_active_role


class UserMixin:
    @cached_property
    def project_access_role(self):
        return get_active_role(self)

    @property
    def is_annotator(self):
        return self.project_access_role == OrganizationRole.ANNOTATOR

    def is_project_annotator(self, project):
        return self.is_annotator and self.active_organization_id == project.organization_id

    def get_role(self, organization_or_pk, project=None, acting=True, prefer_project_role=False):
        """Roles exist only in Label Studio Enterprise."""
        return None

    def get_acting_role(self, organization_or_pk):
        """Acting as another role exists only in Label Studio Enterprise."""
        return None

    @property
    def is_view_only(self):
        return False

    def has_permission(self, user):
        return OrganizationMember.objects.filter(
            user=user, organization=user.active_organization, deleted_at__isnull=True
        ).exists()
