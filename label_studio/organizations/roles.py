from django.db import models


class OrganizationRole(models.TextChoices):
    ADMIN = 'admin', 'Administrator'
    MANAGER = 'manager', 'Project Manager'
    ANNOTATOR = 'annotator', 'Annotator'


def get_active_role(user):
    if not user.is_authenticated or not user.active_organization_id:
        return None

    membership = (
        user.om_through.filter(organization_id=user.active_organization_id, deleted_at__isnull=True)
        .values_list('role', 'organization__created_by_id')
        .first()
    )
    if membership is None:
        return None
    role, owner_id = membership
    return OrganizationRole.ADMIN if user.pk == owner_id else role
