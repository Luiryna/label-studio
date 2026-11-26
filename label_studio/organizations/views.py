"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from organizations.roles import OrganizationRole


@login_required
def organization_people_list(request):
    if request.user.project_access_role != OrganizationRole.ADMIN:
        raise PermissionDenied
    return render(request, 'organizations/people_list.html')


@login_required
def simple_view(request):
    return organization_people_list(request)
