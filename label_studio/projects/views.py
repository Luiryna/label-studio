"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license."""

import logging

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, render
from organizations.roles import OrganizationRole
from projects.models import Project

logger = logging.getLogger(__name__)


@login_required
def project_list(request):
    return render(request, 'projects/list.html')


@login_required
def project_settings(request, pk, sub_path):
    get_object_or_404(Project.objects.for_user(request.user), pk=pk)
    role = request.user.project_access_role
    if role == OrganizationRole.ANNOTATOR:
        raise PermissionDenied
    if role == OrganizationRole.MANAGER and sub_path.rstrip('/') in {'storage', 'webhooks', 'danger-zone'}:
        raise PermissionDenied
    return render(request, 'projects/settings.html')
